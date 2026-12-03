use std::collections::HashMap;
use std::os::fd::OwnedFd;
use std::path::PathBuf;
use std::time::Duration;

use metal2vulkan_runtime::{
    Block, Buffer, CommandQueue, Device, DeviceOptions, Instance, MemoryClass, MAX_BUFFER_LENGTH,
};

use crate::protocol::MmapShared;

/// Drop order is load-bearing: `buffer` drops before `_block` (so the block returns cleanly
/// with no remaining buffer handle), followed by `guest_shmem` (`munmap`).
struct HostedBuffer {
    #[allow(dead_code)]
    buffer: Buffer,
    _block: Block,
    #[allow(dead_code)]
    guest_shmem: Option<MmapShared>,
    #[allow(dead_code)]
    options: u64,
}

struct ProcessState {
    next_ref: u32,
    buffers: HashMap<u32, HostedBuffer>,
    queues: HashMap<u32, CommandQueue>,
}

impl ProcessState {
    fn new() -> Self {
        Self {
            next_ref: 1,
            buffers: HashMap::new(),
            queues: HashMap::new(),
        }
    }

    fn alloc_ref(&mut self) -> Result<u32, String> {
        for _ in 0..u32::MAX {
            let candidate = self.next_ref;
            self.next_ref = self.next_ref.wrapping_add(1);
            if self.next_ref == 0 {
                self.next_ref = 1;
            }
            if candidate != 0
                && !self.buffers.contains_key(&candidate)
                && !self.queues.contains_key(&candidate)
            {
                return Ok(candidate);
            }
        }
        Err("exhausted per-process object references".to_string())
    }
}

/// Real `metal2vulkan-runtime` host state backed by Vulkan (`lavapipe` or any device passing
/// `PhysicalDevice::check`). Declaration order drops `processes` before `device` before `instance`.
pub struct VulkanHost {
    processes: HashMap<u64, ProcessState>,
    device: Device,
    instance: Instance,
    max_compute_workgroup_size: [u32; 3],
    registry_id: u64,
    next_process_ref: u64,
}

impl VulkanHost {
    pub fn open(cache_dir: Option<PathBuf>) -> Result<Self, String> {
        let instance = Instance::new(&[]).map_err(|e| format!("Instance::new failed: {e}"))?;
        let physicals = instance
            .physical_devices()
            .map_err(|e| format!("physical_devices failed: {e}"))?;

        if physicals.is_empty() {
            return Err("no Vulkan physical devices available".to_string());
        }

        let mut chosen = None;
        let mut reject_reasons = Vec::new();
        for physical in physicals {
            match physical.check() {
                Ok(_) => {
                    chosen = Some(physical);
                    break;
                }
                Err(below) => reject_reasons.push(format!("{below}")),
            }
        }
        let physical = chosen.ok_or_else(|| {
            format!(
                "no Vulkan physical device met metal2vulkan-runtime floor: {}",
                reject_reasons.join("; ")
            )
        })?;

        let (_, vk_instance) = instance.raw();
        // SAFETY: `physical` was enumerated from `vk_instance` above.
        let props = unsafe { vk_instance.get_physical_device_properties(physical.raw()) };
        let max_compute_workgroup_size = props.limits.max_compute_work_group_size;
        let raw_reg = ((props.vendor_id as u64) << 32) | (props.device_id as u64);
        let registry_id = if raw_reg != 0 { raw_reg } else { 0x100000001 };

        let mut options = DeviceOptions::default();
        options.pipeline_cache_dir = cache_dir;
        let device =
            Device::new(&physical, options).map_err(|e| format!("Device::new failed: {e}"))?;

        Ok(Self {
            processes: HashMap::new(),
            device,
            instance,
            max_compute_workgroup_size,
            registry_id,
            next_process_ref: 1,
        })
    }

    pub fn registry_id(&self) -> u64 {
        self.registry_id
    }

    pub fn max_threadgroup_memory_length(&self) -> u32 {
        self.device.max_threadgroup_memory_length()
    }

    pub fn max_compute_workgroup_size(&self) -> [u32; 3] {
        self.max_compute_workgroup_size
    }

