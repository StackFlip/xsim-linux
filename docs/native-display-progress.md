## Status
Blocker: Step 6g attribution on NVIDIA Vulkan measures a 279.19 ms median frame interval (273.20 ms active burst / 3.66 fps; 210.75 ms/frame host critical path across 295 interactive frames) dominated by synchronous SFB display export (167.88 ms/frame: 100.38 ms/frame trace-origin SHA-256 + 63.06 ms/frame 11.7 MiB Unix socket write) and synchronous Metal/Vulkan readback + wait (38.92 ms/frame across 3.86 GiB of `get_bytes` and `wait_until_completed`), while `Apple Maps` textured 3D globe and `MobileSafari` live HTTPS rendering (`stackflip.dev`) now pass cleanly.
Evidence: .cache/evidence/metal/20261206-step6g-frame-attribution/run3/frame-attribution.md
Next: Step 6a–6g, `Apple Maps` textured 3D globe, and `MobileSafari` live HTTPS (`stackflip.dev`) are complete with labs frozen (`<= 60 s` warm boot held); begin Stage 4 clean-product (`StackFlip`) work when ready to replace the synchronous SFB SHA-256/socket copy and GPU->CPU IOSurface readback with zero-copy dma-buf/memfd + async Vulkan submission targeting 30 fps bare / 60 fps expected / 120 fps stretch.


History before November 8: [archive](archive/native-display-progress-before-2026-11-08.md).

## 2026-12-07 — Metal Step 6 Waves 6.27d–6.27e: Live Apple Maps 3D Textured Globe & MobileSafari HTTPS Rendering (`stackflip.dev`) (`commit 43d70ece`)

- **Note on scope (`AGENTS.md` rule 4):** Waves 6.27d–6.27e complete `Apple Maps` 3D textured globe and `MobileSafari` live HTTPS web rendering (`https://stackflip.dev`) in the Step 6 NVIDIA Vulkan trace harness; Stage 4 (`StackFlip`) remains Not Started, and the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Kernel & provider fixes (`native/private_vm_share.h`, `native/patches/darlingserver-step6-wave6_27c.patch`, `tools/build_step6_wave4_dserver.py`, `tests/test_private_vm_share.py`, `tests/test_wave6_3_dserver_fixes.py`):**
  - Updated `native/private_vm_share.h` (`share_convert()`) to allow read-only (`PROT_READ`) file-backed `MAP_PRIVATE` VMAs without UFFD while keeping writable (`rw-p`) private file VMAs returning `K_NOT_SUPPORTED (46)`, unblocking WebKit `APIContentRuleListStore` shared-memory mappings.
  - Fixed a dangling `const std::string&` reference in `DarlingServer::Thread::Thread` (`src/thread.cpp:239`, preventing `stoi` crashes on 4-digit PIDs) and changed `mach_memory_entry_ownership` (`duct-tape/src/memory.c:794`) from `dtape_stub_unsafe()` (`abort`) to `return KERN_NOT_SUPPORTED;` (truthful Rule 5 unsupported error; Apple `WebCore::SharedMemoryHandle::takeOwnershipOfMemory` and `ImageIO` log and continue cleanly).
  - Froze Wave 6.27d bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27d-filero/b-fix` (`provider/snapshot.json` SHA-256 `587bdbfc78783c42c91155022224718a873e2d57ca5fefe4d3caee4aa9974e5e`, `darlingserver` `d657a495f723eb5d592541dcf3b8d780e69fa7b490a8531ee9f695ba4ddb025e`) and Wave 6.27e bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27e-filero/b-fix` (`provider/snapshot.json` SHA-256 `cf51c4b9cf5a18893a1e0386525aa41791dc8bf579ca2cd919cb162f0eebb6b5`, `darlingserver` `6b381e2d5a64dbb29928dbe98d700dce72c9c70942b22912887440506217dc00`, `mldr` `5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`).
- **Display & automation fixes (`tools/record_step6_video.py`, `tools/audit_bundled_apps.py`, `tests/test_record_step6_video.py`, `tests/test_audit_bundled_apps.py`):**
  - Unshifted `Meta_L` to `keycode 133` via `xmodmap` in `send_qt_key_combo` so `Cmd + -` sends clean 4-event USB HID chords (`227`/`45`), added Maps `"Not Now"` modal dismissal, color readiness wait, sheet collapse swipe, `Cmd + -` zoom-out loop, and globe tile settle.
  - Root-caused `MobileSafari`'s 24–43 s main-thread UI freeze (`-[AFDictationConnection forcedOfflineDictationIsAvailableForLanguage:synchronous:]` + `-[AFPreferences offlineDictationStatus]` infinite main-queue recursion storm on missing `'Offline Dictation Status'`) and fixed it by seeding `com.apple.assistant.support.plist` (`Offline Dictation Status: {}`, `Session Language: en-US`) and `com.apple.assistant.backedup.plist` (`Session Language: en-US`), plus extended the Safari typed-URL wait window (`26 s` deadline / `20 s + 3 s` quiescence) for `TextInput.kbd`'s `12 s` pause on `'.'`.
- **Live NVIDIA Vulkan Verification (`.cache/evidence/metal/20261207-maps-globe-safari-stackflip/`):**
  - **Apple Maps textured 3D Earth globe (`run5`, `wave6_27d-filero/b-fix`):** `run5/audit-report.md` & `run5/apps/maps-globe.png` (`Phase: passed`, `Opened: 2/2`, `Returned Home: 2/2`, `0` `XSIM_FATAL_SIGNAL`, `0` crashes, `0` Metal/Vulkan warnings; `zoom_steps=18`, `mad_from_open=97.77`, `mean_luma=103.14`, `color_pixels=788236`, `unique_colors_sample=6779`), rendering the textured 3D Earth globe in starry space.
  - **MobileSafari live HTTPS browsing (`run11`, `wave6_27e-filero/b-fix`):** `run11/audit-report.md`, `run11/apps/safari-page.png`, & `run11/apps/safari-after.png` (`Phase: passed`, `url=stackflip.dev`, `Opened: 1/1`, `Returned Home: 1/1`, `0` `XSIM_FATAL_SIGNAL`, `0` crashes, `0` Metal/Vulkan warnings; `scroll_delta=12.5`, `mean_luma=246.75`, `color_pixels=4528`, `unique_colors_sample=462`), completing WebKit + TLS 1.3 + HTTP/2 + Metal rendering of `https://stackflip.dev` (logo, `"software, flipped"`, `"Voyager7 v1.0"`), scroll, and clean Home return.

## 2026-12-07 — Metal Step 6g: Measure-Only Frame-Time Attribution Trace (`run3`, `295` Interactive Frames)

