#!/usr/bin/env python3
"""Run the original HID consumer in an explicitly selected owned display prefix."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
from build_apple_surface_probe import ROOT
from build_indigo_probe import HID
from verify_native_display import guest
from verify_runtime_sfb import check_snapshot

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix",required=True,help="owned xsim-display DPREFIX")
    parser.add_argument("--overlay",type=Path,required=True)
    parser.add_argument("--device",type=Path,required=True)
    parser.add_argument("--snapshot",type=Path,required=True,help="frozen installed display-provider manifest")
    parser.add_argument("--evidence",type=Path,default=ROOT/".cache/evidence/indigo-original-system")
    parser.add_argument("--host-build",type=Path,default=ROOT/".cache/native-display")
    parser.add_argument("--client-build",type=Path,default=ROOT/".cache/native-display")
    args=parser.parse_args()
    if not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-"):
        parser.error("this tool may run only an owned display prefix")
    snapshot=args.snapshot.resolve()
    json.loads(snapshot.read_text())
    overlay=args.overlay.resolve(); device=args.device.resolve(); evidence=args.evidence.resolve()
    if not overlay.name.startswith("display-") or not device.name.startswith("display-"):
        parser.error("overlay/device must be independently owned display paths")
    evidence.mkdir(parents=True,exist_ok=True); (device/"tmp").mkdir(parents=True,exist_ok=True)
    args.overlay=overlay
    installed_check=check_snapshot(args)
    client_build=args.client_build.resolve()
    adapter=client_build/"XsimHIDHostSim.dylib"
    probe=client_build/"indigo-system-probe-sim"
    manifest=json.loads((client_build/"indigo-system-probe-manifest.json").read_text())
    for path in (adapter,probe):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest["artifacts"][str(path)]:
            raise ValueError(f"Original HID consumer artifact differs from its manifest: {path.name}")
    for item in manifest["images"].values():
        if hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError(f"Original HID consumer image changed: {item['path']}")
    host=args.host_build.resolve()/"indigo-host-probe"
    common=["docker","exec","--env","DPREFIX="+args.prefix,"xsim-display","timeout","--kill-after=5","70","darling","shell"]
    home=guest(device); root=guest(overlay)
    env=["env","DYLD_ROOT_PATH="+root,"IPHONE_SIMULATOR_ROOT="+root,"SIMULATOR_ROOT="+root,
         "HOME="+home,"CFFIXED_USER_HOME="+home,"SIMULATOR_SHARED_RESOURCES_DIRECTORY="+home,
         "IPHONE_SHARED_RESOURCES_DIRECTORY="+home,"TMPDIR="+home+"/tmp/",
         "SIMULATOR_HID_SYSTEM_MANAGER="+guest(HID.parent),"DYLD_INSERT_LIBRARIES="+guest(adapter)]
    host_command=common+[guest(host)]
    client_command=common+env+[guest(probe),"/System/Library/PrivateFrameworks/SimulatorClient.framework/SimulatorClient",
        "/System/Library/Frameworks/IOKit.framework/IOKit",guest(HID.parent),guest(adapter),"--parent-host-domain"]
    started=time.monotonic(); client_code=-1; host_code=-1
    with (evidence/"host.log").open("w") as out:
        sender=subprocess.Popen(host_command,stdout=out,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline and sender.poll() is None:
                if "registration listener ready" in (evidence/"host.log").read_text(): break
                time.sleep(0.1)
            client=subprocess.run(client_command,capture_output=True,text=True,timeout=80)
            client_code=client.returncode; (evidence/"client.log").write_text(client.stdout+client.stderr)
            try: host_code=sender.wait(timeout=10)
            except subprocess.TimeoutExpired: sender.terminate(); host_code=sender.wait(timeout=10)
        finally:
            if sender.poll() is None: sender.terminate(); sender.wait(timeout=10)
    client_text=(evidence/"client.log").read_text(); host_text=(evidence/"host.log").read_text()
    expected=["Original HID consumer UUIDs verified","Original SimHIDSystem host registration lookup:",
        "Original SimulatorClient spawned original SimHIDSystem: 1","callback keyboard: page7 usage4 down=1",
        "callback keyboard: page7 usage4 down=0","Original HID-system callback digitizer:","callbacks mask=7"]
    passed=client_code==0 and host_code==0 and all(s in client_text for s in expected) and "bytes=352" in host_text
    report={"passed":passed,"host_exit":host_code,"client_exit":client_code,"host_command":host_command,
        "client_command":client_command,"installed_provider_check":installed_check,"provider_snapshot":{"path":str(snapshot),"sha256":hashlib.sha256(snapshot.read_bytes()).hexdigest()},
        "artifacts":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (host,probe,adapter)},
        "original_hid_system_registration_verified":passed,"original_hid_system_callback_verified":passed,
        "callback_owner":"our component observer over the original event-system object",
        "backboard_callback_verified":False,"application_input_verified":False,"simulator_boot_verified":False,
        "elapsed_seconds":time.monotonic()-started}
    (evidence/"verification.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2)); raise SystemExit(0 if passed else 1)

if __name__=="__main__": main()