    pub fn new_process(&mut self) -> u64 {
        loop {
            let pref = self.next_process_ref;
            self.next_process_ref = self.next_process_ref.wrapping_add(1);
            if self.next_process_ref == 0 {
                self.next_process_ref = 1;
            }
            if pref != 0 && !self.processes.contains_key(&pref) {
                self.processes.insert(pref, ProcessState::new());
                return pref;
            }
        }
    }

    pub fn release_process(&mut self, pref: u64) -> bool {
        self.processes.remove(&pref).is_some()
    }

    pub fn new_buffer(
        &mut self,
        process_ref: u64,
        length: u64,
        options: u64,
        mapped_len: u64,
        shmem_fd: Option<OwnedFd>,
        inline_bytes: &[u8],
    ) -> Result<(u32, &'static str), String> {
        if length == 0 {
            return Err("new_buffer: length must be > 0".to_string());
        }
        if length > MAX_BUFFER_LENGTH {
            return Err(format!(
                "new_buffer: length {length} exceeds MAX_BUFFER_LENGTH ({MAX_BUFFER_LENGTH})"
            ));
        }
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }

        let storage_mode = (options >> 4) & 0xf;
        let hosted = match storage_mode {
            0 => {
                if shmem_fd.is_some() && !inline_bytes.is_empty() {
                    return Err("new_buffer: cannot specify both shmem_fd and inline_bytes".to_string());
                }
                let len_usize = usize::try_from(length)
                    .map_err(|_| format!("new_buffer: length {length} overflows usize"))?;
                let alloc_len = length.max(4096);
                let block = self
                    .device
                    .take_block(MemoryClass::Shared, alloc_len)
                    .map_err(|e| format!("take_block(Shared, {alloc_len}) failed: {e}"))?;
                let buffer = self
                    .device
                    .new_buffer(block.id, 0, length, Some(0))
                    .map_err(|e| format!("new_buffer(Shared, {length}) failed: {e}"))?;

                if let Some(fd) = shmem_fd {
                    let mmap = MmapShared::open(fd, mapped_len, length)?;
                    if (mmap.len() as u64) < length {
                        return Err(format!(
                            "shmem len {} is smaller than buffer length {length}",
                            mmap.len()
                        ));
                    }
                    let contents = buffer.contents().ok_or_else(|| {
                        "Shared buffer unexpectedly has no host mapping".to_string()
                    })?;
                    // SAFETY: `contents` points to `length` bytes of the Shared Vulkan buffer,
                    // disjoint from `mmap`'s guest shmem range.
                    unsafe {
                        std::ptr::copy_nonoverlapping(
                            mmap.as_slice().as_ptr(),
                            contents.as_ptr(),
                            len_usize,
                        );
                    }
                    (
                        HostedBuffer {
                            buffer,
                            _block: block,
                            guest_shmem: Some(mmap),
                            options,
                        },
                        "fd",
                    )
                } else if !inline_bytes.is_empty() {
                    let copy_len = inline_bytes.len().min(len_usize);
                    let contents = buffer.contents().ok_or_else(|| {
                        "Shared buffer unexpectedly has no host mapping".to_string()
                    })?;
                    // SAFETY: `contents` points to `length` bytes and `copy_len <= len_usize`.
                    unsafe {
                        std::ptr::copy_nonoverlapping(
                            inline_bytes.as_ptr(),
                            contents.as_ptr(),
                            copy_len,
                        );
                    }
                    (
                        HostedBuffer {
                            buffer,
                            _block: block,
                            guest_shmem: None,
                            options,
                        },
                        "inline",
                    )
                } else {
                    (
                        HostedBuffer {
                            buffer,
                            _block: block,
                            guest_shmem: None,
                            options,
                        },
                        "zero",
                    )
                }
            }
            2 | 3 => {
                if shmem_fd.is_some() || !inline_bytes.is_empty() {
                    return Err(format!(
                        "storageMode {storage_mode} does not accept shmem_fd or inline_bytes"
                    ));
                }
                let alloc_len = length.max(4096);
                let block = self
                    .device
                    .take_block(MemoryClass::Private, alloc_len)
                    .map_err(|e| format!("take_block(Private, {alloc_len}) failed: {e}"))?;
                let buffer = self
                    .device
                    .new_buffer(block.id, 0, length, None)
                    .map_err(|e| format!("new_buffer(Private, {length}) failed: {e}"))?;
                (
                    HostedBuffer {
                        buffer,
                        _block: block,
                        guest_shmem: None,
                        options,
                    },
                    "private",
                )
            }
            _ => return Err(format!("Unsupported storageMode {storage_mode}")),
        };

        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let ref_id = proc.alloc_ref()?;
        proc.buffers.insert(ref_id, hosted.0);
        Ok((ref_id, hosted.1))
    }

    pub fn new_command_queue(
        &mut self,
        process_ref: u64,
        max_command_buffer_count: u64,
    ) -> Result<u32, String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let count = if max_command_buffer_count == 0 {
            64
        } else {
            max_command_buffer_count.min(1024) as u32
        };
        let queue = self
            .device
            .new_command_queue(count)
            .map_err(|e| format!("new_command_queue({count}) failed: {e}"))?;
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let ref_id = proc.alloc_ref()?;
        proc.queues.insert(ref_id, queue);
        Ok(ref_id)
    }

    pub fn delete_object(
        &mut self,
        process_ref: u64,
        delete_op: u64,
        object_ref: u64,
    ) -> Result<bool, String> {
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let obj_id = u32::try_from(object_ref).ok();
        match delete_op {
            1000 => Ok(obj_id.is_some_and(|id| proc.buffers.remove(&id).is_some())),
            1008 => Ok(obj_id.is_some_and(|id| proc.queues.remove(&id).is_some())),
            1001..=1003 | 1005..=1007 | 1009..=1013 => Ok(false),
            _ => Err(format!("invalid delete_op {delete_op}")),
        }
    }

    pub fn compute_info(&self) -> [u8; 32] {
        let mut out = [0u8; 32];
        let [w, h, d] = self.max_compute_workgroup_size;
        let max_tg_mem = u64::from(self.device.max_threadgroup_memory_length());
        out[0..8].copy_from_slice(&u64::from(w).to_le_bytes());
        out[8..16].copy_from_slice(&u64::from(h).to_le_bytes());
        out[16..24].copy_from_slice(&u64::from(d).to_le_bytes());
        out[24..32].copy_from_slice(&max_tg_mem.to_le_bytes());
        out
    }

    pub fn shutdown(mut self) -> bool {
        self.processes.clear();
        let idle = self.device.quiesce(Duration::from_secs(5));
        if !idle {
            // Per `metal2vulkan_runtime::Device::quiesce` docs, never drop an unquiesced Device;
            // caller terminates via `_exit`.
            std::mem::forget(self);
            return false;
        }
        let Self {
            processes,
            device,
            instance,
            ..
        } = self;
        drop(processes);
        drop(device);
        let _ = instance.wait_until_devices_torn_down(Duration::from_secs(5));
        drop(instance);
        true
    }
}

