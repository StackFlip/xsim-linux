#!/usr/bin/env python3
"""Observe owned display hosts and correlate isolated original CALayer frames."""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent
LARGE = Path("/mnt/DATA/xsim-linux-cache")
CONTAINER = "xsim-display"
LOADER_SHA = "0f60496cc889d11d025154f04e4058e356f2e47c5c38a6bc9f08fe6419400bf9"


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def frozen(path: Path) -> dict:
    manifest = json.loads(path.read_text())
    for name, entry in manifest["files"].items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Unsafe snapshot entry: {name}")
        payload = path.parent / relative
        expected = entry if isinstance(entry, str) else entry["sha256"]
        if payload.stat().st_mode & 0o222 or sha(payload) != expected:
            raise ValueError(f"Changed or writable frozen payload: {payload}")
    if path.stat().st_mode & 0o222:
        raise ValueError(f"Writable frozen manifest: {path}")
    return manifest


def guest(path: Path) -> str:
    path = path.resolve()
    if path.is_relative_to(ROOT):
        return "/Volumes/SystemRoot/workspace/" + str(path.relative_to(ROOT))
    if path.is_relative_to(LARGE):
        return "/Volumes/SystemRoot" + str(path)
    raise ValueError(f"Path is outside the shared owned mounts: {path}")


# This observer reads only owned host processes. It never attaches, resumes,
# changes registers, or reads arbitrary environment variables.
PERL_JSON = r'''
sub readfile { my ($p)=@_; open my $f,'<',$p or return undef; local $/; return <$f>; }
sub quote { my ($v)=@_; return 'null' unless defined $v; $v =~ s/(["\\\x00-\x1f])/sprintf("\\u%04x",ord($1))/ge; return '"'.$v.'"'; }
sub json { my ($v)=@_; if(ref($v) eq 'HASH'){return '{'.join(',',map {quote($_).':'.json($v->{$_})} sort keys %$v).'}';} if(ref($v) eq 'ARRAY'){return '['.join(',',map {json($_)} @$v).']';} return quote($v); }
'''
WATCHER = PERL_JSON + r'''
my ($target,$bound)=@ARGV; my $deadline=time()+$bound; my (%seen,%tracked,@rows); my $mapped=$target; $mapped =~ s{^/Volumes/SystemRoot}{};
my %keys=map {$_=>1} qw(DPREFIX DYLD_INSERT_LIBRARIES DYLD_FORCE_FLAT_NAMESPACE DYLD_FRAMEWORK_PATH XSIM_HOST_BOOTSTRAP_CONTEXT XSIM_HOST_XPC_STRING_WIRE USER LOGNAME);
while(time()<$deadline){
 for my $p(glob('/proc/[0-9]*')){
  my $cmd=readfile("$p/cmdline"); next unless defined $cmd;
  my @argv=grep {length} split(/\0/,$cmd); my $maps=readfile("$p/maps");
  my $matches=(grep {$_ eq $target} @argv) && defined $maps && index($maps,$mapped)>=0;
  next unless $matches || exists $tracked{$p};
  my $stat=readfile("$p/stat"); next unless defined $stat; my @fields=split(/ /,(split(/\) /,$stat,2))[1]);
  my ($pid)=$p =~ m{/([0-9]+)$}; my $identity=$pid.':'.$fields[19];
  next if exists $tracked{$p} && $tracked{$p} ne $identity;
  $tracked{$p}=$identity if $matches;
  my %row=(wall_time=>time(),pid=>$pid,argv=>\@argv,status=>readfile("$p/status"),stat=>$stat,threads=>[]);
  $row{linux_exit_status}=$fields[49];
  if(!exists $seen{$identity}){
   my $env=readfile("$p/environ"); my %env;
   for my $a(split(/\0/,$env//'')){my($k,$v)=split(/=/,$a,2);$env{$k}=$v if $keys{$k};}
   $row{environment}=\%env;$row{maps}=$maps;
  }
  for my $t(glob("$p/task/[0-9]*")){my($tid)=$t =~ m{/([0-9]+)$}; push @{$row{threads}},{tid=>$tid,status=>readfile("$t/status"),wchan=>readfile("$t/wchan"),syscall=>readfile("$t/syscall"),stat=>readfile("$t/stat")};}
  my $signature=json([$row{stat},$row{threads}]); if(($seen{$identity}//'') ne $signature && @rows<512){push @rows,\%row;}$seen{$identity}=$signature;
 }
 select(undef,undef,undef,.01);
}
print json({scope=>'Read-only Linux task state for mapped owned host image',target=>$target,samples=>\@rows}),"\n";
'''
SERVER_STATE = PERL_JSON + r'''
my @rows;
for my $p(glob('/proc/[0-9]*')){
 my $cmd=readfile("$p/cmdline"); next unless defined $cmd;my @argv=grep {length} split(/\0/,$cmd);
 next unless @argv && $argv[0] eq 'darlingserver';my $stat=readfile("$p/stat");next unless defined $stat;
 my @fields=split(/ /,(split(/\) /,$stat,2))[1]);my ($pid)=$p =~ m{/([0-9]+)$};
 push @rows,{pid=>$pid,argv=>\@argv,starttime=>$fields[19]};
}
print json(\@rows),"\n";
'''
LIVE_HOSTS = PERL_JSON + r'''
my %found=map {$_=>[]} @ARGV;
for my $p(glob('/proc/[0-9]*')){
 my $cmd=readfile("$p/cmdline"); next unless defined $cmd;my @argv=grep {length} split(/\0/,$cmd);my $maps=readfile("$p/maps");next unless defined $maps;
 for my $target(@ARGV){my $mapped=$target;$mapped =~ s{^/Volumes/SystemRoot}{};
  if((grep {$_ eq $target} @argv) && index($maps,$mapped)>=0){my ($pid)=$p =~ m{/([0-9]+)$};push @{$found{$target}},{pid=>$pid,status=>readfile("$p/status"),stat=>readfile("$p/stat")};}
 }
}
print json(\%found),"\n";
'''



