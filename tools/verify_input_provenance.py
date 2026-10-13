#!/usr/bin/env python3
"""Check input audit observation with actual Mach delivery to an original decoder."""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import socket
import struct
import subprocess
import time
from verify_display_provenance import Capture, CONTAINER, LARGE, guest, sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prefix", "overlay", "device", "provider", "source", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    for key, name in (("base", "display-host-provider-v2a"), ("string-wire", "display-host-string-wire-v1"), ("context", "display-nextstage-tools-v1")):
        parser.add_argument("--"+key, type=Path, default=LARGE / name / "snapshot.json")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id): parser.error("run-id contains unsupported characters")
    capture = Capture(args)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    socket_path = capture.out / "input.sock"
    process = None
    opened = []
    try:
        capture.guard()
        sock = socket_path
        server.bind(str(sock)); server.listen(1); server.settimeout(70)
        base, kit = capture.paths["base"].parent, capture.paths["provenance"].parent
        capture.submit("IndigoTrace", ["XSIM_HOST_BOOTSTRAP_CONTEXT=inherited", "XSIM_INDIGO_TRACE_ORIGIN=1"],
                       [guest(kit/"indigo-input-bridge"), guest(sock), "4"])
        hid = LARGE / "apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/Frameworks/SimulatorHID.framework/SimulatorHID"
        iokit = Path(capture.images["IOSurface"]["path"]).parents[2]/"Frameworks/IOKit.framework/Versions/A/IOKit"
        capture.result["original_decoder_images"] = {name: {"path": str(path), "sha256": sha(path)} for name,path in (("SimulatorHID",hid),("IOKit",iokit))}
        capture.guard()
        command = ["docker", "exec", "--env", "DPREFIX="+str(args.prefix), CONTAINER, "timeout", "--kill-after=5", "70", "darling", "shell",
                   guest(capture.paths["context"].parent/"bootstrap-context-exec"), guest(args.overlay), guest(args.device), "",
                   guest(base/"indigo-runtime-probe-sim"), guest(hid), "/System/Library/Frameworks/IOKit.framework/IOKit", "4"]
        started = time.monotonic(); utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        streams = [(capture.out/name).open("w") for name in ("decoder.stdout","decoder.stderr")]; opened.extend(streams)
        process = subprocess.Popen(command, stdout=streams[0], stderr=streams[1])
        with server.accept()[0] as connection:
            packets = []
            for seq, kind, x, y, code, state in ((1,2,0.,0.,4,1),(2,2,0.,0.,4,2),(3,1,.25,.75,0,1),(4,1,.25,.75,0,2)):
                packet = struct.pack("<IIIIQddII",0x494d5358,1,48,kind,seq,x,y,code,state)
                packets.append(packet); connection.sendall(packet)
            capture.result["source_packets"] = [{"input_sequence": index+1, "hex": packet.hex(), "sha256": hashlib.sha256(packet).hexdigest()} for index,packet in enumerate(packets)]
        code = process.wait(timeout=75)
        stdout=(capture.out/"decoder.stdout").read_text(); stderr=(capture.out/"decoder.stderr").read_text()
        capture.records.append({"phase":"original-decoder","command":command,"started_utc":utc,"elapsed_seconds":time.monotonic()-started,
                                "exit_code":code,"stdout":stdout,"stderr":stderr})
        if code or "Original Indigo Mach transport/decoder cleanup completed" not in stdout:
            raise RuntimeError("Original decoder did not complete actual input delivery")
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            trace=(capture.out/"IndigoTrace.log").read_text()
            if "Continuous Indigo sender cleanup completed" in trace: break
            time.sleep(.01)
        registration=next((line for line in trace.splitlines() if line.startswith("Indigo registration provenance:")),None)
        events=[dict(re.findall(r"([a-z_][a-z0-9_]*)=([^ ]+)",line)) for line in trace.splitlines() if line.startswith("Indigo input provenance:")]
        sender=re.search(r"Public host context selection: pid=(\d+)",stdout)
        identity=dict(re.findall(r"([a-z_][a-z0-9_]*)=([^ ]+)",registration or ""))
        if not sender or identity.get("audit_available")!="1" or identity.get("audit_pid")!=sender[1]:
            raise RuntimeError("Actual diagnostic registration audit does not match its original-decoder launcher")
        if len(events)!=4 or any(event.get("send_result")!="0" or event.get("cleanup_release")!="0" or
                event.get("input_sequence")!=str(index+1) or event.get("registration_audit_pid")!=sender[1] for index,event in enumerate(events)):
            raise RuntimeError("Actual input send sequence or registration identity is unproved")
        if stdout.count("Original Indigo target selection: keyboard target=100")!=2 or stdout.count("Original Indigo target selection: touch target=50")!=2:
            raise RuntimeError("Original decoder did not verify the expected input targets")
        capture.result.update(actual_diagnostic_registration_audit_verified=True,original_decoder_delivery_verified=True,
                              original_hid_system_registration_verified=False,application_input_verified=False,
                              registration=identity,input_events=events,
                              scope="Controlled Linux protocol packets to actual Mach destination and original SimulatorHID decoder; no Qt interaction, original SimHIDSystem registration, BackBoard callback or application input claimed")
    except Exception as error:
        capture.result["failure"]=str(error)
    finally:
        if process and process.poll() is None:
            process.terminate()
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill();process.wait()
        server.close()
        if socket_path.is_socket(): socket_path.unlink()
        for stream in opened:stream.close()
        capture.finish()
    print(json.dumps({"evidence":str(capture.out),"failure":capture.result.get("failure"),"diagnostic_audit_verified":capture.result.get("actual_diagnostic_registration_audit_verified",False)}))
    if "failure" in capture.result:raise SystemExit(1)


if __name__=="__main__":main()