#[cfg(test)]
pub(crate) static LIVE_VULKAN_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[cfg(test)]
mod tests {
    use super::*;
    use crate::protocol::create_memfd_with_bytes;

    fn buffer_bytes(host: &VulkanHost, pref: u64, buf_ref: u32) -> Option<Vec<u8>> {
        let hosted = host.processes.get(&pref)?.buffers.get(&buf_ref)?;
        let ptr = hosted.buffer.contents()?;
        let len = usize::try_from(hosted.buffer.length()).ok()?;
        // SAFETY: `ptr` points to `len` host-mapped bytes of the Shared buffer.
        let slice = unsafe { std::slice::from_raw_parts(ptr.as_ptr(), len) };
        Some(slice.to_vec())
    }

    #[test]
    fn live_lavapipe_full_lifecycle() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open on lavapipe");

        // compute_info
        let info = host.compute_info();
        let w = u64::from_le_bytes(info[0..8].try_into().unwrap());
        let h = u64::from_le_bytes(info[8..16].try_into().unwrap());
        let d = u64::from_le_bytes(info[16..24].try_into().unwrap());
        let tg = u64::from_le_bytes(info[24..32].try_into().unwrap());
        assert!(w > 0 && h > 0 && d > 0, "invalid workgroup size {w}x{h}x{d}");
        assert!(tg > 0 && tg <= 32 * 1024, "unexpected max_tg_mem={tg}");