class Capture:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.out = args.output.resolve()
        if self.out.exists() and any(self.out.iterdir()):
            raise ValueError("Use a new empty evidence directory")
        if not self.out.is_relative_to((ROOT / ".cache/evidence").resolve()):
            raise ValueError("Evidence must be under the repository .cache/evidence")
        self.out.mkdir(parents=True, exist_ok=True)
        self.records: list[dict] = []
        self.snapshots: dict[str, dict] = {}
        self.paths: dict[str, Path] = {}
        for key in ("provider", "source", "base", "string_wire", "context", "provenance"):
            path = getattr(args, key).resolve()
            self.paths[key] = path
            self.snapshots[key] = {"path": str(path), "sha256": sha(path), "payloads": len(frozen(path)["files"])}
        self.provider = json.loads(self.paths["provider"].read_text())
        for key in ("prefix", "overlay", "device"):
            path = getattr(args, key).resolve()
            if path.parent != LARGE or not path.name.startswith("display-") or not path.is_dir():
                raise ValueError(f"Use an existing display-owned {key} under {LARGE}")
            setattr(args, key, path)
        if self.provider.get("container") != CONTAINER or self.provider.get("installed") is not True:
            raise ValueError("Provider snapshot is not installed in the display-owned container")
        for key in ("prefix", "overlay"):
            if Path(self.provider[key]).resolve() != getattr(args, key):
                raise ValueError(f"Provider snapshot does not match requested {key}")
        source = json.loads(self.paths["source"].read_text())
        host_names = {"host-launchd", "host-launchd-provenance.json"}
        if host_names.intersection(source["files"]):
            if not host_names.issubset(source["files"]) or not host_names.issubset(self.provider["files"]):
                raise ValueError("Declared host launchd was not installed with its provenance")
            host_info = json.loads((self.paths["source"].parent / "host-launchd-provenance.json").read_text())
            if (host_info.get("host_launchd_sha256") != source["files"]["host-launchd"] or
                host_info.get("source_commit") != "e947f0d5a3c6bba27e3631d9bf0da2a9840e6894" or
                host_info.get("capabilities", {}).get("importance_watch") is not False):
                raise ValueError("Host launchd capability/provenance mismatch")
        for name, entry in self.provider["files"].items():
            if source["files"].get(name) != entry["sha256"]:
                raise ValueError(f"Accepted source and installed display provider differ: {name}")
        self.images = json.loads((self.paths["base"].parent / "runtime-sfb-probe-manifest.json").read_text())["images"]
        self.host_sfb = LARGE / "apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Frameworks/SimFramebuffer.framework/Versions/A/SimFramebuffer"
        self.images["host_SimFramebuffer"] = {"path": str(self.host_sfb), "sha256": "e0e4c6717bed53bb1f5a53335c352892561757de7e029af83c9c21d176bf4543"}
        for name, image in self.images.items():
            if sha(Path(image["path"])) != image["sha256"]:
                raise ValueError(f"Original Apple image changed: {name}")
        self.server: dict | None = None
        self.viewer: subprocess.Popen | None = None
        self.watcher: subprocess.Popen | None = None
        self.jobs: list[str] = []
        self.result: dict = {"diagnostic_only": True, "runtime_created_ui": False, "springboard_frame_verified": False,
                             "simulator_boot_verified": False, "original_images": self.images, "snapshots": self.snapshots,
                             "verifier_source_sha256_at_start": sha(Path(__file__)),
                             "original_sfb_fence_and_cleanup_verified": False}

    def run(self, phase: str, command: list[str], limit: float = 30) -> subprocess.CompletedProcess:
        started = time.monotonic()
        utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired as error:
            decode = lambda value: value.decode(errors="replace") if isinstance(value, bytes) else value or ""
            result = subprocess.CompletedProcess(command, 124, decode(error.stdout), decode(error.stderr))
        row = {"phase": phase, "command": command, "started_utc": utc, "elapsed_seconds": time.monotonic()-started,
               "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
        self.records.append(row)
        (self.out / (phase + ".json")).write_text(json.dumps(row, indent=2) + "\n")
        (self.out / "running-records.json").write_text(json.dumps(self.records, indent=2) + "\n")
        return result

    def guard(self) -> None:
        for key, expected in self.snapshots.items():
            if sha(self.paths[key]) != expected["sha256"]:
                raise ValueError(f"Snapshot manifest changed: {key}")
            frozen(self.paths[key])
        files = self.provider["files"]
        expected = {"/usr/libexec/darling/usr/lib/system/"+name: files[name]["sha256"] for name in
                    ("libsystem_kernel.dylib", "libsystem_pthread.dylib", "libsystem_platform.dylib", "libxsim_kernel.dylib")}
        expected.update({"/usr/libexec/darling/usr/lib/dyld": files["dyld"]["sha256"],
                         "/usr/bin/darlingserver": files["darlingserver"]["sha256"],
                         "/usr/libexec/darling/usr/libexec/darling/mldr": LOADER_SHA})
        if "host-launchd" in files:
            expected["/usr/libexec/darling/sbin/launchd"] = files["host-launchd"]["sha256"]
        result = self.run("preflight-"+str(len(self.records)), ["docker", "exec", CONTAINER, "sha256sum", *expected])
        actual = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in result.stdout.splitlines() if line.strip()}
        if result.returncode or actual != expected:
            raise ValueError("Installed display provider or loader does not match the frozen snapshot")
        for source, destination in (("libxsim_kernel_sim.dylib", "libxsim_kernel.dylib"),
                                    ("libsystem_sim_kernel.dylib", "libsystem_sim_kernel.dylib")):
            if sha(self.args.overlay / "usr/lib/system" / destination) != files[source]["sha256"]:
                raise ValueError(f"Overlay provider mismatch: {destination}")
        result = self.run("server-"+str(len(self.records)), ["docker", "exec", CONTAINER, "perl", "-e", SERVER_STATE])
        rows = json.loads(result.stdout) if not result.returncode else []
        if len(rows) != 1 or rows[0]["argv"][1] != str(self.args.prefix):
            raise ValueError("Require exactly one live display server on the requested prefix")
        if self.server is not None and self.server != rows[0]:
            raise ValueError("Owned display server changed during this capture")
        self.server = rows[0]

    def darling(self, phase: str, argv: list[str], limit: int = 120) -> subprocess.CompletedProcess:
        self.guard()
        user = ["--user", self.args.user] if getattr(self.args, "user", None) else []
        command = ["docker", "exec", *user, "--env", "DPREFIX="+str(self.args.prefix), CONTAINER,
                   "timeout", "--kill-after=5", str(limit), "darling", "shell", *argv]
        return self.run(phase, command, limit+7)

    def submit(self, suffix: str, env: list[str], argv: list[str]) -> None:
        label = "org.xsim.display."+self.args.run_id+"."+suffix
        log = guest(self.out / (suffix + ".log"))
        # Record the label before submission so a partial operation is cleaned up.
        self.jobs.append(label)
        command = [guest(self.paths["base"].parent / "launchctl-context"), "submit", "-l", label,
                   "-o", log, "-e", log, "--", "/usr/bin/env", *env, *argv]
        result = self.darling("submit-"+suffix, command)
        if result.returncode:
            raise RuntimeError(f"Managed {suffix} submission failed: {result.returncode}")

    def capture(self) -> None:
        self.guard()
        base, provenance = self.paths["base"].parent, self.paths["provenance"].parent
        observer = guest(provenance / "host-process-observer")
        host = guest(base / "iosurface-remote-server")
        env = ["XSIM_HOST_BOOTSTRAP_CONTEXT=inherited", "XSIM_HOST_XPC_STRING_WIRE=1", "DYLD_FORCE_FLAT_NAMESPACE=1",
               "DYLD_FRAMEWORK_PATH="+guest(base)]
        insert = ":".join(guest(base / name) for name in ("XsimUlock.dylib", "XsimXPCShmem.dylib"))
        insert += ":"+guest(self.paths["string_wire"].parent / "XsimXPCStringWire.dylib")
        watcher_command = ["docker", "exec", "--user", "root", CONTAINER, "perl", "-e", WATCHER, host, "35"]
        self.watcher = subprocess.Popen(watcher_command, stdout=(self.out / "host-workers.json").open("w"),
                                        stderr=(self.out / "host-workers.stderr").open("w"), text=True)
        self.result["worker_observer_command"] = watcher_command
        self.submit("IOSurface", env+["DYLD_INSERT_LIBRARIES="+insert], [observer, "--observe", host, "--service", "com.apple.IOSurface.Remote"])
        if self.args.host_only:
            deadline = time.monotonic()+30
            while time.monotonic() < deadline:
                text = (self.out / "IOSurface.log").read_text() if (self.out / "IOSurface.log").exists() else ""
                match = re.search(r"host_wait child_pid=(\d+) waited_pid=(\d+) raw_status=(\d+) errno=(\d+) exited=(\d+) exit_code=(\d+) signaled=(\d+) signal=(\d+) core=(\d+)", text)
                if match:
                    self.result["host_wait"] = dict(zip(("child_pid", "waited_pid", "raw_status", "errno", "exited", "exit_code", "signaled", "signal", "core"), map(int, match.groups())))
                    return
                time.sleep(.05)
            self.result["host_wait_observed"] = False
            raise RuntimeError("No actual IOSurface.Remote exit was observed within 30 seconds")
        sock = self.out / "display.sock"
        viewer_command = [str(provenance / "xsim-display"), "--socket", str(sock), "--exit-after-frame", "--timeout", "120",
                          "--save-frame", str(self.out / "frame.png"), "--report", str(self.out / "viewer.json")]
        self.guard()
        self.viewer = subprocess.Popen(viewer_command, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                                       stdout=(self.out / "viewer.stdout").open("w"), stderr=(self.out / "viewer.stderr").open("w"))
        self.result["viewer_command"] = viewer_command
        deadline = time.monotonic()+5
        while not sock.exists() and self.viewer.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        if not sock.exists() or self.viewer.poll() is not None:
            raise RuntimeError("Actual Qt viewer did not create its owned socket")
        sfb_insert = ":".join(guest(base / name) for name in ("XsimLog.dylib", "XsimWeakMap.dylib", "XsimFence.dylib", "XsimUlock.dylib"))
        sfb_insert += ":"+guest(self.paths["string_wire"].parent / "XsimXPCStringWire.dylib")
        self.submit("SFB", env+["SIMULATOR_FRAMEBUFFER_FRAMEWORK=1", "DYLD_INSERT_LIBRARIES="+sfb_insert],
                    [guest(provenance / "sfb-listener"), "com.apple.CoreSimulator.SimFramebufferServer", guest(sock),
                     "--diagnostic", "--frames", "1", "--width", "16", "--height", "16", "--apple-library", guest(self.host_sfb),
                     "--diagnostic-timeout-ms", "120000", "--trace-origin", "1"])
        # A successful actual lookup and live mapped hosts are required. Old log
        # markers cannot satisfy this barrier.
        lookup_option = "--lookup-user" if self.args.host_lookup_context == "user" else "--lookup"
        lookup_argv = [observer, lookup_option, "com.apple.IOSurface.Remote", "com.apple.CoreSimulator.SimFramebufferServer"]
        readiness_deadline = time.monotonic() + self.args.host_ready_timeout
        ready = self.darling("lookup-hosts", lookup_argv,
                             limit=max(1, int(self.args.host_ready_timeout)) if self.args.host_ready_timeout else 120)
        attempt = 0
        while (ready.returncode == 4 and self.args.host_ready_timeout > 0 and
               re.search(r"host_lookup service=\S+ result=1102 port=0", ready.stdout) and
               time.monotonic() < readiness_deadline):
            time.sleep(.1)
            attempt += 1
            ready = self.darling("lookup-hosts-retry-"+str(attempt), lookup_argv,
                                 limit=max(1, int(readiness_deadline-time.monotonic())))
        if ready.returncode:
            raise RuntimeError("Actual host service lookup failed; original component was not launched")
        if self.args.host_lookup_context == "user":
            lookup_manager = re.search(r"host_lookup_manager result=0 manager_pid=(\d+)", ready.stdout)
            submitted_managers = [re.search(r"manager_pid=(\d+) result=0", row["stdout"])
                                  for row in self.records if row["phase"] in ("submit-IOSurface", "submit-SFB")]
            if (not lookup_manager or len(submitted_managers) != 2 or
                any(not match or match[1] != lookup_manager[1] for match in submitted_managers)):
                raise RuntimeError("Lookup manager differs from the actual managed host namespace")
            self.result["lookup_manager_pid"] = int(lookup_manager[1])
        self.require_live_hosts([host, guest(provenance / "sfb-listener")])
        component_insert = ":".join(guest(base / name) for name in ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimCASoftwareSim.dylib"))
        image = lambda name: guest(Path(self.images[name]["path"]))
        result = self.darling("original-client", ["env", "DYLD_LIBRARY_PATH="+guest(base), "XSIM_CA_SOFTWARE_RENDERER=1",
                "SIMULATOR_FRAMEBUFFER_FRAMEWORK="+image("SimFramebuffer"), guest(self.paths["context"].parent / "bootstrap-context-exec"),
                guest(self.args.overlay), guest(self.args.device), component_insert, guest(base / "runtime-sfb-probe-sim"),
                "/System/Library/Frameworks/IOSurface.framework/IOSurface", image("SimFramebuffer"),
                "/System/Library/Frameworks/QuartzCore.framework/QuartzCore", "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", "/usr/lib/system/libxpc.dylib"])
        self.result["original_client_exit"] = result.returncode
        if self.viewer.wait(timeout=10) or not (self.out / "frame.png").exists():
            raise RuntimeError("No Qt frame readback")
        # Frame and source identity checks are performed against the exact trace,
        # payload hash, and RGBA PNG after an actual frame reaches the viewer.
        from PIL import Image
        report = json.loads((self.out / "viewer.json").read_text())
        pixels = Image.open(self.out / "frame.png").convert("RGBA")
        if report["received_frames"] != "1" or sha_rgba(pixels) != report["rgba_sha256"]:
            raise RuntimeError("Qt PNG readback hash differs from the converted frame")
        trace = (self.out / "SFB.log").read_text()
        source = re.search(r"Public host context selection: pid=(\d+)", result.stdout)
        frame_lines = [line for line in trace.splitlines() if line.startswith("SFB frame provenance:")]
        if source is None or len(frame_lines) != 1:
            raise RuntimeError("Actual source PID or unique SFB frame trace is absent")
        frame = dict(re.findall(r"([a-z_][a-z0-9_]*)=([^ ]+)", frame_lines[0]))
        if frame.get("payload_sha256") != report["payload_sha256"]:
            raise RuntimeError("Actual SFB and Qt payload hashes do not match")
        if (frame.get("audit_available") != "1" or frame.get("audit_pid") != source[1] or
                frame.get("transport_sequence") != report["sequence"] or frame.get("transfer_result") != "0"):
            raise RuntimeError("Actual source audit identity, sequence or successful transport is unproved")
        if pixels.size != (16, 16):
            raise RuntimeError("Isolated component frame geometry differs")
        for y in range(16):
            for x in range(16):
                expected = (0, 0, 255, 255) if 4 <= x < 12 and 4 <= y < 12 else (255, 0, 0, 255)
                if pixels.getpixel((x, y)) != expected:
                    raise RuntimeError(f"Original CALayer readback mismatch at {x},{y}")
        self.result["component_payload_and_readback_verified"] = True
        self.result["source_pid"] = int(source[1])
        self.result["frame_trace"] = frame
        self.result["viewer_report"] = report
        self.result["original_sfb_fence_and_cleanup_verified"] = result.returncode == 0 and all(
            message in result.stdout for message in (
                "received its reuse fence", "Original platform7 SFB/CALayer normal cleanup completed"))
        if not self.result["original_sfb_fence_and_cleanup_verified"]:
            raise RuntimeError("Frame provenance passed, but original SFB reuse fence or cleanup did not complete")

    def require_live_hosts(self, targets: list[str]) -> None:
        result = self.run("host-liveness", ["docker", "exec", "--user", "root", CONTAINER, "perl", "-e", LIVE_HOSTS, *targets])
        states = json.loads(result.stdout) if not result.returncode else {}
        if any(len(states.get(target, [])) != 1 for target in targets):
            raise RuntimeError("Actual service lookup has no unique live mapped host; original component was not launched")
        self.result["live_host_barrier"] = states

    def finish(self) -> None:
        for label in reversed(self.jobs):
            try:
                self.darling("remove-"+label.rsplit(".", 1)[-1], [guest(self.paths["base"].parent / "launchctl-context"), "remove", label])
            except Exception as error:
                self.result.setdefault("cleanup_errors", []).append(str(error))
        if self.viewer:
            if self.viewer.poll() is None:
                self.viewer.terminate()
            try: self.result["viewer_exit"] = self.viewer.wait(timeout=5)
            except subprocess.TimeoutExpired: self.viewer.kill(); self.viewer.wait(); self.result["viewer_exit"] = -9
        if self.watcher:
            try: self.result["worker_observer_exit"] = self.watcher.wait(timeout=40)
            except subprocess.TimeoutExpired: self.watcher.terminate(); self.watcher.wait(); self.result["worker_observer_exit"] = 124
            if self.result["worker_observer_exit"] == 0:
                observations = json.loads((self.out / "host-workers.json").read_text())
                deaths = [row for row in observations["samples"] if row["stat"].rsplit(")", 1)[1].split()[0] == "Z"]
                if deaths:
                    final = deaths[-1]
                    raw = int(final["linux_exit_status"])
                    self.result["actual_linux_host_exit"] = {"container_pid": int(final["pid"]), "raw_status": raw,
                        "normal_exit_code": (raw >> 8) & 255, "signal": raw & 127, "core_bit": bool(raw & 128),
                        "status": final["status"], "stat": final["stat"],
                        "scope": "Actual Linux zombie status for a previously verified mapped owned host with unchanged starttime"}
        self.run("final-processes", ["docker", "exec", CONTAINER, "ps", "-eo", "pid,ppid,uid,stat,args"])
        self.result.update(records=self.records, server=self.server, prefix=str(self.args.prefix), overlay=str(self.args.overlay))
        (self.out / "verification.json").write_text(json.dumps(self.result, indent=2) + "\n")


def sha_rgba(image) -> str:
    return hashlib.sha256(image.tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prefix", "overlay", "device", "provider", "source", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    for key, name in (("base", "display-host-provider-v2a"), ("string-wire", "display-host-string-wire-v1"), ("context", "display-nextstage-tools-v1")):
        parser.add_argument("--"+key, type=Path, default=LARGE / name / "snapshot.json")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--user", help="Actual Linux user who owns the Darling server and prefix")
    parser.add_argument("--host-lookup-context", choices=("inherited", "user"), default="inherited",
                        help="Actual namespace used by the managed host lookup observer")
    parser.add_argument("--host-ready-timeout", type=float, default=0,
                        help="Bounded readiness polling for actual unknown-service replies only")
    parser.add_argument("--host-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id): parser.error("run-id must contain only letters, digits, underscores or hyphens")
    if not 0 <= args.host_ready_timeout <= 30: parser.error("host-ready-timeout must be between 0 and 30 seconds")
    capture = Capture(args)
    try:
        capture.capture()
    except Exception as error:
        capture.result["failure"] = str(error)
    finally:
        capture.finish()
    print(json.dumps({"evidence": str(capture.out), "failure": capture.result.get("failure"), "host_wait": capture.result.get("host_wait")}))
    if "failure" in capture.result: raise SystemExit(1)


if __name__ == "__main__":
    main()