- **Note on scope (`AGENTS.md` rule 4 & Step 6g discipline):** Step 6g is strictly measure-only (`XSIM_FRAME_TRACE=1` / `--frame-trace`, default `OFF` with zero overhead). No Stage 4 zero-copy or performance rewrite was performed. The four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Opt-in host/display trace & analyzer (`commit 385bee1d`):**
  - Added monotonic `mach_absolute_time()` (`___linux_clock_gettime(CLOCK_MONOTONIC)`) + wall-clock instrumentation in [`native/display/metal_sim_server.c`](../native/display/metal_sim_server.c), [`native/display/iosurface_export.c`](../native/display/iosurface_export.c), [`native/display/iosurface_export.h`](../native/display/iosurface_export.h), and [`native/display/sfb_listener.c`](../native/display/sfb_listener.c), plus Rust sub-stage timers in [`native/metal-vulkan-host/src/backend.rs`](../native/metal-vulkan-host/src/backend.rs) and [`native/metal-vulkan-host/src/main.rs`](../native/metal-vulkan-host/src/main.rs) (releasing after discovering Darling `libsystem_c.dylib`'s `clock_gettime(6)` rolls back by `-1.0 s` across wall-clock second boundaries).
  - Added per-frame socket relay timing (`frames/relay-trace.jsonl`) and worker PNG timings (`frames/manifest.jsonl`) in [`tools/capture_display_frames.py`](../tools/capture_display_frames.py), plumbed `--frame-trace` through [`tools/run_display_host_services.py`](../tools/run_display_host_services.py), [`tools/run_metal_boot_trace.py`](../tools/run_metal_boot_trace.py), and [`tools/audit_bundled_apps.py`](../tools/audit_bundled_apps.py), and wrote [`tools/analyze_frame_attribution.py`](../tools/analyze_frame_attribution.py) + [`tests/test_frame_attribution.py`](../tests/test_frame_attribution.py).
  - Built release `metal-vulkan-host` (`d0a52da4056d2578b95e4a706670258eb04347c22b9fd6a47191fece10fb00e8`) and froze read-only `/mnt/DATA/xsim-linux-cache/metal-step2-snapshot-step6g-r2` (`snapshot.json` `628ca1e8d882188bb8bab3b32299ecab18c8314e08e454bfcebfa02913f8ab5f`, `metal-sim-server` `d9ccfe71f824afffe2eec1f59e13298eea1f54b174aa9c91cbe9a29410ff46f0`, `sfb-listener` `199004a3cd0fa2441855ddfc550add1984699ebca04f65f35ff2866aeb31ca4f`).
- **Verified NVIDIA Vulkan live capture (`.cache/evidence/metal/20261206-step6g-frame-attribution/run3/`):**
  - `--apps maps,settings,calendar --frame-trace --reuse-tree` (`2m54s`, exit `0`, `Opened: 3/3`, `Returned Home: 3/3`, `0` fatals, `0` crashes, `0` Metal/Vulkan warnings, `0` uint64 clock wrap outliers): captured **`295` interactive presented frames** (`121.757 s`, `543` Metal submits = `1.84 submits/frame`, `draws=18,933`, `blits=1,715`, `dispatches=339`).
  - **Cadence:** `sfb-listener` `median dt = 279.186 ms` (`3.58 fps`), `active-burst (< 1000 ms, n=279) median dt = 273.195 ms` (`3.66 fps`, `p90 = 473.016 ms`); `capture` relay `median dt = 271.017 ms` (`active median = 263.600 ms`); per-app active `dt`: `maps` `254.23 ms` (`187` frames), `settings` `297.61 ms` (`58` frames), `calendar` `306.90 ms` (`42` frames).
  - **Disjoint critical-path breakdown (`210.745 ms/frame` measured host work / `77.1%` of `273.195 ms` active `dt` + `62.450 ms/frame` / `22.9%` guest UIKit/QuartzCore, darlingserver XPC/Mach IPC & VSync waits):**
    - **`sfb_listener` display export = `167.884 ms/frame` (`61.4%` active `dt`, `79.7%` of measured host work):** `export_sha256_and_log` `100.375 ms/frame` (`36.7%`, synchronous `--trace-origin 1` SHA-256 over `11.7 MiB` frames), `export_unix_sock_write` `63.061 ms/frame` (`23.1%`, synchronous `11.7 MiB` BGRA socket write), plus `iosurface_lookup_from_port` `1.444 ms`, `export_other` `1.320 ms`, `export_rect_copy` `0.909 ms` (median `0.099 ms`), `mach_reply_and_fence_destroy` `0.528 ms`, `sfb_present_callback_send` `0.183 ms`.
    - **`metal-sim-server` + `metal-vulkan-host` = `38.916 ms/frame` (`14.2%` active `dt`):** `get_bytes_gpu_readback` (`12.282 ms/frame`, `4.5%`) + `get_bytes_rpc_roundtrip_overhead` (`4.392 ms/frame`, `1.6%`) + `iosurface_lock_memcpy_writeback` (`1.615 ms/frame`, `0.6%`) = **`18.289 ms/frame` (`6.7%`) GPU→CPU IOSurface readback (`3.86 GiB` across 543 submits)**; `wait_until_completed` `12.051 ms/frame` (`4.4%`, median `2.025 ms`, `p90 = 19.770 ms`); `xpc_status_100_101_reply` `2.911 ms/frame`; `buffer_dirty_hashing_128` `2.073 ms/frame` (`0.8%` overall; `7.5 ms/submit` on `Maps`); `iosurface_texture_sync_in` `1.821 ms/frame`; `buffer_sync_in_rpc` `0.822 ms/frame`; `encode_and_commit` `0.595 ms/frame`; submit RPC/pack/sync-out/other `~0.35 ms/frame`.
    - **`capture_display_frames.py` relay:** `4.020 ms/frame` (`1.5%`: `stream_relay_feed` `3.962 ms` + `forward` `0.058 ms`); off-critical-path async PNG worker (`png_decode_and_encode_worker`) averaged `229.983 ms/frame` (`42.14 ms` decode + `183.60 ms` PNG encode).

## 2026-12-07 — Metal Step 6 Wave 6.27c: Cooperative Workqueues, `Maps` Vector Tiles, `locationd`/`navd`/`nanoregistryd` & `Safari` Navigation Diagnostics (`commit 5cffb338`)

- **Cooperative workqueue dispatch, runtime size cap & WebKit sandbox (`commit 5cffb338`):**
  - Implemented `xsim_pthread_workqueue_add_cooperativethreads` per XNU `bsd/pthread/pthread_workqueue.c:2914-2954, 3744-3750` (`BUCKETS 12->32`, preserves `_PTHREAD_PRIORITY_COOPERATIVE_FLAG = 0x08000000UL`, constrained `<= 64` pool, `EINVAL 22` on overcommit+coop, `ENOTSUP 45` on eventmgr) in `native/workqueue.{h,c}`, `native/pthread_compat.c`; froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27c-coop/b-fix` (`provider_snapshot_sha256` `d1352ca2bf8c6ccb477f15dee87d7d8d7b3b30cc423ab1dc8dfe3fc334f435a7`, `libxsim_kernel_base_sim.dylib` `3a0924215afdd6f24167ba45093afcb840bdae719e64fce15f1a478112d1244f`).
  - Raised `native/main_image_join.hpp` runtime cap `32 MiB -> 512 MiB` so `Maps` (`54.5 MiB`) and `locationd` (`58.9 MiB`) stage without `EINVAL`; added `com.apple.webkit.extension.{mach,iokit}` + unconfined ops in `native/sandbox_tokens.hpp` and `native/patches/darlingserver-step6-wave6_27c.patch` (`darlingserver` `eb91ec5637e2737c36678708d0d215c9db53d767845d5b05cb58a96df6c5832f`).
  - Added SFB Present Callback (`msgh_id = 12`, 28-byte `_SimSwapchainPresentCallback=QQQI`) in `native/display/sfb_listener.c`, clamped IOSurface-backed Metal textures to `min(desc, surface)` in `native/display/metal_sim_server.c`, added Darwin x86_64 FP-chain capture helper `tools/capture_proc_bt.py`, and added Maps/GeneralMapsWidget modal auto-dismissal in `tools/audit_bundled_apps.py` (`186/186` targeted offline tests green).
- **Live NVIDIA Vulkan verification (`.cache/evidence/metal/20261206-wave6_27c-maps-safari/`):**
  - **`safari-maps-coop-r3` (`--apps maps,safari`, `2m25s`, exit `0`, `Opened: 2/2`, `Returned Home: 2/2`, `0` fatals, `0` crashes, `0` Metal/Vulkan warnings):** `GeneralMapsWidget` (`apps/home-page1.png`) and full Apple `Maps` (`apps/maps-open.png`, `apps/maps-after.png`, `scroll_delta=3.2`) render full-color vector maps of Lebanon (`Tripoli`, `LEBANON`, `Jounieh`, `Beirut`, `Baalbek`, `Damascus`, `Tyr`). `MobileSafari[6979]` spawned `WebContent[7336,7858,7996]`, `Networking[7367]`, and `GPU[7399]` with Start Page rendered cleanly.
  - **`safari-webkit-diag-r2` & `safari-webkit-diag-r3` (`--apps safari --verbose-os-log`, `0` fatals, `0` crashes, `0` Metal/Vulkan warnings):** Verified TLS 1.3 (`TLS_AES_256_GCM_SHA384`, ALPN `h2`), `GPUProcess`, `NetworkProcess`, Start Page `httpStatusCode=200`, `SafeBrowsing` (`no threat, completing navigationID=70` via `token.safebrowsing.apple`), `dmd` (`Successfully requested policies for 1 websiteURLs`), `swcd` (`app-site-association.cdn-apple.com`), and `AppSSODaemon`; narrowed remaining external-URL stall to `MobileSafariUI`'s `-[TabDocument _internalWebView:decidePolicyForNavigationAction:preferences:decisionHandler:]` never invoking `decisionHandler` (`listener called`) for external URLs (`apps/safari-page.png` shows URL pill `example.com` with progress sliver over white viewport).

## 2026-12-06 — Metal Step 6 Wave 6.27b: Layer 2 Simulator Networking (`mDNSResponder`, `configd_sim`, `trustd`, `EVFILT_SOCK` & Live HTTPS / Maps Tiles)

- **Note on scope (`AGENTS.md` rule 4):** Wave 6.27b completes Step 6f Layer 2 Simulator networking in the Step 6 NVIDIA Vulkan trace harness; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Frozen snapshots built & verified (`tools/build_sim_networking_l2.py`, `tools/build_step6_wave3_bundle.py`):**
  - Layer 2 networking snapshot `/mnt/DATA/xsim-linux-cache/sim-networking-l2-wave6_27b` (`snapshot.json` SHA-256 `4346d632f54577f14aecb886d85a8092120dcf89b1adcbaf44efe0d08de346d9`, `xsim_mdns_bridge` `7878674921bba4111bb944bd6fdafe09477de88821260f8d01e19030d731de32`, `xsim_configd_host` `41299308000fd6f2ad279da31e42ac51513e1fe57c3b6dd486dcb803784d68e3`).
  - Wave 6.27b provider bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27b/b-fix` (`provider_snapshot_sha256` `0bdf6a63a3d0b990e8461ae1a80a0dc6759d67227054490573f1f36ae0881fa6`, `libxsim_kernel_base.dylib` `33a96c5569acecead2327ccec1244f8e43e9c56605f6af72135c924e883d7796`, `libxsim_kernel_base_sim.dylib` `ac59198fe727a58b32cb0f3f7ef5914a8b1e019857e6e4085a3af53a5d0b1373`, `darlingserver` `619262dbce6a5145eec05b6420467f810ae757d2b9c5d72258ec806a7bb9e0b1`, `mldr` `5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`, `helpers_snapshot_sha256` `dcaf42bea434801f30e197fe7729fc2ee9ec063da6ec19995daea1c896ee95e9`, `client_bundle_snapshot_sha256` `cb8328ab1a03739bf7270fcae261106c3c40f6fa7e960358504ffaa442d148ba`, `rpc_abi_verified: true`, `runtime_apple_files_modified: false`).
- **Host DNS bridge & live overlayfs socket symlinks (`native/xsim_mdns_bridge.c`, `tools/run_metal_boot_trace.py`, `tests/test_xsim_mdns_bridge.py`):**
  - Implemented Linux `xsim_mdns_bridge` speaking Apple's `mDNSResponder` IPC protocol over `<tree>/mdns.sock` (`0666`) with thread-safe `getaddrinfo` and `DNSServiceQueryRecord` resolution. Because Darling prefix startup wipes `prefix/var/run/*` before `launchd_sim` starts, `_mdns_live_link_command` inside `wrapped_start(self)` links `/var/run/mDNSResponder` and `/private/var/run/mDNSResponder` -> `/Volumes/SystemRoot<tree>/mdns.sock` through live overlayfs after startup cleanup and before `launchd_sim`.
- **SystemConfiguration, `distnoted`, `geod`, and `trustd` staging (`native/xsim_configd_host.c`, `tools/clean_prefix_accounts.py`, `tools/run_metal_boot_trace.py`, `tools/audit_bundled_apps.py`):**
  - Implemented platform-7 `xsim_configd_host` answering `com.apple.SystemConfiguration.configd` alongside untouched `com.apple.configd_sim`, encoding `configget_m` (`20016`) outer-dict values as RFC 4648 Base64 `<data>` XML plists matching `_SCUnserializeMultiple` while returning raw inner plists for `configget` (`20010`), plus `_distnote` (`241:241`) system account, `NETWORKING_L2_ORIGINAL_JOBS` (`configd_sim`, `distnoted`, `trustd`, `geod`), and writable `0777` directories under `prefix/{var,private/var}/run`, `trustd/private`, and `Keychains/Analytics`.
- **`libkqueue` `EVFILT_SOCK` (`-13`), `EVFILT_WRITE`, & `EVFILT_READ` fixes (`native/kqueue_{linux_write,linux_read,common_filter,common_kqueue}.c`, `native/workloop.c`, `native/workqueue.c`, `tools/build_step6_wave3_bundle.py`, `tests/test_step6_wave3_bundle.py`):**
  - Disassembly of iOS 26.5 `Network.framework` (`nw_socket_connect`, `nw_socket_init_socket_event_source_blk`) paired with `--diag-layers` showed `nw_tcp_ip4` stalling at `state=2 (preparing)` (`wrc=49`) because `EVFILT_SOCK` (`-13`) was unregistered in `libkqueue` and refused in `workloop.c`/`workqueue.c`, `evfilt_socket_copyout` returned `TIOCOUTQ` (`0`) instead of free send buffer space (`SO_SNDBUF - TIOCOUTQ`), and `evfilt_read_copyout` returned `0` when `FIONREAD` failed with `ENOTTY` on `eventfd` (`necp_open`).
  - Added full `EVFILT_SOCK` (`NOTE_CONNECTED`, `NOTE_CONNRESET`, `NOTE_DISCONNECTED`, `NOTE_READCLOSED`, `NOTE_WRITECLOSED`, etc.) using Linux `TCP_INFO` (`tcpi_state`) + `getpeername` + `EPOLLET` (without `EPOLLONESHOT` so pre-connect `TCP_CLOSE` drops do not disarm `epoll`) + 64-bit level-triggered dedup in `kn->data.vnode.size`, fixed `EVFILT_WRITE` send-space calculation (`4096` fallback for pipes) and `EVFILT_READ` `eventfd` fallback, registered all 17 slots in `filter.c`/`kqueue_closed_fd`, and permitted `-13` in `native/workloop.c` and `native/workqueue.c` (`_evfilt_sock` linked in `libxsim_kernel_base_sim.dylib`).
- **Live Verification on `/mnt/DATA/xsim-linux-cache/w627b-boot-r2` (`--enable-networking-l2`, NVIDIA Vulkan):**
  - **Probe C R6 (`--diag-layers`, `.cache/evidence/metal/20261206-wave6_27b-l2-networking/l2-probe-r6/result.json`):** `23.181 s` (`probe_elapsed_seconds: 10.716 s`), `passed: true`, **`5/5` PASS** (`getaddrinfo` `17.253.144.10`, `dnssd_shared` `v4=2 v6=2 done=1`, `sc_dynamic_store` `primary_if=eth0 proxies=1`, `nwi_dns_config` `resolvers=1 ns0=1 nwi_if=eth0`, `https_nsurlsession` `captive.apple.com` `200/69 B` & `configuration.ls.apple.com` `200/33096 B`), `nw_tcp_ip4`, `nw_tcp_host`, `nw_tls_host` all reached `state=3 (wait_rc=0)`, `trustd[669]` spawned cleanly via Mach/XPC, and `mdns-bridge.log` resolved `ocsp.digicert.com` + `ocsp2.apple.com` (`gai=0`).
  - **Probe C R6b (clean, `.cache/evidence/metal/20261206-wave6_27b-l2-networking/l2-probe-r6b/result.json`):** `12.746 s` (`probe_elapsed_seconds: 2.559 s`), `passed: true`, **`5/5` PASS**, `trustd[651]` spawned on demand cleanly.
  - **Live Maps audit (`maps-l2`, `.cache/evidence/metal/20261206-wave6_27b-l2-networking/maps-l2/audit-report.md`):** `Opened: 1/1`, `0/0` `maps` fatals/crashes (`2` pre-app `+0x1e781bd7` `XSIM_FATAL_SIGNAL`s on `pid=1652`), `128` `mdns-bridge.log` lines (`configuration.ls.apple.com`, `gspe1-ssl`, `gspe19-ssl`, `gspe19-2-ssl`, `gspe35-ssl`, `gsp-ssl`, `cdn.apple-mapkit.com`, `ocsp.digicert.com`, `ocsp2.apple.com`), `geod[2588]` created `MapTiles.sqlitedb` (`66` downloaded `DvMt` tiles, `9,623` `edition` rows, `0` `failed_tiles`), rendered 3D Metal globe + Wi-Fi status bar.
  - **Warm `maps,news,safari` audit (`maps-news-safari-l2`, `.cache/evidence/metal/20261206-wave6_27b-l2-networking/maps-news-safari-l2/audit-report.md`, `--wait-home-visuals 35 --settle-after-open 20`):** **`Opened: 3/3`**, **`Returned Home: 3/3`**, **`0/0` Fatals/Crashes across all 3 apps**, **`0` `Metal/Vulkan` warnings** (`797/797` command buffer submits succeeded; `1` pre-app background `pid=3692` `+0x1e781bd7` `SIGSEGV`, plus `1` shutdown-teardown `backboardd [96]` `SIGILL` `1.2 s` after `finished_unix`). `mdns-bridge.log` (`26` lines) resolved `Maps`, `News` (`news-edge.apple.com`, `configuration.apple.com`, `bag.itunes.apple.com`, `tr.iadsdk.apple.com`), and `gateway.icloud.com`/`ssl.gstatic.com` (`gai=0`); `MapTiles.sqlitedb` grew to `86` `DvMt` tiles (`0` failed_tiles). Visually, Home rendered `MercuryPoster` + `Calendar` widget + Wi-Fi bars (`apps/home-page1.png`), `Maps` rendered the 3D Metal globe + `Apple Maps` search sheet + right action buttons (`apps/maps-after.png`; continent painting/routing awaits higher-layer `locationd`/`navigationService`), `News` reached `"Welcome to Apple News"` with spinner (`apps/news-after.png`, awaiting `accountsd`/`newsd`), and `Safari` rendered its Start Page (`apps/safari-after.png`).

## 2026-12-06 — Metal Step 6 Wave 6.27a: Simulator Kernel Networking (Layer 0 + Layer 1) & Stage 4 FPS Tiers

- **Note on scope (`AGENTS.md` rule 4):** Wave 6.27a clears Layer 0 prefix networking hygiene and Layer 1 Simulator kernel networking in the Step 6 NVIDIA Vulkan trace harness; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Stage 4 FPS tiers (`docs/metal-plan.md`, `docs/post-acceptance-work.md`, `docs/PORTING.md`):**
  - Updated Stage 4 clean-product frame-pacing contract to `30 fps` bare minimum, `60 fps` expected minimum, and `120 fps` ProMotion stretch target, while keeping performance optimization deferred until after bundled apps + Simulator networking and taking one bounded measure-only attribution trace (`Step 6g`).
- **Layer 0 — Prefix service accounts & DNS config (`tools/clean_prefix_accounts.py`, `tools/run_metal_boot_trace.py`, `tests/test_clean_prefix_accounts.py`):**
  - Added `_trustd` (`uid/gid 282`) and `_securityd` (`uid/gid 64`) to `tools/clean_prefix_accounts.py` and synced `/etc/resolv.conf` into `<tree>/prefix/private/etc/resolv.conf` during clean tree preparation/reset.
- **Layer 1 — Kernel networking, `PF_ROUTE`, Apple interface ioctls, `accept(NULL, NULL)` guard, NECP & `connectx` (`native/patches/darling-libsystem-kernel-networking.patch`, `tools/build_v1_o2_clients.py`, `tests/test_kernel_networking.py`, `tests/test_guarded_fd.py`):**
  - Disassembled thinned iOS 26.5 Simulator `Network.framework` (`_nw_route_get_ifindex`) after baseline `maps-diag` showed `nw_route_get_ifindex socket(PF_ROUTE, SOCK_RAW, PF_ROUTE) failed [22: Invalid argument]` and `path: unsatisfied (No network route)`.
  - Added `xsim_pfroute_impl.h` (`socketpair(AF_UNIX, SOCK_DGRAM)`, `/proc/net/route` + `/proc/net/ipv6_route` + interface lookup returning `RTM_GET` + `RTA_IFP` `AF_LINK` replies, wired via `socket.c`, `write.c`, `sendto.c`, `close.c`), 5 Apple interface ioctls (`SIOCGIFFUNCTIONALTYPE`, `SIOCGIFEXPENSIVE`, `SIOCGIFCONSTRAINED`, `SIOCGIFULTRACONSTRAINED`, `SIOCGIFDELEGATE`) in `helper/ioctl/socket.c`, `SO_USELOOPBACK` in `setsockopt.c`, sysctl/sockopt/NECP (`501/502`)/`connectx` (`447`)/`disconnectx` (`448`) support, plus a NULL-pointer guard in `accept.c` (`if (from && socklen && *socklen >= 2)`) after Live Probe A caught `_xsim_raw_sys_accept_nocancel` faulting at `libsystem_kernel.dylib+0x397f6` on `accept(lfd, NULL, NULL)`.
  - Rebuilt `/mnt/DATA/xsim-linux-cache/v1-o2-clients-wave6_27a/b-o2` (`cb8328ab1a03739bf7270fcae261106c3c40f6fa7e960358504ffaa442d148ba`, `libsystem_kernel.dylib` `5a3a86ba9dcfd2698ea35709aa025b54f8052df4fdcdab820bb2bf0b0001776a`, `source_hooks_verified: true` `"87/87 verified"`, `rpc_abi_verified: true`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27a/b-fix` (`b2213535be118b0f09a78af745cebf6b4ec6a174d244617c4f7b5c01ed6e5920`, `helpers_snapshot_sha256` `dcaf42bea434801f30e197fe7729fc2ee9ec063da6ec19995daea1c896ee95e9`, `darlingserver` `619262dbce6a5145eec05b6420467f810ae757d2b9c5d72258ec806a7bb9e0b1`, `mldr` `5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`, `runtime_apple_files_modified: false`).
- **Live Probe A (`native/sim_networking_l1_probe.c`, `tools/probe_sim_networking_l1.py`, `tests/test_probe_sim_networking_l1.py`) on `/mnt/DATA/xsim-linux-cache/w627a-boot-r3`:**
  - `.cache/evidence/metal/20261206-wave6_27a-kernel-networking/l1-probe/result.json` (`2.602 s`, `echild: true`, `reaped_count: 2`, `DEFAULT_TREE: /mnt/DATA/xsim-linux-cache/w627a-boot-r3`): all `6/6` required checks passed (`getifaddrs`: `lo=127.0.0.1 eth0=172.17.0.2`; `ioctl`: `eth0_flags=0x8843 eth0_mtu=1500 eth0_ftype=2 lo_ftype=1`; `pf_route`: `r0=0 r1=0 default_if=2(want=2) lo_if=1(want=1)`; `sockopt`: `bound_if=2 tc=700 cto=3`; `connectx`: `lo_port=47151 drc=0 out_rc=0 out_err=0 out_drc=0`; `nw_path`: `status=1 types=[other:0,wifi:0,cell:0,wired:1,loopback:0]`) alongside `sc_reachability INFO` (`target=0x7fae9670cee0 ok=1 flags=0x2`).
- **Live Probe B (`Maps`) before vs after (`w627a-boot-r3`):**
  - Baseline verbose `maps-diag` (`.cache/evidence/metal/20261206-wave6_27a-kernel-networking/maps-diag/diag-logs/diag-geod-3842.stderr.log`) recorded `nw_route_get_ifindex ... [22: Invalid argument]`, `path: unsatisfied (No network route)`, `SCDynamicStore server not available`, and `dnssd_clientstub ConnectToServer: connect() failed path:/var/run/mDNSResponder Socket:35 Err:-1 Errno:2`.
  - Clean `maps-diag-r3` (`.cache/evidence/metal/20261206-wave6_27a-kernel-networking/maps-diag-r3/audit-report.md`, `1m49s`): **`Phase: passed`**, **`Opened: 1/1`**, **`Returned Home: 1/1`**, **`Global XSIM_FATAL_SIGNAL: 0`**, **`0` `launchd` crashes**, **`0` `Metal/Vulkan warnings`**, `SpringBoard` peak `922` FDs (`failed_lookups_in_window` confirms Layer 2 `com.apple.trustd`, `com.apple.securityd`, `com.apple.distributed_notifications@1v3`, and `com.apple.Maps.mapspushd` remain for Wave 6.27b).

## 2026-12-06 — Metal Step 6 Wave 6.26: `Photos`, `Contacts`, `Files` Unblocked (`17/17` Bundled Apps Clean)

- **Note on scope (`AGENTS.md` rule 4):** Wave 6.26 clears the remaining local-app compatibility blockers across the 17 user-facing bundled iOS 26.5 apps in the Step 6 NVIDIA Vulkan trace harness; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Track A — `tccd` PID-targeted (`0x10000`) & `com.apple.tcc.kTCCService*` sandbox tokens + `proc_info_extended_id` (`native/sandbox_tokens.hpp`, `native/patches/darlingserver-step6-wave6_26.patch` `998b3707c96269f4fff56024bccfebde00e302c6219e40e7f80e1b9eeb6f0a3e`, `native/patches/darling-libsystem-kernel-proc-info-extended-id.patch` `0c62fc1b3f936dc7c71a2866ef8d2fb7e1c36aaf0f3bf906cc3ebe20742da099`, `tools/build_step6_wave4_dserver.py`, `tools/build_v1_o2_clients.py`):**
  - Updated `XsimTokens::validFlags` and `supportedClass` (`native/sandbox_tokens.hpp`) to accept `0x10000` PID-only targeted extensions (`_sandbox_extension_issue_file_to_process_by_pid`) and validated `com.apple.tcc.kTCCService*` classes (including empty path for TCC service grants), plus `proc_info_extended_id` (BSD syscall `356`, `PROC_PIDT_SHORTBSDINFO`) so `tccd`, `assetsd`, and `Photos` exchange library/database tokens cleanly (`tests/test_sandbox_tokens.py`, `tests/test_step6_wave4_dserver.py`, `tests/test_wave6_3_dserver_fixes.py`).
- **Track B — `SampleContent` upgrade migration & reuse guard (`tools/run_metal_boot_trace.py`, `tests/test_metal_sim_step2.py`):**
  - Updated `seed_sample_content_dir` via `_write_binary_plist_with_fallback` to write `Library/Preferences/com.apple.migration.plist` with `{"LastSystemVersion": "20A1"}` so `com.apple.datamigrator` treats seeded containers as an upgrade (`Photos.sqlite` migrated to `PLModelVersion: 19607` with `ZASSET count = 6`; `ABStore` migrated with all `6` sample contacts) and guarded `run_boot_trace` so seeding does not overwrite warm reused trees (`if seed_sample_content is not None and not reuse_tree:`).
- **Track C — Guarded-FD syscalls (`441..444, 484..487`) & `sys_pthread_fchdir` (`native/patches/darling-libsystem-kernel-guarded-fd.patch` `f990735688bbfc214f8673904193abd3fcabe3e39aab8f88ab790cd5469b871e`, `tools/build_v1_o2_clients.py`, `tests/test_guarded_fd.py`, `tests/test_v1_o2_clients.py`):**
  - Implemented XNU guarded-FD syscalls `guarded_open_np` (`441`), `guarded_close_np` (`442`), `guarded_kqueue_np` (`443`), `change_fdguard_np` (`444`), and `guarded_write_np` / `guarded_pwrite_np` / `guarded_writev_np` / `guarded_pwritev_np` (`484..487`), enforced guard semantics across `close`/`dup`/`dup2`/`fcntl`/`fork`, and fixed `sys_pthread_fchdir` to duplicate guarded directory FDs via `LINUX_F_DUPFD_CLOEXEC` (matching XNU `vfs_syscalls.c:4465-4510` which bypasses `GUARD_DUP`). `com.apple.searchd` built full `CoreSpotlight/Priority` + `index.spotlightV2` databases (`store.db`, `.store.db`, `dbStr-1..5`, `live.0.*`), clearing `Files` `"Content Unavailable"` (`0` `err:78`, `0` `invalid path`, `0` `CSSearchQueryErrorDomain`).
  - Rebuilt `/mnt/DATA/xsim-linux-cache/v1-o2-clients-wave6_26/b-o2` (`ef35a9569691939fbccf47b2ecd05aacdb116bd6c8e4706e512317e9bb6278cc`, `libsystem_kernel.dylib` `627f29359e04d71906d8b7ed1d0e484e2eacee4acfb18a748001429ce7aab714`, `rpc_abi_verified: true`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_26/b-fix` (`be632880d615f09012e092ce7129c93b33e9040dc7eb865890e4103815e156bf`, `darlingserver` `619262dbce6a5145eec05b6420467f810ae757d2b9c5d72258ec806a7bb9e0b1`, `runtime_apple_files_modified: false`).
- **Track D — Audit harness hardening (`tools/audit_bundled_apps.py`, `tests/test_audit_bundled_apps.py`):**
  - Updated `DEFAULT_STEP2_BUILD` to `/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_24` (`metal-sim-server` `b8784feaa4...`, `XsimIOSurfaceHostSim.dylib` `b5e568132b...`), added `"What's New"` `Continue` pill dismissal (`_detect_whats_new_continue_target`), hardened `_ensure_page2()` with 5 progressive swipe attempts and loud failure if stuck on Page 1, increased folder-open settle to `4.0 s`, and guarded folder-app `opened` detection against dismissed-folder Home frames.
- **Offline tests & Live NVIDIA Vulkan Verification (`/mnt/DATA/xsim-linux-cache/wave6_26-apps-tree`, `80.6–80.9 GiB` free):**
  - Targeted 9-module offline suite (`test_guarded_fd`, `test_v1_o2_clients`, `test_work_interval_ctl`, `test_sandbox_tokens`, `test_step6_wave4_dserver`, `test_wave6_3_dserver_fixes`, `test_audit_bundled_apps`, `test_metal_sim_step2`, `test_progress_notes`) passed `166/166` (`26.661 s`).
  - Verbose 3-app cold/warm probes (`.cache/evidence/metal/20261206-wave6_26e-probe-{cold,warm}`): `Contacts` showed all 6 seeded contacts, `Files` showed `"Recents / No Recents"`, `searchd` ran `<CSSearchQuery>` cleanly, `Photos` completed `Photos.sqlite` migration on cold boot (`ZASSET = 6`) and displayed `"What's New in Photos"` on warm boot (`1` expected out-of-scope background `fileproviderd[5877]` `FPDDomain.m:218` `non-apfs` `SIGABRT`).
  - Clean **Batch 1** (`.cache/evidence/metal/20261206-apps-audit-wave6_26-batch1`): **`Opened: 10/10`**, **`Returned Home: 10/10`**, `0` `launchd` crash exits, `0` `Metal/Vulkan warnings`, `0` `0xe00002c7` errors, `0` `dserver.log` panics; `Photos` rendered `"Library — 6 Photos"` (`apps/photos-open.png`, `Scroll: 34.8`), `MobileSafari` rendered its Start Page (`apps/safari-after.png`), and `Calendar`, `Reminders`, `News`, `Maps`, `Health`, `Wallet`, `Settings`, `Messages` all rendered cleanly (`dserver.log` logged `3` background `XSIM_FATAL_SIGNAL`s: pre-Calendar `_getsegmentdata+17` `pid=3879` `SIGSEGV`, commpage `___malloc_init+1756` `pid=5025` `SIGFPE`, and `fileproviderd` `pid=6957` `SIGABRT`).
  - After earlier `batch2` (Home Page 2 swipe miss) and `batch2-r2` (`Utilities` folder double-tap closing onto Home Page 2 for `shortcuts`), clean **Batch 2-r3** (`.cache/evidence/metal/20261206-apps-audit-wave6_26-batch2-r3`): **`Opened: 7/7`**, **`Returned Home: 7/7`**, **`Global XSIM_FATAL_SIGNAL: 0`**, **`0` `launchd` crashes**, **`0` `Metal/Vulkan warnings`**, **`0` `0xe00002c7` errors**, **`0` `dserver.log` panics** — `Fitness` (`luma=3.4` dark UI), `Watch`, `Contacts` (`6` seeded contacts), `Files` (`"Recents — No Recents"`), `Preview`, `Shortcuts` (`"All Shortcuts — No Shortcuts"`), and `Passwords` all visually verified.

## 2026-12-06 — Metal Step 6 Wave 6.25: `MobileSafari` Writable Missing-Leaf Tokens, Full `_sandbox_check_common` Filter Validation, Native `lsd` Reseed & Harness Fixes

- **Note on scope (`AGENTS.md` rule 4):** Wave 6.25 advances bundled-app functional compatibility in the Step 6 NVIDIA Vulkan trace harness; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Track A — Writable missing-leaf sandbox tokens & Apple `_sandbox_check_common` filter validation (`native/sandbox_token_path.hpp`, `native/patches/darlingserver-step6-wave6_25.patch` `113cb6a4c44c700a836f6e0d306140da8181569cdd0cb9324b48df56e3cb7fd3`, `tools/build_step6_wave4_dserver.py`, `tests/test_sandbox_tokens.py`, `tests/test_wave6_3_dserver_fixes.py`, `tests/test_step6_wave4_dserver.py`):**
  - Updated `XsimTokens::authorizePath` (`native/sandbox_token_path.hpp`) so writable extension tokens (`com.apple.app-sandbox.read-write`, e.g., `MobileSafari` `tmp/com.apple.WebKit.Networking`) succeed on missing leaves under an existing writable directory (`ENOENT && needWrite && S_ISDIR(st.st_mode)` + `pathPermission(..., 7)`), validate all remaining path components (`..` still fails `-13`), and keep `needWrite == false` returning `-2` (`-ENOENT`) while non-directory prefixes still refuse (`-13`/`-45`).
  - Expanded `src/sandbox.cpp` in `darlingserver-step6-wave6_25.patch` to allow `file-write-mode`, `network-outbound`, and `syscall-unix`, plus the full `_sandbox_check_common` (`libsystem_sandbox.dylib` `0xee9..0x10e8`) filter wire table: string-pointer filters (`1, 5, 6, 7, 0x13, 0x19, 0x1b, 0x1c, 0x21, 0x22, 0x2d, 0x32, 0x45` covering `0x13` `AppleKeyStoreUserClient`), `header.filter == 65` (`syscall-unix`, scalar `<= UINT32_MAX`), `header.filter == 0xf0` (`header.argument <= INT32_MAX`), and explicit `-78` otherwise.
  - Built `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_25/darlingserver` (`9da0264af9ebf31149a1c0963e7b9dc19530976b3ca0a74717149beae370532e`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_25/b-fix` (`provider_snapshot_sha256: c414044e5a026ecd20a846593051721544765e3a5ca1e7675ea48513a4c62ef6`, `rpc_abi_verified: true`, `controller_from_repo: true`).
- **Track B — Migration plist reset on SampleContent seeding (`tools/run_metal_boot_trace.py`):**
  - Updated `seed_sample_content_dir` via `_remove_file_if_exists_with_fallback` to unlink stale `Library/Preferences/com.apple.migration.plist` under `device/data` (and `ui-device/data` when present). Verified `com.apple.datamigrator` ran to `exit(0)` and `00LaunchServicesMigrator` natively rebuilt `com.apple.LaunchServices-20971544-v2.csstore` (`0` stale `wave6_19-tree` refs, `1,090` `wave6_25-apps-tree` refs), though `MobileSlideShow.migrator` intentionally skips `assetsd` on Simulator and deleting `com.apple.migration.plist` yielded `SyntheticDidUpgrade: False`.
- **Track C — Bundled-apps harness fixes (`tools/audit_bundled_apps.py`, `tests/test_audit_bundled_apps.py`):**
  - Added `_is_rich_dark_ui` and `_is_app_frame_opened` so dark-mode rendered apps (`Fitness` `mean_luma=3.4`) are detected accurately while true black splashes remain rejected, fixed `_PROC_FD_SCRIPT` (`self_pid` skip and `argv0` match) to eliminate the `4`-FD self-match, and added `--reseed-lsd` + `--home-timeout` CLI flags.
- **Offline tests & Live NVIDIA Vulkan Verification (`/mnt/DATA/xsim-linux-cache/wave6_25-apps-tree`, `80.9–81.4 GiB` free):**
  - Targeted offline suite (`6` modules: `test_sandbox_tokens`, `test_wave6_3_dserver_fixes`, `test_step6_wave4_dserver`, `test_audit_bundled_apps`, `test_metal_sim_step2`, `test_progress_notes`) passed `139/139` tests (`16.294 s`).
  - Cold migration boots `Batch 1` (`.cache/evidence/metal/20261206-apps-audit-wave6_25-batch1`, caught `filter=0x13` `AppleKeyStoreUserClient`) and `Batch 1-r2` (`...-batch1-r2`, cleared `filter=0x13`, generated native `csstore`, hit a one-time cold-migration `SpringBoard [88]` `SIGSEGV`).
  - Warm **Batch 1-r3** (`...-batch1-r3`, `Opened: 10/10`, `0` launchd crashes, `SpringBoard` peak `911` FDs): `MobileSafari` rendered its full Start Page (`mad=183.3 luma=234.3`, `0` fatals); `Photos` hit `1` `XSIM_FATAL_SIGNAL` (`NSRangeException`); `home-page1.png` locked before PosterBoard wallpaper faded in (`Returned Home: 0/10`, though subsequent screenshots show full wallpaper + icons). Zero `syscall-unix`, `network-outbound`, `file-write-mode`, or `filter=0x13` sandbox-check failures.
  - Warm **Batch 2** (`...-batch2`, `Opened: 7/7`, `Returned Home: 7/7`, `0` fatals, `0` crashes, `SpringBoard` peak `837` FDs): `Fitness` (`mad=164.4 luma=3.4`), `Watch`, `Contacts` (`"No Contacts"`), `Files` (`"Content Unavailable"`), `Preview`, `Shortcuts`, and `Passwords` all opened and returned Home cleanly.

## 2026-12-06 — Metal Step 6 Wave 6.24: `EVFILT_FS` `fileproviderd` Fix, `IOSurface` `SetPurgeable` (`method=13`), Unconfined `sandbox_check` Expansion & `15/17` Bundled Apps

- **Note on scope (`AGENTS.md` rule 4):** Wave 6.24 advances bundled-app functional compatibility in the Step 6 NVIDIA Vulkan trace harness; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Track A — `EVFILT_FS` (`-9`) workloop + `libkqueue` direct-syscall mount monitor (`native/workloop.c`, `native/kqueue_linux_fs.c`, `tools/build_step6_wave3_bundle.py`, `tests/test_kqueue_vnode_linux.py`, `tests/workloop_registry_fixture.c`):**
  - Disassembly of `fileproviderd`'s `SIGILL` showed `libxsim_kernel_base.dylib` failing `EVFILT_FS` (`-9`) workloop registrations (`ordinary_change`) and Darling's `linux/fs.c` mis-checking `EVFILT_MACHPORT` and calling Darwin `open("/proc/mounts")` with uninitialized `kn_dupfd`.
  - Allowed `event->filter != -9` in `native/workloop.c`, replaced `linux_fs.o` via `native/kqueue_linux_fs.c` (correct `EVFILT_FS` filter check, `kn_dupfd = -1`, raw `__linux_syscall(257, -100L, ...)` on `/proc/mounts`, `EEXIST`/`ENOENT`/`EBADF` handling, and `EV_VANISHED` stripping), and added `EVFILT_FS` tests (+ idle-retirement race guard in `tests/workloop_registry_fixture.c`).
- **Track B — `darlingserver` unconfined `sandbox_check` expansion & diagnostics (`native/patches/darlingserver-step6-wave6_24.patch`, `tools/build_step6_wave4_dserver.py`, `tests/test_step6_wave4_dserver.py`):**
  - Expanded `__sandbox_ms` call 2 (`src/sandbox.cpp`) with `(header.flags & ~0x1fu)` validation, unified PID and audit-token `_sandboxNone` subject resolution, 25 allowed unconfined ops (`isAllowedUnconfinedOp`), and quiet-memory `XSIM_SANDBOX_CHECK_FAIL` telemetry.
  - Built `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_24/darlingserver` (`sha256: b4d1bb9481cc657cd522a4231f61ae1711f9242212171802eee558ce30d39595`, `all_duct_tape_o2: true`, `patch_sha256: 7fef53d559c36ff59e389e5dc9775c6ff7ba49456b5019e1a66d7068c21f2ce7`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_24/b-fix` (`provider_snapshot_sha256: 3fe738dc9e2a3cf93365b484ede112fb906a148b16cc3e73ad91e6ebd70e7021`, `rpc_abi_verified: true`, `controller_from_repo: true`).
- **`IOSurfaceClientSetPurgeable` (`method=13`) (`native/display/iosurface_remote_server.c`, `tests/test_iosurface_use_count.py`):**
  - Added per-allocation `purgeable_state` and implemented `handle_set_purgeable` (validates `"NewState" <= 3`, preserves state on `KeepCurrent == 3`, returns `"OldState"`, verified against `_IOSurfaceClientSetPurgeable` disassembly); built `/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_24` (`metal-sim-server` `b8784feaa4eecb490a7ad500cb6ceb7e777d62726a2f93ea871ffa3e8198d02f`).
- **Track C — Bundled-app audit splash & folder fixes (`tools/audit_bundled_apps.py`, `tests/test_audit_bundled_apps.py`):**
  - Added blank-launch-splash guard + single-decode `analyze_app_frame` (default `--app-wait 35.0`), 2-attempt MAD-verified `Utilities` folder open/state tracking (`du + 5.0 < d2`), and `--verbose-os-log`.
- **Offline tests & Live NVIDIA Vulkan Verification (`/mnt/DATA/xsim-linux-cache/wave6_24-apps-tree`, `81.5+ GiB` free):**
  - Targeted offline suite (`9` test modules) passed `143/143` tests (`40.851 s`), and full `unittest discover -s tests` ran `3,535` tests with `3,524` passing (`0` Wave 6.24 failures; `10` pre-existing bare-host GDB `17.2` observer failures and `1` `discover`-only `waitid(P_ALL)` interaction in `test_display_owned_server` that passed `17/17` standalone).
  - First Batch 1 attempt (`.cache/evidence/metal/20261206-apps-audit-wave6_24-batch1`) timed out at Home after `SpringBoard` crashed with `SIGSEGV`; bisection probe `.cache/evidence/metal/20261206-wave6_24-bisect1` (`1/1` calendar) isolated and reverted a global `LIBDISPATCH_LOG=stderr` injection from `tools/run_metal_boot_trace.py`.
  - Clean **Batch 1-r2** (`.cache/evidence/metal/20261206-apps-audit-wave6_24-batch1-r2`, `410.75 s`, `Opened: 8/10`, `Returned Home: 9/10`): Calendar, Reminders, News, Maps, Health, Wallet, Settings, Messages rendered cleanly; `fileproviderd[14296]` stayed alive (`0` `SIGILL`, `0` non-SIGKILL `launchd` crashes); `0` `IOSurface` `0xe00002c7` errors (down from `1,277x`); SpringBoard peak `990` FDs (`13` inotify); `0` Metal/Vulkan warnings. Remaining B1 issues: `Photos` (`NSRangeException` `SIGABRT`, unmigrated `SampleContent` `Photos.sqlite` lacking `ZASSET`) and `Safari` (black screen + status bar, `XSIM_TOKEN call=5 predicted=-2` `-ENOENT` on `tmp/com.apple.WebKit.Networking`).
  - Clean **Batch 2** (`.cache/evidence/metal/20261206-apps-audit-wave6_24-batch2`, `276.43 s`, **`7/7` visually rendered**, `Opened: 6/7` in harness due to `Fitness` dark-mode `mean_luma=3.4 < 8.0`, `Returned Home: 7/7`): `Fitness`, `Watch`, `Contacts` (`"No Contacts"` on unmigrated `ABStore`), `Files` (`"Content Unavailable"`), `Preview`, `Shortcuts`, and `Passwords` (`Scroll=29.6`, `Utilities` folder clean) all rendered with `0` fatals, `0` crashes, `0` Metal/Vulkan warnings, and `0` `0xe00002c7` errors.

## 2026-12-06 — Metal Step 6 Waves 6.20–6.23: Bundled Apps Audit Harness, JSC/NOFILE/VNODE/Workqueue Fixes & SampleContent Seeding

- **Wave 6.20 (`63bd2025`):** Added `work_interval_ctl` `499`, JSC freeze VM support, Metal `MTLFence`, and `tools/audit_bundled_apps.py`; verified `0` Metal/Vulkan warnings and `0` `launchd` crashes across Page 1 + Page 2 bundled apps.
- **Wave 6.21 (`301d719f`):** Fixed aligned/capped `VM_INHERIT_COPY` (eliminating JSC `SIGTRAP`), raised `RLIMIT_NOFILE` to `16384` in `tools/run_display_owned_server.py`, and staged extra daemons (`.cache/evidence/metal/20261206-apps-audit-wave6_21-batch{1,2}-r2`, `12/17` crisp apps).
- **Wave 6.22 (`ca134f0d`):** Retried `KERN_ABORTED` in `native/workqueue.c`, allowed `EVFILT_VNODE` in `native/workloop.c`, allowed `0x10` token flag (`_SANDBOX_EXTENSION_NO_REPORT`), raised `XSIM_IOSURFACE_POOL_MAX_BYTES` to `1 GiB` in `native/display/iosurface_remote_server.c`, and updated `tools/audit_bundled_apps.py` (`.cache/evidence/metal/20261206-apps-audit-wave6_22b-batch{1,2}`, `16/17` opened, `0` `NO_MEMORY` errors).
- **Wave 6.23 (`04591bcf`):** Replaced libkqueue `linux/platform.c` and `linux/vnode.c` (`native/kqueue_linux_{platform,vnode}.c`) using raw `__linux_syscall` so `SpringBoard` activated `13` live inotify FDs (up from `0`), and added `--seed-sample-content` (`.cache/evidence/metal/20261206-apps-audit-wave6_23-batch{1,2}`).

## 2026-12-06 — Metal Step 6 Wave 6.19: External-Owner Turnstile Inheritance, Hardware Home Button & Continuous `.mp4` Video

- **Note on scope (`AGENTS.md` rule 4):** These changes deliver the continuous Step 6 diagnostic `.mp4` recording and workloop fix; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Workloop sync-IPC external-owner turnstile inheritance (`native/patches/darlingserver-step6-wave6_19.patch`, `native/workloop.c`, `--wave6-19` in `tools/build_step6_wave4_dserver.py`):**
  - Disassembly of all 3 `backboardd` `SIGILL` crashes seen during rapid `Back-to-Settings-swipe` input (`0x7ff802896504` `__dispatch_kevent_workloop_poke_drain+0x2c9`, `0x7ff802894091` `__dispatch_event_loop_poke+0x436`, `0x7ff8028a8ebf` `__dispatch_event_loop_ensure_ownership.cold.4+0x18`, all returning `ENOTSUP = 45` `"BUG IN LIBDISPATCH: Unexpected error from kevent"`) traced to `native/workloop.c`'s hardcoded `45` refusal on `NOTE_WL_DISCOVER_OWNER` while `sync_ipc_active > 0`.
  - Added `UPDATE_INHERITOR=9` in `native/patches/darlingserver-step6-wave6_19.patch` (`patch_sha256` `675b1114bd487b8813f12953aacfe1cff0310662cc47ca0c6b943974c0f18744`) and updated `native/workloop.c` (`sync_ipc_change`, `workloop_change` `DISCOVER_OWNER`/`END_OWNER`, and `deliver` `done:` unbind guard) so `kqwl_turnstile` follows XNU's `kqwl_owner ?: servicer` inheritance without spurious `ENOTSUP` (`tests/test_workloop_sync_ipc_refusal.py` + `tests/test_step6_wave4_dserver.py`).
  - Built isolated `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_19/darlingserver` (`c6d9d447111ea23c4e9dd3564bb29df11279dc3be63fbe5740d3da3dbf14ed21`) and frozen bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_19/b-fix` (`provider_snapshot_sha256` `3ae8930f818c4ce4e1295dd31a0e12acb8f6e80382fbcc224fa21f77f3fe8a2a`, `rpc_abi_verified: true`).
- **Hardware Home Button support (`display-host-kit-home-v1/host-kit`, `snapshot.json` SHA-256 `8457fca91994882c0cc2644ef89860eb86634f4b0c88ebd072158c071ad10fc2`):**
  - Added `XSIM_INPUT_BUTTON` (`3u`) / `XSIM_BUTTON_HOME` (`0u`) mapped from `Qt::Key_Home` across `native/display/{input_protocol.h,indigo_wire.h,indigo_input_bridge.c,viewer.cpp}` encoding `SimulatorHID` `MainScreenButtonsService` (`target = 51`, `eventSource = 0`, Consumer Page `0x0C` / Usage `0x40`) with C ABI test in `tests/test_record_step6_video.py`.
  - Built frozen host kit via `tools/build_display_home_kit.py` into `/mnt/DATA/xsim-linux-cache/display-host-kit-home-v1/host-kit` (`89` read-only files), wired `XSIM_DISPLAY_HOST_KIT` in `tools/run_display_host_services.py`, and integrated Home-to-Settings-tap -> General-tap -> `edge_swipe` -> `home_button` into `tools/run_metal_boot_trace.py` and `tools/record_step6_video.py` (defaulting to `/mnt/DATA/xsim-linux-cache/wave6_19-tree` and `/usr/share/vulkan/icd.d/nvidia_icd.json`).
- **Live NVIDIA Vulkan Runs (`wave6_19-tree`, `0` fatal signals, `0` `xsim_sync_ipc_refusal`):**
  - Cold seed `.cache/evidence/metal/20261206-step6-wave6_19-seed` (`208.730 s`, `passed: true`) + NVIDIA warm-cache `.cache/evidence/metal/20261206-step6-wave6_19-warm-cache` (`101.223 s`, `79` `IconsCache` files / `71` `.isdata`, `0` fatals).
  - **Final Continuous Video (`.cache/evidence/metal/20261206-step6-sub60s-video/ios26_5-boot-settings-general-back.mp4`, SHA-256 `710fd76c730da9c561476dab7c5d1422f14bc72d5bc05cef3f15266292404789`):** `h264`, `yuv420p`, `368x800`, `30/1 fps`, **`68.733 s`**, `486,835 bytes` (`trim_start 3.975 s`, `elapsed_seconds 80.825 s`, `IconsCache 94` files, `indigo-input-bridge` `15/15` delivered including button seq `14`/`15`, `undelivered=0`, `back_to_settings: edge_swipe`, `back_to_home: home_button` `home_color_pixels=1,064,821`, `0` `XSIM_FATAL_SIGNAL` in `dserver.log`, `0` non-SIGKILL signals in `launchd.log`). Visual inspection of all 6 keyframes (`kf01`–`kf06`) confirmed crisp Apple logo, Home (`MercuryPoster`, `Calendar` widget, `8/8` Home + `2/2` Dock icons), Settings (`9/9` colored row icons), General (header gear + `8/8` rows), Back-to-Settings (`9/9` colored row icons), and Back-to-Home (settled `Sun 6` Calendar app icon, `MercuryPoster`, `Calendar` widget, Dock) with no X11 cursor or pillarboxes.

## 2026-12-06 — Metal Step 6 Wave 6.18: Fast x86-64 String Ops, Wait-Free Bitset kqueue Map, POSIX `/proc` I/O & `56.299 s` Sub-60s Boot

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Three hardware-profile-driven optimizations (`v1-o2-clients-wave6_18/b-o2` + `metal-dserver-step6-wave6_18/b-fix`):**
  - **Fix #1 — x86-64 fast string ops (`native/patches/darling-libplatform-fast-string.patch`, `--libplatform-patch` in `tools/build_v1_o2_clients.py`):** Replaced generic 4-byte `memset_pattern4`/`bzero` and byte/overlapping `memmove`/`memcmp` loops in `libsystem_platform.dylib` (`bzero.c`, `memset_pattern.c`, `memmove.c`, `memcmp.c`) with x86-64 `rep stosq`/`rep stosb`, unaligned SSE2 vector copies with tail preload and compiler barriers, and `tzcntq` mismatch compare (`libsystem_platform.dylib` `a63be8a8dbccd19ac012887cb50523f2c8e41d21697c919de1584b68677c396b` inside frozen `/mnt/DATA/xsim-linux-cache/v1-o2-clients-wave6_18/b-o2`, `provider_snapshot_sha256` `4d57604e8ccd0113ce13014f197a7d6f2b2a25228cba7af26afbcc0779075ce6`, verified via `llvm-objdump-19 --macho -d` and `14/14` tests in `tests/test_v1_o2_clients.py`).
  - **Fix #2 — wait-free 2-level bitset kqueue map (`native/kqueue_map_fast.c` in `tools/build_step6_wave3_bundle.py`):** Compiled `common_map.o` with `-iquote` against `/src/common` to replace linear `524,288`-slot scanning in `libxsim_kernel_base.dylib:_map_foreach` with a wait-free 2-level sticky bitset (`tzcntq` over 1 KiB L2, `libxsim_kernel_base.dylib` `c4a70ebac49354672b5c56055cc52895d423cad2f7a3bf8902bd0a7ceb36eeef`, verified by `18/18` tests in `tests/test_step6_wave3_bundle.py` including a 4-thread C stress test).
  - **Fix #3 — POSIX `/proc` readers (`native/patches/darlingserver-step6-wave6_18.patch`, `patch_sha256` `40110516717cbad56ca27374dc0f2d33d4748da42c67faf40e093fd4be3eec39`, `--wave6-18` in `tools/build_step6_wave4_dserver.py`):** Replaced C++ `std::ifstream`/`std::istringstream`/`std::filesystem` `/proc` I/O in `src/proc-short-bsd.cpp` with stack-buffered POSIX `open`/`read`/`opendir`/`openat` (`19/19` tests in `tests/test_step6_wave4_dserver.py`), built into `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_18/darlingserver` (`a154ec22115c8338fca93eb7a416402ca92fa11bf184e22fccef69284ece75c0`) and `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_18/b-fix` (`provider_snapshot_sha256` `ccc4324ffed81a5fb3ac6e339eb319f3775db201774b5aba1ac72ae52205fc7b`).
- **Focused Component Probe — Probe 6h-w618 (`.cache/evidence/metal/20261206-step6-wave6_18-probes/probe-6h-w618-dserver.json`):** `catalog_bulk_probe_sim` passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`, `echild=True`, `records=47`, `errors=0`): `nocache` `wall=0.930 s` (`owned=17.489 s`), `cache_cold` `wall=0.419 s` (`owned=17.003 s`), `cache_warm` `wall=0.411 s` (`owned=16.956 s`).
- **Live NVIDIA Vulkan Verification (`wave6_18-tree`, `0` fatal signals):**
  - `m10-seed` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10-seed`): `226.719 s`, `25` `.isdata` files archived in `icons-cache`, `505` files in `poster-store`.
  - `m10` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10`, `--reuse-tree --adaptive-general --profile-boot`): `60.301 s` (`59.124 s` passive, `56.893 s` interactive, Settings tap `+43.360 s`, General tap `+53.656 s`), `darlingserver` `44.31 s` CPU, `650,000` RPCs (`363,740` `mach_msg_overwrite`), `home_color_pixels: 1646703`, `0` fatal signals.
  - `m10-warm2` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10-warm2`): `58.615 s` (`57.556 s` passive, `55.637 s` interactive, Settings tap `+42.538 s`, General tap `+52.504 s`), `home_color_pixels: 1670772`, `52` `icons-cache` `.isdata` files, `0` fatal signals.
  - `m10-warm-cache` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10-warm-cache`, `--general-wait 35`): `83.827 s`, populated `com.apple.IconsCache` to `93` archived `.isdata` files, `0` fatal signals.
  - `m10-warm3` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10-warm3`): **`56.299 s`** (`55.158 s` passive, `53.553 s` interactive, Settings tap `+39.815 s`, General tap `+50.770 s`, General frames `+50.842 s`..`+53.426 s`), `home_color_pixels: 1646604`, `93` `icons-cache` `.isdata` files, `0` fatal signals in `launchd.log`/`dserver.log`, full Home (`MercuryPoster`, `Calendar` widget, Dock), 9/9 colored Settings icons, and General header gear + 8/8 General rows verified visually.
- **Evaluated and rejected `--stage-maps-services` (`m10-maps-r1`):** On `wave6_18-maps-tree` (`.cache/evidence/metal/20261206-step6-wave6_18-nvidia-m10-maps-r1`), staging `geod`/`locationd`/`navd`/`sleepd` cut failed XPC lookups by `97.0%` (`17,646` in `m10-warm2` -> `525`) and `darlingserver` CPU by `40.4%` (`44.31 s` -> `26.39 s`), but elapsed time rose to `70.397 s`, Maps widget remained pale-green without tiles, Home wallpaper stayed black (`home_color_pixels: 69978`), and `launchd.log` recorded `1` `SpringBoard[96]` `SIGSEGV` (`ran for 0ms`). Parked in favor of the clean `wave6_18-tree` baseline.

## 2026-12-05 — Metal Step 6 Wave 6.17 & 6.17b: Filesystem Identity Cache, Harness Trims & Hardware Perf Audit

- **Filesystem identity caching (`native/filesystem_identity.c` + `tools/build_step6_wave3_bundle.py`, `b-fix` `066ef5e14936e9cc9a39f27afce81edddea7eb75a4e0b379fb84fab665b88e3c`):** Added 64-entry `#ifdef XSIM_FILESYSTEM_IDENTITY_CACHE` `STATX_MNT_ID_UNIQUE` + `fstatfs` cache, reducing `dserver_callnum_filesystem_identity` calls by `94.5%` (`60,984` in `m8` -> `3,375` in `m9`, `3,122` in `perf-run`).
- **Harness & profiler additions:** `tools/run_metal_boot_trace.py` switched Xvfb screenshot capture to `import -window`, added `(0.40, 0.62)` Home and `(0.25, 0.60)` General OCR crops plus concurrent artifact archival; `tools/profile_boot_perf.py` (`tests/test_profile_boot_perf.py`) added hardware `perf` callchain profiling.
- **Live runs on `wave6_17-tree` (`0` fatal signals):** `m9-seed=343.493 s`, `m9=72.323 s` (`68.994 s` interactive), `m9-warm2=70.685 s` (`62.312 s` interactive), `perf-run=64.548 s` (`.cache/evidence/metal/20261205-step6-wave6_17-perf-run/perf-hotspots.txt`), pinpointing the Wave 6.18 hotspots: `libsystem_platform.dylib` (`28.7%` of `SpringBoard`, `24.3%` of `chronod`, `16.8%` of `launchd_sim`), `libxsim_kernel_base.dylib:_event` (`34.7%` of `launchd_sim`, `12.3%` of `chronod`, `9.3%` of `SpringBoard`), and `darlingserver` `/proc` C++ stream parsing.

