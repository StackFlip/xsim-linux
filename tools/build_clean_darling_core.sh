#!/usr/bin/env bash
# Build Darling's "core" component, 64-bit only, from an unmodified checkout.
#
#   tools/build_clean_darling_core.sh <darling-checkout> <output-dir>
#
# Nothing is installed on the host and no xsim container, prefix, overlay or
# provider is touched. The checkout (with its submodules) is mounted read-only
# into a throwaway container of IMAGE, which has no network. Configuration
# mirrors debian/rules of the checkout (how the official debs were made):
#   CFLAGS="" CXXFLAGS="" CPPFLAGS="" LDFLAGS="" cmake <src>
#     -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_POSITION_INDEPENDENT_CODE=ON
#     -DDEBIAN_PACKAGING=ON -DJSC_UNIFIED_BUILD=ON      (generator: Unix Makefiles,
#     no CMAKE_BUILD_TYPE, compiler picked by Darling's CMakeLists: "clang")
#   make -j$(nproc)
#   DESTDIR=<stage> cmake -DCOMPONENT=core -P cmake_install.cmake
# plus -DCOMPONENTS=core -DTARGET_i386=OFF, and CMAKE_EXPORT_COMPILE_COMMANDS=ON
# (writes a JSON file next to the build; does not change any object).
#
# OFFICIAL_PATHS=1: build at the paths the official debs were built at
# (GitHub Actions: source /home/runner/work/darling/darling, build dir
# .../debbuild; both are compiled into the binaries through __FILE__ and the
# linker's debug map). The tracked files of the checkout and its submodules are
# first exported to <output-dir>/source (git ls-files --recurse-submodules),
# with an empty debbuild/ as mount point, and that copy is mounted read-only.
#
# SUBMODULES_ONLY=<file>: export as above, but only the submodules named in
# <file> (one path per line) get their files; every other submodule is an empty
# folder, as in a clone where it was never initialised. Used to verify which
# submodules the core component needs.
# TARGET_I386=ON: diagnostic only; builds the i386 slices too (default OFF).
# COMPONENTS=<list>: Darling components to configure instead of "core", separated
# by ";" (Darling adds each one's dependencies). INSTALL_COMPONENTS=<names
# separated by spaces>: install each named component into <output-dir>/stage/<name>,
# as debian/rules does per package, instead of installing "core" into stage/.
#
# Output layout: <output-dir>/{build,stage,logs,receipt.json}[,source]
set -euo pipefail

