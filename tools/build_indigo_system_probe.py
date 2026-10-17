#!/usr/bin/env python3
"""Stage the original HID consumer and a checked parent-host registration hook."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
from build_apple_surface_probe import ROOT, RUNTIME, uuid_x86_64
from build_indigo_probe import HID
from build_iosurface_host_bridge import verify

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/".cache/native-display")
    parser.add_argument("--runloop-activity",action="store_true",help="Bounded public runloop activity/thread diagnostics")
    parser.add_argument("--mach-transport-trace",action="store_true",help="Enable the separate fixture-only Mach interposer before RunInMode")
    parser.add_argument("--public-stop-control",action="store_true",help="Separate callback/close control: stop the retained main runloop once after actual callback mask 7")
    parser.add_argument("--linux-process-identity",action="store_true",help="Opt-in actual Linux PID/starttime metadata before HID initialization")
    parser.add_argument("--close-signal-record",action="store_true",help="Default-off SIGSEGV context record around Close; diagnostic exit211/212 replaces natural teardown")
    parser.add_argument("--close-field-readback",action="store_true",help="Default-off read-only print of the event-system object pointer field that Close hands to IONotificationPortSetDispatchQueue")
    args=parser.parse_args(); output=args.output.resolve(); output.mkdir(parents=True,exist_ok=True)
    if args.public_stop_control and (not args.runloop_activity or args.mach_transport_trace):
        parser.error("--public-stop-control requires --runloop-activity and excludes --mach-transport-trace")
    if args.close_signal_record and (not args.public_stop_control or not args.linux_process_identity or args.mach_transport_trace):
        parser.error("--close-signal-record requires --public-stop-control and --linux-process-identity, and excludes --mach-transport-trace")
    if args.close_field_readback and not args.close_signal_record:
        parser.error("--close-field-readback requires --close-signal-record")
    bundle=HID.parent
    plist=bundle/"Info.plist"; metadata=plistlib.loads(plist.read_bytes())
    if metadata.get("NSPrincipalClass")!="SimHIDSystem" or metadata.get("CFBundleExecutable")!="SimulatorHID":
        raise ValueError("Unsupported SimulatorHID bundle")
    gate=bytes.fromhex("e8a790000085c00f8567020000")
    verify(HID,"61c8520fd96231dea5c480bcd7a4efc4",{0x5584:gate})
    images={"SimulatorHID":(HID,"61c8520fd96231dea5c480bcd7a4efc4"),
            "SimulatorClient":(RUNTIME/"System/Library/PrivateFrameworks/SimulatorClient.framework/SimulatorClient","1a696fea8dad3a52bab993d2c1b75c0f"),
            "IOKit":(RUNTIME/"System/Library/Frameworks/IOKit.framework/IOKit","1bf481cdb4ff359bbeeee9ec17c6ef3c")}
    provenance={}
    for name,(path,expected) in images.items():
        actual=uuid_x86_64(path)
        if actual!=expected: raise ValueError(f"Unsupported original {name} UUID")
        provenance[name]={"path":str(path),"uuid":actual,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    declarations={
        "libSystem":("/usr/lib/libSystem.B.dylib",["_NDR_record","___bzero","_dladdr","_dlopen","_dlsym","_dlerror","_getenv","_printf","_fflush","_usleep","_memset",
            "_bootstrap_look_up","_mach_task_self_","_task_get_special_port","_mach_port_type","_mach_port_mod_refs","_mach_port_deallocate","_mach_port_destroy","_mach_msg","_mach_msg_destroy","_mach_reply_port"]),
        "libobjc":("/usr/lib/libobjc.A.dylib",["_objc_autoreleasePoolPush","_objc_autoreleasePoolPop"]),
        "CoreFoundation":("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",["_CFRelease","_CFRunLoopRunInMode","_kCFRunLoopDefaultMode"]),
    }
    if args.runloop_activity:
        declarations["libSystem"][1].extend(["_pthread_self","_pthread_mach_thread_np","_pthread_main_np","_mach_absolute_time"])
        declarations["CoreFoundation"][1].extend(["_CFRunLoopGetCurrent","_CFRunLoopObserverCreate","_CFRunLoopAddObserver","_CFRunLoopContainsObserver","_CFRunLoopObserverInvalidate"])
    if args.public_stop_control:
        declarations["CoreFoundation"][1].extend(["_CFRetain","_CFRunLoopStop"])
    if args.close_signal_record:
        declarations["libSystem"][1].extend(["_sigaction","_sigprocmask","___error","__dyld_image_count","__dyld_get_image_header","__dyld_get_image_vmaddr_slide","__dyld_get_image_name"])
    stubs=output/"indigo-system-link-interfaces"; stubs.mkdir(exist_ok=True)
    for name,(install,symbols) in declarations.items():
        (stubs/(name+".tbd")).write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"+
            f"install-name: '{install}'\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ "+", ".join(symbols)+" ]\n...\n")
    commands=[]
    for source in ("indigo_system_probe.c","hid_host_compat.c","bootstrap_legacy.c"):
        cmd=["clang-19","--target=x86_64-apple-ios26.5-simulator","-ffreestanding","-O2","-Wall","-Wextra","-Werror","-fno-stack-protector",
             "-c",str(ROOT/"native/display"/source),"-o",str(output/(Path(source).stem+"_hid_system_sim.o"))]
        if args.runloop_activity: cmd.insert(1,"-DXSIM_HID_RUNLOOP_ACTIVITY_TRACE")
        if args.mach_transport_trace: cmd.insert(1,"-DXSIM_MACH_TRANSPORT_TRACE")
        if args.public_stop_control: cmd.insert(1,"-DXSIM_HID_PUBLIC_STOP_CONTROL")
        if args.linux_process_identity: cmd.insert(1,"-DXSIM_LINUX_PROCESS_IDENTITY")
        if args.close_signal_record:
            cmd.insert(1,"-DXSIM_HID_CLOSE_SIGNAL_RECORD")
            cmd.insert(1,"-fno-builtin")
        if args.close_field_readback: cmd.insert(1,"-DXSIM_HID_CLOSE_FIELD_READBACK")
        subprocess.run(cmd,check=True); commands.append(cmd)
    adapter=output/"XsimHIDHostSim.dylib"
    cmd=["ld64.lld","-arch","x86_64","-platform_version","ios-simulator","26.5","26.5","-dylib",
         "-install_name","@rpath/XsimHIDHostSim.dylib","-o",str(adapter),
         str(output/"hid_host_compat_hid_system_sim.o"),str(output/"bootstrap_legacy_hid_system_sim.o"),str(stubs/"libSystem.tbd")]
    subprocess.run(cmd,check=True); commands.append(cmd)
    probe=output/"indigo-system-probe-sim"
    cmd=["ld64.lld","-arch","x86_64","-platform_version","ios-simulator","26.5","26.5","-o",str(probe),
         str(output/"indigo_system_probe_hid_system_sim.o"),*[str(stubs/(name+".tbd")) for name in declarations]]
    subprocess.run(cmd,check=True); commands.append(cmd)
    report={"installed":False,"platform_id":7,"runloop_activity_diagnostic":args.runloop_activity,"mach_transport_trace_diagnostic":args.mach_transport_trace,"public_stop_control":args.public_stop_control,"linux_process_identity":args.linux_process_identity,"close_signal_recorder":args.close_signal_record,"close_field_readback":args.close_field_readback,"close_signal_exit_semantics":"Diagnostic211/212 replaces natural SIGSEGV termination; no normal teardown claim" if args.close_signal_record else "unchanged","images":provenance,
        "bundle":{"path":str(bundle),"Info_plist_sha256":hashlib.sha256(plist.read_bytes()).hexdigest(),"principal_class":"SimHIDSystem"},
        "environment":{"SIMULATOR_HID_SYSTEM_MANAGER":"the original SimulatorHID.framework bundle directory"},
        "host_adapter":{"image":str(adapter),"original_caller":"SimulatorHID+0x5589","gate_address":"0x5584","gate_bytes":gate.hex(),
            "service":"IndigoHIDRegistrationPort","configuration":"xsim_hid_host_use_parent_port receives and retains a real parent-host bootstrap send right before original HID initialization",
            "child_parent_endpoint":"com.apple.CoreSimulator.host.bootstrap_port","child_services_unchanged":["com.apple.iohideventsystem"],
            "policy_dependency":"verified Darling loader allowInterposing bit6 correction"},
        "required_injections":["XsimHIDHostSim.dylib"],
        "probe":{"image":str(probe),"original_route":"IOHIDEventSystemCreate/Open/SetCallback; original IndigoHIDSystemSpawnLoopback; original principal-class initialization and Mach callback",
            "observer":"component callback checks keyboard page7/usage4/down/up and digitizer delivery; this callback is not BackBoard or an app",
            "default_namespace":"original child bootstrap lookup resolves the actual parent-host endpoint",
            "standalone_namespace":"--parent-host-domain is permitted only in an explicitly owned parent host prefix",
            "cleanup":("public callback removal, diagnostic IOHIDEventSystemClose under the close signal recorder, then local CF/Mach references" if args.close_signal_record else "public callback removal and CFRelease only; IOHIDEventSystemClose is not called because the original IOKit never assigns the notification-port field it dereferences (display-hid-close-field-capture-v1); original SimulatorClient manager retains process-lifetime state")},
        "artifacts":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (probe,adapter)},
        "original_hid_system_registration_verified":False,"original_hid_system_callback_verified":False,
        "application_input_verified":False,"simulator_boot_verified":False,"commands":commands}
    (output/"indigo-system-probe-manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"staged":True,"installed":False,"probe":str(probe),"adapter":str(adapter)}))

if __name__=="__main__": main()