        // new_process
        let pref = host.new_process();
        assert_ne!(pref, 0);

        // Shared inline 1032-byte buffer
        let inline_pattern: Vec<u8> = (0..1032u32).map(|i| ((i * 19 + 5) & 0xff) as u8).collect();
        let (buf_inline, mode) = host
            .new_buffer(pref, 1032, 0, 0, None, &inline_pattern)
            .expect("Shared inline buffer");
        assert_eq!(mode, "inline");
        assert_eq!(
            buffer_bytes(&host, pref, buf_inline).as_deref(),
            Some(inline_pattern.as_slice())
        );

        // Shared zeroed buffer
        let (buf_zero, mode) = host
            .new_buffer(pref, 256, 0, 0, None, &[])
            .expect("Shared zero buffer");
        assert_eq!(mode, "zero");
        assert_eq!(
            buffer_bytes(&host, pref, buf_zero).as_deref(),
            Some(vec![0u8; 256].as_slice())
        );

        // Shared memfd shmem buffer
        let fd_pattern: Vec<u8> = (0..2048u32).map(|i| ((i * 43 + 9) & 0xff) as u8).collect();
        let memfd = create_memfd_with_bytes("xsim-host-buf", &fd_pattern, 4096);
        let (buf_fd, mode) = host
            .new_buffer(pref, 2048, 0, 4096, Some(memfd), &[])
            .expect("Shared memfd buffer");
        assert_eq!(mode, "fd");
        assert_eq!(
            buffer_bytes(&host, pref, buf_fd).as_deref(),
            Some(fd_pattern.as_slice())
        );

        // Private 4096-byte buffer
        let (buf_priv, mode) = host
            .new_buffer(pref, 4096, 2 << 4, 0, None, &[])
            .expect("Private buffer");
        assert_eq!(mode, "private");
        assert!(buffer_bytes(&host, pref, buf_priv).is_none());

        // Memoryless 4096-byte buffer
        let (buf_memless, mode) = host
            .new_buffer(pref, 4096, 3 << 4, 0, None, &[])
            .expect("Memoryless buffer");
        assert_eq!(mode, "private");
        assert!(buffer_bytes(&host, pref, buf_memless).is_none());

        // Unsupported storageMode 1 (Managed) and length 0
        let err_managed = host
            .new_buffer(pref, 4096, 1 << 4, 0, None, &[])
            .unwrap_err();
        assert!(err_managed.contains("Unsupported storageMode 1"));
        assert!(host.new_buffer(pref, 0, 0, 0, None, &[]).is_err());

        // new_command_queue(64)
        let queue_ref = host
            .new_command_queue(pref, 64)
            .expect("new_command_queue(64)");
        assert_ne!(queue_ref, 0);

        // delete_object(1000) / delete_object(1008) / non-buffer/queue delete ops / invalid delete_op
        assert_eq!(host.delete_object(pref, 1000, u64::from(buf_inline)), Ok(true));
        assert_eq!(host.delete_object(pref, 1000, u64::from(buf_inline)), Ok(false));
        assert_eq!(host.delete_object(pref, 1008, u64::from(queue_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1008, u64::from(queue_ref)), Ok(false));
        assert_eq!(host.delete_object(pref, 1001, 1), Ok(false));
        assert_eq!(host.delete_object(pref, 1013, 1), Ok(false));
        assert!(host.delete_object(pref, 1004, 1).is_err());
        assert!(host.delete_object(pref, 999, 1).is_err());

        // release_process + shutdown
        assert!(host.release_process(pref));
        assert!(!host.release_process(pref));
        assert!(host.delete_object(pref, 1000, u64::from(buf_fd)).is_err());
        assert!(host.shutdown());
    }
}