[ $# -eq 2 ] || { echo "usage: $0 <darling-checkout> <output-dir>" >&2; exit 2; }
src=$(realpath "$1"); out=$(realpath -m "$2")
IMAGE=${IMAGE:-xsim-darling-builder:24.04}
JOBS=${JOBS:-$(nproc)}
repo=$(cd "$(dirname "$0")/.." && pwd)

python3 "$repo/tools/disk_floor.py" || { echo "disk floor failed; not building" >&2; exit 3; }
[ -e "$out" ] && { echo "refusing to reuse $out" >&2; exit 2; }
[ -f "$src/CMakeLists.txt" ] || { echo "not a Darling checkout: $src" >&2; exit 2; }
if [ -n "$(git -C "$src" status --porcelain --ignore-submodules=none)" ]; then
  echo "checkout is not clean (git status --porcelain is not empty)" >&2; exit 2
fi

mkdir -p "$out/build" "$out/stage" "$out/logs"
commit=$(git -C "$src" rev-parse HEAD)
git -C "$src" submodule status --recursive > "$out/logs/submodules.txt"
SRC_IN=/src/darling BUILD_IN=/build mount_src=$src
if [ "${OFFICIAL_PATHS:-0}" = 1 ]; then
  SRC_IN=/home/runner/work/darling/darling BUILD_IN=/home/runner/work/darling/darling/debbuild
fi
if [ "${OFFICIAL_PATHS:-0}" = 1 ] || [ -n "${SUBMODULES_ONLY:-}" ]; then
  mkdir "$out/source"
  t0=$(date +%s)
  if [ -n "${SUBMODULES_ONLY:-}" ]; then
    cp "$SUBMODULES_ONLY" "$out/logs/submodules-only.txt"
    awk '{print $2}' "$out/logs/submodules.txt" > "$out/logs/submodule-paths.txt"
    (cd "$src" && git ls-files --recurse-submodules -z) | python3 -c '
import sys
paths = sorted(open(sys.argv[1]).read().split(), key=len, reverse=True)
keep = set(open(sys.argv[2]).read().split())
for f in sys.stdin.buffer.read().split(b"\0"):
    if not f: continue
    s = next((p for p in paths if f.decode() .startswith(p + "/")), None)
    if s is None or s in keep: sys.stdout.buffer.write(f + b"\0")
' "$out/logs/submodule-paths.txt" "$SUBMODULES_ONLY" > "$out/logs/exported-files.nul"
    (cd "$src" && tar --null -T "$out/logs/exported-files.nul" -cf -) | tar -xf - -C "$out/source"
    (cd "$out/source" && xargs mkdir -p < "$out/logs/submodule-paths.txt")
  else
    (cd "$src" && git ls-files --recurse-submodules -z | tar --null -T - -cf -) | tar -xf - -C "$out/source"
  fi
  mkdir -p "$out/source/debbuild"
  echo "{\"phase\": \"export-source\", \"exit_code\": 0, \"elapsed_seconds\": $(( $(date +%s) - t0 ))}" \
    >> "$out/logs/phases.jsonl"
  mount_src=$out/source
fi
image_id=$(docker image inspect --format '{{.Id}}' "$IMAGE")

CMAKE_OPTIONS=(-G "Unix Makefiles" -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_POSITION_INDEPENDENT_CODE=ON
               -DDEBIAN_PACKAGING=ON -DJSC_UNIFIED_BUILD=ON "-DCOMPONENTS=${COMPONENTS:-core}" -DTARGET_i386=${TARGET_I386:-OFF}
               -DCMAKE_EXPORT_COMPILE_COMMANDS=ON)

# Explicit experimental flags preserve assertions and the default build type.
if [ "${XSIM_OPTIMIZE:-0}" = 1 ]; then
  CMAKE_OPTIONS+=(-DCMAKE_C_FLAGS=-O2 -DCMAKE_CXX_FLAGS=-O2 -DCMAKE_OBJC_FLAGS=-O2 -DCMAKE_OBJCXX_FLAGS=-O2)
fi

# Sample disk use of the build and stage folders while the container runs.
( while sleep 60; do du -sk "$out/build" "$out/stage" 2>/dev/null | awk '{s+=$1} END {print s}'; done ) \
  > "$out/logs/du-samples.txt" &
sampler=$!
trap 'kill $sampler 2>/dev/null || true' EXIT

# One container per phase so each phase has its own log and exit code.
run_phase() {  # name, shell script
  local name=$1 script=$2 t0 rc
  t0=$(date +%s)
  set +e
  docker run --rm ${XSIM_BUILD_CONTAINER_PREFIX:+--name "${XSIM_BUILD_CONTAINER_PREFIX}-${name}"} --network none --user "$(id -u):$(id -g)" \
    --mount "type=bind,source=$mount_src,target=$SRC_IN,readonly" \
    --mount "type=bind,source=$out/build,target=$BUILD_IN" \
    --mount "type=bind,source=$out/stage,target=/stage" \
    -e HOME=$BUILD_IN/.home -w "$BUILD_IN" "$IMAGE" nice -n 19 bash -euo pipefail -c "$script" \
    > "$out/logs/$name.log" 2>&1
  rc=$?
  set -e
  printf '{"phase": "%s", "exit_code": %d, "elapsed_seconds": %d}\n' \
    "$name" "$rc" $(( $(date +%s) - t0 )) >> "$out/logs/phases.jsonl"
  return $rc
}

opts=$(printf '%q ' "${CMAKE_OPTIONS[@]}")
printf '%s\n' "${CMAKE_OPTIONS[@]}" > "$out/logs/cmake-options.txt"
start=$(date +%s)
status=ok
run_phase configure "CFLAGS='' CXXFLAGS='' CPPFLAGS='' LDFLAGS='' cmake -S $SRC_IN -B $BUILD_IN $opts" \
  || status=configure-failed
[ "$status" = ok ] && { run_phase build "make -j$JOBS" || status=build-failed; }
install_script="DESTDIR=/stage cmake -DCOMPONENT=core -P cmake_install.cmake"
if [ -n "${INSTALL_COMPONENTS:-}" ]; then
  install_script="for c in $INSTALL_COMPONENTS; do DESTDIR=/stage/\$c cmake -DCOMPONENT=\$c -P cmake_install.cmake; done"
fi
[ "$status" = ok ] && { run_phase install "$install_script" || status=install-failed; }
elapsed=$(( $(date +%s) - start ))
kill $sampler 2>/dev/null || true
wait $sampler 2>/dev/null || true

peak_kib=$(sort -n "$out/logs/du-samples.txt" | tail -1); peak_kib=${peak_kib:-0}
build_kib=$(du -sk "$out/build" | cut -f1)
stage_kib=$(du -sk "$out/stage" | cut -f1)
src_kib=$(du -sk "$mount_src" | cut -f1)
[ $((build_kib + stage_kib)) -gt "$peak_kib" ] && peak_kib=$((build_kib + stage_kib))

python3 - "$out" <<EOF
import json, sys
out = sys.argv[1]
subs = [l.split()[:2] for l in open(out + '/logs/submodules.txt') if l.strip()]
phases = [json.loads(l) for l in open(out + '/logs/phases.jsonl')]
receipt = {
  "status": "$status",
  "checkout": "$src",
  "commit": "$commit",
  "submodules": {path: sha.lstrip('+-U ') for sha, path in subs},
  "builder_image": "$IMAGE",
  "builder_image_id": "$image_id",
  "cmake_options": open(out + '/logs/cmake-options.txt').read().splitlines(),
  "environment": {"CFLAGS": "", "CXXFLAGS": "", "CPPFLAGS": "", "LDFLAGS": ""},
  "build_command": "make -j$JOBS",
  "install_command": """$install_script""",
  "container": "docker run --rm --network none, source mounted read-only at $SRC_IN, build dir $BUILD_IN",
  "official_paths": "${OFFICIAL_PATHS:-0}" == "1",
  "submodules_only": "${SUBMODULES_ONLY:-}" or None,
  "phases": phases,
  "elapsed_seconds": $elapsed,
  "disk_kib": {"source": $src_kib, "build_final": $build_kib, "stage": $stage_kib,
               "build_plus_stage_peak_sampled": $peak_kib},
}
json.dump(receipt, open(out + '/receipt.json', 'w'), indent=1)
print(json.dumps({k: receipt[k] for k in ('status', 'commit', 'elapsed_seconds', 'disk_kib')}, indent=1))
EOF
[ "$status" = ok ] || { echo "$status; see $out/logs" >&2; exit 1; }