## 2026-12-05 — Metal Step 6 Wave 6.16: `Kprintf` Debug Gate, Inline Non-Blocking RPCs & `65.81 s` Warm Boot

- **Server & harness refinements:** `native/patches/darlingserver-step6-wave6_16.patch` (`Kprintf` debug gate + 12 additional `isInlineSafeCall()` cases in `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_16/darlingserver` `dd0c3cba1ec82651eb6e97490018218bc8867828d026e8447bcd2e9b7372f587` and `b-fix` `8d212b28647e2d1ebf1872fac9e670f07f059796dda10f8aedc96f061afe45b9`), plus measurement and harness refinements in `tools/measure_display_mapdb.py`, `tools/measure_display_render_present.py`, and `tools/run_metal_boot_trace.py`.
- **Live runs on `wave6_16-tree` (`0` fatal signals):** `m8-seed=243.478 s`, `m8=65.809 s` (`61.094 s` interactive, `home_color_pixels: 1637985`), `m8-warm2=66.582 s` (`63.191 s` interactive, `home_color_pixels: 1646703`).

## 2026-12-05 — Metal Step 6 Wave 6.15: Inline Non-Blocking RPCs, Inline Message Control/Log Paths, Batching, Harness Optimizations & `64.877 s` Full-Visual Warm Boot

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.15 server and harness optimizations (`metal-dserver-step6-wave6_15/b-fix`):**
  - **Track 1 (`darlingserver` Wave 6.15 patch `native/patches/darlingserver-step6-wave6_15.patch`, SHA-256 `7bf772eb8dd495b88d5d7d92a4dcb83de6a2c9dd079056b395fd642955b13fee`):** Added `--wave6-15` and `--container` (`_resolve_container_loader_sha256`) to `tools/build_step6_wave4_dserver.py` (source `/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_15` from `.../server-step6-wave6_14`), modifying `src/call.cpp` (inline `Call::FilesystemIdentity` reply path in `Call::callFromMessage` via `xsimTranslateFilesystemErrno`, plus `descriptorCount()`), `internal-include/darlingserver/{message.hpp,saved_reply_ring.hpp}` and `src/message.cpp` (`_inlineControl[64]` inline control buffer, `MessageQueue::drainTo()`, omit `msg_control` in `sendMany()` when `descriptorCount() == 0`), `internal-include/darlingserver/logging.hpp` and `src/logging.cpp` (`std::atomic<int> _cachedMinLevel` + inline `Stream` methods), `internal-include/darlingserver/workers.hpp` and `src/server.cpp` (`WorkQueue::pushMany()` and 16-item worker batching, fail-closed throw in `dtape_hook_current_thread_syscall_return`), and `internal-include/darlingserver/thread.hpp` and `src/thread.cpp` (non-blocking inline execution in `Thread::doWork()` for 23 safe RPCs via `isInlineSafeCall()`, fail-closed suspend guard, and removing `[[noreturn]]` on `Thread::syscallReturn`). Built `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_15/darlingserver` (`c49cb079061ef3193d1d434c85dd38ae5446c86935344f9a0debed062a9a2f6a`, `124` compile units via `host-clang-18` in `15.24 s`, `all_duct_tape_o2: true`, `rpc_callnums` `0x58530001..0x5853000a`, `nm -u` clean outside GLIBC/CXXABI/GCC) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_15/b-fix` (`provider_snapshot_sha256` `c8879271e786d206e4f373cc7cd8572f498a1603985e3a1ddccd94677d9333b1`, `controller_from_repo: true`, `rpc_abi_verified: true`).
  - **Track 2 (Harness OCR, shutdown, and caching optimizations in `tools/run_metal_boot_trace.py`, `tools/run_display_host_services.py`, `tools/measure_display_mapdb.py`, `tools/run_display_owned_server.py`):** Removed `iconservicesagent` `SIGKILL` from `_quiesce_and_stop_iconservicesagent()` and skipped quiesce on `--reuse-tree`, combined `count_home_icon_color_pixels` + `is_home_frame_faded_in` into single-decode `_inspect_home_frame()`, combined `xdotool mousemove+mousedown` with `0.06 s` click hold, parallelized `_capture_runtime_caches()`, tightened poll intervals (`0.05 s` manifest, `0.02 s` startup/observer/teardown), fixed `csv.DictReader(..., delimiter="\t", quoting=csv.QUOTE_NONE)` in `_ocr_tsv_rows()` after an unescaped `"` token in `m7-warm2` swallowed downstream TSV rows including `Settings`, and enabled `XSIM_FAST_SHUTDOWN=1` under `--metal-fast` (concurrent observer spawn before `Services.start()`, skipping redundant `managed-job-list` and `launchctl-context remove`).
- **Focused Component Probe — Probe 6h-w615 (`.cache/evidence/metal/20261205-step6-wave6_15-probes/probe-6h-w615-dserver.json`):** `catalog_bulk_probe_sim` passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`): `nocache` `wall=2.357 s` (`owned=19.077 s`), `cache_cold` `wall=0.538 s` (`owned=17.056 s`), `cache_warm` `wall=0.412 s` (`owned=17.041 s`).
- **Verified NVIDIA Vulkan live runs (`xsim-clean-metal-step2`, fresh `/mnt/DATA/xsim-linux-cache/wave6_15-tree`, `--step2-build /mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_10`, `--dyld-shared-cache-dir /mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp`, `--metal-fast --quiet-os-log --no-dumps --profile-boot --tap-settings`):**
  - **Seed Boot `m7-seed` (`.cache/evidence/metal/20261205-step6-wave6_15-nvidia-m7-seed/run-meta.json`, `--wait-home-visuals 45 --pre-tap-wait 12 --general-wait 35`):** `251.016 s` total (`passive_progress=238.051 s`, `isj_diff=241.026 s`; phases `3.564 s`, `190.472 s`, `11.186 s`, `41.716 s`), `passed: true`, `0` fatals across `2,844` `dserver.log` lines, `51` peers, `384` submits (`bad_vk=[]`), `1,750,000` calls, `IconsCache` `45` files (`37` `.isdata`, `19` `30324B` `dim0_3`, `tint-color-registry.map` present), `home_color_pixels=1,740,966`.
  - **Warm Visual Boot `m7` (`.cache/evidence/metal/20261205-step6-wave6_15-nvidia-m7/run-meta.json`, `--reuse-tree --adaptive-general --pre-tap-wait 0.25`):** **`66.463 s` total** (`passive_progress=55.811 s`, `isj_diff=58.720 s`, phases sum `65.276 s`: `4.316 s` `0->launchd_sim`, `34.837 s` `launchd_sim->Home ready`, `15.272 s` `Settings tap->Settings ready`, `10.851 s` `General tap->General ready`), `passed: true`, `0` fatals across `86` `dserver.log` lines, `48` peers, `250` submits (`bad_vk=[]`), `575,000` calls, `53` `.isdata` (`20` `dim0_3`, `tint-color-registry.map` present), `home_color_pixels=1,637,988`, full Home + 9/9 colored Settings + General icons verified in PNGs.
  - **First Confirmation Diagnostic `m7-warm2` (`.cache/evidence/metal/20261205-step6-wave6_15-nvidia-m7-warm2/run-meta.json`):** Hit `failed_home_timeout` (`486.384 s`, `0` fatals across `81` `dserver.log` lines, `81` `.isdata` / `20` `dim0_3`, `home_color_pixels=1,646,703`) after frame 8's TSV `" ` token swallowed `"Settings"` under default `csv.DictReader` quoting; fixed by `quoting=csv.QUOTE_NONE`.
  - **Clean Warm Visual Confirmation `m7-warm2-r2` (`.cache/evidence/metal/20261205-step6-wave6_15-nvidia-m7-warm2-r2/run-meta.json`, `--reuse-tree --adaptive-general --pre-tap-wait 0.25`):** **`64.877 s` total** (`passive_progress=54.104 s`, `isj_diff=57.137 s`, phases sum `63.344 s`: `3.812 s` `0->launchd_sim`, `34.439 s` `launchd_sim->Home ready`, `13.881 s` `Settings tap->Settings ready`, `11.212 s` `General tap->General ready`; only `1.533 s` outside phases), `passed: true`, `0` fatals across `82` `dserver.log` lines, `48` peers, `157` submits (`bad_vk=[]`), `550,000` calls (`mach_msg_overwrite` `221,728`, `mach_port_deallocate` `61,630`, `filesystem_identity` `58,330`), `81` `.isdata` (`20` `dim0_3`, `tint-color-registry.map` present), `home_color_pixels=1,646,606`. Visual inspection (`input-before-Settings.png`, `input-before-General.png`, `frames/000037-36-last.png`) confirmed live MercuryPoster wallpaper, live Calendar widget, full Home icons, 9/9 colored Settings root icons, and all 8 visible General icons rendered (`General`, `About`, `Screen Capture`, `AutoFill & Passwords`, blue `Dictionary`, `Fonts`, `Keyboard`, blue `Language & Region`).

## 2026-12-05 — Metal Step 6 Wave 6.14: Lockless/Pooled Dispatch & Workloop Optimizations (`64.5–72.5 s`)

- **Wave 6.14 implementation (`native/patches/darlingserver-step6-wave6_14.patch`, `601` lines, SHA-256 `f6ed5b7d7997823c0db241531278cc95ead5d93a3c85fbdd05110b98e8543d89`, `native/workloop.c`, `tools/{build_step6_wave4_dserver,capture_display_frames,run_display_keepserving,run_display_owned_server,run_metal_boot_trace}.py`):** Froze `metal-dserver-step6-wave6_14/darlingserver` (`207b4c5f38dfaf052eccc0cb5c0818a9bf42170d099a0bd7b5b74a2af0d561c9`) and `metal-dserver-step6-wave6_14/b-fix` (`ab54013cca7ca3712f343283bf70796e36481612037bd0473c9546c451ecdc08`).
- **Focused Component Probe — Probe 6h-w614 (`.cache/evidence/metal/20261205-step6-wave6_14-probes/probe-6h-w614-dserver.json`):** Passed all 3 modes (`nocache` `wall=0.922 s` / `owned=17.477 s`, `cache_cold` `wall=0.410 s` / `owned=16.967 s`, `cache_warm` `wall=0.539 s` / `owned=17.109 s`).
- **Verified NVIDIA Vulkan runs (`/mnt/DATA/xsim-linux-cache/wave6_14-tree`):** `m6-seed` `.cache/evidence/metal/20261205-step6-wave6_14-nvidia-m6-seed/run-meta.json` (`138.172 s`, `passed: true`, `0` fatals across `793` `dserver.log` lines, `bad_vk: 0`, `33` `.isdata`, `4` `dim0_3`), `m6` `.cache/evidence/metal/20261205-step6-wave6_14-nvidia-m6/run-meta.json` (`64.527 s`, `passed: true`, `0` fatals across `81` lines, `bad_vk: 0`, `40` `.isdata`, `4` `dim0_3`), and `m6-warm2` `.cache/evidence/metal/20261205-step6-wave6_14-nvidia-m6-warm2/run-meta.json` (`72.452 s`, `passed: true`, `0` fatals across `84` lines, `bad_vk: 0`, `48` `.isdata`, `5` `dim0_3`, `43.28 s` `darlingserver` CPU). Only `StandBy` (`1/9`) Settings icons rendered in `m6`/`m6-warm2` because `m6-seed` populated only `4` `dim0_3` entries and `_quiesce_and_stop_iconservicesagent` `SIGKILL`ed `iconservicesagent` before teardown (both resolved in Wave 6.15).

## 2026-12-05 — Metal Step 6 Wave 6.13: Custom x86_64 Fibers, Direct `sendmsg`, Page-Bounded `pin()`, Adaptive Frame-Change Capture & `72–74 s` Warm Boot

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.13 server, client adapter, and harness optimizations (`metal-dserver-step6-wave6_13/b-fix`):**
  - **Track 1 (`darlingserver` Wave 6.13 patch `native/patches/darlingserver-step6-wave6_13.patch`, SHA-256 `2cc207cfb8da5f5a50f7ce14ab66f815b17ca9318f96132799b46335ba66337e`):** Added `--wave6-13` to `tools/build_step6_wave4_dserver.py` (source `/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_13` from `.../server-step6-wave6_12` HEAD `103fc443d2189d54784339af08c7236995b55e74`), modifying `internal-include/darlingserver/{thread,registry,message}.hpp` and `src/{thread,stack-pool,message,server}.cpp` to replace glibc `getcontext`/`setcontext`/`makecontext` with `xsim_fiber_save`/`xsim_fiber_jump`/`xsim_fiber_make` + noinline TLS reload helpers (`xsimCurrentThreadVar`, `xsimBackToThreadTopContext`), expand lazy `StackPool` (`IDLE_THREAD_STACK_COUNT=1024`, prealloc `16`), add `std::shared_lock` lookup fast-path to `Registry::registerIfAbsent`, and add direct `sendmsg(..., MSG_DONTWAIT | MSG_NOSIGNAL)` fast-path (`MessageQueue::trySendDirect`) plus `kBatchSize = 64`. Built `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_13/darlingserver` (`618119b7079c6e8d582f78e2d5e6d2fa9401c6468252de68c28b0fca848a1878`, `46` compile units via `host-clang-18` in `46.25 s`, `--startup-loader-sha256 5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`, `rpc_callnums` `0x58530001..0x5853000a`, zero `getcontext`/`setcontext`/`makecontext` undefined imports in `nm -u`).
  - **Track 2 (Client filesystem fast paths in `native/filesystem_private_dispatch.c` & `native/filesystem.c`):** Replaced `pin()`'s 1-byte `copy()` loop with page-bounded `copy()` (preserving `-14`/`-63`/`-2` semantics) and extracted `accessx_probe()` so `accessx_check()` short-circuits in-process when `same` holds instead of `fork()`+`wait4()`. Rebuilt adapters (`libxsim_kernel.dylib` `14c81b4e02bd3f82a286533eb52a71918e88d42b5259afce86abd8628695773d`, `libxsim_kernel_sim.dylib` `321d969d5e4060db58d4bcec301529a1518ff3e7856006c152af773676a6edd3`, `libxsim_kernel_base.dylib` `fe279ae45fd445ea95aa58d1b13f36877d37328371f41f01ffb63ced4b556d0a`, `libxsim_kernel_base_sim.dylib` `4125a7d515cb512a38748d0a5fa4eb14ed947863a4968752f23118fbc2b5a9d2`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_13/b-fix` (`provider_snapshot_sha256` `1e1cc88b176ef0bc6ddbf8c7695e3069d5f304bbe139de0cfab4e88665acf23b`, `dserver_build_receipt_sha256` `34f04be46cc69eea981e18ebd04fc94ec9b1ad20dea215435d843a36bcde8dea`, `controller_from_repo: true`, `rpc_abi_verified: true`).
  - **Track 3 (Adaptive capture & harness polling in `tools/capture_display_frames.py`, `tools/measure_display_mapdb.py`, `tools/run_metal_boot_trace.py`):** Added `_should_capture_frame_change()` (`0.25 s` debounce) + `XSIM_CAPTURE_ON_FRAME_CHANGE=1` capture in `capture_display_frames.py` (enabled by `--tap-settings --metal-fast`), updated `_unload_parent_with_server_watch()` (`poll_interval=0.1` default, `proc.poll()` at `<= 0.05 s`, throttled `server_alive_for_cleanup()`), added `_quiesce_and_stop_iconservicesagent()` in `_before_finish` under `--metal-fast`, and tightened UI OCR crops (`crop_y_frac=(0.28, 0.88)` Settings, `(0.25, 0.85)` About), trigger intervals (`0.75 s` Settings, `0.5 s` adaptive General, `1.0 s` `about_found_at`), and manifest polling (`0.05 s`).
