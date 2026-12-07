mod backend;
mod command_buffer;
mod protocol;

use std::env;
use std::ffi::CString;
use std::fs;
use std::io::{self, ErrorKind, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::FileTypeExt;
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use backend::{decode_texture_view_ex_req, VulkanHost};
use protocol::{
    recv_req, send_resp, MvhResp, FLAG_HAS_SHMEM_FD, FLAG_INLINE_BYTES, MAX_RESP_PAYLOAD,
    OP_COMPUTE_INFO, OP_DELETE_OBJECT, OP_GET_BYTES, OP_NEW_BUFFER, OP_NEW_COMMAND_QUEUE,
    OP_NEW_COMPUTE_PIPELINE, OP_NEW_DEPTH_STENCIL, OP_NEW_FENCE, OP_NEW_FUNCTION, OP_NEW_PROCESS,
    OP_NEW_RENDER_PIPELINE, OP_NEW_SAMPLER, OP_NEW_TEXTURE, OP_NEW_TEXTURE_VIEW,
    OP_NEW_TEXTURE_VIEW_EX, OP_PING, OP_RELEASE_PROCESS, OP_REPLACE_REGION,
    OP_SUBMIT_COMMAND_BUFFER, OP_SYNC_BUFFER, OP_TEXTURE_ALIGNMENT,
};

static SHUTDOWN: AtomicBool = AtomicBool::new(false);
static QUIET_MODE: AtomicBool = AtomicBool::new(false);
static FRAME_TRACE: AtomicBool = AtomicBool::new(false);

extern "C" fn handle_signal(_sig: libc::c_int) {
    SHUTDOWN.store(true, Ordering::SeqCst);
}

fn install_signal_handlers() -> Result<(), String> {
    // SAFETY: `sigaction` with `handle_signal` (only an atomic store) is async-signal-safe.
    unsafe {
        let mut sa: libc::sigaction = std::mem::zeroed();
        sa.sa_sigaction = handle_signal as *const () as usize;
        libc::sigemptyset(&mut sa.sa_mask);
        sa.sa_flags = 0;
        if libc::sigaction(libc::SIGINT, &sa, std::ptr::null_mut()) != 0 {
            return Err(format!("sigaction(SIGINT) failed: {}", io::Error::last_os_error()));
        }
        if libc::sigaction(libc::SIGTERM, &sa, std::ptr::null_mut()) != 0 {
            return Err(format!("sigaction(SIGTERM) failed: {}", io::Error::last_os_error()));
        }
        if libc::signal(libc::SIGPIPE, libc::SIG_IGN) == libc::SIG_ERR {
            return Err(format!("signal(SIGPIPE) failed: {}", io::Error::last_os_error()));
        }
    }
    Ok(())
}

fn log_line(msg: &str) {
    let mut out = io::stdout().lock();
    let _ = writeln!(out, "{msg}");
    let _ = out.flush();
}

fn log_op(msg: &str) {
    if !QUIET_MODE.load(Ordering::Relaxed) {
        log_line(msg);
    }
}

fn now_wall_us() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_micros() as u64)
        .unwrap_or(0)
}

struct CliArgs {
    socket_path: PathBuf,
    cache_dir: Option<PathBuf>,
    quiet: bool,
    frame_trace: bool,
}

fn parse_args_from<I, T>(args: I, env_quiet: bool) -> Result<CliArgs, String>
where
    I: IntoIterator<Item = T>,
    T: Into<std::ffi::OsString>,
{
    let mut args = args.into_iter().map(Into::into);
    let mut socket_path: Option<PathBuf> = None;
    let mut cache_dir: Option<PathBuf> = None;
    let mut quiet = env_quiet;
    let mut frame_trace = false;

    while let Some(arg) = args.next() {
        let s = arg.to_string_lossy();
        match s.as_ref() {
            "--socket" => {
                let val = args
                    .next()
                    .ok_or_else(|| "--socket requires a path argument".to_string())?;
                socket_path = Some(PathBuf::from(val));
            }
            "--cache-dir" => {
                let val = args
                    .next()
                    .ok_or_else(|| "--cache-dir requires a path argument".to_string())?;
                cache_dir = Some(PathBuf::from(val));
            }
            "--quiet" => {
                quiet = true;
            }
            "--frame-trace" => {
                frame_trace = true;
            }
            "--help" | "-h" => {
                return Err(
                    "Usage: metal-vulkan-host --socket <path> [--cache-dir <path>] [--quiet] [--frame-trace]"
                        .to_string(),
                );
            }
            other => {
                return Err(format!("unknown argument: {other}"));
            }
        }
    }

    let socket_path = socket_path
        .filter(|p| !p.as_os_str().is_empty())
        .ok_or_else(|| "--socket <path> is required".to_string())?;

    Ok(CliArgs {
        socket_path,
        cache_dir,
        quiet,
        frame_trace,
    })
}

fn parse_args() -> Result<CliArgs, String> {
    let env_quiet = env::var_os("XSIM_METAL_QUIET").as_deref() == Some(std::ffi::OsStr::new("1"));
    let env_frame_trace =
        env::var_os("XSIM_FRAME_TRACE").as_deref() == Some(std::ffi::OsStr::new("1"));
    let mut parsed = parse_args_from(env::args_os().skip(1), env_quiet)?;
    if env_frame_trace {
        parsed.frame_trace = true;
    }
    Ok(parsed)
}

fn bind_socket(socket_path: &Path) -> Result<UnixListener, String> {
    let c_path = CString::new(socket_path.as_os_str().as_bytes())
        .map_err(|_| "socket path contains interior NUL byte".to_string())?;

    match fs::symlink_metadata(socket_path) {
        Ok(meta) => {
            if meta.file_type().is_socket() {
                fs::remove_file(socket_path).map_err(|e| {
                    format!("failed to remove stale socket {}: {e}", socket_path.display())
                })?;
            } else {
                return Err(format!(
                    "refusing to remove non-socket path at {}",
                    socket_path.display()
                ));
            }
        }
        Err(e) if e.kind() == ErrorKind::NotFound => {}
        Err(e) => {
            return Err(format!(
                "failed to stat socket path {}: {e}",
                socket_path.display()
            ));
        }
    }

    let listener = UnixListener::bind(socket_path)
        .map_err(|e| format!("failed to bind Unix socket {}: {e}", socket_path.display()))?;

    // Allow UID-0 container clients across UID namespaces to connect.
    // SAFETY: `c_path` is a valid NUL-terminated path created immediately above.
    if unsafe { libc::chmod(c_path.as_ptr(), 0o666) } != 0 {
        let err = io::Error::last_os_error();
        let _ = fs::remove_file(socket_path);
        return Err(format!(
            "chmod({}, 0666) failed: {err}",
            socket_path.display()
        ));
    }

    listener
        .set_nonblocking(true)
        .map_err(|e| format!("set_nonblocking failed: {e}"))?;

    Ok(listener)
}

fn err_resp(req: &protocol::MvhReq, msg: &str) -> (MvhResp, Vec<u8>) {
    log_line(&format!(
        "metal-vulkan-host err op={} process_ref={} msg=\"{msg}\"",
        req.op, req.process_ref
    ));
    MvhResp::err(1, msg)
}

