#!/usr/bin/env bash
# Build darlingserver from scratch out of a git ref of our darlingserver fork.
#
# Nothing is installed and no running container, server or prefix is touched.
# The compile runs in a throwaway builder container without network access.
#
#   tools/build_clean_server.sh <fork-checkout> <git-ref> <output-dir>
#
# Inputs besides the fork, all mounted read-only:
#   native/darlingserver-standalone   this repo; stands in for Darling's top-level build
#   source/bootstrap_cmds             upstream darling-bootstrap_cmds 0f300a7a, unchanged
#   source/support                    seven files of darling e947f0d5, unchanged
#   source/main-verdict.hpp           generated policy header (19 lines)
# The last three are taken from the stage folder that compiled the server of
# provider a8379c19 (REFERENCE below). The container sees fixed paths (/src, /build),
# so the result does not depend on where things live on the host.
set -euo pipefail

fork=$(realpath "$1"); ref=$2; out=$(realpath -m "$3")
REFERENCE=${REFERENCE:-/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r2}
IMAGE=${IMAGE:-xsim-native-builder:24.04}
LOADER_SHA256=${LOADER_SHA256:-c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106}

[ -e "$out" ] && { echo "refusing to reuse $out" >&2; exit 2; }
commit=$(git -C "$fork" rev-parse --verify "$ref^{commit}")
mkdir -p "$out/server-source" "$out/build"
git -C "$fork" archive "$commit" | tar -x -C "$out/server-source"

repo=$(cd "$(dirname "$0")/.." && pwd)
start=$(date +%s)
docker run --rm --network none --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$out/server-source,target=/src/darlingserver,readonly" \
  --mount "type=bind,source=$repo/native/darlingserver-standalone,target=/src/standalone,readonly" \
  --mount "type=bind,source=$REFERENCE/source/bootstrap_cmds,target=/src/bootstrap_cmds,readonly" \
  --mount "type=bind,source=$REFERENCE/source/support,target=/src/support,readonly" \
  --mount "type=bind,source=$REFERENCE/source/main-verdict.hpp,target=/src/main-verdict.hpp,readonly" \
  --mount "type=bind,source=$out/build,target=/build" \
  "$IMAGE" sh -euc "
    cmake -S /src/standalone -B /build -G Ninja \
      -DCMAKE_BUILD_TYPE=Debug -DCMAKE_C_COMPILER=clang-18 -DCMAKE_CXX_COMPILER=clang++-18 \
      -DDARLING_SERVER_SOURCE=/src/darlingserver \
      -DBOOTSTRAP_CMDS_SOURCE=/src/bootstrap_cmds \
      -DDARLING_SUPPORT_SOURCE=/src/support \
      -DXSIM_STARTUP_LOADER_SHA256=$LOADER_SHA256 \
      -DXSIM_MAIN_VERDICT_HEADER=/src/main-verdict.hpp
    cmake --build /build --target darlingserver --parallel \$(nproc)
  " > "$out/build.log" 2>&1 || { echo "build failed, see $out/build.log" >&2; exit 1; }
elapsed=$(( $(date +%s) - start ))

built=$out/build/server/darlingserver
cat > "$out/receipt.json" <<EOF
{
  "fork": "$fork",
  "fork_commit": "$commit",
  "reference": "$REFERENCE",
  "builder_image": "$IMAGE",
  "builder_image_id": "$(docker image inspect --format '{{.Id}}' "$IMAGE")",
  "elapsed_seconds": $elapsed,
  "darlingserver_sha256": "$(sha256sum "$built" | cut -d' ' -f1)",
  "reference_darlingserver_sha256": "$(sha256sum "$REFERENCE/provider/darlingserver" | cut -d' ' -f1)"
}
EOF
cat "$out/receipt.json"