- **Focused Component Probe — Probe 6g (`.cache/evidence/metal/20261205-step6-wave6_13-probes/probe-6g-w613-dserver.json`):** `catalog_bulk_probe_sim` passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`, `records=47, errors=0, batches=1, status=0, eof=true`): `nocache` `wall=0.932 s` (`owned=17.539 s`, vs `4.151 s` in Wave 6.12 Probe 6f), `cache_cold` `wall=0.537 s` (`owned=17.079 s`), `cache_warm` `wall=0.537 s` (`owned=17.093 s`).
- **Verified NVIDIA Vulkan live runs (`xsim-clean-metal-step2`, fresh `/mnt/DATA/xsim-linux-cache/wave6_13-tree`, `--step2-build /mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_10`, `--dyld-shared-cache-dir /mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp`, `OS_ACTIVITY_MODE=off`, `--no-dumps --profile-boot`):**
  - **Fresh Seed Boot `m5-seed` (`.cache/evidence/metal/20261205-step6-wave6_13-nvidia-m5-seed/run-meta.json`, `--seed-lsd-store ...m2/lsd-store --seed-poster-store ...m4-warm3/poster-store --wait-home-visuals 45 --pre-tap-wait 12 --general-wait 20`):** `140.833 s` total (`first_frame` `+9.80 s`, `first_nonblack` `+39.13 s` vs `44.73 s` in `m4-seed`, `home_frame` `+72.04 s`, Settings tap `+99.262 s`, General tap `+112.113 s`, interactive passed `+132.685 s`, `Userspace teardown took: 893 ms`), `exec_error: null`, `passed: true`, `51` peers, `549/551` Vulkan submits OK (`0` `vulkan_rc != 0`), `darlingserver` `121.06 s` (`utime=67.07 s, stime=53.97 s`, `syscr=4,753,921`, `rchar=1,568,974,193`), `SpringBoard` `58.03 s`, `launchd_sim` `67.78 s`, `Spotlight` `29.27 s`, `chronod` `20.05 s`, `Preferences` `17.18 s`, `1,425,000` RPCs (`mach_msg_overwrite` `695,556`, `filesystem_identity` `134,850`), `IconsCache` `56` files (`49` copied), `poster_store` `580` files (`580` copied), `home_color_pixels=108,117` (`1,647,560` after wallpaper faded in at `+89.53 s`), live MercuryPoster wallpaper & Calendar widget confirmed (`input-before-Settings.png`); `0` leaked container samplers and `0` `0x98835`/`XSIM_DSERVER_FATAL`/`SIGABRT`/`SIGSEGV`/`exit(78)` (`launchd.log` recorded `2` intermittent `runningboardd` `SIGILL` exits at `0x7ff802896504` before respawn).
  - **Clean Warm Visual Boot `m5` & Confirmation `m5-warm2` (`.cache/evidence/metal/20261205-step6-wave6_13-nvidia-m5/run-meta.json`, `...-m5-warm2/run-meta.json`, `--reuse-tree --adaptive-general --pre-tap-wait 0.25`):** **`72.354 s` total** (`m5`) and **`73.724 s`** (`m5-warm2`), down `14.1–15.5 s` from Wave 6.12 `m4-warm3` (`87.870 s`), with `0` fatals/crashes (`0x98835`, `XSIM_DSERVER_FATAL`, `SIGABRT`, `SIGSEGV`, `SIGILL`, `exit(78)`) and `0` leaked container samplers:
    - `m5`: `passive_progress=60.475 s`, `first_frame` `+7.87 s`, `first_nonblack` `+40.83 s`, `home_frame` `+41.95 s`, Settings tap `+45.883 s`, `settings_frame` `+59.21 s`, General tap `+60.061 s`, interactive passed `+64.950 s`, `Userspace teardown took: 2414 ms`; `exec_error: null`, `passed: true`, `51` peers, `305/307` submits OK (`0` `vulkan_rc != 0`), `darlingserver` `49.83 s` (`utime=26.57 s, stime=23.22 s`, `syscr=1,089,214`, `rchar=764,705,907`), `SpringBoard` `43.57 s`, `launchd_sim` `40.78 s`, `Spotlight` `30.94 s`, `Preferences` `17.67 s`, `625,000` RPCs (`mach_msg_overwrite` `241,430`, `filesystem_identity` `64,872`), `5,465` failed lookups in `launchd.log`, `IconsCache` `72` files (`64` copied), `poster_store` `581` files, `home_color_pixels=1,604,456`.
    - `m5-warm2`: `passive_progress=63.114 s`, `first_frame` `+7.77 s`, `first_nonblack` `+40.49 s`, `home_frame` `+40.98 s`, Settings tap `+44.990 s`, `settings_frame` `+60.85 s`, General tap `+61.697 s`, interactive passed `+66.632 s`, `Userspace teardown took: 1292 ms`; `exec_error: null`, `passed: true`, `51` peers, `277/279` submits OK (`0` `vulkan_rc != 0`), `darlingserver` `51.61 s` (`utime=27.73 s, stime=23.83 s`, `syscr=1,159,051`, `rchar=778,145,076`), `SpringBoard` `42.61 s`, `launchd_sim` `41.58 s`, `Spotlight` `34.19 s`, `Preferences` `18.19 s`, `chronod` `17.17 s`, `650,000` RPCs (`mach_msg_overwrite` `248,278`, `filesystem_identity` `68,351`), `5,553` failed lookups in `launchd.log`, `IconsCache` `84` files (`76` copied), `poster_store` `582` files, `home_color_pixels=1,646,604`.
    - Visual inspection (`input-before-Settings.png`, `input-before-General.png`, `frames/000072-44-milestone.png` in `m5`, `frames/000071-42-milestone.png` in `m5-warm2`) confirmed live MercuryPoster gradient wallpaper, live Calendar widget, crisp Home icons, `9/9` full-color visible Settings root row icons, and all `8` visible General rows rendered including blue `Dictionary` (`About`, `Screen Capture`, `AutoFill & Passwords`, `Dictionary`, `Fonts`, `Keyboard`, `Language & Region`, `VPN & Device Management`).
- **Offline Verification:** Combined Wave 6.13 offline suite (`217` tests across `test_progress_notes.py`, `test_step6_wave4_dserver.py`, `test_step6_wave3_bundle.py`, `test_metal_sim_step2.py`, `test_capture_display_frames.py`, `test_display_mapdb_measurement.py`, `test_display_owned_server.py`, `test_filesystem_identity.py`, `test_fsgetpath_and_vol_caps.py`, `test_fullpath_extended.py`, `test_getattrlist_common.py`, `test_store_replace_getattrlist.py`, `test_access_extended.py`) passed `217/217` tests (`0` failures/errors/skips).

## 2026-12-05 — Metal Step 6 Wave 6.12: `OS_ACTIVITY_MODE=off`, `darlingserver` Epoll/Thread/Proc Fast Paths, `OwnedTree` Dedup & `74–88 s` NVIDIA Vulkan Warm Boot

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.12 server, profiler, and harness optimizations (`metal-dserver-step6-wave6_12/b-fix`):**
  - **Track 1 (`OS_ACTIVITY_MODE=off` eliminating `diagnosticd` CPU + `--profile-boot` RPC stats & leak fix in `tools/run_metal_boot_trace.py`):** Switched `--quiet-os-log` (`_set_activity_env` and `environment.json` in `_apply_activity_env_to_config_dir`) from `OS_ACTIVITY_MODE=disable` (which sets bit 8 in `libsystem_trace.dylib`, causing `_os_state_add_handler` to return `NULL` and triggering a `SpringBoard` `SIGSEGV` in `PaperBoardUI -[PBUIPosterWallpaperRemoteViewController _addStateCaptureHandlers]`) to `OS_ACTIVITY_MODE=off` (bit 10, disabling `os_log`/`os_signpost`/activity emission while preserving state handlers). Wired `<tree>/dserver-call-stats-path` -> `dserver-call-stats.json` archival under `--profile-boot`, and switched `_start_container_boot_profiler` / `_stop_container_boot_profiler` to `docker exec -i` + stdin-EOF polling so container `/proc` samplers exit cleanly instead of leaking across runs.
  - **Track 2 (`darlingserver` Wave 6.12 patch `native/patches/darlingserver-step6-wave6_12.patch`, `472` lines, SHA-256 `d2d69272cb1943327643c23c7e6f40dde02c830076bfd3ad10a9eaeff0631e0c`):** Added `--wave6-12` to `tools/build_step6_wave4_dserver.py`, modifying `src/thread.cpp` (hoisted `threadRegistry()`, skipped already-registered TIDs before opening `/proc/<pid>/task/*/status`, early loop breaks), `internal-include/darlingserver/server.hpp` + `src/server.cpp` + `src/message.cpp` (dropped `EPOLLONESHOT` on level-triggered `_wakeupFD`, tracked `_wakeupArmed`/`_wakeupFired`, and triggered `_messageArrivalNotificationCallback` only on empty->nonempty queue transitions), `src/process.cpp` (replaced `std::regex_search` on `/proc/<pid>/maps` with allocation-free `parseMapsLine`), and `src/call.cpp` (env-gated atomic `XSIM_DSERVER_CALL_STATS` RPC histogram flushed at `1000`, `5000`, every `25000` calls, and `std::atexit`). Built `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_12/darlingserver` (`798c13a0c2488c5220ffb3aed2f98915d28b770291b32c3e71051ad5c4409e84`, pinned with `--startup-loader-sha256 5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`, `rpc_callnums` `0x58530001..0x5853000a`) and froze `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_12/b-fix` (`provider/snapshot.json` `ac70c11000f3bbc84b6fbf969f99151c756aeda58889255d248638228b9a3b98`, `controller_from_repo: true`).
  - **Track 3 (`OwnedTree` polling/write dedup in `tools/run_display_owned_server.py`):** Added `idle_scan_interval=1.0`, payload deduplication in `OwnedTree.save()`, `_scan_if_due()` (forcing a scan on child exit before `os.waitpid`), single `startup-completed` marker write, and `XSIM_DSERVER_CALL_STATS` propagation from `dserver-call-stats-path`.
- **Focused Component Probe — Probe 6f (`.cache/evidence/metal/20261205-step6-wave6_12-probes/probe-6f-w612-dserver.json`):** `catalog_bulk_probe_sim` passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`, `records=47, errors=0, batches=1, status=0, eof=true`): `nocache` `wall=4.151 s` (`owned=20.802 s`), `cache_cold` `wall=0.425 s` (`owned=16.998 s`), `cache_warm` `wall=0.414 s` (`owned=16.97 s`).
- **Verified NVIDIA Vulkan live runs (`xsim-clean-metal-step2`, fresh `/mnt/DATA/xsim-linux-cache/wave6_12-tree`, `--step2-build /mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_10`, `--dyld-shared-cache-dir /mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp`, `OS_ACTIVITY_MODE=off`, `--no-dumps --profile-boot`):**
  - **Fresh Seed Boot `m4-seed` (`.cache/evidence/metal/20261205-step6-wave6_12-nvidia-m4-seed/run-meta.json`, `--seed-lsd-store ...m2/lsd-store --wait-home-visuals 45`):** `126.868 s` total (`passive_progress=113.462 s`, Settings tap `+92.528 s`, General tap `+111.781 s`, interactive passed `+117.403 s`, `Userspace teardown took: 4246 ms`; vs `m3b-seed` `189.220 s`), `exec_error: null`, `passed: true`, `0` fatals/crashes, `48` peers, `329/329` submits OK (`0` `vulkan_rc != 0`), `darlingserver` `105.95 s`, `diagnosticd` `0.00 s`, `owned_server` `5.11 s`, `1,100,000` RPCs (`mach_msg_overwrite` `523,441`, `filesystem_identity` `87,677`), `home_color_pixels=108,117`, `6` `.isdata` (`13` files), `170` `poster_store` files.
  - **Warm Fast Boot `m4` & Confirmation `m4-warm2` (`.cache/evidence/metal/20261205-step6-wave6_12-nvidia-m4/run-meta.json`, `...-m4-warm2/run-meta.json`, `--adaptive-general --pre-tap-wait 0.25`):** **`74.426 s` total** in `m4` (`passive_progress=57.568 s`, Settings tap `+42.985 s`, General tap `+56.415 s`, interactive passed `+61.569 s`, `Userspace teardown took: 7588 ms`) and **`79.878 s`** in `m4-warm2` (`passive_progress=60.968 s`, passed `+65.885 s`, `Userspace teardown took: 7682 ms`), vs `m3b-warm2` `128.301 s` (`-42%`); `exec_error: null`, `passed: true`, `0` fatals/crashes, `45`/`48` peers, `137/139` and `194/196` submits `status=4 error=0`, `darlingserver` `50.91 s`/`51.92 s` (vs `117.10 s`), `diagnosticd` `0.00 s` (vs `58.69 s`), `owned_server` `3.01 s`/`3.31 s` (vs `32.28 s`), `600,000` RPCs (`mach_msg_overwrite` `238,365`/`221,186`, `filesystem_identity` `65,080`/`66,168`, `mach_port_deallocate` `56,882`/`61,177`). Both runs predated the stdin-EOF sampler cleanup fix (7 accumulated `python3` samplers ran in the container) and tapped before background wallpaper/`IconsCache` warming completed.
  - **Visual-Warm Dwell Boot `m4-visuals` (`.cache/evidence/metal/20261205-step6-wave6_12-nvidia-m4-visuals/run-meta.json`, `--wait-home-visuals 45 --pre-tap-wait 12 --general-wait 20`):** `103.030 s` total (`passive_progress=89.340 s`, Settings tap `+61.203 s`, General tap `+73.314 s`, interactive passed `+93.893 s`, `Userspace teardown took: 4061 ms`), `exec_error: null`, `passed: true`, `0` fatals/crashes, zero leaked container samplers, `51` peers, `261/265` submits OK (`0` `vulkan_rc != 0`), `darlingserver` `84.88 s`, `diagnosticd` `0.00 s`, `owned_server` `3.83 s`, `950,000` RPCs (`mach_msg_overwrite` `434,814`, `filesystem_identity` `91,430`), `home_color_pixels=1,697,948` (`wallpaper_ready=True, wallpaper_mean_lum=145.71, calendar_ready=True`), `579` `poster_store` files, `IconsCache` `8 -> 33` `.isdata` (`41` files).
  - **Clean Warm Visual Confirmation `m4-warm3` (`.cache/evidence/metal/20261205-step6-wave6_12-nvidia-m4-warm3/run-meta.json`, `--adaptive-general --pre-tap-wait 0.25` after `m4-visuals`, zero leaked samplers):** **`87.870 s` total** (`passive_progress=70.537 s`, Settings tap `+51.264 s`, General tap `+67.351 s`, interactive passed `+74.560 s`, `Userspace teardown took: 6102 ms`; phases `4.326 s` `0->launchd_sim`, `46.939 s` `launchd_sim->Home ready`, `16.086 s` `Settings tap->Settings ready`, `17.326 s` `General tap->General ready`), `exec_error: null`, `passed: true`, `0` fatals/crashes, `51` peers (`61` `xpcproxy_sim` spawns), `262/264` submits `status=4 error=0` (`0` `vulkan_rc != 0`), `darlingserver` `61.06 s` (`rchar=766,991,948`, `syscr=1,938,658`), `SpringBoard` `44.45 s`, `launchd_sim` `43.58 s`, `Spotlight` `35.18 s`, `Preferences` `18.28 s`, `chronod` `15.69 s`, `diagnosticd` `0.00 s`, `owned_server` `3.47 s`, `675,000` RPCs (`mach_msg_overwrite` `260,269`, `filesystem_identity` `69,084`, `mach_port_deallocate` `64,412`, `workloop_sync_ipc_backend` `49,684`), `580` `poster_store` files (`41` `IconsCache` files pre-run, `16` files / `8` `.isdata` retained post-teardown), `home_color_pixels=1,612,165`. Visual inspection confirmed live iOS 26 MercuryPoster blue/teal wallpaper, live Calendar widget, 6 colored Home icons (`Calendar`, `Photos`, `Reminders`, `News`, `Maps`, `Messages`) in `input-before-Settings.png`, all 9 visible Settings root row icons in full color in `input-before-General.png`, and `General` header + 7/8 visible General row icons rendered (`Dictionary` grey) in `frames/000063-35-last.png`.
- **Offline Verification:** Targeted suite (`tests/test_progress_notes.py`, `tests/test_metal_sim_step2.py`, `tests/test_display_owned_server.py`, `tests/test_step6_wave4_dserver.py`, `tests/test_step6_wave3_bundle.py`, `tests/test_v1_o2_clients.py`) passed `132/132` tests in `18.537 s` (`PYTHONPATH=tests:. TMPDIR=/tmp`), including `test_container_boot_profiler_exits_on_stdin_eof` and `test_collect_phase2_evidence_archives_dserver_call_stats`.

## 2026-12-05 — Metal Step 6 Wave 6.11: Zero `dyld` `SIGABRT`s, `F_ADDFILESIGS_RETURN` RPC Cache, Shared-Cache `getattrlistbulk` Fix & Boot Profiler

- **Note on scope (`AGENTS.md` rule 4):** The probes and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.11 kernel, loader, server, and harness changes (`v1-o2-clients-wave6_11/b-o2`, `metal-dserver-step6-wave6_11/b-fix`):**
  - **Track 1 (`mldr` Mach-O stack `argv`/`envp` copy eliminating `dyld+0x98835` `SIGABRT`s):** Added `native/patches/mldr-copy-args-to-stack.patch` (reserving `arg_env_bytes` in `mldr.c:setup_space()` and copying `argv`/`envp` strings + pointers onto the `0x7fffffe00000` Mach-O stack in `stack.c`) and wired it into `DEFAULT_MLDR_PATCHES` and `_verify_mldr_source()` in `tools/build_v1_o2_clients.py`.
  - **Track 2 (Cached `F_ADDFILESIGS_RETURN` RPC `0x5853000AU` across `darlingserver` + `dyld`):** Added `native/patches/darlingserver-step6-wave6_11.patch` (`--wave6-11` in `tools/build_step6_wave4_dserver.py`, linking `native/codesign.c`) implementing a 256-entry mutex-guarded LRU `g_fileSigCache` for `cmd == 97` (`rc == 0`) hits and detached `std::thread` validation on misses / `cmd == 83`, paired with `native/patches/darling-libsystem-kernel-dyld-addfilesigs-rpc.patch` in `emulation/xsim/darling_fcntl.c` (`emulation_dyld`).
  - **Track 3 (`Bootstrap.Self` shared cache, fast trim, parallel services & `--profile-boot`):** Updated `tools/run_metal_boot_trace.py` (`_reconcile_dyld_shared_cache_in_config_dir` setting `DYLD_SHARED_CACHE_DIR` in both `Bootstrap.Self` and `Bootstrap.Child`, `trim_self_inserts`, parallel `metal-sim-server` start, cropped/white-mask-first OCR, and `--profile-boot` writing `boot-profile.jsonl` + `boot-profile-summary.json`), `tools/run_display_host_services.py` (`extra_service_tasks` parallel start), and `tools/measure_display_mapdb.py` (`0.05 s` unload poll).
  - **Track 4 (`bsd_syscall_table[461] = xsim_sys_getattrlistbulk` under shared cache):** `M3-diag-poster` (`diag-logs/diag-PosterBoard-619.stderr.log`) proved `PosterBoard[619]` failed every `contentsOfDirectoryAtURL:` call (`Collections`, `versions`, `GalleryCache`) with `NSPOSIXErrorDomain Code=45 "Operation not supported"` (`ENOTSUP`) because Apple's unmodified `RuntimeRoot` `libsystem_sim_kernel.dylib` defines `fstat`/`fstatat`/`getfsstat`/`lstat`/`stat` but re-exports `_getattrlistbulk` from host `libsystem_kernel.dylib` (`__bsd_syscall_table[461]`), which still pointed to Darling's `-ENOTSUP` stub. Added `native/patches/darling-libsystem-kernel-getattrlistbulk-xsim.patch` routing `[461]` to `xsim_sys_getattrlistbulk` under `#ifndef VARIANT_DYLD` (slot `461` verified at `0x6af28`).
  - **Rebuilt Wave 6.11 artifacts:** `v1-o2-clients-wave6_11/b-o2` (`provider/snapshot.json` `adafeedd3430f91bbfa84b7ac6901e3f761106e15040fece9c1afa1ffb7b7a27`, `libsystem_kernel.dylib` `979a0eb997b60a888affb17889fa79c5c6a81997ed19db63d062a9611ac01018`, `dyld` `5ca8f897b20db88eaf269db819b311e68b90fb9bbb3a7fb60e72096fc3da128b`, `mldr` `5369fb7fcf38b3b2ec462521a1d15e8757b40ec845b3c96e5228ccdd8a178099`, `87/87` source hooks verified); `metal-dserver-step6-wave6_11/darlingserver` (`15c815699451822ca78d25e4f8789771d06b562a3783f62127eb80904e3536fc`) and frozen bundle `metal-dserver-step6-wave6_11/b-fix` (`provider/snapshot.json` `c850a9d78605930cab8e0e2d4f9eb672a3d441d0f00d0cbc40dd72940a9d7e1f`, `controller_from_repo: true`).
- **Focused Component Probes (`.cache/evidence/metal/20261205-step6-wave6_11-probes/`):**
  - **Probe 6d-w611 (`probe-6d-w611.json`):** `10/10` `/bin/df` spawns with `DYLD_SHARED_CACHE_DIR` exited `0` (`0` `dyld+0x98835` `SIGABRT`s; spawn #1 `0.418 s`, spawns #2–#10 avg `0.2204 s`, `-47%`).
  - **Probe 6e (`probe-6e-getattrlistbulk-cache.json`):** `catalog_bulk_probe_sim` (`/mnt/DATA/xsim-linux-cache/wave6_11-probes/catalog_bulk_probe_sim`, SHA `f88fc2a58bd0e5549f284473f3755c4404a4f3fcb722000c4ab0d15921cca2fc`) passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`, `records=47, errors=0, eof=true`): `nocache` `3.502 s` (`owned=20.341 s`), `cache_cold` `0.542 s` (`owned=17.123 s`), `cache_warm` `0.546 s` (`owned=17.351 s`).
- **Verified NVIDIA Vulkan live runs (`xsim-clean-metal-step2`, prewarmed uncompressed `/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp`, fresh `/mnt/DATA/xsim-linux-cache/wave6_11b-tree`):**
  - **Pre-patch diagnostic baseline (`M3`, `M3-diag-poster` on `wave6_11-m3-tree`):** Confirmed `0` `dyld+0x98835` `SIGABRT`s (`85.74 s` / `106.52 s`), `3.8x` faster `xpcproxy_sim -> running`, `Settings -> General = 13.66 s` (`M3-warm-reseed`), and pinned `PosterBoard` `Code=45` `ENOTSUP`.
  - **Fresh Seed Boot `m3b-seed` (`.cache/evidence/metal/20261205-step6-wave6_11-nvidia-m3b-seed/run-meta.json`, `--seed-lsd-store` from `m2/lsd-store`, `--wait-home-visuals 45 --no-dumps`):** `189.220 s` total (`187.906 s` passive lifecycle, `175.296 s` passive progress, `+151.801 s` Settings tap, `+174.355 s` General tap, `1.314 s` post-lifecycle), `exec_error: null`, `interactive-settings.json` `passed: true`, `0` `0x98835`/`SIGABRT`/`SIGSEGV`/`SIGILL`/`XSIM_DSERVER_FATAL`/`exit(78)`, `51` peers, `251/253` submits `vulkan_rc=0 status=4 error=0`, `73` `MercuryPoster` lines, `home_color_pixels: 1,708,264`, `SBLockPoster` persisted cleanly (`426` poster-store files, `19` `.isdata`); live MercuryPoster wallpaper and Calendar widget confirmed (`input-before-Settings.png`).
  - **Warm Boot `m3b` (`.cache/evidence/metal/20261205-step6-wave6_11-nvidia-m3b/run-meta.json`, `--reuse-tree --no-dumps --profile-boot`):** `147.646 s` total (`145.758 s` passive lifecycle, `133.603 s` passive progress, `+93.401 s` Settings tap, `+133.853 s` General tap, `1.887 s` post-lifecycle; phases `4.297 s` `0->launchd_sim`, `89.094 s` `launchd_sim->Home ready`, `40.378 s` `Settings tap->Settings ready`, `11.989 s` `General tap->General ready`), `exec_error: null`, `passed: true`, `0` `0x98835`/`SIGABRT`/`SIGSEGV`/`SIGILL`/`XSIM_DSERVER_FATAL`/`exit(78)`, `51` peers, `526/530` submits `vulkan_rc=0 status=4 error=0`, `78` spawns (`38` widget/extension), `36` `MercuryPoster` lines, `home_color_pixels: 1,651,840`, `576` poster-store files, `IconsCache` warmed `19 -> 66` `.isdata` (`74` files); top CPU: `darlingserver` `138.10 s`, `diagnosticd` `65.72 s`, `SpringBoard` `56.20 s`, `launchd_sim` `46.54 s`, `run_display_owned_server.py` `39.17 s`.
  - **Confirmation Warm Boot `m3b-warm2` (`.cache/evidence/metal/20261205-step6-wave6_11-nvidia-m3b-warm2/run-meta.json`, `--reuse-tree --no-dumps --profile-boot`):** **`128.301 s` total** (`126.423 s` passive lifecycle, `115.861 s` passive progress, `+89.652 s` Settings tap, `+116.749 s` General tap, `1.878 s` post-lifecycle; phases `4.051 s` `0->launchd_sim`, `85.585 s` `launchd_sim->Home ready`, `27.042 s` `Settings tap->Settings ready`, `9.746 s` `General tap->General ready`), `exec_error: null`, `passed: true`, `0` `0x98835`/`SIGABRT`/`SIGSEGV`/`SIGILL`/`XSIM_DSERVER_FATAL`/`exit(78)`, `48` peers, `230/234` submits `vulkan_rc=0 status=4 error=0`, `65` spawns, `36` `MercuryPoster` lines, `home_color_pixels: 1,651,824`, `576` poster-store files, `IconsCache` `66 -> 76` `.isdata` (`84` files). Visual inspection confirmed live MercuryPoster wallpaper, Calendar widget, 9/10 Home icons (`Safari` grid pending) in `input-before-Settings.png`, 8/9 visible Settings root icons filled (`Action Button` grey) in `input-before-General.png`, and General icons grey in `frames/000098-49-last.png` while `IconsCache` continues warming. Top CPU in `boot-profile-summary.json`: `darlingserver` `117.10 s` (`rchar=1351MB`, `syscr=5627652`), `diagnosticd` `58.69 s`, `SpringBoard` `52.91 s`, `launchd_sim` `40.56 s`, `run_display_owned_server.py` `32.28 s`.
  - **Offline Verification:** Targeted suite (`tests/test_progress_notes.py`, `tests/test_v1_o2_clients.py`, `tests/test_step6_wave4_dserver.py`, `tests/test_step6_wave3_bundle.py`, `tests/test_codesign_differential.py`, `tests/test_shared_cache_bridge_gates.py`, `tests/test_metal_sim_step2.py`, `tests/test_display_host_services.py`, `tests/test_dyld_sim_cache.py`, `tests/test_display_owned_server.py`) passed `158/158` tests in `20.219 s` (`PYTHONPATH=tests:. TMPDIR=/tmp`); `run_display_owned_server.py` and `run_metal_boot_trace.py` compile clean, and `.githooks/pre-commit` validates staged observers via `tools/check_observers.py --staged`.

## 2026-12-05 — Metal Step 6 Wave 6.10: Shared-Cache-Safe Display Bridges & `81.65 s` NVIDIA Vulkan Warm Boot

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.10 shared-cache bridge fixes & harness updates (`metal-step2-build-wave6_10`):**
  - **Shared-cache layout compatibility across all 3 failing bridge validators:**
    - `native/display/runtime_host_init.c`: added `segname_equals()` and exported `xsim_runtime_host_check_xpc_lookup_gate(const void *base, const unsigned char **lookup_out)` validating `libxpc.dylib` `LC_UUID` (`5c74d94fa65c39d3823c1f19b994db3d`), `__TEXT` and `__DATA_CONST` segments, 11B prefix + 17B suffix at `+0x161ca`, and signed RIP-relative `disp32` (`text_vmaddr + 0x161ca + 15 + disp32` inside `__DATA_CONST`), handling both standalone (`__TEXT.vmaddr = 0`, `disp32 = 0x2e29f`) and shared-cache (`split __TEXT/__DATA_CONST` at `0x7ff8...`) layouts; wired into `xsim_runtime_host_initialize()`.
    - `native/display/iosurface_host_compat.c`: updated `imageUUID()` to compute executable segment offsets relative to `__TEXT.vmaddr` and added the `0x36ca0` magic range check in `xsim_iosurface_host_check_xpc_image()`.
    - `native/display/metal_host_compat.c`: updated `image_uuid()` with the same `__TEXT.vmaddr`-relative executable segment check for `xsim_metal_host_check_xpc_image()` and `xsim_metal_host_check_driver_image()`.
  - **Build & runner updates (`tools/build_metal_sim_step2.py`, `tools/run_metal_boot_trace.py`):**
    - `tools/build_metal_sim_step2.py`: added `IOSURFACE_UUID`/`IOSURFACE_GATES` verification, added `__exit`, `_dlopen`, `_mach_port_get_refs` to `libSystem.tbd`, compiled/linked `XsimRuntimeHostInitSim.dylib` and `XsimIOSurfaceHostSim.dylib` alongside `XsimMetalHostSim.dylib`, and recorded them in `manifest.json`.
    - `tools/run_metal_boot_trace.py`: added `iosurface_host_dylib` override wiring in `patch_boot_config_for_metal()` / `run_boot_trace()`, and added `reconcile_reused_tree_providers()` in `prepare_reused_boot_tree()` so `--reuse-tree` validates and restores candidate container/overlay providers from `installed-report.json` + frozen `snapshot.json` when intervening probes changed container state.
  - **Built Wave 6.10 artifacts (`/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_10`):** `metal-sim-server` (`b57418ac3e53e1bd8655a685aebed93d80d116ab6fe38af89981c79803857216`), `XsimMetalHostSim.dylib` (`fe3cd8dc92914fd59873790de6fe2098df439094723f6385dc1e1ec3d09ce4d5`), `XsimRuntimeHostInitSim.dylib` (`3c9e3985b009be55caae4e4abef4639e3d81dd2c72e2895ce9a7feb9b91aa15f`), `XsimIOSurfaceHostSim.dylib` (`b5e568132b20f3d34a6db3e5684118d10dbada3a8ba64cc770eaee215d75c74a`), `XsimXPCShmemWire.dylib` (`70033dbb11563b20f2b87fe9dce01cd755faf38dcf2618946e587b238da2d6fc`), `metal-sim-probe-sim` (`aa736b872435c2b0fa22ed75806f30da802a0a61ad2a8d6f2da4a20133998373`), `XsimDiagStderrSim.dylib` (`22588eba1fb89db3e9bdc2d5d2a62483eb08369bdcdea612aa9a636edfb3fef1`), and `display-provider/snapshot.json` (`dd0601ae95bb6dddf01007ebe6493ee0b54d49058df9d6969f4f90c172d34115`).
- **Focused Component Probe — Probe 6d-bridge (`.cache/evidence/metal/20261205-step6-wave6_10-probes/probe6d-bridge-shared-cache.json`):**
  - Binary `/mnt/DATA/xsim-linux-cache/wave6_10-probes/probe_bridge_shared_cache_sim` (`7934104cd57e6f1e05bf35cf78e9d0a760307739eeff1bf9497a8d98f2e00c88`) with all 6 bridge dylibs injected (`XsimXPCShmemSim`, Wave 6.10 `XsimIOSurfaceHostSim`, `XsimHIDHostSim`, Wave 6.10 `XsimRuntimeHostInitSim`, `XsimCASoftwareSim`, Wave 6.10 `XsimMetalHostSim`) passed all 3 modes (`PROBE_RC=0`, `owned_exit=0`):
    - `nocache`: `wall=1.058 s`, `minflt=23320`, `majflt=1`, `rhi=0 ios_xpc=0 metal_xpc=0 metal_drv=0`.
    - `cache_cold`: `wall=0.542 s`, `minflt=2544`, `majflt=0`, `libxpc=0x7ff8027a3000`, `IOSurface=0x7ff816df8000`, `MTLSimDriver=0x7ffc07c90000`, `rhi=0 ios_xpc=0 metal_xpc=0 metal_drv=0`.
    - `cache_warm`: `wall=0.541 s`, `minflt=2974`, `majflt=0`, `rhi=0(lookup=0x7ff8027b91ca) ios_xpc=0 metal_xpc=0 metal_drv=0 use_xpc=-1(errno=37,ok=0) posix_dict_ok=0`.
- **Verified NVIDIA Vulkan live runs (`xsim-clean-metal-step2`, prewarmed uncompressed `/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp`, reusing `/mnt/DATA/xsim-linux-cache/wave6_9-l1-tree`, `--enable-backboardd-metal --enable-vulkan-host --vk-icd /usr/share/vulkan/icd.d/nvidia_icd.json --tap-settings --stage-widgets --stage-wallpaper --metal-fast --quiet-os-log --adaptive-general --pre-tap-wait 0.25`):**
  - **Shared-Cache Warm Boot M1 (`.cache/evidence/metal/20261205-step6-wave6_10-nvidia-m1/run-meta.json`, `enable_dumps=true`):** **`89.704 s` total (`79.737 s` passive lifecycle, `70.490 s` passive progress, `+51.457 s` Settings tap, `+69.204 s` General tap, `9.968 s` post-lifecycle)** — down `-42.8%` from Wave 6.9 L2-nocache's `156.905 s`; `exec_error: null`, `interactive-settings.json` `passed: true`, `registry_id=0x10de00002191`, `0` `exit(78)`, `0` `XSIM_DSERVER_FATAL`, `0` `SIGSEGV`, `0` `SIGILL`, `0` `peer_null_events`, `0` `metal-vulkan-host` errors, `33` Metal peers, `113/113` submits `vulkan_rc=0 status=4 error=0` (`synced_bufs=356, skipped_bufs=746`, `67.7%` skipped), `3,955` debug dumps (`195,550,222 B`, `1,110,395 B` `metal-sim-server.log`), `home_color_pixels: 1,670,945`, `116` `.isdata` (`124` `IconsCache` files) and `576` poster-store files kept; visual inspection confirmed crisp MercuryPoster live wallpaper, live Calendar widget, all 10 Home icons (`input-before-Settings.png`), all 9 Settings root icons (`input-before-General.png`), and all 8 visible General row icons (`frames/000065-37-last.png`).
  - **Shared-Cache Warm Boot M2 (`--no-dumps`, `.cache/evidence/metal/20261205-step6-wave6_10-nvidia-m2/run-meta.json`):** **`81.653 s` total (`79.722 s` passive lifecycle, `71.691 s` passive progress, `+51.205 s` Settings tap, `+72.241 s` General tap, `1.931 s` post-lifecycle)** — saving `8.036 s` in post-lifecycle dump archival/translation (`metal-dumps` absent, `metal-sim-server.log` `56,614 B`); `exec_error: null`, `interactive-settings.json` `passed: true`, `registry_id=0x10de00002191`, `0` `exit(78)`, `0` `XSIM_DSERVER_FATAL`, `0` `SIGSEGV`, `0` `SIGILL`, `0` `peer_null_events`, `33` peers, `123/125` submits `vulkan_rc=0 status=4 error=0` (`synced_bufs=385, skipped_bufs=766`, `66.6%` skipped; `MapKit.SnapshotService[3008]` `process_ref=10` logged `2` `op=16 unsupported render command 24` -> `status=5 error=1`), `home_color_pixels: 1,670,424`, `116` `.isdata` (`124` files) / `576` poster-store files preserved; visual inspection confirmed crisp live MercuryPoster wallpaper, live Calendar widget, and full-color Home/Settings/General icons (`input-before-Settings.png`, `input-before-General.png`, `frames/000081-55-last.png`).
- **Offline verification:** Added `tests/test_shared_cache_bridge_gates.py` (compiling all 3 bridge `.c` files on Linux with `clang-19 -ffreestanding -fblocks` and verifying standalone, shared-cache, corrupted, and real `RuntimeRoot` / `dyld-sim-cache-ios26_5-nocmp` slices) and updated `tests/test_metal_sim_step2.py` (`68/68` passing across those two suites).

## 2026-12-05 — Metal Step 6 Wave 6.9: Live iOS 26 MercuryPoster Wallpaper, Live Calendar Widget, Full General Subpage Icons, Zero Teardown SIGSEGV, 157 s Warm Boot & Uncompressed `dyld_sim` Shared Cache

- **Note on scope (`AGENTS.md` rule 4):** The probes and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.9 kernel, loader, teardown, display harness, and shared-cache changes (`v1-o2-clients-wave6_9/b-o2`, `metal-dserver-step6-wave6_9/b-fix`):**
  - **Track 6c (`mldr` commpage cache-line bits solving `MercuryPosterExtension` `SIGILL`):** Claude Fable 5.2 decompilation pinned the `libswiftAccelerate.dylib+0x592b0` (`0x552b0`) `ud2` trap inside `vImage_Buffer.createCGImage` to `rowBytes = 0` caused by unset CPU cache-line bits (`kCache32/64/128`) and `_COMM_PAGE_CACHE_LINESIZE` in `mldr`'s commpage setup. Updated `native/patches/mldr-commpage-ncpus-floor.patch` and `tools/build_v1_o2_clients.py` (`get_cache_line_size()` via CPUID.1 / `_SC_LEVEL1_DCACHE_LINESIZE`, `[1, 255]` `ncpus` clamp shifted by `kNumCPUsShift`, and `_COMM_PAGE_CACHE_LINESIZE`; built `v1-o2-clients-wave6_9/b-o2` `4785be888ddce041fda3eecce50afecb4433c37298c2aca11dd72b2fe5c9ba78`, `mldr` `8f4269f5ac4272679cbf2a1e16b4bc019a291769e8c2453bb46adc598ca647e9`).
  - **Track 6d (`darlingserver` `kqchan` callback spinlock + clean unload wait):** Added `native/patches/darlingserver-step6-wave6_9.patch` (`--wave6-9` in `tools/build_step6_wave4_dserver.py`) adding `callback_lock` around `kqchan_invoke_callback` / `dtape_kqchan_mach_port_disable_notifications` / `knote_post` / `kqchan_waitq_waiter_entry` plus `rsp/rbp/rax`/`caller_at_rsp` crash logging, eliminating the `launchctl unload` `rip=0x0` `SIGSEGV`; built `metal-dserver-step6-wave6_9/darlingserver` (`9fa60ae72a5099a98983ca70468c0a89098d446e9f60a5116397e4793590f016`, receipt `f8ceaf268fb6855e446e350d8f2677b6a02a5a4a9fbb83ca7699c12ad09d6701`) and frozen bundle `metal-dserver-step6-wave6_9/b-fix` (`provider/snapshot.json` `09bbca00ba77c025e2a7816e3f3c256fda817684d24dc46dc169db473562b632`, `helpers/snapshot.json` `dcaf42bea434801f30e197fe7729fc2ee9ec063da6ec19995daea1c896ee95e9`). Updated `tools/measure_display_mapdb.py` (`_unload_parent_with_server_watch`) to poll `server_alive_for_cleanup()`.
  - **Track 6a/6c/6d harness updates (`tools/run_metal_boot_trace.py`):** Removed `_before_finish()`'s `pkill -9 iconservicesagent` so Settings/General `IconsCache` entries flush and persist, added `capture_poster_store_snapshot()` + `poster_store` metadata, and added `is_home_frame_faded_in()`, `check_home_visuals_ready()`, and `--wait-home-visuals`.
  - **Track 6d (`dyld_sim` shared-cache builder & Linux `/proc` A/B harness, `tools/build_dyld_sim_cache.py`):** Claude Fable 5.2 inspection of `JustInTimeLoader.cpp` / `dyldMain.cpp` showed Probe 2b's `>30 s` timeout happened mid-load (before root-override export patching), pointing to cold compressed shared-cache page-in on `/mnt/DATA`. Built uncompressed (`btrfs compression=none`) `/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp` (`4,696,935,494 B`, 7 files) in `505.761 s` (`exit_code: 0`, `probe2c-build.json`) and added discriminating `nocache`/`cache_cold`/`cache_warm` probes guarded by `ENAMETOOLONG` `<104 B` `shellspawn.sock` validation.
- **Focused Component Probes (`.cache/evidence/metal/20261205-step6-wave6_9-probes/`):**
  - **Probe 6c-1 (`probe6c-commpage-vimage.json`, binary `/mnt/DATA/xsim-linux-cache/wave6_9-probes/probe_commpage_vimage_sim` `15aa39a9530c01a9c7a8a6ae8c9aa847a138264d4caea1c07d5bce8df1ba3e31`):** `PROBE_RC=0`, `owned_exit=0`, `cpu_caps32=0x150c172f`, `cache_bits=0x20` (`kCache64`), `ncpus=12`, `cache_linesize=64`, `vimage_err=0`, `rowBytes=16`, `stack_addr=0x7fffffdffe10` (`wall=1.057 s`).
  - **Probe 2c (`probe2c-dyld-cache.json`, `probe2c-dyld-df.json`):** `probe_commpage_vimage_sim` accelerated `-49%` (`nocache` `2.091 s`, `minflt=23291`, `majflt=70` -> `cache_cold` `1.058 s`, `minflt=3549`, `majflt=0` -> `cache_warm` `1.064 s`, `minflt=2507`, `majflt=0`); `bin/df /` (499-image closure) accelerated up to `-56%` (`nocache` `0.954 s`, `minflt=21713` -> `cache_cold` `0.420 s`, `minflt=2096` -> `cache_warm` `0.555 s`, `minflt=4353`, zero stall).
- **Verified NVIDIA Vulkan live runs:**
  - **Boot L1 (`.cache/evidence/metal/20261205-step6-wave6_9-nvidia-l1/run-meta.json`, `/mnt/DATA/xsim-linux-cache/wave6_9-l1-tree`, seeded K1 poster store + K3 `IconsCache` + K2 `lsd-store`, `--wait-home-visuals 60 --general-wait 25`):** `270.080 s` total (`252.760 s` passive), `exec_error: null`, `interactive-settings.json` `passed: true`, **`0` `XSIM_DSERVER_FATAL`, `0` `SIGSEGV`, `0` `SIGILL`** across `51` Metal peers and `368` command-buffer submits. Both `MercuryPosterExtension[4672]` (`PosterBoard`) and `[6725]` (`SpringBoard`) ran cleanly to shutdown. Visual inspection confirmed live **Calendar widget** (`calendar_ready=true`, `calendar_unique_colors=274`, `calendar_dark_pixels=1374`) + full-color Home/Settings root icons while `IconsCache` persisted `116` `.isdata` (`124` total files) and `576` poster-store files.
  - **Boot L2 with `--dyld-shared-cache-dir` (`.cache/evidence/metal/20261205-step6-wave6_9-nvidia-l2/run-meta.json`, reusing `wave6_9-l1-tree`):** `launchd_sim`, `runningboardd`, `backboardd[75]`, and `SpringBoard[76]` loaded `dyld_sim_shared_cache_x86_64` with `0` `XSIM_DSERVER_FATAL`/`SIGSEGV`/`SIGILL`, then exited `78` in `XsimRuntimeHostInitSim.dylib` (`phase=original_xpc_image result=45`, `30.067 s` total, `exec_error: null`), pinning Wave 6.10 to shared-cache-safe display bridges.
  - **Warm Fast-Mode Boot L2-nocache (`.cache/evidence/metal/20261205-step6-wave6_9-nvidia-l2-nocache/run-meta.json`, reusing `wave6_9-l1-tree`, `--metal-fast --quiet-os-log --adaptive-general --pre-tap-wait 0.25`):** **`156.905 s` total (`145.460 s` passive, `150.045 s` interactive completion; `+112.88 s` Settings tap, `+144.36 s` General tap)** — down `-24.3 s` from K4's `181.17 s`, `exec_error: null`, `interactive-settings.json` `passed: true`, **`0` `XSIM_DSERVER_FATAL`, `0` `SIGSEGV`, `0` `SIGILL`**, `42` Metal peers, `185` messages (`183` submitted / `148` IOSurface textures), `home_color_pixels: 1,670,591`, `116` `.isdata` / `576` poster-store files kept. Visually verified **full-color iOS 26 MercuryPoster live wallpaper** + live **Calendar widget** (`SATURDAY / 5 / No Events Today`) + sage Maps card + full-color Settings root icons (`input-before-General.png`) + **all 8 visible General subpage row icons** (`frames/000105-42-last.png`).

## 2026-12-05 — Metal Step 6 Wave 6.8: Full-Color Settings Root Icons, 63.5% Metal Sync Skip, 181 s Warm Interactive Boot & `dyld_sim` Shared Cache Proof

- **Note on scope (`AGENTS.md` rule 4):** The probe and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.8 kernel, loader, client, display, and harness changes (`v1-o2-clients-wave6_8/b-o2`, `metal-dserver-step6-wave6_8/b-fix`, `metal-step2-build-wave6_8`):**
  - **Track 6a (Settings root icons solved + General subpage trace):** Offline analysis of K2 `IconsCache` and Wave 5 r2 (`_IconServices_SwiftUI.AsyncIconImage`, Claude Fable 5.2) showed all 43 new K2 `.isdata` files decode as valid full-color icons and that K2's `--adaptive-general --pre-tap-wait 0.25` left Settings 1.3 s after first draw while `iconservicesagent` was still writing icons every 0.7–3.8 s. Wired `--os-activity-debug` (`OS_ACTIVITY_DT_MODE=1`) in `tools/run_metal_boot_trace.py` and seeded K3 with K2's valid `IconsCache` (`store.index` + `store-source-registry.map` + 79 `.isdata` files).
  - **Track 6b (`MapKit.SnapshotService` Metal targeting + workloop hot-path trim):** Added `com.apple.MapKit.SnapshotService` to `WIDGET_TARGET_PROGS` in `tools/run_metal_boot_trace.py` (eliminating `failed lookup: name = com.apple.metal.simulator.com.apple.MapKit.SnapshotService`), cached `outside_qos` / preflight checks in `native/workloop.c`, and hardened dead-donor / `SCHED_RR`/`SCHED_FIFO` / `EPERM` handling in `native/patches/darlingserver-step6-wave6_8.patch`.
  - **Track 6c (`mldr` commpage ncpus floor + `IOSurfaceColorSpace` preservation):** Added `native/patches/mldr-commpage-ncpus-floor.patch` (and `--rebuild-mldr` / `--mldr-patch` in `tools/build_v1_o2_clients.py`) plus non-geometry `creation_properties` preservation (including `IOSurfaceColorSpace`) in `native/display/iosurface_remote_server.c`.
  - **Track 6d (Dirty-buffer skip, `darlingserver` hot-path cleanup, fast-mode logging & harness optimizations):** Added 128-bit `hash_buffer_128()` dirty-buffer skip (`skipped_bufs=%d`) and fast-mode log throttling in `native/display/metal_sim_server.c`, `--quiet` / `XSIM_IOSURFACE_QUIET=1` in `native/display/iosurface_remote_server.c` and `tools/run_display_host_services.py`, `XSIM_SKIP_WINDOW_CAPTURE=1` in `tools/capture_display_frames.py`, `MessageQueue::_recvScratch` and `locks.c` debug-log gating in `native/patches/darlingserver-step6-wave6_8.patch` (`--wave6-8` in `tools/build_step6_wave4_dserver.py`), plus single post-teardown `_capture_runtime_caches()` and per-worker `ContextVar` OCR cache in `tools/run_metal_boot_trace.py`.
  - **Frozen Wave 6.8 build SHAs:**
    - `v1-o2-clients-wave6_8/b-o2`: `provider/snapshot.json` `e3ed8d3438b492569680aa666c3d20d023310a4f884e1432bf2d841915a0e0fa`, `mldr` `9c90cbc4ad31f21839ec042ac9d3b5d8681d88e0b1744e79ee887600c3c835d9`.
    - `metal-dserver-step6-wave6_8/darlingserver`: `b5ff1c0254908b0c930ba0dbdb6839f999a37c18c183640639826c5c02fc0669`; frozen bundle `metal-dserver-step6-wave6_8/b-fix`: `provider/snapshot.json` `d13b8335af04076e4f2e8e2ce7f329d45c36367675ed9a7b63958e7d0fa26faf`.
    - `metal-step2-build-wave6_8`: `metal-sim-server` `c6eb74627ca8ad5949ee6b0817379717e352db6f7ce59425357363a620e07d1a`, `XsimMetalHostSim.dylib` `652e1aac32cc6933f06cecc3efaeff91c8be81342014bc5c3e521cff34e46688`, `XsimXPCShmemWire.dylib` `70033dbb11563b20f2b87fe9dce01cd755faf38dcf2618946e587b238da2d6fc`, `XsimDiagStderrSim.dylib` `22588eba1fb89db3e9bdc2d5d2a62483eb08369bdcdea612aa9a636edfb3fef1`.
- **Focused Component Probe — Probe 2b (`dyld_sim_shared_cache_x86_64`, `.cache/evidence/metal/20261205-step6-wave6_8-probes/probe2b-dyld-cache.json`):**
  - Apple `update_dyld_sim_shared_cache` (`a313d2adcb5564417095fa2a1c4a71a5ff77091765dfddd7a99c86a20c1a2713`) built a real 4.4 GiB iOS 26.5 shared cache (`3,316` dylibs, 6 subcaches) in `103.038 s` (`t3_run`, `rc=0`) using split-seg stub host libs.
  - `t4_diag` proved `dyld_sim` mapped all 6 subcaches (`0x7FF800000000..0x7FFD8CA87FFF`) with zero `mmap`/`codesign` errors and served cached frameworks.
  - Single-prefix A/B timing (`t5_ab` on `bin/df /`) exposed a `>30 s` per-spawn root-override export-patching stall (`RUN2_CACHE_STATS` `30.602 s`, `RUN3_CACHE_WARM` `30.990 s`, watchdog `rc=137` vs `RUN1_NOCACHE` `5.449 s`) because all 4 baked stub/sim system libs (`/usr/lib/system/libsystem_{kernel,platform,pthread}.dylib` + `libsystem_sim_kernel.dylib`) are overridden on disk at runtime. Deferred to Wave 6.9 (split-seg builds of real Darling host libs); disposable cache dir deleted after recording evidence.
- **Verified NVIDIA Vulkan live runs:**
  - **Diagnostic Seeded Boot K3 (`.cache/evidence/metal/20261205-step6-wave6_8-nvidia-k3/run-meta.json`, fresh `/mnt/DATA/xsim-linux-cache/wave6_8-k3-tree` seeded with K2 `IconsCache` + `lsd-store`, `--os-activity-debug --diag-stderr-progs Preferences,iconservicesagent,MercuryPosterExtension --pre-tap-wait 12 --general-wait 25`):** `exec_error: null`, `273.29 s` total (`+164.37 s` Settings tap, `+227.31 s` General tap, `+253.22 s` `interactive-settings.json` `passed: true`), `45` Metal peers, `3,175` messages, `160/160` Vulkan submits completed (`0` `vulkan_rc != 0`), **`synced_bufs=337, skipped_bufs=554` (`62.2%` skipped)**, `0` `XSIM_DSERVER_FATAL`/`workloop`/`bind_check`/`SIGILL`/`SIGSEGV` events in `dserver.log`, and `0` `MapKit.SnapshotService` Metal lookup failures. Visual inspection confirms **all 9 visible Settings root row icons rendered in full color** (`input-before-General.png`, `frames/000042-34-milestone.png`) plus the 60pt `General` header and `Screen Capture` row (`frames/000054-45-periodic.png`). Captured `diag-logs/` (`iconservicesagent` `10,067 B`, `Preferences` `463,023 B`, `MercuryPosterExtension` `200,286 B`) showed `iconservicesagent[1617]` still creating the 7 General row icon transactions at `10:31:39.23–.31` before teardown `pkill -9` (`XPC_ERROR_CONNECTION_INTERRUPTED` / `Error returned from iconservicesagent image request` in `Preferences` at `10:31:59.96–10:32:00.22`), and exposed a stale seeded `lsd` path (`/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay//System/Library/CoreServices/IconsetResources.bundle/Assets.car`).
  - **Warm Fast-Mode Boot K4 (`.cache/evidence/metal/20261205-step6-wave6_8-nvidia-k4/run-meta.json`, `--reuse-tree /mnt/DATA/xsim-linux-cache/wave6_8-k3-tree --metal-fast --quiet-os-log --adaptive-general --pre-tap-wait 0.25`):** Pre-teardown interactive run passed in **`181.17 s`** (down `-111 s` / `-38%` from K2's `292.14 s`; **`+108.39 s`** Settings tap vs K2 `176.42 s`, `+174.98 s` General tap, `passive-progress.json` `175.26 s`, `interactive-settings.json` `passed: true`). `IconsCache` persisted and grew `79 -> 90` `.isdata` files (`98` total files); `metal-sim-server.log` shrank to `111,894 B` (`834` lines, `262/262` Vulkan submits completed, **`synced_bufs=518, skipped_bufs=901`, `63.5%` skipped**, all `vulkan_rc=0`); `iosurface-remote-server.log` shrank to `25,423 B` (`386` lines). Visual inspection confirms all 9 full-color Settings root icons (`frames/000094-27-milestone.png`) and General header + `Screen Capture` (`frames/000135-34-periodic.png`). **Honest teardown/guest failures recorded for Wave 6.9:** (1) During teardown, `darlingserver` hit pre-existing `XSIM_DSERVER_FATAL sig=11 si_addr=0x0 rip=0x0`, hanging `launchctl unload` (`exec_error: TimeoutExpired`, `244.60 s` elapsed; leftover container processes and host `iokit_power_bridge` cleanly stopped afterward); (2) SpringBoard-launched `MercuryPosterExtension[4912]` exited on `SIGILL` (`libswiftAccelerate.dylib+0x592b0`) at `10:37:11.515`.
- **Offline verification:** `132/132` targeted Python tests (`20.621 s`, `0` failures/errors across `tests/test_{iosurface_use_count,fullpath_extended,display_host_services,metal_sim_step2,step6_wave4_dserver,v1_o2_clients,dserver_perf_phase1,store_replace_getattrlist,getattrlist_common}.py`) and `27/27` `cargo test` (`5.31 s`, `native/metal-vulkan-host/Cargo.toml`) passed cleanly after all edits. In the prior full `3,440`-test host sweep (`3,790.304 s`), `3,386` passed and `42` skipped before fixing `tests/test_iosurface_use_count.py` (`CFStringGetCString` mock) and `tests/test_fullpath_extended.py` (`0xffffde0f` `ATTR_CMN_USERACCESS` mask), with the other `10` failures/errors in host-mode GDB `timeout --signal=INT` observer tests run without `XSIM_OBSERVER_TEST_CONTAINER` under host `ptrace_scope=1`.

## 2026-12-05 — Metal Step 6 Wave 6.7: Zero `workloop`/`anonymous_vm` Widget Crashes, OOL `@XPC` Live Wallpaper, `IconsCache` Persistence & Harness Speedups

- **Note on scope (`AGENTS.md` rule 4):** The probes and NVIDIA Vulkan runs below are Step 6 component/UI diagnostic runs; the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.7 kernel, client, XPC wire, and server fixes (`v1-o2-clients-wave6_7/b-o2`, `metal-dserver-step6-wave6_7/b-fix`, `metal-step2-build-wave6_7`):**
  - **Track 6a (`_iconservices` UID/GID `240` + Settings icon diagnosis):** Added `_iconservices` (`240:240`) account provisioning in `tools/clean_prefix_accounts.py` and `ensure_icons_cache_ownership()` (`240:1000` `0775`/`0664` + ACL stripping) in `tools/run_metal_boot_trace.py`. Offline disassembly (`IconServices`/`IconFoundation`/`_IconServices_SwiftUI`/`Preferences`, Claude Fable 5.2) established that the grey squircles originate from `-[ISConcreteIcon imageForDescriptor:]`'s in-process fallback (`IFPlaceholderImage`) rather than `IFImageBag` gates or the `iconservicesagent` generic tile, meaning the SwiftUI main-actor update is what did not reach the screen (requiring a live Preferences trace).
  - **Track 6b (Workloop & shared-memory mask fixes + local handoff):** Updated `native/anonymous_vm.c` (`xsim_share_flags_supported` for `0x400043`/`0x400041`), `native/private_vm_share.h` (read-only `region.protection == 1` support + `SYS_MPROTECT`), `native/workloop.c` (`POLICY_TIMESHARE`/`RR`/`FIFO` and `CPU_PERCENT` token-bucket support, removing `-45` `ENOTSUP` across `flags` 1/4/5/7), and enabled `local_handoff=True` in `tools/build_step6_wave3_bundle.py`, eliminating all `30` `libdispatch.dylib+0x1cd02`, `10` `libxpc.dylib+0x988a`, and `runningboardd` `workloop.c:551` guest crashes.
  - **Track 6c (OOL `@XPC` body deserialization for `Mach` trailer messages):** Added out-of-line `descriptor[0]` `@XPC` body unpacking to `native/xpc_shmem_wire.c` (swizzling `-[OS_xpc_deserializer initWithoutHeaderWithMessage:]` and `dealloc` with a bounded 1,024-slot table) and fixed the empty-inline-body check after Probe 3 showed Darling `libdispatch` appends `DISPATCH_MACH_TRAILER_SIZE` (`dmsg_size = msgh_size + trailer`): comparing `(cursor - base) == base->header.msgh_size` while keeping `desc0->deallocate` cleared lets OOL `@XPC` messages unpack cleanly instead of returning `event = NULL` (`type=0x0 desc=<null>`). Added `--seed-poster-store` to `tools/run_metal_boot_trace.py`.
  - **Track 6d (Server/syscall/codesign & harness optimizations):** Added `native/patches/darlingserver-step6-wave6_7.patch` (`darlingserver` `e636daf64676a31d5854aa086235ba4a9dd9ed1eddcb47e61601219e3c13f33a`), `native/patches/darling-libsystem-kernel-persona-enosys.patch` (syscall `494` `sys_persona -> -ENOSYS`), `65536`-byte buffered `blob_reader` + direct 64-byte SHA-256 block loop in `native/codesign.c` (`O2` clients `b-o2` `0a5a5f59f0c62cae7000dd7b39e4aa73421c33e057334b62bfdb966f3c28b05b`, frozen bundle `b-fix` `17d5f15dbc73f7f8f36d6199cc36594bca8ba60c061fd3dc4e9ba66eb43f450f`), parallel `Services.start()`/`close()` in `tools/run_display_host_services.py`, `iconservicesagent` teardown `pkill -9` and `--dyld-shared-cache-dir` plumbing in `tools/run_metal_boot_trace.py`, plus `white_text_mask` OCR fallback (`R,G,B >= 225`, `--oem 1 --psm 11`) so `find_tap_target_point` locates white `Settings` labels over colored Home wallpaper. Built `metal-step2-build-wave6_7` (`XsimXPCShmemWire.dylib` `70033dbb11563b20f2b87fe9dce01cd755faf38dcf2618946e587b238da2d6fc`, `metal-sim-server` `d01afd57a01ce2e908dc75ddc4de159652287116c18d58b7dc3bdba710ac55ae`).
- **Focused Component Probes (`.cache/evidence/metal/20261205-step6-wave6_7-probes/`):**
  - **Probe 1 (`probe1-iconservices.json`):** `id _iconservices` returned `uid=240(_iconservices) gid=240(_iconservices)` (`rc=0`); platform-7 `probe_uid_sim` reported `lstat_rc=0 errno=0 st_uid=240 st_gid=1000 st_mode=0775 self_uid=0 getpwuid_240=_iconservices`.
  - **Probe 2 (`probe2-dyld-cache.json`):** Apple `update_dyld_sim_shared_cache` exited `1` (`0.327 s`) on missing `_sqlite3_serialize` in `/usr/lib/libsqlite3.dylib`, so live runs omit `--dyld-shared-cache-dir`.
  - **Probe 3 (`probe3-ool-repro.json`):** Standalone platform-7 `probe_ool_repro_sim` (`16,250`-byte `OS_xpc_data` payload > `0x3fbd`) initially reproduced `peer_event seq=1 type=0x0 desc=<null>`, then after the Mach-trailer cursor fix logged `Host XPC OOL body unpacked size=16384`, decoded `key=payload type=data len=16250`, and returned an XPC dictionary reply (`client_rc=0`, `is_dict=1 is_err=0`, `has_null_event=false`).
- **Verified NVIDIA Vulkan live runs:**
  - **Cold Boot K1 (`.cache/evidence/metal/20261205-step6-wave6_7-nvidia-k1/`):** `617.93 s` (`metal-trace-timeout-600s`, `exec_error: null`, `failed_home_timeout` prior to adding the wallpaper OCR fallback), **`8,309` Metal messages across `57` peers with `0` `desc=<null>` events**, **`8` `Host XPC OOL body unpacked` calls (`16384`/`20480` B)**, `0` `metal-vulkan-host` errors (`19` processes), `0` `XSIM_DSERVER_FATAL`, **`0` `libdispatch+0x1cd02` / `libxpc+0x988a` / `runningboardd` crashes**, and **`frames/000283-104-last.png` visibly rendered the real iOS 26.5 blue/teal gradient wallpaper** alongside all 10 full-color Liquid Glass Home icons and the Calendar widget. Also exposed 4 post-render `MercuryPosterExtension` `SIGILL` traps at `libswiftAccelerate.dylib+0x552b0` (`vImage_Buffer.createCGImage` returning `NULL` -> `ud2`) and revealed why raw Tesseract missed `"Settings"` on white-over-teal wallpaper (`find_tap_target_point` smoke test on `000283-104-last.png` passed at `[367, 364]` after adding `white_text_mask`).
  - **Warm Boot K2 (`.cache/evidence/metal/20261205-step6-wave6_7-nvidia-k2/`, reusing K1's tree):** **`292.14 s` total** (`+176.42 s` Settings tap, `+265.30 s` General tap, `+282.01 s` `passed: true`, `exec_error: null`), `9,530` Metal messages across `42` peers with **`0` `desc=<null>` events**, **`4` `Host XPC OOL body unpacked` (`16384`/`20480` B)**, `0` `unsupported_error_set=1`, `0` `metal-vulkan-host` errors, **`0` `Deleting cache folder due to invalid ownership` lines with `43` `IconsCache` entries preserved per device (`78` copied)**, **`0` `XSIM_DSERVER_FATAL`**, **`0` `libdispatch`/`libxpc`/`workloop` guest crashes** (only `2` `MercuryPosterExtension` `libswiftAccelerate+0x592b0`/`0x552b0` `SIGILL` and `1` early `mldr[3548]` `libsystem_malloc+0x243de` `SIGFPE`). Visual inspection confirms crisp Home icons (`000071-8-periodic.png`), `Apple Account` dots + grey row squircles in Settings (`000137-33-milestone.png`) and General (`000153-42-periodic.png`), and reveals `launchd-iconservices.log` `failed lookup: name = com.apple.metal.simulator.com.apple.MapKit.SnapshotService` explaining the blank Maps widget card.
- **Offline verification:** `145` Python tests across all `12` modified Wave 6.7 test suites passed (`OK (skipped=1)` container-only test) and `27/27` `cargo test` passed (`native/metal-vulkan-host/Cargo.toml`).

## 2026-12-05 — Metal Step 6 Waves 6–6.6b: Live Calendar Widget, PosterBoard Store, task_info Guard & Warm Boot

- **Note on scope (`AGENTS.md` rule 4):** The NVIDIA Vulkan runs below are component/UI diagnostic verification runs for Step 6 (widget rendering, `PosterBoard` persistence, warm-boot latency, and `Settings -> General` navigation); the four acceptance checks in `docs/PORTING.md` remain unchanged.
- **Wave 6.0–6.6 kernel, client, and display fixes (`v1-o2-clients-wave6_6/b-o2`, `metal-step2-build-wave6_6`):**
  - Landed Wave 6.0–6.5 kernel/filesystem/sandbox/spawn/workloop patches (`native/patches/{apfs-fuse-path-from-id,darling-libsystem-kernel-madvise-align,darling-libsystem-kernel-xattr-user,darlingserver-step6-wave6*,mldr-socket-bitmap-fix}.patch`, `native/workloop_sync_ipc_linux_v68.cpp`, `native/filesystem*.c`, `native/sandbox_token*.hpp`, `native/spawn*.c`, and `native/display/{metal_host_compat.c,runtime_host_init.c}` with new unit suites under `tests/`).
  - Raised `anonymous_vm` `COUNT` from `128` to `4096` (`native/anonymous_vm.c`), reordered `check_schedule()` QoS `EPERM` checks before `dlsym` (`native/workloop.c`), added `ATTR_CMN_FNDRINFO` (`0x4000` -> `user.com.apple.FinderInfo`) read/setattrlist support (`native/filesystem.c`, `native/patches/darling-libsystem-kernel-setattrlist-fndrinfo.patch`), and short-circuited `_sys_pthread_canceled` to `-ENOSYS` without a Mach RPC (`native/patches/darling-libsystem-kernel-pthread-canceled.patch`) in `-O2` client bundle `/mnt/DATA/xsim-linux-cache/v1-o2-clients-wave6_6/b-o2` (`provider/snapshot.json` `5854a22779430e025133c99b3dd93c876822c11d528653df794e2c276924889c`).
  - Added `IOSurface.Remote` UseCount external methods `15, 16, 17, 22, 23` plus peer-release cleanup (`native/display/{xpc_abi.h,iosurface_remote_server.c}`, `tests/test_iosurface_use_count.py`), buffered `metal_sim_server` fast-mode stdout with 16 KiB `_IOFBF` (`native/display/metal_sim_server.c`, `ff448492c0237c405a8f1db815cd3ccb4d659e7d76e0b76a5493aa021b2063b6`), added `--quiet` / `XSIM_METAL_QUIET=1` high-frequency op gating in `native/metal-vulkan-host/src/main.rs` (`27/27` `cargo test`), and removed `_before_finish()`'s `SIGKILL` of `iconservicesagent` in `tools/run_metal_boot_trace.py`.
- **Wave 6.6b `darlingserver` `task_info(TASK_NULL)` XNU guard (`metal-dserver-step6-wave6_6b/b-fix`):**
  - Warm Boot I2 stopped at `111.56 s` (`failed_settings_timeout`, `6.2 s` after tapping `Settings`) when `darlingserver` hit `XSIM_DSERVER_FATAL sig=11 si_addr=0x0 rip=0x5e2348a3797d` (`task_info`).
  - Added `native/patches/darlingserver-step6-wave6_6b.patch` guarding `task == TASK_NULL`, `dtape_task == NULL`, and `task_info_count == NULL` in `task_info()` and `task_info_from_user()` per XNU `xnu-12377.1.9` `osfmk/kern/task.c:5403-5405`, building `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_6b/darlingserver` (`915129bbfc86580d9bab94d1ccf6d2cef8d0099d2db77dfa8c9d6226072ceb64`) and frozen bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_6b/b-fix` (`provider/snapshot.json` `4482009181e47d6d013c352ba2d90ef97bfae688ef4cbe6f0a64c234b0a36db2`).
- **Verified NVIDIA Vulkan live runs:**
  - **Cold Boot I1 (`.cache/evidence/metal/20261205-step6-wave6_6-nvidia-r1/run-meta.json`):** `414.46 s` total (`348.2 s` to Settings tap, `382.3 s` to General tap, `392.1 s` passed), `exec_error: null`, `interactive-settings.json` `passed: true`, **live Calendar widget** rendered on Home Screen (`frames/000166-30-periodic.png`: `"SATURDAY / 5 / No Events Today"`), `PosterBoard` `Code=512` / `ENOTSUP` errors dropped to `0` (`space.dynamic` logged `143` times and `PRBPosterExtensionDataStore/61/.../com.apple.MercuryPoster` delivered to `SpringBoard`), `0` `PthreadCanceled` RPCs, `0` `kr=6` `anonymous_vm` errors, `149` `IOSurface.Remote` UseCount calls (`40/30/79`) with `0` `e00002c7` errors, `metal-vulkan-host.log` `2,612 B`, `IconsCache` `22` files.
  - **Warm Boot I2 (`.cache/evidence/metal/20261205-step6-wave6_6-nvidia-r2-warm/run-meta.json`):** `frames/000043-7-periodic.png` at `+104.3 s` displayed all 10 crisp full-color Home Screen icons (`home_color_pixels: 95,678`), before halting at `111.56 s` on the pre-6.6b `darlingserver` `task_info` `SIGSEGV`.
  - **Seeded Boot J1 (`.cache/evidence/metal/20261205-step6-wave6_6b-nvidia-r1-seeded/run-meta.json`):** Seeded with Cold Boot I1's `lsd-store`; **`164.57 s`** total (`89.0 s` to Settings tap, `139.4 s` to General tap, `148.7 s` passed), `passed: true`, **`0` `XSIM_DSERVER_FATAL`**, `2` guest `XSIM_FATAL_SIGNAL` events, `0` `PthreadCanceled` RPCs, `0` `kr=6`, `147` UseCount calls (`18/14/115`) with `0` `e00002c7`, `IconsCache` `31` files.
  - **True Warm Boot J2 (`.cache/evidence/metal/20261205-step6-wave6_6b-nvidia-r2-warm/run-meta.json`):** Reused J1's tree (`metal-boot-s6-wave6_6b-nv-r1`); **`207.81 s`** total (`151.4 s` to Settings tap, `190.2 s` to General tap, `196.9 s` passed), `passed: true`, **`0` `XSIM_DSERVER_FATAL`**, `15` guest `XSIM_FATAL_SIGNAL` events, `0` `PthreadCanceled` RPCs, `0` `kr=6`, `165` UseCount calls (`32/19/114`) with `0` `e00002c7`, `metal-vulkan-host.log` `2,484 B`, `IconsCache` `25` files; `frames/000120-75-milestone.png` (`Settings`) and `frames/000131-83-milestone.png` (`General`) verified visually.
- **Host Docker image rebuild & Wave 6.7 next blockers:**
  - Rebuilt missing `xsim-native-builder:24.04` image (`runtime/NativeBuild.Dockerfile`, `sha256:aa54f9107b55a99e3be0b870317b25b768ddbe4b9b56f9c9afa791a936af18d3`) so `tests/test_display_passive_capture.py` passes (`AGENTS.md` rule 8), and updated `tests/test_filesystem_{identity,statx}_interpose.py` for the 16-byte `fsgetpath` interpose tuple (`2/2` OK).
  - Remaining Wave 6.7 targets: `libdispatch.dylib+0x1cd02` `SIGSEGV` (`rax=0xfffffffffffffffc`, `addr=0x2c`) in widget extensions, `libxpc.dylib+0x988a` `SIGSEGV` (`addr=0x0`) in `WidgetRenderer_Default`, `SpringBoard` `Poster scene is not ready: no content` leaving a black wallpaper, grey row squircles in `Preferences`, and cutting warm boot from `164.57–207.81 s` to `<= 60 s`.

## 2026-12-04 — Metal Step 5b (`lavapipe` + stack-leak fix), `op = 8`, Step 5c default wiring, and Step 6 roadmap

- **Fixed `darlingserver` kernel-async runner stack leak (`00ff3bf8`, Claude Fable 5.2) & verified Step 5b Mesa `lavapipe` parity:**
  - Initial `lavapipe` Step 5b run `r1` (`.cache/evidence/metal/20261204-step5b-settings-lavapipe-r1/report.md`) hit a host OOM kill after `1.95M` × `64 KiB` stack allocations (`17.8 GiB` RSS + `26.2 GiB` swap) leaked inside `darlingserver`'s `kernelAsyncRunnerThreadWorker`.
  - Claude Fable 5.2 landed `native/patches/darlingserver-kernel-runner-self-reference.patch` (`00ff3bf8`), producing canonical server bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix` (`darlingserver` `65b71ea5...`, `provider/snapshot.json` `55125897...`).
  - Re-running Step 5b on Mesa `lavapipe` (`.cache/evidence/metal/20261204-step5b-dserver-stack-pileup/fix-r2/harness/report.md`) passed cleanly in `402.91 s` with `VmData` flat at `31,544 -> 78,404 KiB` (`0.03 -> 0.075 GiB`, `VmSwap: 0`): `12` peers (`SpringBoard[79]`, `backboardd[78]`, `iconservicesagent[1205]`, `Preferences[2465]`), `7,582` XPC messages, `392/392` submits `status = 4, error = 0`, `32` compute dispatches, `0` `metal-vulkan-host` errors, `55` frames, and `interactive-settings.json` `passed: true`.
- **Implemented & live-verified `messageType = 12 op = 8` (`newTextureViewWithPixelFormat:textureType:levels:slices:`):**
  - Added `XSIM_MVH_OP_NEW_TEXTURE_VIEW_EX = 19` (`xsim_mvh_texture_view_ex_req_t`, 52B serializer request -> 8B reply) across `native/display/metal_vulkan_ipc.h`, `native/display/metal_sim_server.c`, and `native/metal-vulkan-host/src/{protocol.rs,backend.rs,main.rs}` (`26/26` `cargo test` passed; release `metal-vulkan-host` `78a84937...`, `metal-sim-server` `ed9f3311...`).
  - Live NVIDIA trace verification on `metal-dserver-runner-leak-fix-r2/b-fix` (`.cache/evidence/metal/20261204-step5c-op8-nvidia-r1/report.md`): `454.65 s`, `12` peers (`SpringBoard[79]`, `backboardd[78]`, `iconservicesagent[1114]`, `Preferences[2422]`), `8,138` messages, **`14/14` `op = 8` calls succeeded**, **`0` `unsupported_error_set=1`**, **`413/413` submits `status = 4, error = 0`**, `24` compute dispatches, `0` errors, `48` frames, and `interactive-settings.json` `passed: true`. Confirms `op = 8` is not the cause of grey Settings row icons.
- **Wired Step 5c frozen Metal-on-Vulkan host into the default `xsim-display` clean-boot stack:**
  - Clarified architecture: `tools/run_simulator_bootstrap.py` is the older `xsim-bootstrap` runner; the actual `xsim-display` stack is `tools/prepare_clean_boot.py` + `tools/prepare_simulator_bootstrap.py` + `tools/run_display_host_services.py` + `tools/run_clean_boot.py`.
  - Added `tools/metal_host_config.py`, updated those runners plus `tools/build_metal_sim_step2.py` (`--freeze-snapshot`) and `tools/run_metal_boot_trace.py` (`74` targeted Python unit tests passing), and froze read-only `/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1` (`snapshot.json` `f4a45fb6...`, `12` verified files). Live `run_clean_boot.py` uses `--diagnostic` or a rebuilt container `controller/` snapshot.
- **Planned Step 6 (Full iOS Simulator Polish & `<= 60 s` Boot Target):**
  - **6a Settings & General row icons:** `Preferences` still displays `[224..228]` light-grey rounded gradient `84x84` / `180x180` squircles despite `iconservicesagent` populating all `15` full-color `.isdata` files in `IconsCache` (`1E57EBFA` `87x87`, `BCEDF686` `180x180`, `layerDataSize = 0`). Offline decompile shows `Preferences` / `SettingsHostUI` / `Settings` use `AsyncIconImage` (or UIKit `_PSBlankIconImage`), meaning a visible grey rounded squircle comes from a non-placeholder `IFImage` such as `CacheMissIcon_iOS` (`_placeholderImageForError:` marked `placeholder == NO`, blocking retries) or `_PSBlankIconImage`, alongside `mldr` 100 s corking and `SecTaskLoadEntitlements`/`RBSExecutablePathForPID` denials. Next: decode `Assets.car` `GenericAppIcon_iOS` vs `CacheMissIcon_iOS`, then capture `Preferences` stderr (`OS_ACTIVITY_DT_MODE=1`) + warm `IconsCache` boot.
  - **6b Home Screen Widgets (`Waiting...`):** `WidgetRenderer_Default` already spawns and transitions all 5 `CHUISWidgetScene`s to `ready`; unblock by staging `com.apple.chronod` (`com.apple.chronoservices`, 25 failed lookups) + `com.apple.pluginkit.pkd` and adding `WidgetRenderer_Default` to Metal targeting (6 failed lookups).
  - **6c Home Screen Wallpaper (black background):** Add `System/Library/LaunchAngels` support (currently staging/validation hardcodes `LaunchDaemons`) and stage `com.apple.PosterBoard.plist` (`com.apple.posterboardservices.services`) + `pkd` / optional `dasd` + `PosterBoard` Metal targeting.
  - **6d `<= 60 s` Boot Target & `darlingserver` Stability:** Cut `~188 s` cold boot via Phase 1 (`~100–125 s`: native Linux mutex/eventfd wake for Thread-1 `kernelAsync` eliminating `33.26M` mutex warnings / `810.5 CPU-s` / `r2` waitq `SIGSEGV` race, `-O2` `duct-tape`, silence `flavor=33`, move Python signing off worker thread, gate `metal-sim-server` verbose `fflush` + `11.85 MB` `count_nonzero_bytes()`, stop host `iokitd` 10 s crash loop, frame-arrival Home detection) and Phase 2 (`~40–55 s`: enable `XSIM_WORKLOOP_EVENT_WAIT` `perf-r11` `event5` + event-driven `workqueue.c`, `-O2` `libsystem_platform`, `dyld_sim` shared cache / lazy `apfs-fuse`, warm caches).

## 2026-12-04 — Metal v1 Step 4 (NVIDIA + Mesa `lavapipe`) & `darlingserver` freeze fix

- **Eliminated `darlingserver` 9–10 s server freezes (`b-fix`, `cf9cf1e5`):**
  Diagnosed two root causes: (1) `Thread::kernelAsync()` (`src/thread.cpp`) calls
  `dtape_semaphore_up()` on Thread 1 (`current_thread() == NULL`) concurrently
  with `WorkQueue::worker`, letting non-atomic `xnu_thread.state` updates in
  `dtape_thread_exiting`/`dtape_thread_entering` clobber `TH_WAIT` clears and
  strand `PERM[7]`; (2) `dtape_mutex_try_lock` (`duct-tape/src/locks.c`) unlocked
  `dtape_queue_lock` without locking it. Added
  `native/patches/darlingserver-thread-state-atomics.patch`, host builder
  `tools/build_dserver_state_race_fix.py` (`darlingserver` `97a515f8`),
  `tools/observe_dserver_freeze.py`, and tests (`test_dserver_thread_state_atomics.py`,
  `test_observe_dserver_freeze.py`). In `nv-fix-r1` (`20261204-step4-nvidia-fix-r1`),
  `freeze_samples: 0` across `660.27 s` (`0` `XSIM_SEMAPHORE`/panic lines, max
  active gap `3.211 s`).
- **Root-caused & resolved grey Home Screen placeholders (`nv-fix-r1` -> `nv-fix-r2`):**
  Disassembly of `SpringBoardHome` (`SBIconImageView`, `SBLeafIcon`,
  `_SBHGetIconLayerFromIconServicesImage`) and `IconFoundation`
  (`-[IFConcreteImage ICRIconLayer]`) proved `SpringBoard` requires
  `[RBDevice sharedDefaultDevice]` (`MTLCreateSystemDefaultDevice()`) inside
  `SpringBoard` itself or `ICRIconLayer` returns `nil` without falling back to
  `[ifImage CGImage]` (leaving grey placeholders in `nv-fix-r1` even with 60
  full-color `.isdata` files on disk, while `opt-level=0` debug
  `metal-vulkan-host` dragged pre-caching to `410.78 s`). Built release
  `metal-vulkan-host` (`d9fd307a`) and updated `tools/run_metal_boot_trace.py`
  + `tests/test_metal_sim_step2.py` to target `backboardd,iconservicesagent,SpringBoard`
  and patch `ui-configuration/jobs/com.apple.SpringBoard.plist`.
- **Verified Step 4 on NVIDIA (`20261204-step4-nvidia-fix-r2/report.md`):**
  All 3 processes connected (`9` peers across `backboardd[79]`,
  `SpringBoard[80]`, `iconservicesagent[1116]`), `8,292` messages, `0`
  `metal-vulkan-host` errors, `408/408` submits `status = 4, error = 0`,
  `201/204` non-zero IOSurface writebacks, `0` software `IconRendering` fallback
  lines, `0` real server freezes (`max gap = 4.697 s`), and `frames/000015-39-last.png`
  (`456,984 B`) displays all 10 full-color Liquid Glass Home Screen icons
  (`107,868` color pixels `chroma >= 40` in `y=[650..2480]`, `max_chroma = 255`
  vs `0` in `nv-fix-r1`). Two Chrono widget slots remain white (`Waiting...`,
  `WidgetRenderer_Default` outside `--target-prog`); 3 benign `SpringBoard`
  `op = 8/11` replies returned `unsupported_error_set=1`.
- **Verified Step 4 on Mesa `lavapipe` (`20261204-step4-lavapipe-fix-r1/report.md`):**
  All 3 processes connected (`9` peers across `backboardd[79]`,
  `SpringBoard[80]`, `iconservicesagent[1321]`), `8,040` messages, `0`
  `metal-vulkan-host` errors, `401/401` submits `status = 4, error = 0`,
  `204/207` non-zero IOSurface writebacks, `0` software `IconRendering` fallback
  lines, `freeze_samples: 0` (`observer-summary.json`, max booted gap `5.560 s`),
  and `frames/000014-47-last.png` (`460,156 B`) displays all 10 full-color
  Liquid Glass Home Screen icons (`107,876` color pixels `chroma >= 40`).
  Component/trace verification only; **Step 5a (2026-12-04)** added compute
  pipeline (`op = 11 / 1006`) + compute command encoder (`encoderType = 1`)
  support and verified interactive Home Screen -> **Settings** (`Preferences[2292]`)
  -> **General** navigation via Qt + Indigo input on NVIDIA Vulkan
  (`.cache/evidence/metal/20261204-step5a-settings-nvidia-r3/report.md`:
  `419/419` submits `status = 4, error = 0`, `30` compute dispatches for
  `compute_average_luma` / `compute_sum_luma`, `44` viewer frames, visual + OCR
  verified; pre-fix `r1` and `b-fix` `SIGSEGV` `r2` archived alongside `r3`).
  Mesa `lavapipe` Step 5b parity, default boot integration, and
  `WidgetRenderer_Default` / `op = 8` remain Step 5b+.

## 2026-12-03 — Metal v1 Steps 1–2b (component/trace milestones)

All results below are component, offline-translation, and live trace
milestones only (per Rule 4, not Vulkan GPU execution, full-color `.isdata`
icons, or QuartzCore Metal compositing; `backboardd` still uses QuartzCore
software rendering via `XsimCASoftwareSim.dylib` today). See
[docs/metal-plan.md](metal-plan.md) for the full Step 3a / 3b / 4 plan.

- **Steps 1 & 1b (offline wire/serializer/compiler map):** Mapped all `19`
  `messageType`s across `66` driver-to-host call sites (`MTLSimDriver`
  `822203a2...`, `SimMetalHost` `d864de79...`), `MetalSerializer` (`4c2bb84c...`,
  `op = 1..48`, delete ops `1000..1013`, Render/Compute/Blit/Event encoder
  opcodes), `MTLSimImplementation`, and `MTLCompiler` (`simulatorDummyPlugin`
  compiled in, producing complete single-function `MTLB` containers sent as
  inline `"functionIR"` on `messageType = 15`). Evidence:
  `.cache/evidence/metal/20261203-protocol-map-r1/report.md` and
  `.cache/evidence/metal/20261203-serializer-map-r1/report.md`.
- **Steps 2 & 2b (XPC handshake, zero-copy `xpc_shmem`, booted `iconservicesagent` trace):**
  Built `XsimMetalHostSim.dylib` (with `metal_host_trampoline.S` tail-jump
  trampolines and `&_xpc_type_connection` libxpc check), `XsimXPCShmemWire.dylib`
  (`0xc000` -> `mach_vm_map`), and `metal-sim-server`. Under UID-0 Build C
  `darlingserver`, standalone `metal-sim-probe-sim` completed all three
  `messageType = 0` handshakes and zero-copy `4096B` `xpc_shmem` buffer
  transfers (`messageType = 1`). In an isolated booted clean display tree
  (`xsim-clean-metal-step2` / `metal-boot-r1`), `backboardd`
  (`XsimIOSurfaceHostSim`, `XsimHIDHostSim`, `XsimCASoftwareSim.dylib`) and
  `SpringBoard` booted cleanly while two `iconservicesagent` spawns (`pid=1089`,
  `pid=1323`) connected to `com.apple.metal.simulator.iconservicesagent`,
  completed all three `messageType = 0` handshakes, and sent `messageType = 1`
  (`1032`-byte quad index buffer over `4096B` zero-copy `xpc_shmem`) before
  aborting (`SIGABRT`/`SIGILL`) when `metal-sim-server` truthfully returned
  unsupported. Evidence:
  `.cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/report.md`.
- **Step 3 offline `metal2vulkan` & Mesa `lavapipe` readiness:** Updated host
  Rust to `1.100.1`, built read-only `/home/sal/repo/steelbrain/metal2vulkan`
  (`d8735b75f`) out-of-tree into `/mnt/DATA/xsim-linux-cache/m2v-target`,
  verified Mesa `lavapipe` (`libvulkan_lvp.so`, `1.4.354`) passes
  `metal2vulkan-runtime` device/headless-swapchain checks (`601` runnable
  `m2v_cpu_icd` tests passed; `253` runtime and `2` air failures are solely host
  `llvm-as` `19.1.1` on LLVM `21+` `.ll` fixtures), and decoded `121/121`
  functions across mounted Apple `.metallib` archives (`8/8`
  `SimStreamProcessorObjects`, `24/24` vertex + `31/36` fragment `RenderBox`,
  plus `53` `Visible`/`Extern` helpers needing pipeline linking). Evidence:
  `.cache/evidence/metal/20261203-m2v-lavapipe-check-r1/report.md`.

- **Step 3a (live `metal-vulkan-host` on Mesa `lavapipe` for buffers, queues & deletes):**
  Added native Linux worker `native/metal-vulkan-host/` (`metal2vulkan-runtime`
  on Mesa `lavapipe`), `native/display/metal_vulkan_ipc.h`, `AF_UNIX` IPC in
  `metal-sim-server`, and `--enable-vulkan-host` orchestration in
  `tools/run_metal_boot_trace.py`. On `xsim-clean-metal-step2` (`metal-boot-r2`),
  `iconservicesagent[1052]` stayed alive without crashing until teardown,
  allocated `bufferRef=1` (`1032B`) and `commandQueueRef=2, 3`, exercised
  async deletes (`1008`, `1000`), and emitted `374` `messageType = 8` calls
  (`op = 1` `newTextureWithDescriptor:` x `366` across 10 2D descriptors,
  `op = 3` `newSamplerStateWithDescriptor:` x `8`) before stopping cleanly on
  Step 3a's unsupported error reply. Evidence:
  `.cache/evidence/metal/20261203-step3a-vulkan-buffers-and-trace-r1/report.md`.

- **Step 3b — Pass 1 (live textures, sampler, `replaceRegion`, `MTLB` `functionIR` parsing & `1001..1005` deletes on Mesa `lavapipe`):**
  Extended `XMV1` IPC, `metal-vulkan-host`, `metal-sim-server`, and
  `tools/run_metal_boot_trace.py` (`92ba95d5`, `578a6277`, `2688dd29`) to back
  `messageType = 8` (`op = 1` texture, `op = 3` sampler, `op = 4`
  depth-stencil returning `4`-byte `replyData`), `messageType = 9`
  (`op = 2` `replaceRegion:`), `messageType = 10` (`getBytes:`),
  `messageType = 15` (`op = 15` `newFunctionWithRequest:`), `messageType = 12`
  `op = 1..4`, and `op = 1001..1003, 1005` deletes with per-process
  `IndexPool` reclaim (`13` Cargo tests offline, `27` Python unit tests offline).
  On `xsim-clean-metal-step2` (`metal-boot-r3`), `iconservicesagent[1053]`
  allocated `bufferRef=1` (`1032B`), `bufferRef=7` (`65536B`),
  `commandQueueRef=2`, `13` textures (`RGB10A2Unorm`, `RGBA16Float`,
  `RG16Float`, `R16Float`, `Stencil8`, `BGRA8Unorm`), sampler `ref=31` (`idx=1`),
  a `512B` `replaceRegion` upload (`seq=24` on `R16Float 16x16`), `16/16`
  `op = 1005` deletes, and parsed `17/17` live `MTLB` `functionIR` blobs across
  `9` unique shaders (`plane_color`, `filter_distance`, `filter_blur`,
  `primitive_image` families; offline `metal2vulkan --profile .../lavapipe.json`
  verified both vertex `MTLB`s to SPIR-V), advancing to `15`
  `messageType = 12, op = 14` (`newRenderPipelineStateWithDescriptor:`) calls
  before stopping on Pass 1's unsupported reply (`0` `.isdata` files generated
  yet; `0` SpringBoard `Failed to generate` errors). Also observed at `seq=70`
  (`peer=1`) that `handle_peer_event` treated `event=0x0 desc=<null>` as a
  process exit and released `process_ref 1` early before `6` in-flight `peer=2`
  texture calls (`seq=71..77`); Pass 2 will guard `event == NULL` / multi-peer
  teardown and implement `messageType = 12, op = 14`. Evidence:
  `.cache/evidence/metal/20261203-step3b-pass1-textures-samplers-r1/report.md`.
- **Step 3b — Pass 2 (live render pipelines `op = 14`, multi-peer refcounting & `> 16 KiB` `OS_xpc_data` wire on Mesa `lavapipe`):**
  Implemented `CompactPropertyList` + `SerializedObjectList` decode and Vulkan graphics pipeline compilation (`messageType = 12, op = 14`, `XSIM_MVH_OP_NEW_RENDER_PIPELINE = 13`, `op = 1007` delete, constexpr sampler index allocation/reclaim) in `native/metal-vulkan-host` (`5e284e1d`, `16` Cargo tests including `15/15` captured Pass 1 pipelines on `lavapipe`), added `MACH_MSG_TYPE_PORT_SEND` (`> 16 KiB` / `0x8000`) `OS_xpc_data` deserialization in `native/xpc_shmem_wire.c` plus per-peer `process_ref` retain/release and `op = 14` dispatch in `native/display/metal_sim_server.c` (`4125def8`), and updated `tools/run_metal_boot_trace.py` + `tests/test_metal_sim_step2.py` (`c769389e`, `29` Python tests). On `xsim-clean-metal-step2` (`metal-boot-r4`, after two early pre-Metal `SIGILL` spawns `[1049]`/`[1155]`), `iconservicesagent[1254]` connected across all three peers with `0` null events, stayed alive `~86s` until shutdown through `141` XPC messages across `9` message types (`4` buffers, `1` queue, `31` textures, `2` `op = 1001` deletes, `2` samplers, `3` depth-stencil states, `3` `replaceRegion:` uploads including `192,176B` via `MACH_MSG_TYPE_PORT_SEND`, `35/35` `MTLB` `functionIR` parses, `28` `op = 1005` deletes), compiled **`24/24` `op = 14` render pipelines cleanly on Mesa `lavapipe`** across `12` labels (`plane_color`, `path_edges`, `path_interior`, `path_exterior`, `accumulator_coverage`, `primitive_color`, `custom_effect:clampToEdges_v1`, `filter_distance`, `filter_blur`, `primitive_image`, `plane_image_stretch`, `alpha_effect`), and advanced to **`3` `messageType = 6` (`submitCommandBuffers:count:`) submissions** (`60` `64 KiB` segments total, logged/dumped without execution or `100/101` callbacks yet) plus `2` `messageType = 12, op = 7` (`newTextureViewWithPixelFormat:`) requests returning unsupported. Clean teardown verified (`release_process rc=0`, `shutdown idle=true`). Evidence:
  `.cache/evidence/metal/20261203-step3b-pass2-render-pipelines-r1/report.md`.
- **Step 3b — Passes 3 & 4 (command execution, `op = 7` texture views, `messageType = 13` IOSurface textures & full-color `.isdata` icons on Mesa `lavapipe`):**
  Implemented `messageType = 12, op = 7` (`newTextureViewWithPixelFormat:`) and `op = 33/34` texture alignment queries, command-buffer segment trimming (`header.h0`) & Vulkan `Render`/`Blit` command execution on `metal-vulkan-host` (`lavapipe`), buffer `sync_in`/`sync_out`, and unsolicited `messageType = 100/101` completion replies (`52d4a457`, `209b9aad`, `acef6bf5`, `5ee76ad9`, `c62a81c8`, `92d4a95f`), yielding `47` non-zero compressed `ISTC` `layerData` textures via `getBytes:` in `metal-boot-r7` (`.cache/evidence/metal/20261203-step3b-pass4-zero-diag-r1`) while isolating empty `+0x30` bitmaps to missing `IOSurface.Remote` + `messageType = 13` support. Pass 4 then activated `XsimIOSurfaceHostSim` + `XsimXPCShmemSim` inside `metal_host_compat.c`, added RenderBox packed formats (`'RGhA'`, `'R10k'`, etc.) and truthful `IOSurfaceGetBytesPerElement` in `XsimIOSurface.dylib` / `iosurface-remote-server` (frozen `display-provider` `0bf5f7ed`), and added GPU-written texture tracking + `Shared` storage (`2a974028`) and `messageType = 13` (`newTextureWithDescriptor:iosurface:plane:`) + pre/post-submit IOSurface sync & writeback (`c28376b5`, `3654b1cf`). In live `metal-boot-r8` (`xsim-clean-metal-step2`, `iconservicesagent[1040]`, `390.12 s`), all `942` messages (`0` errors) and `27/27` command buffers (`status = 4, error = 0`) completed cleanly alongside `16` `IOSurfaceCreate` (`0x0`), `20` `messageType = 13` `'RGhA'` textures, `11/11` non-zero GPU->IOSurface writebacks, `0` `IOSurface.Remote` lookup errors, and `0` SpringBoard `"layer data size zero"` warnings. Both captured `192x192` fp16 `.isdata` files carry `BOMStore` `layerData` and full-color Liquid Glass pixels vs the `2026-11-20` software baseline: `Messages` (`3D0A9CB9`, `85,144 B` `layerData`) shows a crisp frosted-white bubble (`center=[219, 246, 223]`, `7,013` px `min>=220` vs `0` faded `[48, 203, 74]`) on green `[40, 193, 66]`; `Safari` (`537BE18E`, `139,320 B` `layerData`) renders the vivid red compass needle (`(120,64) = [255, 40, 61]`, `max_red_excess = 222.0`, `843` red px vs `0` faded `[75, 173, 246]`). Component icon-rendering milestone only; `backboardd` QuartzCore compositing remains on `XsimCASoftwareSim.dylib` until Metal Step 4. Evidence:
  `.cache/evidence/metal/20261203-step3b-pass4-iosurface-r1/report.md`.

## Live: check 4 evidence complete; Settings General opens, second launch works, 2026-11-10

Provider a8379c19, prefix `display-combined-r27-prefix`, with the controller's
fixed 790 s home deadline replaced by a progress-based stop (db7f572c). Lifetime
A: home at 513 s, Settings tap, General tap, OCR "General" and "About", frames
changing over 109 s, clean shutdown (four services tracked-clean SIGKILL,
SpringBoard and Preferences on SIGTERM). Lifetime B from A's saved data: home at
505 s, Settings opens again. Acceptance checks 2 and 4 passed by coordinator
decision in the same commit as this entry. Evidence
`.cache/evidence/display-settings-progress-20261110-r28/report.md` (OpenAI
gpt-6.1-sol; commit db7f572c).

## Live: fewer pauses on provider a8379c19; boot stopped by our home deadline, 2026-11-10

Provider a8379c19 (pending-continuation and timer-expiry starvation fixes,
e3c3c7d5) on new prefix `display-combined-r27-prefix`. Host registration
passed in 11.6 s. SpringBoard logged five pauses of 9 s or more (r25: 17) and
reached home-screen controller initialization; the controller's 790 s deadline
then requested shutdown at 798 s with Qt still showing the Apple logo. r20b
reached home at 530 s and r18 at 790 s, so the deadline is too tight to call
this an Apple failure. Shutdown: containermanagerd_system, containermanagerd,
lsd and systemstatusd SIGKILLed at once as tracked clean, SpringBoard exited on
SIGTERM, no 10 s fallback. Shutdown data saved. Evidence
`.cache/evidence/display-settings-r2-20261110-r27/report.md` (OpenAI
gpt-6.1-sol; commit f961e4d4).

## Live: darlingserver aborts at thread.cpp:505 under debug logging, 2026-11-10

Same combined provider f18f8bed and prefix `display-combined-r25-prefix`, with
`DSERVER_LOG_LEVEL=debug` and /proc sampling of notifyd and SpringBoard.
darlingserver aborted at `thread.cpp:505` (pending call versus continuation)
before a qualifying 9–12 s log pause occurred, so the pause's cause is still
unmeasured. Partial results: SpringBoard Mach waits of 14.9 s and 22.5 s ended
right after backboardd sent to it; notifyd had three semaphore waits that timed
out after about 9.4 s while SpringBoard's main thread was in a futex wait. This is
the intermittent `pendingcall` abort listed as a side item on 2026-11-10; it now
stops a boot on the chain. Evidence `.cache/evidence/display-notify-pause-20261110-r26/report.md`
(OpenAI gpt-6.1-sol; commit b387192d).

## Live: launchd_sim fixed and shutdown clean; 10 s log pauses remain, 2026-11-10

Combined provider f18f8bed (shutdown fixes, vm_remap with its simulator helper,
timer earliest-deadline rearm; c32540d0) on new prefix
`display-combined-r25-prefix`. Original launchd_sim stayed up and host
registration passed in 26.8 s. SpringBoard logged 17 pauses of 9–12 s and
had not reached home at the 791 s deadline, so there was no Settings tap or
second lifetime. At shutdown, containermanagerd_system, containermanagerd,
lsd and systemstatusd were all killed at once as tracked clean (as XNU does);
none needed the 10 s fallback. The timer rearm fix therefore did not remove
the pauses. Evidence `.cache/evidence/display-settings-combined-20261110-r25/report.md`
(OpenAI gpt-6.1-sol; commit 2cff8cd3).

## Live: bisect puts launchd_sim's abort on the vm_remap change; the 10 s notify waits return, 2026-11-10

Two short lifetimes. On e823a27e (prefix `display-remap-r23-prefix`) original
launchd_sim and its trampoline tank exit with wait status 134 (SIGABRT); the
server log shows `sigexc_handler(6)` for both after their last call
(task_self_trap); the code that raised the abort is not yet identified. On
eca095f4 (shutdown fixes only, new prefix `display-shutdown-r24-prefix`) host
registration succeeds in 12 s, but SpringBoard's log lines again arrive 9–12 s
apart, as in r19, and the controller stopped at its home deadline after
2426 s, with no home and no tap; no test run or hook was active at launch. At
that shutdown, the user containermanagerd and lsd were SIGKILLed at once
(tracked clean, as XNU does), containermanagerd_system still waited for the
10 s fallback, and systemstatusd had not started. Evidence
`.cache/evidence/display-launchd-death-20261110-r24/report.md` (OpenAI
gpt-6.1-sol; commit 043824ae).

## Live: host bootstrap registration fails before launchd_sim, 2026-11-10

Provider e823a27e (vm_remap fixed/overwrite on top of the shutdown fixes;
merges ae8d794d, e1b17c16) on new prefix `display-remap-r23-prefix`. The first
preparation failed in the Darling loader because the receiver omitted the new
`libxsim_process.dylib`; fixed in c2ba1433. The corrected attempt reached
original liblaunch_sim's host registration: find returned -308, register
returned 1102, and the registrar exited 1 after 2.8 s. No original simulator
process started, so neither the General page nor the shutdown behaviour of the
four services was measured. Evidence
`.cache/evidence/display-settings-general-20261110-r23/report.md` (OpenAI
gpt-6.1-sol; commit c2ba1433).

## Live: the Settings crash is in AttributeGraph's arena growth, 2026-11-10

Same provider and prefix as r21. The detached runner attached the qualified
observer to original Preferences, tapped General and caught SIGSEGV (si_code 2,
a write to a page without access) at 0x7b0965212008. The pc maps to original
`AttributeGraph` `AG::data::table::alloc_page+0x277` (instruction bytes match
the read-only image) initializing a 512-byte graph page beyond its 1 MiB shared
mapping. Static analysis traces the lost growth reservation to darlingserver's
shared `vm_remap`, which ignores the fixed destination and `VM_FLAGS_OVERWRITE`.
The live child was stopped by Codex's cyber filter after launch; the capture
finished on its own (attempt record `.cache/evidence/filter-stops-20261110/r22-attempts.md`).
Evidence `.cache/evidence/display-settings-general-fault-20261110-r22/analysis.md`
(OpenAI gpt-6.1-sol; checkpoint 9889827b).

## Live: Settings crashes after a tap on General, 2026-11-10

Same provider and prefix as r20b. Settings opened again (handshake +118 s, scene
ready +230 s, content in Qt +259 s after the home tap). A tap on the General row
went through the Qt input socket and the Indigo Mach event path; 19.1 s later
launchd logged original Preferences exiting on SIGSEGV. No General page was
captured. Shutdown was recorded; the planned second boot was skipped under the
first-failure rule. No fault address was captured. Evidence
`.cache/evidence/display-settings-interact-20261110-r21/report.md` (OpenAI
gpt-6.1-sol; commit e900d080).

## Live: original Settings renders in the Qt window, 2026-11-10

On provider 3c447d0b (XNU-matching signature registration) and prefix
`display-blobsig-r19-prefix`, with no test run or hook on the host, SpringBoard
reached home in 530 s. One Settings tap: SpringBoard sent the scene create at
+121 s, original Preferences' FrontBoard handshake arrived at +122 s, the scene
became ready at +214 s, and the first Settings content reached Qt at +239 s.
The window shows the Settings title, Apple Account card and General,
Accessibility and the other rows (`large/frames/000066-43-periodic.window.png`);
row icons are grey placeholders. SpringBoard's timezone notify check stayed
fast, so r19's 10 s log waits were specific to that run, which overlapped a
test hook (static report `.cache/evidence/display-notify-check-20261110/report.md`).
Attempt 1 of this round (`...-r20/report.md`) was stopped at 291 s by a shared
stop marker, fixed in 727c6ca1. Evidence
`.cache/evidence/display-settings-clean-20261110-r20b/report.md` (OpenAI
gpt-6.1-sol; commits 727c6ca1, 1bd80ba1). Check 4 remains open: it also needs
an interaction inside the app, continued rendering and a second launch.

## Live: SpringBoard's log calls wait 10 s each on the XNU-matching verifier, 2026-11-10

Provider 3c447d0b (signature registration hashes only metadata, as XNU does;
commit 496ab51a) on new prefix `display-blobsig-r19-prefix`. SpringBoard never
reached home in 45 minutes (r18: 13m10s), so there was no Settings tap. One
qualified stack snapshot placed SpringBoard's main thread in `_os_log_impl` →
`localtime_r` → `notify_check_tz` → original `notify_check+0x350`, then a Mach
wait; 207 gaps between log lines measure 9–12 s (median 10.17 s). notifyd was
mapped and reported running. The boot started while the test child's pre-commit
hook was still running, so the run is not a clean comparison with r18.
Evidence `.cache/evidence/display-settings-blobsig-20261110-r19/report.md`
(OpenAI gpt-6.1-sol; commit 8ac6837b).

## Note: 60x fewer verifier reads do not get Settings to its handshake, 2026-11-10

Same symptom as r17 (not a new round). With provider 16648a8f (16 KiB verifier
reads, commit 8c4b3bcb) on new prefix `display-readahead-r18-prefix`, original
Preferences still has no FrontBoard handshake 300 s after the tap; its one
startup thread is still verifying framework signatures and mostly waiting for
filesystem pages. SpringBoard reaches home in 13m10s against 15m15s before.
Evidence `.cache/evidence/display-settings-readahead-20261110-r18/report.md`
(OpenAI gpt-6.1-sol; commit f8a0232a).

## Live: Settings stalls in our signature verifier before its handshake, 2026-11-10

SpringBoard's logs show no workspace handshake from Preferences, so its scene
stays preparing (static decompile: `.cache/evidence/display-settings-scene-decompile-20261110/report.md`).
Passive `/proc` sampling of Preferences for 167 s after exec found one thread,
almost always in `sys_pread_nocancel` or a page-cache wait; one qualified stack
snapshot placed it in `read_exact` → `read_from_darling` inside our injected
verifier, reading 256 bytes at offset 0xb50000 of original `MIL.framework/MIL`.
Reads advance, so this is slowness, not a deadlock. `native/codesign.c:121-131`
hashes each page in 256-byte chunks for fcntl 83/97 (`F_ADDFILESIGS_FOR_DYLD_SIM`,
`F_ADDFILESIGS_RETURN`, XNU `bsd/sys/fcntl.h:349,361`). Attempt 1 of this round
(`.cache/evidence/display-settings-handshake-20261110-r17/report.md`) was lost
when its agent turn was interrupted; the host side is now launched detached
(commit 594bf0d0). Evidence `.cache/evidence/display-settings-handshake-20261110-r17b/report.md`
(OpenAI gpt-6.1-sol; commits 2a9cf717, 594bf0d0).

## Live: fixed runtime root; original Settings executes, scene stays preparing, 2026-11-10

Original xpcproxy_sim now spawns Settings: launchd reports `Successfully spawned
Preferences`, and runningboardd builds Program `.../Applications/Preferences.app/Preferences`.
Every second boot now binds its current overlay at one fixed root (the persisted
r8 path) before launchd starts, so saved data never points at an empty path.
The static decompile showed both path defects had one cause: Foundation clears
the directory bit when `stat` of the bundle fails, and the relative URL then
drops `Preferences.app/` (`.cache/evidence/display-settings-path-decompile-20261110/report.md`).
The saved LaunchServices store was correct and was not rebuilt.
SpringBoard registers `com.apple.Preferences-default` as Foreground with content
state preparing; the last frame before stop is black. A passive process census
(20 original lifetimes with image SHA-256, argv, start and exit) rides along for
checks 1 and 2. Evidence `.cache/evidence/display-settings-fixedroot-20261110-r16/report.md`
(OpenAI gpt-6.1-sol; commit 78bc688e). Attempt 1 was lost to a stop-detector
defect, fixed and tested before attempt 2. Check 4 remains open.

## Live: dataless-iopolicy kernel; Settings spawn reaches ENOENT on a persisted r8 overlay path, 2026-11-10

Evidence `.cache/evidence/display-springboard-launch-20261109-r15/report.md`
(OpenAI gpt-6.1-sol; commits 752a7646, ce844582, d447432e and 6c46a83f; brief
SHA 14993691…). Kernel cb54fdc0 (dataless iopolicy), on the new prefix
`display-dataless-r15-prefix`. Three lifetimes, each a fresh copy of r8's
pristine data. Two observer defects were fixed between attempts:
- pseudo-mappings;
- the adapter's six-argument ABI and the return-site mapping hashes.

The qualified spawn observer captured the Settings xpcproxy_sim's adapter
request:
- flags 0x4240 (SETEXEC);
- apptype 0, QoS clamp 0;
- Darwin role 1, options 0x4, dataless policy 2;
- path and argv0
  `/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay/Applications/Preferences`.
The raw return was -2 (ENOENT). There is no attribute rejection any more.

Original xpcproxy (196575f6…) then checks the program with access(X_OK) at
0x100002e32. That fails with errno 2, xpcproxy logs INIT 111 and exits 78.

Coordinator observation: the host's r8 overlay `Applications` is an empty
directory. `prepare_applications_bind` stages it as a mountpoint for a
read-only bind of the original Applications, which each run installs only
on its own overlay. The migrated data persists r8's paths (the LS csstore
among them), so second boots look for apps at an unbound path. The r16
worker is verifying this. Cleanup: no live originals or server remain; 32
defunct GDB entries are left in xsim-display.

## Live: Darwin-roles kernel; Settings passes the trampoline spawn, xpcproxy's exec of Preferences fails with 45, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r14/report.md`
(OpenAI gpt-6.1-sol; commits f41b67c6, 4757e5ad and 526e18e5; brief SHA
e3b02093…). Kernel 7a0725a1, on the new prefix `display-roles-r14-prefix`.
Three outer attempts:
- attempt 1 failed before the runtime started;
- attempt 2's private Xvfb `:2` could not be opened; it was fixed with
  `-noreset`;
- attempt 3 is the measured lifetime.
Home came at 811 s. One Settings tap.

At +61.9 s, launchd_sim logged `xpcproxy_sim spawned with pid 2272`, with
SPAWNED code 0. The focal-role trampoline rejection from r13 is gone. At
+106.9 s, the original xpcproxy_sim (196575f6…, Linux 34373) logged
`Service could not initialize: posix_spawn(.../Applications/Preferences)`
and `xpcproxy_sim + 12007 ... 0x2d`, then exited 78. Runningboardd reported
`spawn failed, error=45`. The job dictionary is as in r13; the exact refused
attribute was not traced. No Settings UI appeared; the frames show black,
then home again with the clock at 8:27.

Spotlight:
- role-3 jobs also pass the trampoline and fail at the same xpcproxy stage;
- other Spotlight jobs carry Darwin role 6 (DARWIN_BG), which is not
  admitted, and fail with `trampoline spawn failed: 45`;
- no role-4 job was emitted.
Cleanup restored the providers.

## Live: workqueue kernel; Settings launch reaches runningboardd and fails with role-1 error 45, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r13/report.md`
(OpenAI gpt-6.1-sol; commits 6a0347fe, c02f3f81 and 3e945e4b; brief SHA
5fc15dc0…). Kernel 7374b1bc (workqueue worker growth), display 6a2b15f7, a
second boot from a copy of r8's pristine data, one Settings tap. Home was
received 820 s (13.7 min) after launch.

From the tap:
- +22.2 s: `Touches began`;
- +22.8 s: `Launching application com.apple.Preferences`;
- +26.8 s: `Asked to bootstrap`, then `Bootstrapping app<com.apple.Preferences>`;
- +26.9 s: RBS `Sending launch request`;
- +36.3 s: runningboardd builds the job (20 keys, including
  ProcessType=SystemApp, InitialTaskRole=1, UserName=mobile,
  MaterializeDatalessFiles=true, `_LaunchType`=3, RootedSimulatorPath and a
  Program in the overlay's `Applications/Preferences`);
- +36.7 s: `submitAndStart ... spawn failed, error=45`.

The workqueue samples are consistent with idle-worker reuse: the bucket had
15 workers and 10 busy, and the pool was at 42. Some observer coverage was
lost: the FrontBoard observer joined a widget's process instead of Settings',
and it stopped at its coverage-record limit. The frames show black with the
home indicator. The runtime exited 0 and the providers were restored.

The "bootstrap block never runs" blocker is cleared; its root cause was our
workqueue backend never growing for busy buckets.

## Live: futex kernel; tap handled in 1.3 s, FrontBoard's bootstrap block is enqueued but never runs, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r12/report.md`
(OpenAI gpt-6.1-sol; commits 4593c3e3 and ad45855b; brief SHA 52e23c4c…).
Kernel 1e85f2cd (futex workloop lock plus warning rate limit), display
6a2b15f7, a second boot from a copy of r8's pristine data, prefix
`display-perf-after-prefix`. Private Xvfb, no mirror, one Settings tap, one
lifetime. Home was recognized at 24m28s; that is slower than the perf run's
12m47s, with observers and conditions differing.

The Settings tap went down at 18:51:24.05 UTC. SpringBoard logged `Touches
began` 1.3 s later (r11: about 50 s), `Launching application` at +1.7 s, and
`Asked to bootstrap` and `Creating process` at about +12.2 s.

The qualified FrontBoard observer (dc2664df, requalified 7/7) saw the
constructor return, then the enqueue call at FrontBoard 0x565ec 0.36 s
later, for manager 0x6000036b4210 and process 0x71d125d74b70. Block entry
(0x56639) never fired in the 180 s bracket, and neither did any later site:
manager lock, bootstrap, recursive lock, `_bootstrapAndExec` or RBS. At
enqueue and at the end, the manager lock word was 1287 and then 0, and the
process bootstrap and recursive locks were 0, so no FrontBoard lock is held.

The all-thread snapshot covers 162 threads, of which 161 have their top PC
at the same address (0x71d1bfe19f4b). It is not yet symbolized; per the perf
run it is plausibly the shim's syscall-return path. Frames after the tap are
black. No Settings bootstrap, RBS request or runningboardd job appeared. The
runtime exited 0 and the providers were restored. The outer wrapper hit a
PermissionError on an existing marker (fixed in ad45855b), and the HID
debugger had a cleanup error.

The touch lag is cleared by the futex lock: 1.3 s against about 50 s.

## Offline: both app launches stop after FrontBoard creates the process, before "Bootstrapping", 2026-11-09

Evidence `.cache/evidence/display-app-launch-trace-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 88fe99d0).

From r11's SpringBoard log (FrontBoard runs inside SpringBoard), both
launches got to the same point:
- `Asked to bootstrap a new process` for `app<com.apple.Preferences>` at
  16:56:33.6 UTC, and for mobilecal at 16:59:42.9;
- `Creating process (sync=false)`;
- a workspace created for the process with an `<invalid>` handle.
None reached `Bootstrapping ...`, and no runningboardd request followed.
Calendar's tap later interrupted the Settings transaction, which then logged
"Completed after 88.63s".

In original FrontBoard (14faf5ae…), the path after that log is:
- `_bootstrap_consumeLock_addProcess:` dispatch_asyncs a block (0x56591–0x565ec)
  to the concurrent queue `com.apple.frontboard.process-manager.bootstrap`;
- the block (0x56639) takes the manager lock (+0x48), then the process
  bootstrap lock (+0x7c), then the recursive lock (+0x70);
- `_bootstrapAndExec` (0x2a943) logs "Bootstrapping" and sends the
  `RBSLaunchRequest`.

So the stall is somewhere between the constructor tail or enqueue and
`_bootstrapAndExec`: queue delivery, the manager lock or the process locks.
Which one is unmeasured. Runningboardd shows a working connection from
SpringBoard (the Spotlight requests) and no Preferences or mobilecal request.
The SpringBoard CPU saturation observed during r11 (about 7.5 cores of user
time) is a candidate common cause, not established. A four-breakpoint
rotating observer is designed but not yet qualified.

## Live: taps reach SpringBoard on the named-create kernel; app launch starts, but no spawn reaches runningboardd, 2026-11-09

Evidence `.cache/evidence/display-springboard-input-20261109-r11/report.md`
(OpenAI gpt-6.1-sol; commits 59f43ba0, e70bda9f, 6e0b4243 and b809fc74; brief
SHA 075980d4…). Kernel 705d45a9 (named-create memory entries), on a fresh
prefix `display-recorder-r11-prefix`. Second boot from a copy of r8's
pristine shutdown data. Two original lifetimes: in attempt 1 the HID observer
missed IOKit's versioned path, so no tap was sent. Attempt 2 is the capture.

Backboardd no longer logs `unable to make mach memory entry`. For
SpringBoard's connection, CopyQueue returned a queue (0x7fcfa1707ac0), and
every enqueue and caller return was 0. Backboardd and SpringBoard map the
same 20 KiB `memfd:xsim-named-create`, and their queue head and tail advance
together. There was no "Digitizer event dropped".

Settings tap at 16:53:34 UTC. SpringBoard logged touch began at 16:54:24,
`Icon tapped` at 16:54:29, and `Launching application com.apple.Preferences`
at 16:54:30. The roughly 50 s handler lag fits the observed CPU saturation.
Calendar tap at 16:55:49: `Launching application com.apple.mobilecal` at
16:57:40.

Neither app produced a runningboardd spawn request, a generated job or a
spawn result. Two Spotlight jobs did reach runningboardd and failed with 45:
InitialTaskRole 3 at 16:53:49, and role 4 at 16:57:00.

Frames: the home screen, then a blurred zoom-out of the home screen, then
black with the home indicator (`000017-13`, `000019-18` and `000021-24` under
`/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r11-attempt2/frames/`).
No -70 abort. Cleanup restored the accepted providers.

The `Digitizer event dropped` blocker is cleared (root cause: refused
named-create memory entries).

## Offline: dropped taps trace to a missing HID event queue (named-create memory entry refused), 2026-11-09

Evidence `.cache/evidence/display-hid-dispatch-error-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 082bc517). In original IOKit (4cac30af…),
`IOHIDEventSystemConnectionDispatchEvent` (0x8a358) starts with
0xE00002BC. It returns that unchanged when `CopyQueue` gives null (0x8a3a2).
Queue-full, timeout and bad-port paths return other codes.

The queue is null because `IOHIDEventQueueCreate` (0x8769f) calls
`mach_make_memory_entry_64(..., 0x60003 = NAMED_CREATE|PURGABLE|RW, ...)`.
Backboardd logged that call failing with 0x2e. Our provider's
`duct-tape/src/memory.c:687-705` accepts only SHARE/COPY.
`_io_hideventsystem_queue_create` (0x8d865) still returns 0, so SpringBoard's
connection registers (bundleID com.apple.springboard, pid 100) without a
queue. The `(null)` destination name is a separate Sandbox-preflight label,
not a registration failure.

Kernel is implementing NAMED_CREATE truthfully (kernel r1, 2026-11-09).

## Live: first real taps reach backboardd; delivery to SpringBoard fails with 0xE00002BC, 2026-11-09

Evidence `.cache/evidence/display-springboard-input-20261109-r10/report.md`
(OpenAI gpt-6.1-sol; commits 00fdc14f, 95b0c2e1 and f1f5bbd6; brief SHA
5778dff8…). This is r9's composition: kernel 0faf6d92, display 6a2b15f7, the
IconServices job, and a second boot from a fresh copy of r8's pristine
shutdown data. The viewer ran on a private Xvfb `:2`, with a view-only
mirror on the user's `:1`. No input went to `:1`. Migration completed at
about 7.8 min and home at about 18.7 min. The first minute callback came at
15:40:47 UTC, before the taps.

Two XTEST taps went to the viewer: Settings at 15:41:05 (window 368,372,
normalized 0.848/0.465) and Calendar at 15:44:43. For each, Qt sent
down/up. The Indigo bridge sent the four packets, and original SimulatorHID
(0647ca27…) in original backboardd (f4e3c56c…, Darwin 99) decoded them as
type-11 digitizer events with matching coordinates. Backboardd logged the
contact, a hit test inside the 390×844 region, and the destination
`(null).100 contextID C5B4EDC1`, which is SpringBoard's Darwin PID. Then it
logged `IOHIDEventSystemConnectionDispatchEvent error:0xE00002BC -- Digitizer
event dropped`: four times per tap, two destinations per phase.

No launch request for Settings or Calendar appeared in the SpringBoard,
FrontBoard or runningboardd logs, and the frames show no zoom or app
content. 0xE00002BC is the generic kIOReturnError
(`iokit/IOKit/IOReturn.h:136-144`), so the failing backend is not yet
identified.

Separately, a Spotlight startup launch failed before the taps with POSIX 45
and `InitialTaskRole` 4. At 15:54:16, 13 minutes after the first tap,
SpringBoard took SIGILL in a CoreFoundation/Foundation/CoreUI/UIKitCore
chain. No link to the taps is shown. The minute clock kept ticking with
delays until then. 30 frame pairs were saved. Cleanup restored the accepted
providers; one orphaned GDB zombie was reaped by restarting only
xsim-display.

## Live: second boot reaches home in 18.5 min; SpringBoard's clock ticks every minute and the screen keeps updating, 2026-11-09

Evidence `.cache/evidence/display-springboard-secondboot-20261109-r9/report.md`
(OpenAI gpt-6.1-sol; commits e9f32ecd and 539156f7; brief SHA 0b6d8120…).

Unchanged r8 providers (kernel 0faf6d92, display 6a2b15f7, IconServices
job) on prefix `display-recorder-r8-prefix`. The device data was a reflink
copy of r8's shutdown snapshot; the snapshot itself was verified pristine
afterwards. Only generated paths were relocated; five Apple-written files
naming the r8 tree were left as they were. There was one attempt, with load
1.3 at launch and the viewer on the desktop `:1`.

Second boot, timed from launch:
- 127 s: SpringBoard is born;
- 395 s: `checkIn(first)`;
- 474 s: `FBSServiceMilestoneDataMigrationCompleted` (r8 took about 77 min,
  r7 38 min);
- 1,111 s (18.5 min): the home screen appears.
Original datamigrator ran, but no long plugin pass was seen.

All seven SpringBoardFoundation `mk_timer_arm_leeway` calls returned 0
(port 215835, flags 3, leeway 0). The first deadline was 14:52:59.97 UTC; CF
delivered it at 15:01:17.73, 497.761 s late. The first home image therefore
showed the stale time 2:52. Through that wait, the 2 s samples show the main
thread in Linux recvmsg on fd 1023; expiration and the queue are unmeasured.

Then, at each boundary from 15:02 to 15:06, the whole chain ran: CF delivery
(1.3–2.2 s late, including observer overhead), `_onMachTimer`, a re-arm
returning 0, and `_updateTimeItemsWithDate:`. Each minute had a new SFB
presentation, and the frames read 3:02, 3:03, 3:04, 3:05 and 3:06 (OCR and
visual check; for example `large/frames/000015-13-periodic.png` and
`000019-17-periodic.png`).

The r4 stop, where backboardd presented nothing new because SpringBoard
changed no layers, is cleared. Its root cause was Mach trap 95 missing from
our client library (kernel 0faf6d92). The server did not abort: zero
pending-call diagnostics in 6.8 M new log lines. The final census shows no
server, originals, debuggers or zombies.

## Live: trap-95 kernel lets SpringBoard's minute timer arm (0); run stopped before home, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r8/report.md`
(OpenAI gpt-6.1-sol; commits 36310289 and 0bf9c964; brief SHA 86ccc62c…).
Kernel 0faf6d92 (trap 95 routed), with both timer adapter libraries
installed. Original SpringBoard mapped the overlay adapter. Prefix
`display-recorder-r8-prefix`, fresh device data, one attempt, viewer on the
desktop `:1`.

Migration completed at 4,623 s, slower than r7's 2,306 s. At 14:25:22.705 UTC
SpringBoard armed with port 291639, flags 3, deadline 196295361577971 and
leeway 0, and the raw return was 0. In r7 the same call returned 5. The
deadline was 14:25:59.967 UTC. The controller's inherited ten-second
missing-delivery grace began cleanup at 14:26:13, 14 s after the deadline.
There was no CF callback, `_onMachTimer` or re-arm before that. The screen
still showed the Apple logo; the last presentation is in 14:21.

This is a premature stop by our controller, so callback delivery is
unmeasured and nothing is counted. The server did not abort: there are zero
pending-call diagnostics in 36.8 M new log lines. 11,833 presentations and
79 frame pairs, with no recorder errors. Migration-complete and shutdown
data snapshots are retained under `large/data-snapshots/`, in the r8 prefix
lineage.

## Live: SpringBoard's minute-timer arm returns KERN_FAILURE; home screen on the user's desktop, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r7/report.md`
(OpenAI gpt-6.1-sol; commits a5da8110, 5575477a and d8d94e56; brief SHA
4a96d527…). The composition is r6's with diagnostic kernel f6b20f0e, on
prefix `display-recorder-r7-prefix`. There was one runtime attempt; the
controller exited 0 after 3,412 s.

The server did not abort this time, so the pending-call diagnostic did not
fire. Migration completed at 2,306 s. The home screen was recognized at Unix
1794227799.97; the user watched it on the host desktop (`:1`).

The qualified SpringBoard observer recorded:
- the deadline sample, from continuous time 189078073367465 with timebase
  1/1;
- the arm at 0x1f666: port 280347, flags 3, deadline 189095361578095,
  leeway 0;
- the raw return at 12:25:42.810 UTC: 5, which is KERN_FAILURE
  (`osfmk/mach/kern_return.h:94`).

There was no second arm, no CF callback (0x1f5c6) and no `_onMachTimer` at the
12:37, 12:38 and 12:39 boundaries. A later `_updateTimeItemsWithDate:` from an
uncaptured caller moved the clock from 12:25 to 12:37 at 12:37:09. Main-thread
samples sit in recvmsg on fd 1023. The queue reader failed all three
attachments on GDB C++ type lookup, so the queue count is unmeasured; with a
failed arm it is moot.

Frames: 50 frame/window pairs from 5,133 presentations, with no recorder
errors. Migration-complete and shutdown reflink snapshots of the device data
are retained under `large/data-snapshots/` for a later second-boot round.

IconServices:
- iconservicesagent ran four times; three of those runs exited with SIGSEGV;
- SpringBoard's `com.apple.iconservices` connection failed with
  NSCocoaErrorDomain 4097;
- SpringBoard's iconscache container query succeeded, so the code-signing
  identity fix worked for that query;
- the icons remain placeholders.

Cleanup: zero servers and originals. Three orphaned GDB-helper zombies were
cleared by restarting only xsim-display.

## Live: server abort during migration ends r6; IconServices spawns, crashes once, restarts, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r6/report.md`
(OpenAI gpt-6.1-sol; commits 405fb48c, 51afa576, 24f82f39, fbbcf21a and
f1f348c4; brief SHA 8e5cb01f…).

Composition `display-recorder-composition-20261109-r6` (display 6a2b15f7,
kernel 0858ed08, IconServices job; prefix `display-recorder-r6-prefix`). There
were two attempts. Attempt 1 was stopped after 151 s because the daemon
loader/home paths still named the r4 tree. The paths were relocated and attempt
2 ran.

At 3,258 s, darlingserver PID 110797 aborted with SIGABRT: `terminate ...
std::runtime_error: Thread's pending call overwritten while active`. That
exception is thrown by `Thread::setPendingCall` when a call that is not
InterruptEnter arrives while the thread already has a pending, undispatched
call. The calling thread and the call were not captured. Original SpringBoard
(e16fd052…) had logged `checkIn(first): (waits for migration:YES)`, a
database seeding wait and `databaseWasRebuilt`, but no migration completion.

The clock observer was qualified against a synthetic program and its four
sites were authenticated in SpringBoard. No arm was reached, so nothing about
the timer was measured.

The recorder repair held: 48 frames, no errors, no rejected headers. The last
frame (seq 9162) shows the progress bar without the logo.

IconServices, from logs only:
- lsd's lookup spawned iconservicesagent in the user/1000 domain;
- that agent (Darwin 561) exited with SIGSEGV after about 63 s;
- a second instance (636) started;
- lsd's own `systemgroup.com.apple.lsd.iconscache` query succeeded.
SpringBoard's own lookup and container query were not reached. The closing
audit shows zero servers, originals and zombies.

The user watched this run live through a view-only ffplay mirror of the
viewer's Xvfb (`:2`) on the desktop. Future runs put the viewer on the host
desktop.

## Offline: SpringBoard's minute clock is a Mach timer that never re-arms; recorder repaired; r6 composition staged, 2026-11-09

Evidence `.cache/evidence/display-springboard-clock-mechanism-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 8238ce36) and
`.cache/evidence/display-recorder-composition-20261109-r6/report.md` (commit
fb935112). This is offline: no attach and no launch.

Timing. SpringBoard's CA media time advances at 0.9996 of the host rate, and
its logged wall/continuous pair matches every commit's envelope time to within
0.02–9.8 s. The clock is not running slow; the displayed text is stale.

Mechanism. SpringBoard `SBStatusBarStateAggregator` (SpringBoard.framework
388caface…) registers a minute handler on `SBFMachNextMinuteDateProvider`
(SpringBoardFoundation 3d842558…). That provider computes a continuous-time
deadline from `mach_get_times` (0xcde84). It arms an mk_timer through
`mk_timer_arm_leeway` with flags 3 and leeway 0 (0x1f666), and receives the
expiry on the main CFRunLoop (0x1f5c6 → 0xce49c → `_updateHandlers`, which
re-arms). r4's log has one arm at 05:47:49 UTC and no callback or re-arm. The
server's `mk_timer_arm_trap_internal` honours only bit 0 and compares the
deadline with mach_absolute_time, which matches the reference XNU 12377.1.9.
Bit 2's 26.5 meaning is unknown.

Recorder. `tools/capture_display_frames.py` now forwards and parses each chunk
independently, keeps forwarding after a parse error, and saves the rejected
header. Composition `display-recorder-composition-20261109-r6`:
- display 6a2b15f7;
- kernel 0858ed08;
- the IconServices job;
- new prefix `display-recorder-r6-prefix`.
r6 measures the timer live.

## Live (instrument failure): frame recorder crash ends r5 before home; late commits carry no changes, 2026-11-09

Evidence `.cache/evidence/display-springboard-clockstop-20261109-r5/report.md`
(OpenAI gpt-6.1-sol, commits 8b9050d3, 4d8e6695 and 902786ae; brief SHA
ea980bce…).

Offline from r4's retained payloads: all 1,664 SpringBoard commits after the
last presentation decode completely. 1,648 are 80-byte transactions with the
0x20 change flag false; 16 are 108-byte transactions with three 0x01 object
deletions and the flag false. None has a set-object (0x02), layer-update (0x03)
or animation (0x04) command. The original QuartzCore (548b9d4a…)
`Context::did_commit` (0xc7334) skips `mark_changed` when that flag is false,
so backboardd correctly has nothing to render. The stop is upstream, in
SpringBoard.

Live: one replay of the unchanged r4 composition, with three qualified
backboardd capture attempts. 1,841 frames were exported. Then our host recorder
(`tools/capture_display_frames.py:184`) raised `ValueError: oversized stream
frame` and closed the stream. Original backboardd logged "Framebuffer Server
Died" and took SIGILL at 09:52:20 UTC, and SpringBoard exited after its
migration reply failed. The suspected cause is a partial-forward timeout that
drops a chunk from the parser; it is not proven. This is our instrument's
failure, not an original-process blocker, so it is not counted and the
Blocker line does not name it.

The Blocker line is corrected from r4's "backboardd stops presenting" to
SpringBoard, on the offline classification. Clock times in r4: the frame
presented at 05:55:03 UTC shows 5:47, and the one at 06:09:49 shows 5:55. So
the displayed time lags real time, and the lag grows. The closing audit shows
zero servers, originals and zombies. Load averaged 13 (peak 22).

## Live: Qt shows original SpringBoard's home screen; acceptance check 3 passes (coordinator decision), 2026-11-09

Evidence `.cache/evidence/display-springboard-frames-20261109-r4/report.md`
(OpenAI gpt-6.1-sol, commits f0f935ee and 5e8ba955; brief SHA 170bed7a…). The
r3 composition was replayed with frozen display snapshot 6a2b15f7 and kernel
snapshot 816d6820, at warning-level logging, for 12,638 s; the run stopped on the
3.5-hour limit, not a fault. The closing audit shows zero servers, originals and
zombies.

The Qt viewer window `0x200006` ("iOS runtime display", 480×800) received
12,220 presentations from original backboardd. Every one was authenticated by
SFB audit as Darwin 101 = Linux 85891, image SHA f4e3c56c…. The rasterizer is
QuartzCore's own software renderer, the same composition whose
CA::OGL::SWContext entries were traced on 2026-11-03 (display r7); r4 did not
re-trace it. 207 PNG/window-capture
pairs were saved. For every pair, the SFB payload hash, the Qt payload hash and the
decoded RGBA hash match. The images move from the Apple logo, to the
progress bar, to original SpringBoard's (Darwin 102, Linux 85892, SHA
e16fd052…) home screen at 05:55 UTC. That screen shows a status bar,
two widgets marked "Waiting...", eight app labels (Calendar, Photos,
Reminders, News, Maps, Health, Wallet, Settings) on gray placeholder icons, page
dots, "Search" and two dock placeholders. Examples:
`large/frames/000073-12212-periodic.png` and
`large/frames/000207-12220-last.window.png`.

Coordinator decision: acceptance check 3 passes as written. The check requires
three things, and the evidence covers each:
- The window is captured.
- Its originating simulator processes are original backboardd, which presents,
  and original SpringBoard, whose home-screen layers appear.
- The graphics transfer path is CA commit, then QuartzCore software render,
  IOSurface, SFB, and Qt, with matching hashes.

Scope limits:
- The X server was the display container's headless Xvfb; nothing was shown on
  the host desktop.
- The icons are SpringBoard's placeholders, because lookups of
  `com.apple.iconservices` fail.
- Presentations become sparse and stop. After the home screen there are only 13
  presentations: 05:55:00–05:56:08, then 06:09:49 (clock 5:55), then
  06:44:48 and 06:45:17, both with an identical image. The clock never advances
  through the 84 minutes to shutdown.

Acceptance check 4 (input changes the screen, an app opens, rendering
continues, relaunch) stays open, and the presentation stop blocks it.

Darwin 443 from r3 is the original `com.apple.datamigrator`, identified from its
command line only, with no birth-time image authentication. The server log has
exactly one `thread_policy_get` flavor 3 → 46 result and no saved-reply
collision or panic. Load averaged 64 (peak 136) with the user's QEMU VMs
running.
## Offline: CPU IOSurface lookup waits for its worker instead of a 1 s deadline, 2026-11-09

Evidence `.cache/evidence/display-sfb-lookup-deadline-20261109-r3/report.md`
(OpenAI gpt-6.1-sol, commit 9fb22347). This is offline preparation, so no
provider was frozen and no container was used. The runtime's IOSurface.framework
(`19228dac…`) has `IOSurfaceLookupFromMachPort` (0x66e7) going through
`IOSurfaceClientLookupFromMachPort` to `xpc_connection_send_message_with_reply_sync`
(0x8f0d), with no client deadline. It returns null on connection failure, an
error reply or a missing memory object. XNU `osfmk/mach/message.h:1377`:
MACH_RCV_TIMED_OUT means only that no message arrived, not that the peer is
dead. Our lookup now sends once and waits without an overall deadline. Every
1 s it checks the worker port with `mach_port_type` and fails only if that port
is dead or invalid. Real RPC, shm, map and reference errors still return null.
Tradeoff: a live but hung worker blocks the lookup. Host component tests cover
a 3.2 s slow worker (1 send, 4 receives, success), death during the wait, and
dead or invalid destinations. The 2,959 ms send-reference time in r2 is a full
darlingserver round trip (`mach_kernelrpc.c:222-231` →
`ipc_right.c:1381`), not a timeout. The producer-lifetime concern (each surface's
worker keeps its storage) is unchanged and untested. The display owner freezes
this after the live replay ends.

## SpringBoard completes migration, passes thread_policy_get, and keeps committing for over two hours, 2026-11-09

Evidence `.cache/evidence/display-springboard-keepserving-20261109-r3/report.md`
(OpenAI gpt-6.1-sol, stop-criteria commit 0f1a8589). Display snapshot
`6a2b15f7…` on kernel `816d6820…`, reused prefix `display-lookup-r2-prefix`,
warning-level server log, with written stop criteria. Attempt 1 was a staging
error (a symlinked replay overlay broke the Applications bind). Attempt 2 ran
12,756 s and stopped on the 3.5-hour limit, with no fault or server exit. UTC
timeline:
- 00:42:01 check-in starts.
- 01:12:32 `databaseWasRebuilt`.
- 01:26:13 the known lsd CSStore EACCES, then lsd exits and restarts.
- 01:36:18.949 the migration callback returns error 0; shell check-in
  completes at 01:36:19.944.
- 01:44:05 icon precaching starts.
- 01:46:11.211 the server logs `thread_policy_get flavor=3 result=46 count=1
  get_default=0` for SpringBoard's main thread. That is
  THREAD_PRECEDENCE_POLICY with no current-state backend; XNU
  `osfmk/mach/thread_policy.h:178`.
- After that, SpringBoard carries on through icon precaching, window and scene
  setup, notification providers and widgets.

backboardd receives 14,590 commits: 2,238 from SpringBoard (Darwin 99), 2,236
of them after icon precaching, the last at 04:05:09. Darwin 443 sent 12,330 and
backboardd itself 22. Our SFB listener exported all 12,347 presentations, with
no lookup failure (so the refusal path is still unexercised) and no
"Framebuffer Server Died". The last presentation is at about 02:31, and the
Qt viewer's last frame is 1170x2532 BGRA, rgba SHA-256 `c7ad0d17…`. No frame
image was saved, so its content is unknown. Near the end, SpringBoard keeps
retrying `com.apple.chrono.WidgetRenderer-Default` scenes ("remote process
connection not established"), cause unmeasured. The log has no saved-reply
collision. Host one-minute load was mean 59 / max 131 during the run. The
user's QEMU VMs were running at the same time, so load can't be attributed to
our run. The SpringBoard observer logged 349 GDB thread-object exceptions,
which limits its profile evidence. Cleanup: zero servers, original processes
and zombies. No GUI or acceptance claim.

## Keep-serving SFB listener: 10,183 frames, no lookup failure; replay stopped before migration finished, 2026-11-09

Evidence `.cache/evidence/display-sfb-lookup-20261109-r2/report.md`
(OpenAI gpt-6.1-sol, commit 89543a7b). Our CPU IOSurface lookup now names the
failing stage (RPC, reply, shm open, header map/validate, storage
map/validate, send reference) with result, errno and timing. The listener
refuses only an unresolvable presentation, through its existing `refuse` path
(error 5), and keeps serving. Component tests force each stage to fail and
then succeed. Display snapshot `6a2b15f7…` (92 files) runs on kernel
`816d6820…`, new prefix `display-lookup-r2-prefix`, at
`DSERVER_LOG_LEVEL=warning`. One replay, 3,279 s: 10,183 presentations, all
exported, zero lookup failures (sequence 5129 included). Per-stage maxima are
RPC 259 ms and send reference 2,959 ms. Host load was mean 9.9 / max 16.8,
against debug-level mean 18.8. The server log was 3.8 GB against 9.0 GB. The
log has no `thread_policy_get` and no saved-reply dump. backboardd received
no commits from SpringBoard.

SpringBoard starts check-in at 22:41:21 and gets `databaseWasRebuilt` at
23:10:54. At 23:24:19 lsd fails its atomic CSStore replace (Cocoa 513, POSIX
13), logs the save error, exits on languagePrefChanged and restarts. The child
stopped the run at 23:27:41, treating this as a new blocker. It isn't one: the
same lines appear in the threadinfo run (13:40:31) and the mincore run
(16:12:48), and both runs then completed migration about 15 minutes later
(13:55:37, 16:27:07). So the stop came about 12 minutes too early, and this run
names no new blocker. The full suite had one failure and one error, both
observer-timing tests that pass in isolation.

## SFB lookup: no 5,129-frame limit; 6,500-frame component harness passes, 2026-11-08

Evidence `.cache/evidence/display-sfb-lookup-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, harness commit 473e6b07). This is preparation, not a
measured original run. Retained logs show 3,190 / 3,193 / 10,791 / 5,129
presentations in today's threadinfo / mincore / threadpolicy / saved-reply runs,
and the threadpolicy run had passed 5,129 with no lookup failure. Per
presentation, the listener destroys every received descriptor
(`sfb_listener.c:535-550`). Lookup in our CPU-backed IOSurface
(`native/display/iosurface_cpu.m:195-228`) makes an RPC to the surface's
worker with a 1,000 ms reply deadline, then opens, maps and closes the shm. The
listener's CFRelease drops the extra send right and the mapping. A harness on
xsim-display ran the real listener source and the original SFB serializer with
one real 16x16 surface: 6,500 exports, zero failures, a steady 13 port names,
9 fds and 280-281 maps, at host load 2.4-2.8. The failure did not reproduce.
Open hypotheses: the 1 s lookup deadline expiring under the saved-reply run's
host load (mean 18.8), and the surface worker ignoring its reply-send result
(`iosurface_cpu.m:282`). A separate unmeasured lifetime concern is that each
created surface's worker holds its storage until its receive loop ends
(`:266-312`), with no no-senders retirement. The full suite had one HID
observer timeout, which passed alone.

## Our SFB listener's surface lookup fails; backboardd loses its framebuffer server, 2026-11-08

Evidence `.cache/evidence/display-springboard-savedreply-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, launcher commit 9b485902). Provider `816d6820…`
(saved-reply diagnostics on `325aded3…`), new prefix `display-savedreply-prefix`,
same composition. One attempt, 3,105 s (lifecycle exit 0, cleanup only).
SpringBoard starts shell check-in at 20:46:01 UTC, and LaunchServices registers
174 apps and 152 extensions. Our SFB listener (Darwin 27) presents through
sequence 5128. At 5129 it receives surface port 3371, prints `Presented
IOSurface lookup failed` and takes the exit path at
`native/display/sfb_listener.c:495-496` (return 7; the exit status itself
was not captured). A replacement listener starts. backboardd logs `Framebuffer
Server Died` and takes SIGILL at 21:29:33 in a libdispatch-called frame; its
module is unmapped in the snapshot. At 21:29:36-38, SpringBoard's migration
callback receives BSServiceConnectionErrorDomain 3, and SpringBoard exits 0.
The server stays up until the cleanup SIGTERM. Neither the saved-reply
collision nor a `thread_policy_get` appears in the 9.0 GB log, so neither is
measured. backboardd receives 5,120 commits (4 from itself, 5,116 from Darwin
466), none from SpringBoard.

Correction: the previous entry said migration was "much later than in earlier
runs". That is not supported. Earlier runs also spent about 40-80 minutes before
migration completed. This run's sampling shows the host one-minute load during
the wait was 7.5-31.8 (mean 18.8), up from 2.0 at admission. The live gate
checks load only at launch.

## cfprefsd reply collision aborts the server before SpringBoard's policy request, 2026-11-08

Evidence `.cache/evidence/display-springboard-threadpolicy-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, observer commit 74f99a13). Provider `325aded3…`
(thread_policy_get answers instead of aborting), new prefix
`display-threadpolicy-prefix`, same composition as the mincore run's attempt 2.
One attempt, 3,521 s (lifecycle exit 0, cleanup only). SpringBoard starts shell
check-in at 17:40:23 UTC and waits for migration. LaunchServices rebuilds its
database (SpringBoard gets `databaseWasRebuilt` at 18:22:03). At 18:31:58.737 the server logs `interrupt_enter` for
user cfprefsd (Linux 49006, Darwin 143) worker TID 50808. That worker's
`semaphore_wait` reply carries 14 (KERN_ABORTED, a legitimate interrupted-wait
result per XNU `osfmk/kern/sync_sema.c:615`). At 18:31:58.740 the worker
pushes a reply, and the server throws `Client-pushed reply overwriting existing
saved reply` (`src/call.cpp:219-220`) and exits with SIGABRT (status 134, no
cleanup signal). The cfprefsd identity comes from argv and the RPC log; its
image and Apple stack were not captured. The same guard fired in October for
the ELF loader's stale RPC descriptor (docs/mldr-lifecycle-progress.md). No
`thread_policy_get` appears anywhere in the log, so this run measures nothing
about the policy fix. The new backboard observer stayed attached to exit and
recorded 10,788 commit receives, but none were from SpringBoard (owners 100 and
433). The settled audit shows zero servers, original processes, or zombies.

## SpringBoard passes SQLite's mincore checks; thread_policy_get aborts the server, 2026-11-08

Evidence `.cache/evidence/display-springboard-mincore-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, observer commit 66e99e43). Provider `9b5836ea…`
(unaligned mincore rounds to pages), new prefix `display-mincore-prefix`, same
composition, device data from `prepare_device_data` +
`prepare_installd_directories`. Attempt 1 (26 s) was a staging error: the
adapter payloads were installed as absolute symlinks, launchd_sim got signal 6
and registration returned 1102. Not counted. Attempt 2 ran 5,516 s (lifecycle
exit 0, cleanup only). Between 16:35:13 and 16:35:25 UTC, all seven of
SQLite's `mincore` checks in `fts3TokenizerFunc` (length 8, module
0x600003dc4180 and six callback pointers) return 0. At 16:35:26.850,
execution reaches VM 0x13080d, past the last check. SpringBoard goes on to
icon-label precaching (16:37:00), keyboard framework loading and Dashboard
setup. At 16:38:55.174 the server logs `stub (unsafe): thread_policy_get` for
SpringBoard's main thread (P:44432, Darwin 103), then exits with SIGABRT (wait
status 134, no cleanup signal), and SpringBoard and backboardd exit with it.
The flavor, target thread and Apple caller are not captured. XNU's
implementation starts at `osfmk/kern/thread_policy.c:1283`. backboardd
receives two SpringBoard context commits (16:27:45). The backboard observer
lost its thread objects before icon setup, so later commits are unobserved,
not disproved. No pixels are claimed. The settled audit shows zero servers,
original processes, or zombies.

## thread_info no longer stops the server; SpringBoard reaches icon setup, then SIGILL in SQLite, 2026-11-08

Evidence `.cache/evidence/display-springboard-threadinfo-20261108-r1/report.md`
(OpenAI gpt-6.1-sol). Provider `1f87be2e…` (display lineage plus a thread_info
that returns errors instead of aborting), new prefix
`display-threadinfo-prefix`, same composition. Attempt 1 was a staging error
(device data prepared without `prepare_device_data`), stopped and not counted.
Attempt 2 ran 5,202 s (lifecycle exit 0, cleanup only). At 14:01:44.419 UTC
the server logs `thread_info flavor=5 has no extended accounting backend` for
SpringBoard's main thread (P:39737, Darwin 100), which is the
KERN_NOT_SUPPORTED (46) branch. The client-side return value was not
captured. The server stays up until the lifecycle's own SIGTERM. SpringBoard
continues: Control Center window at 14:02:41, icon creation from 14:03:26,
icon-controller listeners at 14:03:48. At 14:03:48.021 a background dispatch
worker takes SIGILL at the ud2 at libsqlite3 `fts3TokenizerFunc+0x55f` (VM
0x13094f) via `sqlite3_step` → `sqlite3VdbeExec`, called from
`ITSRegisterSQLiteICUTokenizer` (InternationalTextSearch, reached from
ProactiveSupport and AppPredictionClient). The decompile shows the
two-argument registration path calling `mincore` (8 bytes) on the module
pointer and its callbacks, then trapping on a nonzero result. The saved
module pointer 0x600002777640 is nonnull. The failing call's arguments and
errno were not captured. backboardd again receives two SpringBoard context
commits (13:56:18-19); no pixels are claimed. The closing audit shows zero
servers, original processes, or zombies.

## SpringBoard passes the CoreAudio dispatch retry; a thread_info flavor aborts the server, 2026-11-08

Evidence `.cache/evidence/display-springboard-workloop-20261108-r1/report.md`
(OpenAI gpt-6.1-sol). Provider `69a39b5b…` (display lineage, role-2 spawn,
no fixed workloop count), new prefix `display-workloop-registry-prefix`, same
composition as before. One original run (lifecycle exit 0, 5,449 s, cleanup
only). SpringBoard does migration check-in at 12:00:16 UTC and starts application
loading at 12:01:24. SystemStatus relaunches at 12:02:26, and
`_loadApplications:remove:` returns at 12:06:34. CoreAudio still logs no system
object (12:07:26), but none of 514 main-thread samples sit at the old errno-12
sleep (libdispatch 0x2486b), and the main thread goes on to configure
notification destinations. The last main sample, at 12:07:29, is
`-[SpringBoard _startBulletinBoardServer]` →
`-[SBBulletinSpokenObserverGateway init]` → `AFSiriAnnouncementRequestCapabilityManager
addObserver:` → `dispatch_channel_async` → `kevent_id`. At 12:07:36.739 the
server logs `stub (unsafe): thread_info:Unimplemented flavor` for P:34832(104)
T:34832(104), SpringBoard's main thread, and darlingserver exits with status 134
(SIGABRT). The flavor, target and exact caller are not captured. The stub is
in the default case of darlingserver's `duct-tape/src/thread.c` thread_info
(about line 1296). XNU `osfmk/kern/thread.c:2068-2254` implements the
supported flavors and returns KERN_INVALID_ARGUMENT otherwise. Live named
workloops were not counted, because the old observer only reads the 64-slot
array. backboardd receives two SpringBoard context commits (message 40002,
owner 104) at 12:01:01-02; no pixels are claimed.

## systemstatusd runs in display; SpringBoard passes its SystemStatus wait and reaches CoreAudio, 2026-11-08

Evidence `.cache/evidence/display-springboard-systemstatus-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commits `9766e26c`, `3730499f`, `95c7f973`, `906b4736`).
Kernel provider `d6144f0a…` (display lineage with the role-2 spawn adapters),
new prefix `display-systemstatus-role2-prefix`, and the original systemstatusd
plist staged unchanged. SIMULATOR_ROOT is stable and the server namespace has
no tracefs. One original run (exit 0, 5,146.8 s). Original systemstatusd
(Darwin 2479) reaches its run loop. SpringBoard completes migration check-in
(09:51:27 UTC) and starts application loading at 09:52:53. SystemStatus logs
`Server launched, resending data if necessary` at 09:53:36, and SpringBoard
activates the publisher. `_loadApplications:remove:` returns at 09:57:51. The
earlier error 3 and the resend wait (0x4918b) do not recur; a matched
SystemStatus reply is not captured. SpringBoard then sets up Siri audio-route
monitoring. CoreAudio logs `HALC_ProxyObjectMap::_CreateSystemObject: there is
no system object` (09:59:02, 09:59:11). The main thread sits in
`HALC_ShellPlugIn::ConnectToServer` → `dispatch_after` →
`_dispatch_event_loop_poke` → `_dispatch_kq_poll` (0x24772): the errno-12
compare at 0x2485d, then `_dispatch_temporary_resource_shortage`. 54 matching
samples over 524 s. The kevent variant and request are not captured. backboardd
receives two QuartzCore transactions (message 40002) from SpringBoard (Darwin
102) at 09:52:29; no pixels are claimed. LaunchServices: the system and main
saves succeed (09:21:01, 09:23:57). The later replacement fails with POSIX 13
(stores root:root 0660). The relaunched lsd (Darwin 1914) shows no
WrongSimulatorHash and does not reseed, so the stable root works; the store
ownership is still to fix.

## Stable simulator root for reused devices; store ownership still unmeasured, 2026-11-08

Evidence `.cache/evidence/display-lsd-store-persistence-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `2689f79c`). The A/B diagnosis
(`.cache/evidence/ab-lsd-store-persistence-20261108/`, Astra and Sol agree) found
two causes. First, restarted lsd rejects its store (-10817) because CoreServices
`GetCurrentSimulatorRootHash` (0xace84) hashes SIMULATOR_ROOT, version, build
and CPU, and display generated a new root path per run; the recomputed digests
match the log. Second, replacements fail with POSIX 13 because the stores are
root:root 0600 and CSI's `accessx_np` write check (0x23195) runs as Darwin 1000.
`tools/measure_display_render_present.py` now keeps `SIMULATOR_ROOT` unchanged
across replays of a reused device. The prepared environment hashes to the
writer's `458edccc…`, which is an offline check only. The live trace of which
operation creates the stores as root was not run: load stayed above 6 during
the round's own full suite, and no qualified observer yet records Linux
fsuid/fsgid together with Darwin credentials. Full suite: 2,766 tests, two
failures outside the change, both passing on isolated retry.

## Without tracefs, lsd registers every app and SpringBoard loads them, 2026-11-08

Evidence `.cache/evidence/display-springboard-tracefs-isolation-20261108-r1/report.md`
(OpenAI gpt-6-astra; commits `9924ebfa` offline probe, `62e6d2d0` follow-up
observer). Offline, the production getfsstat walker and identity registry
return 44 rows without tracefs and -45 (Linux 95 on that row) with tracefs at
`/sys/kernel/tracing`: one unsupported row rejects the whole table. Live, same
provider `02168691…` and prefix, no tracefs in the server namespace: all 174
bundle and 456 extension registrations succeed; SpringBoard `5:4:2:1`. Attempt
2 (exit 0, 5,881.6 s): SpringBoard completes data-migration check-in at
03:39:27 UTC, logs `Loading application library...` at 03:40:17, accepts 161
SBApplicationInfo records including com.apple.springboard (non-null at
0x7f983df12240), and `_loadApplications:remove:` returns at 03:56:12. The
nil-removal crash is cleared. backboardd receives two QuartzCore transactions
(message 40002) whose contexts belong to SpringBoard (Darwin PID 101) at
03:40:04; no SpringBoard pixels or sustained frames are claimed. At 03:56:52
SpringBoard's lookup of `com.apple.systemstatus.publisher` fails (error 3,
"Couldn't communicate with a helper application") and its main thread sits in
`-[STStatusDomainPublisherXPCServerHandle _internalQueue_resendDataIfNecessary]`
(SystemStatus 0x4918b) in a synchronous XPC send for 310 s of samples. The
runtime ships `com.apple.systemstatusd.plist` (conditioned on the
`SystemStatus/EmbeddedDaemon` feature, excluded on `HasFactoryContent`) and
`com.apple.systemstatusd-nonui.plist` (`HasFactoryContent` only); neither is
staged. Separately, lsd's store replacements fail with Cocoa 513 / POSIX 13
(existing store 0:0 mode 0600) and a restarted lsd rejects the old store
(`WrongSimulatorHash`, -10817) and reseeds; this delays but did not stop
application loading. Kernel follow-up: a truthful policy for unsupported
mount rows (tracefs) in getfsstat.

## SpringBoard registration fails in the volume lookup, 2026-11-08

Evidence `.cache/evidence/display-springboard-registration-20261108-r1/report.md`
(OpenAI gpt-6-astra). Staging fix `c090a65c`: the Applications bind target and
its check now come from `IPHONE_SIMULATOR_ROOT`; lsd scans 158 Applications
and 16 CoreServices apps. Registration observer `tools/measure_display_registration.py`
(pin fix `d05f4e19`). Same provider `02168691…` and prefix
`display-installd-identity-r1-prefix`; attempt 1 lost to a malformed observer
pin (zero events), attempt 2 complete (exit 0, 1,549.8 s). In SpringBoard's
transaction (00:29:19.93–00:29:20.71 UTC), `_FSNodeCreateWithURL` 0,
`_LSContextInit` 0, then inside CoreServicesInternal `createVolumeURL`
(0x1eb3f) `MountInfoPrepare` false and `GetStatfsByFSID` (0x1eef5, via
`getmntinfo_r_np`) -1, and `_LSFindOrRegisterBundleNode` -43; transaction
`5:4:2:0`. All 174 registrations fail the same way. The `(null)` in the
createVolumeURL log line is a cached CF field, not a syscall result. Bootstrap
and display providers differ only in darlingserver. Display's lsd namespace
has tracefs at `/sys/kernel/tracing` (mounted for its signal capture);
bootstrap's has none. `native/darlingserver/filesystem-identity.hpp:36-40`
rejects unlisted filesystem types (tracefs 0x74726163 is not listed) and
`native/filesystem_private_dispatch.c:254-283` fails the whole getfsstat
query on one rejected row. That is a strong candidate, not yet a measured
getfsstat return. Full suite: 2,745 tests, 1 error (bootstrap shutdown-tail
ready-file race; passes alone), 41 skipped.