fn dispatch_request(
    host: &Arc<Mutex<VulkanHost>>,
    req: &protocol::MvhReq,
    fd: Option<std::os::fd::OwnedFd>,
    payload: &[u8],
) -> (MvhResp, Vec<u8>) {
    let trace_on = FRAME_TRACE.load(Ordering::Relaxed);
    let t_req = if trace_on { Some(Instant::now()) } else { None };
    let mut guard = host.lock().unwrap_or_else(|e| e.into_inner());
    let lock_wait_us = t_req.map_or(0, |t| t.elapsed().as_micros() as u64);
    match req.op {
        OP_PING => {
            log_line(&format!("metal-vulkan-host ping arg0={}", req.arg0));
            (MvhResp::ok(req.arg0, 0), Vec::new())
        }
        OP_NEW_PROCESS => {
            let pref = guard.new_process();
            let reg_id = guard.registry_id();
            log_line(&format!(
                "metal-vulkan-host new_process process_ref={pref} registry_id=0x{reg_id:x}"
            ));
            (MvhResp::ok(pref, reg_id), Vec::new())
        }
        OP_RELEASE_PROCESS => {
            let ok = guard.release_process(req.process_ref);
            log_line(&format!(
                "metal-vulkan-host release_process process_ref={} ok={ok}",
                req.process_ref
            ));
            if ok {
                (MvhResp::ok(1, 0), Vec::new())
            } else {
                MvhResp::err(1, &format!("unknown process_ref {}", req.process_ref))
            }
        }
        OP_NEW_BUFFER => {
            if (req.flags & FLAG_HAS_SHMEM_FD) != 0 && (req.flags & FLAG_INLINE_BYTES) != 0 {
                return err_resp(req, "cannot specify both FLAG_HAS_SHMEM_FD and FLAG_INLINE_BYTES");
            }
            if (req.flags & FLAG_INLINE_BYTES) == 0 && !payload.is_empty() {
                return err_resp(req, "inline payload sent without FLAG_INLINE_BYTES");
            }
            if (req.flags & FLAG_INLINE_BYTES) != 0 && payload.is_empty() {
                return err_resp(req, "FLAG_INLINE_BYTES set with empty payload");
            }
            match guard.new_buffer(req.process_ref, req.arg0, req.arg1, req.arg2, fd, payload) {
                Ok((ref_id, mode)) => {
                    log_op(&format!(
                        "metal-vulkan-host new_buffer process_ref={} ref={ref_id} len={} options=0x{:x} mode={mode}",
                        req.process_ref, req.arg0, req.arg1
                    ));
                    (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_NEW_COMMAND_QUEUE => match guard.new_command_queue(req.process_ref, req.arg0) {
            Ok(ref_id) => {
                log_op(&format!(
                    "metal-vulkan-host new_command_queue process_ref={} ref={ref_id} count={}",
                    req.process_ref, req.arg0
                ));
                (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_DELETE_OBJECT => match guard.delete_object(req.process_ref, req.arg0, req.arg1) {
            Ok(removed) => {
                log_op(&format!(
                    "metal-vulkan-host delete_object process_ref={} op={} obj={} removed={removed}",
                    req.process_ref, req.arg0, req.arg1
                ));
                (MvhResp::ok(u64::from(removed), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_COMPUTE_INFO => {
            let info = guard.compute_info();
            let [w, h, d] = guard.max_compute_workgroup_size();
            let tg_mem = guard.max_threadgroup_memory_length();
            log_line(&format!(
                "metal-vulkan-host compute_info wg={w}x{h}x{d} max_tg_mem={tg_mem}"
            ));
            (MvhResp::ok_payload(0, 0, info.len() as u32), info.to_vec())
        }
        OP_NEW_TEXTURE => {
            let is_iosurface = req.arg1 != 0;
            match guard.new_texture(req.process_ref, payload, is_iosurface) {
                Ok((ref_id, desc, assigned_idx)) => {
                    if is_iosurface {
                        log_op(&format!(
                            "metal-vulkan-host new_texture process_ref={} ref={ref_id} idx={assigned_idx:?} pf={:?} {}x{}x{} usage=0x{:x} iosurface=1",
                            req.process_ref,
                            desc.pixel_format,
                            desc.width,
                            desc.height,
                            desc.depth,
                            desc.usage.as_raw()
                        ));
                    } else {
                        log_op(&format!(
                            "metal-vulkan-host new_texture process_ref={} ref={ref_id} idx={assigned_idx:?} pf={:?} {}x{}x{} usage=0x{:x}",
                            req.process_ref,
                            desc.pixel_format,
                            desc.width,
                            desc.height,
                            desc.depth,
                            desc.usage.as_raw()
                        ));
                    }
                    (
                        MvhResp::ok(u64::from(ref_id), u64::from(assigned_idx.unwrap_or(0))),
                        Vec::new(),
                    )
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_NEW_SAMPLER => match guard.new_sampler(req.process_ref, payload) {
            Ok((ref_id, idx)) => {
                log_op(&format!(
                    "metal-vulkan-host new_sampler process_ref={} ref={ref_id} idx={idx}",
                    req.process_ref
                ));
                (MvhResp::ok(u64::from(ref_id), u64::from(idx)), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_NEW_DEPTH_STENCIL => match guard.new_depth_stencil(req.process_ref, payload) {
            Ok(ref_id) => {
                log_op(&format!(
                    "metal-vulkan-host new_depth_stencil process_ref={} ref={ref_id}",
                    req.process_ref
                ));
                (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_NEW_FENCE => match guard.new_fence(req.process_ref) {
            Ok(ref_id) => {
                log_op(&format!(
                    "metal-vulkan-host new_fence process_ref={} ref={ref_id} client_ref={}",
                    req.process_ref, req.arg0
                ));
                (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_NEW_FUNCTION => match guard.new_function(req.process_ref, payload) {
            Ok((ref_id, name, stage)) => {
                log_op(&format!(
                    "metal-vulkan-host new_function process_ref={} ref={ref_id} name=\"{name}\" stage={stage:?} bytes={}",
                    req.process_ref,
                    payload.len()
                ));
                (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_NEW_RENDER_PIPELINE => match guard.new_render_pipeline(req.process_ref, payload) {
            Ok((ref_id, label)) => {
                log_op(&format!(
                    "metal-vulkan-host new_render_pipeline process_ref={} ref={ref_id} label=\"{label}\" bytes={}",
                    req.process_ref,
                    payload.len()
                ));
                (MvhResp::ok(u64::from(ref_id), 0), Vec::new())
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_NEW_COMPUTE_PIPELINE => match guard.new_compute_pipeline(req.process_ref, payload) {
            Ok((ref_id, label, reply24)) => {
                let max_threads = u16::from_le_bytes([reply24[8], reply24[9]]);
                let exec_width =
                    u32::from_le_bytes([reply24[10], reply24[11], reply24[12], reply24[13]]);
                let static_tg_mem = u64::from_le_bytes([
                    reply24[14],
                    reply24[15],
                    reply24[16],
                    reply24[17],
                    reply24[18],
                    reply24[19],
                    reply24[20],
                    reply24[21],
                ]);
                log_op(&format!(
                    "metal-vulkan-host new_compute_pipeline process_ref={} ref={ref_id} label=\"{label}\" max_threads={max_threads} exec_width={exec_width} static_tg_mem={static_tg_mem} bytes={}",
                    req.process_ref,
                    payload.len()
                ));
                (
                    MvhResp::ok_payload(u64::from(ref_id), 0, reply24.len() as u32),
                    reply24.to_vec(),
                )
            }
            Err(msg) => err_resp(req, &msg),
        },
        OP_REPLACE_REGION => {
            let t_op = t_req.map(|_| Instant::now());
            match guard.replace_region(req.process_ref, payload) {
                Ok((tex_ref, written)) => {
                    log_op(&format!(
                        "metal-vulkan-host replace_region process_ref={} tex_ref={tex_ref} bytes={written}",
                        req.process_ref
                    ));
                    if let (Some(t0), Some(t1)) = (t_req, t_op) {
                        log_line(&format!(
                            "FRAME_TRACE vulkan_replace_region ts_wall_us={} process_ref={} tex_ref={tex_ref} lock_wait_us={lock_wait_us} replace_us={} total_us={} bytes={written}",
                            now_wall_us(),
                            req.process_ref,
                            t1.elapsed().as_micros() as u64,
                            t0.elapsed().as_micros() as u64,
                        ));
                    }
                    (MvhResp::ok(u64::from(tex_ref), written as u64), Vec::new())
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_GET_BYTES => {
            let t_op = t_req.map(|_| Instant::now());
            match guard.get_bytes(req.process_ref, payload, req.arg0) {
                Ok((tex_ref, buf)) => {
                    let buf_len = buf.len();
                    log_op(&format!(
                        "metal-vulkan-host get_bytes process_ref={} tex_ref={tex_ref} bytes={buf_len}",
                        req.process_ref
                    ));
                    if let (Some(t0), Some(t1)) = (t_req, t_op) {
                        log_line(&format!(
                            "FRAME_TRACE vulkan_get_bytes ts_wall_us={} process_ref={} tex_ref={tex_ref} lock_wait_us={lock_wait_us} get_bytes_us={} total_us={} bytes={buf_len}",
                            now_wall_us(),
                            req.process_ref,
                            t1.elapsed().as_micros() as u64,
                            t0.elapsed().as_micros() as u64,
                        ));
                    }
                    (
                        MvhResp::ok_payload(u64::from(tex_ref), 0, buf_len as u32),
                        buf,
                    )
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_NEW_TEXTURE_VIEW => {
            let base_ref = match u32::try_from(req.arg0) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("base_tex_ref {} exceeds u32::MAX", req.arg0)),
            };
            let raw_pf = match u32::try_from(req.arg1) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("pixel_format {} exceeds u32::MAX", req.arg1)),
            };
            match guard.new_texture_view(req.process_ref, base_ref, raw_pf) {
                Ok((new_ref, idx, pf)) => {
                    log_op(&format!(
                        "metal-vulkan-host new_texture_view process_ref={} base_ref={base_ref} ref={new_ref} idx={idx:?} pf={pf:?}",
                        req.process_ref
                    ));
                    (
                        MvhResp::ok(u64::from(new_ref), idx.map_or(u64::MAX, u64::from)),
                        Vec::new(),
                    )
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_NEW_TEXTURE_VIEW_EX => {
            let view_req = match decode_texture_view_ex_req(payload) {
                Ok(r) => r,
                Err(msg) => return err_resp(req, &msg),
            };
            match guard.new_texture_view_ex(req.process_ref, &view_req) {
                Ok((new_ref, idx, desc)) => {
                    log_op(&format!(
                        "metal-vulkan-host new_texture_view_ex process_ref={} base_ref={} ref={new_ref} idx={idx:?} pf={:?} tt={:?} {}x{}x{} mips={} len={} levels={}/{} slices={}/{}",
                        req.process_ref,
                        view_req.base_ref,
                        desc.pixel_format,
                        desc.texture_type,
                        desc.width,
                        desc.height,
                        desc.depth,
                        desc.mipmap_level_count,
                        desc.array_length,
                        view_req.level_start,
                        view_req.level_len,
                        view_req.slice_start,
                        view_req.slice_len,
                    ));
                    (MvhResp::ok(u64::from(new_ref), 0), Vec::new())
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_SYNC_BUFFER => {
            let buf_ref = match u32::try_from(req.arg0) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("buffer_ref {} exceeds u32::MAX", req.arg0)),
            };
            let t_op = t_req.map(|_| Instant::now());
            match req.arg1 {
                0 => match guard.sync_buffer_in(req.process_ref, buf_ref, req.arg2, payload) {
                    Ok(written) => {
                        log_op(&format!(
                            "metal-vulkan-host sync_buffer process_ref={} buf_ref={buf_ref} dir=in off={} bytes={written}",
                            req.process_ref, req.arg2
                        ));
                        if let (Some(t0), Some(t1)) = (t_req, t_op) {
                            log_line(&format!(
                                "FRAME_TRACE vulkan_sync_buffer ts_wall_us={} process_ref={} buf_ref={buf_ref} dir=in lock_wait_us={lock_wait_us} sync_us={} total_us={} bytes={written}",
                                now_wall_us(),
                                req.process_ref,
                                t1.elapsed().as_micros() as u64,
                                t0.elapsed().as_micros() as u64,
                            ));
                        }
                        (MvhResp::ok(written as u64, 0), Vec::new())
                    }
                    Err(msg) => err_resp(req, &msg),
                },
                1 => {
                    if !payload.is_empty() {
                        return err_resp(req, "sync_buffer dir=out does not accept request payload");
                    }
                    match guard.sync_buffer_out(req.process_ref, buf_ref, req.arg2) {
                        Ok(bytes) => {
                            let bytes_len = bytes.len();
                            log_op(&format!(
                                "metal-vulkan-host sync_buffer process_ref={} buf_ref={buf_ref} dir=out max={} bytes={bytes_len}",
                                req.process_ref, req.arg2
                            ));
                            if let (Some(t0), Some(t1)) = (t_req, t_op) {
                                log_line(&format!(
                                    "FRAME_TRACE vulkan_sync_buffer ts_wall_us={} process_ref={} buf_ref={buf_ref} dir=out lock_wait_us={lock_wait_us} sync_us={} total_us={} bytes={bytes_len}",
                                    now_wall_us(),
                                    req.process_ref,
                                    t1.elapsed().as_micros() as u64,
                                    t0.elapsed().as_micros() as u64,
                                ));
                            }
                            (
                                MvhResp::ok_payload(bytes_len as u64, 0, bytes_len as u32),
                                bytes,
                            )
                        }
                        Err(msg) => err_resp(req, &msg),
                    }
                }
                other => err_resp(req, &format!("invalid sync_buffer direction {other}")),
            }
        }
        OP_SUBMIT_COMMAND_BUFFER => {
            let queue_ref = match u32::try_from(req.arg0) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("queue_ref {} exceeds u32::MAX", req.arg0)),
            };
            let cb_ref = match u32::try_from(req.arg1) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("cmd_buf_ref {} exceeds u32::MAX", req.arg1)),
            };
            let seg_count = match usize::try_from(req.arg2) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("segment_count {} exceeds usize", req.arg2)),
            };
            match guard.submit_command_buffer(req.process_ref, queue_ref, cb_ref, seg_count, payload) {
                Ok(res) => {
                    let written_buf = res.gpu_written_buffers.len();
                    let written_tex = res.gpu_written_textures.len();
                    let written_count = written_buf + written_tex;
                    let mut out = Vec::with_capacity(written_count * 4);
                    for buf_ref in &res.gpu_written_buffers {
                        out.extend_from_slice(&buf_ref.to_le_bytes());
                    }
                    for tex_ref in &res.gpu_written_textures {
                        out.extend_from_slice(&tex_ref.to_le_bytes());
                    }
                    if out.len() > MAX_RESP_PAYLOAD {
                        return err_resp(
                            req,
                            &format!(
                                "submit_command_buffer written resource list ({} bytes) exceeds MAX_RESP_PAYLOAD",
                                out.len()
                            ),
                        );
                    }
                    log_op(&format!(
                        "metal-vulkan-host submit_command_buffer process_ref={} queue={queue_ref} cb={cb_ref} segs={seg_count} passes={} draws={} blits={} dispatches={} status={} error={} written_tex={written_tex}",
                        req.process_ref, res.passes, res.draws, res.blits, res.dispatches, res.status, res.error
                    ));
                    if let Some(t0) = t_req {
                        log_line(&format!(
                            "FRAME_TRACE vulkan_host ts_wall_us={} process_ref={} queue={queue_ref} cb_ref={cb_ref} segs={seg_count} passes={} draws={} blits={} dispatches={} written_tex={written_tex} written_buf={written_buf} lock_wait_us={lock_wait_us} sync_in_us={} encode_us={} wait_us={} sync_out_us={} total_us={} status={}",
                            now_wall_us(),
                            req.process_ref,
                            res.passes,
                            res.draws,
                            res.blits,
                            res.dispatches,
                            res.sync_in_us,
                            res.encode_us,
                            res.wait_us,
                            res.sync_out_us,
                            t0.elapsed().as_micros() as u64,
                            res.status,
                        ));
                    }
                    (
                        MvhResp::ok_payload(
                            u64::from(res.status),
                            u64::from(res.error),
                            out.len() as u32,
                        ),
                        out,
                    )
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        OP_TEXTURE_ALIGNMENT => {
            let kind = match u32::try_from(req.arg0) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("alignment kind {} exceeds u32::MAX", req.arg0)),
            };
            let raw_pf = match u32::try_from(req.arg1) {
                Ok(v) => v,
                Err(_) => return err_resp(req, &format!("pixel_format {} exceeds u32::MAX", req.arg1)),
            };
            match guard.texture_alignment(req.process_ref, kind, raw_pf) {
                Ok(align) => {
                    log_op(&format!(
                        "metal-vulkan-host texture_alignment process_ref={} kind={kind} pf={raw_pf} align={align}",
                        req.process_ref
                    ));
                    (MvhResp::ok(align, 0), Vec::new())
                }
                Err(msg) => err_resp(req, &msg),
            }
        }
        other => err_resp(req, &format!("unsupported op {other}")),
    }
}

fn handle_client(mut stream: UnixStream, host: Arc<Mutex<VulkanHost>>, shutdown: &AtomicBool) {
    if let Err(e) = stream.set_read_timeout(Some(Duration::from_millis(200))) {
        log_line(&format!("metal-vulkan-host client set_read_timeout failed: {e}"));
        return;
    }

    while !shutdown.load(Ordering::Acquire) {
        match recv_req(&mut stream) {
            Ok(Some((req, fd, payload))) => {
                let (resp, resp_payload) = dispatch_request(&host, &req, fd, &payload);
                if let Err(e) = send_resp(&mut stream, &resp, &resp_payload) {
                    log_line(&format!("metal-vulkan-host client send_resp failed: {e}"));
                    break;
                }
            }
            Ok(None) => break,
            Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::TimedOut) => {
                continue;
            }
            Err(e) => {
                if e.kind() == ErrorKind::InvalidData {
                    let (resp, resp_payload) = MvhResp::err(1, &e.to_string());
                    let _ = send_resp(&mut stream, &resp, &resp_payload);
                }
                log_line(&format!("metal-vulkan-host client recv_req failed: {e}"));
                break;
            }
        }
    }
}

fn reap_finished(workers: &mut Vec<JoinHandle<()>>) {
    let mut active = Vec::with_capacity(workers.len());
    for handle in workers.drain(..) {
        if handle.is_finished() {
            let _ = handle.join();
        } else {
            active.push(handle);
        }
    }
    *workers = active;
}

fn run() -> Result<ExitCode, String> {
    let args = parse_args()?;
    QUIET_MODE.store(args.quiet, Ordering::Relaxed);
    FRAME_TRACE.store(args.frame_trace, Ordering::Relaxed);
    install_signal_handlers()?;

    let host = VulkanHost::open(args.cache_dir)?;
    let max_tg_mem = host.max_threadgroup_memory_length();
    let listener = bind_socket(&args.socket_path)?;
    let host = Arc::new(Mutex::new(host));

    log_line(&format!(
        "metal-vulkan-host ready socket={} max_tg_mem={max_tg_mem}",
        args.socket_path.display()
    ));

    let mut workers: Vec<JoinHandle<()>> = Vec::new();
    while !SHUTDOWN.load(Ordering::Acquire) {
        match listener.accept() {
            Ok((stream, _addr)) => {
                reap_finished(&mut workers);
                let host_clone = Arc::clone(&host);
                let handle = thread::Builder::new()
                    .name("mvh-client".to_string())
                    .spawn(move || handle_client(stream, host_clone, &SHUTDOWN))
                    .map_err(|e| format!("failed to spawn client thread: {e}"))?;
                workers.push(handle);
            }
            Err(e) if e.kind() == ErrorKind::WouldBlock => {
                reap_finished(&mut workers);
                thread::sleep(Duration::from_millis(100));
            }
            Err(e) if e.kind() == ErrorKind::Interrupted => continue,
            Err(e) => {
                log_line(&format!("metal-vulkan-host accept error: {e}"));
                break;
            }
        }
    }

    drop(listener);
    for handle in workers {
        let _ = handle.join();
    }

    let host_mutex = Arc::try_unwrap(host)
        .map_err(|_| "internal error: client threads still hold VulkanHost".to_string())?;
    let host = host_mutex.into_inner().unwrap_or_else(|e| e.into_inner());
    let idle = host.shutdown();

    let _ = fs::remove_file(&args.socket_path);
    log_line(&format!("metal-vulkan-host shutdown idle={idle}"));

    if !idle {
        // SAFETY: `Device::quiesce` returned false; per its contract we must terminate via `_exit`
        // rather than running C/Rust atexit destructors on a live Vulkan device.
        unsafe {
            libc::_exit(0);
        }
    }

    Ok(ExitCode::SUCCESS)
}

fn main() -> ExitCode {
    match run() {
        Ok(code) => code,
        Err(msg) => {
            let _ = writeln!(io::stderr(), "metal-vulkan-host error: {msg}");
            ExitCode::from(1)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::backend::LIVE_VULKAN_LOCK;
    use crate::protocol::{
        create_memfd_with_bytes, send_req_with_fds, MvhReq, MVH_MAGIC, RESP_SIZE,
    };
    use std::io::Read;
    use std::os::fd::AsRawFd;

    fn read_resp(stream: &mut UnixStream) -> (MvhResp, Vec<u8>) {
        let mut hdr = [0u8; RESP_SIZE];
        stream.read_exact(&mut hdr).expect("read resp header");
        let resp = MvhResp::decode(&hdr);
        assert_eq!(resp.magic, MVH_MAGIC);
        let mut payload = vec![0u8; resp.payload_len as usize];
        if !payload.is_empty() {
            stream.read_exact(&mut payload).expect("read resp payload");
        }
        (resp, payload)
    }

    #[test]
    fn ipc_client_dispatch_roundtrip_on_lavapipe() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let host = Arc::new(Mutex::new(
            VulkanHost::open(None).expect("VulkanHost::open"),
        ));
        let shutdown = Arc::new(AtomicBool::new(false));
        let (server_stream, mut client_stream) = UnixStream::pair().expect("pair");

        let host_srv = Arc::clone(&host);
        let shutdown_srv = Arc::clone(&shutdown);
        let worker = thread::spawn(move || handle_client(server_stream, host_srv, &shutdown_srv));

        // 1. PING
        let ping = MvhReq {
            magic: MVH_MAGIC,
            op: OP_PING,
            process_ref: 0,
            arg0: 123,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &ping, &[], &[]).expect("send ping");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 123);
        assert!(payload.is_empty());

        // 2. COMPUTE_INFO
        let cinfo = MvhReq {
            magic: MVH_MAGIC,
            op: OP_COMPUTE_INFO,
            process_ref: 0,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &cinfo, &[], &[]).expect("send compute_info");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(payload.len(), 32);

        // 3. NEW_PROCESS
        let new_proc = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_PROCESS,
            process_ref: 0,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &new_proc, &[], &[]).expect("send new_process");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let pref = resp.value0;
        assert_ne!(pref, 0);
        assert_ne!(resp.value1, 0);

        // 4. NEW_BUFFER (fd)
        let pattern = vec![0x5au8; 512];
        let memfd = create_memfd_with_bytes("ipc-buf", &pattern, 4096);
        let new_buf = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_BUFFER,
            process_ref: pref,
            arg0: 512,
            arg1: 0,
            arg2: 4096,
            flags: FLAG_HAS_SHMEM_FD,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &new_buf, &[memfd.as_raw_fd()], &[]).expect("send buf");
        drop(memfd);
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let buf_ref = resp.value0;

        // 5. NEW_COMMAND_QUEUE + DELETE_OBJECT + RELEASE_PROCESS + unknown op error
        let new_q = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_COMMAND_QUEUE,
            process_ref: pref,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &new_q, &[], &[]).expect("send queue");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let q_ref = resp.value0;

        let del_buf = MvhReq {
            magic: MVH_MAGIC,
            op: OP_DELETE_OBJECT,
            process_ref: pref,
            arg0: 1000,
            arg1: buf_ref,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &del_buf, &[], &[]).expect("send del buf");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 1);

        let del_q = MvhReq {
            magic: MVH_MAGIC,
            op: OP_DELETE_OBJECT,
            process_ref: pref,
            arg0: 1008,
            arg1: q_ref,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &del_q, &[], &[]).expect("send del q");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 1);

        let bad_op = MvhReq {
            magic: MVH_MAGIC,
            op: 999,
            process_ref: pref,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &bad_op, &[], &[]).expect("send bad op");
        let (resp, err_payload) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);
        assert!(std::str::from_utf8(&err_payload).unwrap().contains("unsupported op 999"));

        let rel_proc = MvhReq {
            magic: MVH_MAGIC,
            op: OP_RELEASE_PROCESS,
            process_ref: pref,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&client_stream, &rel_proc, &[], &[]).expect("send release");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);

        drop(client_stream);
        worker.join().expect("worker join");

        let host = Arc::try_unwrap(host)
            .ok()
            .expect("single arc")
            .into_inner()
            .unwrap();
        assert!(host.shutdown());
    }

    #[test]
    fn ipc_client_textures_samplers_ds_fn_bytes_roundtrip() {
        use crate::backend::{build_test_metallib, build_texture_region_cmd};
        use crate::protocol::{
            OP_DELETE_OBJECT, OP_GET_BYTES, OP_NEW_DEPTH_STENCIL, OP_NEW_FUNCTION,
            OP_NEW_SAMPLER, OP_NEW_TEXTURE, OP_RELEASE_PROCESS, OP_REPLACE_REGION,
        };

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let host = Arc::new(Mutex::new(
            VulkanHost::open(None).expect("VulkanHost::open"),
        ));
        let shutdown = Arc::new(AtomicBool::new(false));
        let (server_stream, mut client_stream) = UnixStream::pair().expect("pair");

        let host_srv = Arc::clone(&host);
        let shutdown_srv = Arc::clone(&shutdown);
        let worker = thread::spawn(move || handle_client(server_stream, host_srv, &shutdown_srv));

        let req = |op: u32, process_ref: u64, arg0: u64, arg1: u64, payload_len: u32| MvhReq {
            magic: MVH_MAGIC,
            op,
            process_ref,
            arg0,
            arg1,
            arg2: 0,
            flags: 0,
            payload_len,
        };

        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_PROCESS, 0, 0, 0, 0),
            &[],
            &[],
        )
        .expect("send new_process");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let pref = resp.value0;
        assert_ne!(pref, 0);

        // 1. Color texture (RGBA8Unorm, 4x4, ShaderRead | RenderTarget, Shared)
        let mut color_desc = [0u8; 32];
        color_desc[0..4].copy_from_slice(&((70u32 << 16) | (0x5u32 << 8) | 2u32).to_le_bytes());
        color_desc[4..8].copy_from_slice(&4u32.to_le_bytes());
        color_desc[8..12].copy_from_slice(&4u32.to_le_bytes());
        color_desc[12..16].copy_from_slice(&1u32.to_le_bytes());
        color_desc[16..18].copy_from_slice(&1u16.to_le_bytes());
        color_desc[18..20].copy_from_slice(&1u16.to_le_bytes());
        color_desc[20..22].copy_from_slice(&1u16.to_le_bytes());
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_TEXTURE, pref, 0, 0, color_desc.len() as u32),
            &[],
            &color_desc,
        )
        .expect("send color OP_NEW_TEXTURE");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "color new_texture failed: {:?}", String::from_utf8_lossy(&payload));
        assert!(resp.value0 > 0);
        assert!(resp.value1 >= 1);
        let tex_ref = resp.value0 as u32;

        // 2. Depth-only texture (Depth32Float, 4x4, RenderTarget, Private) -> index None (0)
        let mut depth_desc = [0u8; 32];
        depth_desc[0..4].copy_from_slice(&((252u32 << 16) | (0x4u32 << 8) | 2u32).to_le_bytes());
        depth_desc[4..8].copy_from_slice(&4u32.to_le_bytes());
        depth_desc[8..12].copy_from_slice(&4u32.to_le_bytes());
        depth_desc[12..16].copy_from_slice(&1u32.to_le_bytes());
        depth_desc[16..18].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[18..20].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[20..22].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[22..24].copy_from_slice(&0x20u16.to_le_bytes());
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_TEXTURE, pref, 0, 0, depth_desc.len() as u32),
            &[],
            &depth_desc,
        )
        .expect("send depth OP_NEW_TEXTURE");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "depth new_texture failed: {:?}", String::from_utf8_lossy(&payload));
        assert!(resp.value0 > 0);
        assert_ne!(resp.value0 as u32, tex_ref);
        assert_eq!(resp.value1, 0);
        let depth_tex_ref = resp.value0 as u32;

        // Bad descriptor size error
        let short_desc = [0u8; 31];
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_TEXTURE, pref, 0, 0, short_desc.len() as u32),
            &[],
            &short_desc,
        )
        .expect("send bad OP_NEW_TEXTURE");
        let (resp, err_payload) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);
        assert!(!err_payload.is_empty());

        // 3. OP_REPLACE_REGION + OP_GET_BYTES roundtrip
        let pixels: Vec<u8> = (0..64u8).map(|i| i.wrapping_mul(3).wrapping_add(7)).collect();
        let replace_cmd = build_texture_region_cmd(
            2,
            tex_ref,
            [0, 0, 0],
            [4, 4, 1],
            0,
            0,
            16,
            64,
            &pixels,
        );
        send_req_with_fds(
            &client_stream,
            &req(OP_REPLACE_REGION, pref, 0, 0, replace_cmd.len() as u32),
            &[],
            &replace_cmd,
        )
        .expect("send OP_REPLACE_REGION");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "replace_region failed: {:?}", String::from_utf8_lossy(&payload));
        assert_eq!(resp.value0, u64::from(tex_ref));
        assert_eq!(resp.value1, 64);

        let get_cmd =
            build_texture_region_cmd(5, tex_ref, [0, 0, 0], [4, 4, 1], 0, 0, 16, 64, &[]);
        send_req_with_fds(
            &client_stream,
            &req(OP_GET_BYTES, pref, 64, 0, get_cmd.len() as u32),
            &[],
            &get_cmd,
        )
        .expect("send OP_GET_BYTES");
        let (resp, got_pixels) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "get_bytes failed: {:?}", String::from_utf8_lossy(&got_pixels));
        assert_eq!(resp.value0, u64::from(tex_ref));
        assert_eq!(resp.payload_len, 64);
        assert_eq!(got_pixels, pixels);

        // OP_GET_BYTES with max_bytes < needed fails cleanly
        send_req_with_fds(
            &client_stream,
            &req(OP_GET_BYTES, pref, 63, 0, get_cmd.len() as u32),
            &[],
            &get_cmd,
        )
        .expect("send small-max OP_GET_BYTES");
        let (resp, err_payload) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);
        assert!(std::str::from_utf8(&err_payload).unwrap().contains("exceeds max_bytes"));

        // 4. OP_NEW_SAMPLER
        let mut samp_desc = [0u8; 24];
        samp_desc[0..8].copy_from_slice(&(1u64 << 31).to_le_bytes());
        samp_desc[8..12].copy_from_slice(&0.0f32.to_le_bytes());
        samp_desc[12..16].copy_from_slice(&32.0f32.to_le_bytes());
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_SAMPLER, pref, 0, 0, samp_desc.len() as u32),
            &[],
            &samp_desc,
        )
        .expect("send OP_NEW_SAMPLER");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "new_sampler failed: {:?}", String::from_utf8_lossy(&payload));
        assert!(resp.value0 > 0);
        assert!(resp.value1 >= 1);
        let sampler_ref = resp.value0 as u32;

        // 5. OP_NEW_DEPTH_STENCIL
        let mut ds_desc = [0u8; 28];
        ds_desc[0..4].copy_from_slice(&(7u32 | 8u32).to_le_bytes());
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_DEPTH_STENCIL, pref, 0, 0, ds_desc.len() as u32),
            &[],
            &ds_desc,
        )
        .expect("send OP_NEW_DEPTH_STENCIL");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "new_depth_stencil failed: {:?}", String::from_utf8_lossy(&payload));
        assert!(resp.value0 > 0);
        let ds_ref = resp.value0 as u32;

        // 6. OP_NEW_FUNCTION (valid + invalid)
        let mtlb = build_test_metallib(&[("vertex_main", 0)]);
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_FUNCTION, pref, 0, 0, mtlb.len() as u32),
            &[],
            &mtlb,
        )
        .expect("send OP_NEW_FUNCTION");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0, "new_function failed: {:?}", String::from_utf8_lossy(&payload));
        assert!(resp.value0 > 0);
        let fn_ref = resp.value0 as u32;

        let bad_mtlb = b"BAD!";
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_FUNCTION, pref, 0, 0, bad_mtlb.len() as u32),
            &[],
            bad_mtlb,
        )
        .expect("send bad OP_NEW_FUNCTION");
        let (resp, _) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);

        // 7. OP_DELETE_OBJECT for 1001, 1002, 1003, 1005
        for (del_op, obj_ref) in [
            (1001u64, tex_ref),
            (1001u64, depth_tex_ref),
            (1002u64, ds_ref),
            (1003u64, sampler_ref),
            (1005u64, fn_ref),
        ] {
            send_req_with_fds(
                &client_stream,
                &req(OP_DELETE_OBJECT, pref, del_op, u64::from(obj_ref), 0),
                &[],
                &[],
            )
            .expect("send delete first");
            let (resp, _) = read_resp(&mut client_stream);
            assert_eq!(resp.status, 0);
            assert_eq!(resp.value0, 1);

            send_req_with_fds(
                &client_stream,
                &req(OP_DELETE_OBJECT, pref, del_op, u64::from(obj_ref), 0),
                &[],
                &[],
            )
            .expect("send delete second");
            let (resp, _) = read_resp(&mut client_stream);
            assert_eq!(resp.status, 0);
            assert_eq!(resp.value0, 0);
        }

        // Re-create textures + sampler after deletion to verify reclaimed indices and process teardown:
        // depth-only fallback returned idx=2 first, then deleting tex_ref=1 queued idx=1 behind it.
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_TEXTURE, pref, 0, 0, color_desc.len() as u32),
            &[],
            &color_desc,
        )
        .expect("send reused OP_NEW_TEXTURE #1");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value1, 2);

        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_TEXTURE, pref, 0, 0, color_desc.len() as u32),
            &[],
            &color_desc,
        )
        .expect("send reused OP_NEW_TEXTURE #2");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value1, 1);

        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_SAMPLER, pref, 0, 0, samp_desc.len() as u32),
            &[],
            &samp_desc,
        )
        .expect("send reused OP_NEW_SAMPLER");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value1, 1);

        // 8. OP_RELEASE_PROCESS + shutdown
        send_req_with_fds(
            &client_stream,
            &req(OP_RELEASE_PROCESS, pref, 0, 0, 0),
            &[],
            &[],
        )
        .expect("send release");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);

        drop(client_stream);
        worker.join().expect("worker join");

        let host = Arc::try_unwrap(host)
            .ok()
            .expect("single arc")
            .into_inner()
            .unwrap();
        assert!(host.shutdown());
    }

    #[test]
    fn ipc_client_render_pipeline_roundtrip() {
        use crate::backend::{
            build_test_metallib, captured_step3b_dumps_dir, extract_cpl_from_t12,
            remap_cpl_function_refs,
        };
        use crate::protocol::{
            OP_DELETE_OBJECT, OP_NEW_FUNCTION, OP_NEW_PROCESS, OP_NEW_RENDER_PIPELINE,
            OP_RELEASE_PROCESS,
        };

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let host = Arc::new(Mutex::new(
            VulkanHost::open(None).expect("VulkanHost::open"),
        ));
        let shutdown = Arc::new(AtomicBool::new(false));
        let (server_stream, mut client_stream) = UnixStream::pair().expect("pair");

        let host_srv = Arc::clone(&host);
        let shutdown_srv = Arc::clone(&shutdown);
        let worker = thread::spawn(move || handle_client(server_stream, host_srv, &shutdown_srv));

        let req = |op: u32, process_ref: u64, arg0: u64, arg1: u64, payload_len: u32| MvhReq {
            magic: MVH_MAGIC,
            op,
            process_ref,
            arg0,
            arg1,
            arg2: 0,
            flags: 0,
            payload_len,
        };

        send_req_with_fds(&client_stream, &req(OP_NEW_PROCESS, 0, 0, 0, 0), &[], &[])
            .expect("send new_process");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let pref = resp.value0;
        assert_ne!(pref, 0);

        // 1. Invalid/empty CPL fails over IPC without dropping the connection
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_RENDER_PIPELINE, pref, 0, 0, 0),
            &[],
            &[],
        )
        .expect("send empty OP_NEW_RENDER_PIPELINE");
        let (resp, err_payload) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);
        assert!(!err_payload.is_empty());

        // 2. Synthetic CPL referencing a Kernel function fails stage check over IPC
        let mtlb_kern = build_test_metallib(&[("k", 2)]);
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_FUNCTION, pref, 0, 0, mtlb_kern.len() as u32),
            &[],
            &mtlb_kern,
        )
        .expect("send kernel OP_NEW_FUNCTION");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        let kern_ref = resp.value0 as u32;
        let bad_cpl: Vec<u8> = [1u8, 1u8, 4u8]
            .into_iter()
            .chain(kern_ref.to_le_bytes())
            .collect();
        send_req_with_fds(
            &client_stream,
            &req(OP_NEW_RENDER_PIPELINE, pref, 0, 0, bad_cpl.len() as u32),
            &[],
            &bad_cpl,
        )
        .expect("send bad-stage OP_NEW_RENDER_PIPELINE");
        let (resp, err_payload) = read_resp(&mut client_stream);
        assert_ne!(resp.status, 0);
        assert!(String::from_utf8_lossy(&err_payload).contains("stage"));

        // 3. Delete unknown pipeline ref (1007) returns Ok(false) -> value0 == 0
        send_req_with_fds(
            &client_stream,
            &req(OP_DELETE_OBJECT, pref, 1007, 9999, 0),
            &[],
            &[],
        )
        .expect("send unknown 1007 delete");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 0);

        // 4. Captured Step 3b plane_color render pipeline roundtrip
        let dumps_dir = captured_step3b_dumps_dir();
        assert!(
            dumps_dir.is_dir(),
            "missing captured Step 3b evidence dumps at {}",
            dumps_dir.display()
        );
        let frag_ir = std::fs::read(dumps_dir.join("msg-000011-t15-functionIR.bin"))
            .expect("read msg-000011-t15");
        let vert_ir = std::fs::read(dumps_dir.join("msg-000012-t15-functionIR.bin"))
            .expect("read msg-000012-t15");
        let pipe_t12 = std::fs::read(dumps_dir.join("msg-000013-t12-command.bin"))
            .expect("read msg-000013-t12");

        let mut remap = std::collections::HashMap::new();
        for (client_ref, ir) in [(8u32, frag_ir), (9u32, vert_ir)] {
            send_req_with_fds(
                &client_stream,
                &req(OP_NEW_FUNCTION, pref, 0, 0, ir.len() as u32),
                &[],
                &ir,
            )
            .expect("send captured OP_NEW_FUNCTION");
            let (resp, payload) = read_resp(&mut client_stream);
            assert_eq!(
                resp.status,
                0,
                "captured new_function failed: {}",
                String::from_utf8_lossy(&payload)
            );
            remap.insert(client_ref, resp.value0 as u32);
        }

        let raw_cpl = extract_cpl_from_t12(&pipe_t12).expect("extract cpl");
        let remapped_cpl = remap_cpl_function_refs(raw_cpl, &remap).expect("remap cpl");
        send_req_with_fds(
            &client_stream,
            &req(
                OP_NEW_RENDER_PIPELINE,
                pref,
                0,
                0,
                remapped_cpl.len() as u32,
            ),
            &[],
            &remapped_cpl,
        )
        .expect("send captured OP_NEW_RENDER_PIPELINE");
        let (resp, payload) = read_resp(&mut client_stream);
        assert_eq!(
            resp.status,
            0,
            "captured new_render_pipeline failed: {}",
            String::from_utf8_lossy(&payload)
        );
        let pipe_ref = resp.value0;
        assert!(pipe_ref > 0);

        send_req_with_fds(
            &client_stream,
            &req(OP_DELETE_OBJECT, pref, 1007, pipe_ref, 0),
            &[],
            &[],
        )
        .expect("send 1007 delete");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 1);

        send_req_with_fds(
            &client_stream,
            &req(OP_DELETE_OBJECT, pref, 1007, pipe_ref, 0),
            &[],
            &[],
        )
        .expect("send duplicate 1007 delete");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 0);

        send_req_with_fds(
            &client_stream,
            &req(OP_RELEASE_PROCESS, pref, 0, 0, 0),
            &[],
            &[],
        )
        .expect("send release");
        let (resp, _) = read_resp(&mut client_stream);
        assert_eq!(resp.status, 0);

        drop(client_stream);
        worker.join().expect("worker join");

        let host = Arc::try_unwrap(host)
            .ok()
            .expect("single arc")
            .into_inner()
            .unwrap();
        assert!(host.shutdown());
    }

    #[test]
    fn ipc_client_texture_view_sync_and_submit_roundtrip() {
        use crate::backend::{
            build_test_blit_copy_tex_to_buf_cmd, build_test_render_pass_clear_cmd,
            build_test_segment_block, pack_test_segments,
        };
        use crate::protocol::{
            OP_DELETE_OBJECT, OP_NEW_BUFFER, OP_NEW_COMMAND_QUEUE, OP_NEW_PROCESS, OP_NEW_TEXTURE,
            OP_NEW_TEXTURE_VIEW, OP_RELEASE_PROCESS, OP_SUBMIT_COMMAND_BUFFER, OP_SYNC_BUFFER,
        };

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let host = Arc::new(Mutex::new(
            VulkanHost::open(None).expect("VulkanHost::open"),
        ));
        let shutdown = Arc::new(AtomicBool::new(false));
        let (server_stream, mut client_stream) = UnixStream::pair().expect("pair");

        let host_srv = Arc::clone(&host);
        let shutdown_srv = Arc::clone(&shutdown);
        let worker = thread::spawn(move || handle_client(server_stream, host_srv, &shutdown_srv));

        let rpc = |stream: &mut UnixStream,
                   op: u32,
                   process_ref: u64,
                   arg0: u64,
                   arg1: u64,
                   arg2: u64,
                   flags: u32,
                   payload: &[u8]|
         -> (MvhResp, Vec<u8>) {
            let req = MvhReq {
                magic: MVH_MAGIC,
                op,
                process_ref,
                arg0,
                arg1,
                arg2,
                flags,
                payload_len: payload.len() as u32,
            };
            send_req_with_fds(stream, &req, &[], payload).expect("send req");
            read_resp(stream)
        };

        let (resp, _) = rpc(&mut client_stream, OP_NEW_PROCESS, 0, 0, 0, 0, 0, &[]);
        assert_eq!(resp.status, 0);
        let pref = resp.value0;

        let (resp, _) = rpc(&mut client_stream, OP_NEW_COMMAND_QUEUE, pref, 64, 0, 0, 0, &[]);
        assert_eq!(resp.status, 0);
        let q_ref = resp.value0;

        // R8Unorm(10) 192x192 usage=0x17 -> OP_NEW_TEXTURE_VIEW A8Unorm(1)
        let mut r8_desc = [0u8; 32];
        r8_desc[0..4].copy_from_slice(&((10u32 << 16) | (0x17u32 << 8) | 2u32).to_le_bytes());
        r8_desc[4..8].copy_from_slice(&192u32.to_le_bytes());
        r8_desc[8..12].copy_from_slice(&192u32.to_le_bytes());
        r8_desc[12..16].copy_from_slice(&1u32.to_le_bytes());
        r8_desc[16..18].copy_from_slice(&1u16.to_le_bytes());
        r8_desc[18..20].copy_from_slice(&1u16.to_le_bytes());
        r8_desc[20..22].copy_from_slice(&1u16.to_le_bytes());
        let (resp, payload) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE,
            pref,
            0,
            0,
            0,
            FLAG_INLINE_BYTES,
            &r8_desc,
        );
        assert_eq!(resp.status, 0, "new R8Unorm failed: {}", String::from_utf8_lossy(&payload));
        let r8_ref = resp.value0;

        let (resp, payload) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE_VIEW,
            pref,
            r8_ref,
            1,
            0,
            0,
            &[],
        );
        assert_eq!(resp.status, 0, "new_texture_view failed: {}", String::from_utf8_lossy(&payload));
        let view_ref = resp.value0;
        assert_ne!(view_ref, 0);
        assert_ne!(resp.value1, u64::MAX);

        // Depth-only view returns value1 == u64::MAX
        let mut depth_desc = [0u8; 32];
        depth_desc[0..4].copy_from_slice(&((252u32 << 16) | (0x4u32 << 8) | 2u32).to_le_bytes());
        depth_desc[4..8].copy_from_slice(&8u32.to_le_bytes());
        depth_desc[8..12].copy_from_slice(&8u32.to_le_bytes());
        depth_desc[12..16].copy_from_slice(&1u32.to_le_bytes());
        depth_desc[16..18].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[18..20].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[20..22].copy_from_slice(&1u16.to_le_bytes());
        depth_desc[22..24].copy_from_slice(&0x20u16.to_le_bytes());
        let (resp, _) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE,
            pref,
            0,
            0,
            0,
            FLAG_INLINE_BYTES,
            &depth_desc,
        );
        assert_eq!(resp.status, 0);
        let depth_ref = resp.value0;

        let (resp, _) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE_VIEW,
            pref,
            depth_ref,
            252,
            0,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value1, u64::MAX);

        let (resp, _) = rpc(
            &mut client_stream,
            OP_DELETE_OBJECT,
            pref,
            1001,
            view_ref,
            0,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 1);

        // OP_NEW_TEXTURE BGRA8Unorm 4x4 + OP_NEW_BUFFER 64B + OP_SYNC_BUFFER roundtrip
        let mut bgra_desc = [0u8; 32];
        bgra_desc[0..4].copy_from_slice(&((80u32 << 16) | (0x7u32 << 8) | 2u32).to_le_bytes());
        bgra_desc[4..8].copy_from_slice(&4u32.to_le_bytes());
        bgra_desc[8..12].copy_from_slice(&4u32.to_le_bytes());
        bgra_desc[12..16].copy_from_slice(&1u32.to_le_bytes());
        bgra_desc[16..18].copy_from_slice(&1u16.to_le_bytes());
        bgra_desc[18..20].copy_from_slice(&1u16.to_le_bytes());
        bgra_desc[20..22].copy_from_slice(&1u16.to_le_bytes());
        let (resp, _) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE,
            pref,
            0,
            0,
            0,
            FLAG_INLINE_BYTES,
            &bgra_desc,
        );
        assert_eq!(resp.status, 0);
        let tex_ref = resp.value0 as u32;

        let (resp, _) = rpc(&mut client_stream, OP_NEW_BUFFER, pref, 64, 0, 0, 0, &[]);
        assert_eq!(resp.status, 0);
        let buf_ref = resp.value0 as u32;

        let (resp, _) = rpc(
            &mut client_stream,
            OP_SYNC_BUFFER,
            pref,
            u64::from(buf_ref),
            0,
            8,
            FLAG_INLINE_BYTES,
            &[1, 2, 3, 4],
        );
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 4);

        let (resp, buf_data) = rpc(
            &mut client_stream,
            OP_SYNC_BUFFER,
            pref,
            u64::from(buf_ref),
            1,
            64,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 64);
        assert_eq!(&buf_data[8..12], &[1, 2, 3, 4]);

        // OP_SUBMIT_COMMAND_BUFFER: render clear + blit tex->buf
        let clear = [
            f64::from(0x11u8) / 255.0,
            f64::from(0x22u8) / 255.0,
            f64::from(0x33u8) / 255.0,
            1.0,
        ];
        let seg0 = build_test_segment_block(
            0,
            0,
            0,
            &build_test_render_pass_clear_cmd(tex_ref, 4, 4, clear),
        );
        let seg1 = build_test_segment_block(
            2,
            0,
            0,
            &build_test_blit_copy_tex_to_buf_cmd(tex_ref, buf_ref, [4, 4, 1], 0, 16, 64),
        );
        let submit_pay = pack_test_segments(&[seg0, seg1]);
        let (resp, written_pay) = rpc(
            &mut client_stream,
            OP_SUBMIT_COMMAND_BUFFER,
            pref,
            q_ref,
            1,
            2,
            FLAG_INLINE_BYTES,
            &submit_pay,
        );
        assert_eq!(resp.status, 0, "submit failed: {}", String::from_utf8_lossy(&written_pay));
        assert_eq!(resp.value0, 4);
        assert_eq!(resp.value1, 0);
        let mut expected_written = Vec::with_capacity(8);
        expected_written.extend_from_slice(&buf_ref.to_le_bytes());
        expected_written.extend_from_slice(&tex_ref.to_le_bytes());
        assert_eq!(written_pay, expected_written);

        let (resp, cleared_bytes) = rpc(
            &mut client_stream,
            OP_SYNC_BUFFER,
            pref,
            u64::from(buf_ref),
            1,
            64,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        let expected: Vec<u8> = [0x33u8, 0x22, 0x11, 0xff]
            .iter()
            .copied()
            .cycle()
            .take(64)
            .collect();
        assert_eq!(cleared_bytes, expected);

        // Error checks
        assert_ne!(
            rpc(&mut client_stream, OP_NEW_TEXTURE_VIEW, pref, r8_ref, 99999, 0, 0, &[])
                .0
                .status,
            0
        );
        assert_ne!(
            rpc(
                &mut client_stream,
                OP_SYNC_BUFFER,
                pref,
                u64::from(buf_ref),
                2,
                64,
                0,
                &[],
            )
            .0
            .status,
            0
        );

        let empty_compute = pack_test_segments(&[build_test_segment_block(1, 0, 0, &[])]);
        let (cresp, _) = rpc(
            &mut client_stream,
            OP_SUBMIT_COMMAND_BUFFER,
            pref,
            q_ref,
            2,
            1,
            FLAG_INLINE_BYTES,
            &empty_compute,
        );
        assert_eq!(cresp.status, 0);
        assert_eq!(cresp.value0, 4);

        let bad_enc = pack_test_segments(&[build_test_segment_block(3, 0, 0, &[])]);
        assert_ne!(
            rpc(
                &mut client_stream,
                OP_SUBMIT_COMMAND_BUFFER,
                pref,
                q_ref,
                3,
                1,
                FLAG_INLINE_BYTES,
                &bad_enc,
            )
            .0
            .status,
            0
        );

        let (resp, _) = rpc(
            &mut client_stream,
            crate::protocol::OP_TEXTURE_ALIGNMENT,
            pref,
            0,
            90,
            0,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        assert!(resp.value0 >= 1 && resp.value0.is_power_of_two());
        let (resp, _) = rpc(
            &mut client_stream,
            crate::protocol::OP_TEXTURE_ALIGNMENT,
            pref,
            1,
            90,
            0,
            0,
            &[],
        );
        assert_eq!(resp.status, 0);
        assert!(resp.value0 >= 1 && resp.value0.is_power_of_two());
        assert_ne!(
            rpc(
                &mut client_stream,
                crate::protocol::OP_TEXTURE_ALIGNMENT,
                pref,
                0,
                99999,
                0,
                0,
                &[],
            )
            .0
            .status,
            0
        );

        assert_eq!(
            rpc(&mut client_stream, OP_RELEASE_PROCESS, pref, 0, 0, 0, 0, &[])
                .0
                .status,
            0
        );

        drop(client_stream);
        worker.join().expect("worker join");

        let host = Arc::try_unwrap(host)
            .ok()
            .expect("single arc")
            .into_inner()
            .unwrap();
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_unix_socket_texture_view_ex() {
        use crate::protocol::{
            OP_DELETE_OBJECT, OP_NEW_PROCESS, OP_NEW_TEXTURE, OP_NEW_TEXTURE_VIEW_EX,
            OP_RELEASE_PROCESS,
        };

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let host = Arc::new(Mutex::new(
            VulkanHost::open(None).expect("VulkanHost::open"),
        ));
        let shutdown = Arc::new(AtomicBool::new(false));
        let (server_stream, mut client_stream) = UnixStream::pair().expect("pair");

        let host_srv = Arc::clone(&host);
        let shutdown_srv = Arc::clone(&shutdown);
        let worker = thread::spawn(move || handle_client(server_stream, host_srv, &shutdown_srv));

        let rpc = |stream: &mut UnixStream,
                   op: u32,
                   process_ref: u64,
                   flags: u32,
                   payload: &[u8]|
         -> (MvhResp, Vec<u8>) {
            let req = MvhReq {
                magic: MVH_MAGIC,
                op,
                process_ref,
                arg0: 0,
                arg1: 0,
                arg2: 0,
                flags,
                payload_len: payload.len() as u32,
            };
            send_req_with_fds(stream, &req, &[], payload).expect("send req");
            read_resp(stream)
        };

        let make_tex_desc = |w: u32, h: u32, mip: u16, pf: u32, usage: u32| -> [u8; 32] {
            let mut raw = [0u8; 32];
            let packed = 2u32 | ((usage & 0xff) << 8) | ((pf & 0xffff) << 16);
            raw[0..4].copy_from_slice(&packed.to_le_bytes());
            raw[4..8].copy_from_slice(&w.to_le_bytes());
            raw[8..12].copy_from_slice(&h.to_le_bytes());
            raw[12..16].copy_from_slice(&1u32.to_le_bytes());
            raw[16..18].copy_from_slice(&mip.to_le_bytes());
            raw[18..20].copy_from_slice(&1u16.to_le_bytes());
            raw[20..22].copy_from_slice(&1u16.to_le_bytes());
            raw
        };

        let make_view_ex = |base: u32,
                            pf: u32,
                            tt: u32,
                            lvl_start: u32,
                            lvl_len: u32,
                            sl_start: u32,
                            sl_len: u32|
         -> [u8; 32] {
            let mut buf = [0u8; 32];
            for (i, v) in [base, pf, tt, 0, lvl_start, lvl_len, sl_start, sl_len]
                .iter()
                .enumerate()
            {
                buf[i * 4..(i + 1) * 4].copy_from_slice(&v.to_le_bytes());
            }
            buf
        };

        let (resp, _) = rpc(&mut client_stream, OP_NEW_PROCESS, 0, 0, &[]);
        assert_eq!(resp.status, 0);
        let pref = resp.value0;

        let desc594 = make_tex_desc(594, 594, 4, 80, 0x17);
        let (resp, pay) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE,
            pref,
            FLAG_INLINE_BYTES,
            &desc594,
        );
        assert_eq!(
            resp.status,
            0,
            "new 594x594 mip=4 failed: {}",
            String::from_utf8_lossy(&pay)
        );
        let tex594_ref = resp.value0 as u32;

        let desc64 = make_tex_desc(64, 64, 1, 80, 0x07);
        let (resp, pay) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE,
            pref,
            FLAG_INLINE_BYTES,
            &desc64,
        );
        assert_eq!(
            resp.status,
            0,
            "new 64x64 mip=1 failed: {}",
            String::from_utf8_lossy(&pay)
        );
        let tex64_ref = resp.value0 as u32;

        // Valid live-capture shapes via OP_NEW_TEXTURE_VIEW_EX
        let (resp, pay) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE_VIEW_EX,
            pref,
            FLAG_INLINE_BYTES,
            &make_view_ex(tex594_ref, 81, 2, 0, 2, 0, 1),
        );
        assert_eq!(
            resp.status,
            0,
            "594x594 levels={{0,2}} failed: {}",
            String::from_utf8_lossy(&pay)
        );
        let v594_ref = resp.value0;
        assert_ne!(v594_ref, 0);
        assert_eq!(resp.value1, 0);

        let (resp, pay) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE_VIEW_EX,
            pref,
            FLAG_INLINE_BYTES,
            &make_view_ex(tex594_ref, 80, 2, 1, 2, 0, 1),
        );
        assert_eq!(
            resp.status,
            0,
            "594x594 levels={{1,2}} failed: {}",
            String::from_utf8_lossy(&pay)
        );
        let v297_ref = resp.value0;
        assert_ne!(v297_ref, 0);
        assert_eq!(resp.value1, 0);

        let (resp, pay) = rpc(
            &mut client_stream,
            OP_NEW_TEXTURE_VIEW_EX,
            pref,
            FLAG_INLINE_BYTES,
            &make_view_ex(tex64_ref, 81, 2, 0, 1, 0, 1),
        );
        assert_eq!(
            resp.status,
            0,
            "64x64 levels={{0,1}} failed: {}",
            String::from_utf8_lossy(&pay)
        );
        let v64_ref = resp.value0;
        assert_ne!(v64_ref, 0);
        assert_eq!(resp.value1, 0);

        // Truthful error responses over socket
        let err_payloads: &[&[u8]] = &[
            &[],
            &[0u8; 31],
            &[0u8; 33],
            &make_view_ex(tex594_ref, 80, 2, 0, 0, 0, 1),
            &make_view_ex(tex594_ref, 80, 2, 0, 1, 0, 0),
            &make_view_ex(tex594_ref, 80, 2, 3, 2, 0, 1),
            &make_view_ex(tex594_ref, 80, 2, 0, 1, 0, 2),
            &make_view_ex(tex594_ref, 80, 99, 0, 1, 0, 1),
            &make_view_ex(tex594_ref, 99999, 2, 0, 1, 0, 1),
            &make_view_ex(999_999, 80, 2, 0, 1, 0, 1),
        ];
        for (i, bad) in err_payloads.iter().enumerate() {
            let (er, ep) = rpc(
                &mut client_stream,
                OP_NEW_TEXTURE_VIEW_EX,
                pref,
                FLAG_INLINE_BYTES,
                bad,
            );
            assert_ne!(er.status, 0, "error payload {i} should fail");
            assert!(
                !ep.is_empty() && std::str::from_utf8(&ep).is_ok(),
                "error payload {i} must return UTF-8 message"
            );
        }

        // Delete created views via OP_DELETE_OBJECT
        for view_ref in [v594_ref, v297_ref, v64_ref] {
            let del_req = MvhReq {
                magic: MVH_MAGIC,
                op: OP_DELETE_OBJECT,
                process_ref: pref,
                arg0: 1001,
                arg1: view_ref,
                arg2: 0,
                flags: 0,
                payload_len: 0,
            };
            send_req_with_fds(&client_stream, &del_req, &[], &[]).expect("send delete");
            let (dr, _) = read_resp(&mut client_stream);
            assert_eq!(dr.status, 0);
            assert_eq!(dr.value0, 1);
        }

        assert_eq!(
            rpc(&mut client_stream, OP_RELEASE_PROCESS, pref, 0, &[])
                .0
                .status,
            0
        );

        drop(client_stream);
        worker.join().expect("worker join");

        let host = Arc::try_unwrap(host)
            .ok()
            .expect("single arc")
            .into_inner()
            .unwrap();
        assert!(host.shutdown());
    }

    #[test]
    fn parse_args_handles_quiet_flag_and_env() {
        let plain = parse_args_from(["--socket", "/tmp/a.sock"], false).expect("plain args");
        assert!(!plain.quiet);
        assert!(!plain.frame_trace);
        let flagged = parse_args_from(["--socket", "/tmp/a.sock", "--quiet"], false)
            .expect("quiet flag");
        assert!(flagged.quiet);
        assert!(!flagged.frame_trace);
        let traced = parse_args_from(["--socket", "/tmp/a.sock", "--frame-trace"], false)
            .expect("frame-trace flag");
        assert!(traced.frame_trace);
        let env_set = parse_args_from(["--socket", "/tmp/a.sock"], true).expect("env quiet");
        assert!(env_set.quiet);
        let help = match parse_args_from(["--help"], false) {
            Ok(_) => panic!("--help should return usage Err"),
            Err(msg) => msg,
        };
        assert!(help.contains("[--quiet]"));
        assert!(help.contains("[--frame-trace]"));
    }
}
