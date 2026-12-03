use std::collections::{HashMap, VecDeque};
use std::os::fd::OwnedFd;
use std::path::PathBuf;
use std::time::Duration;

use metal2vulkan::library::{Function, FunctionStage, Library};
use metal2vulkan_runtime::{
    Block, Buffer, CommandQueue, CompareFunction, DepthStencilDescriptor, DepthStencilState,
    Device, DeviceOptions, HostBytes, IndexClass, IndexGrant, Instance, MemoryClass, PixelFormat,
    Region, SamplerAddressMode, SamplerBorderColor, SamplerDescriptor, SamplerMinMagFilter,
    SamplerMipFilter, SamplerReductionMode, SamplerState, StencilDescriptor, StencilOperation,
    StorageMode, Texture, TextureDescriptor, TextureLevelQuery, TextureType, TextureUsage,
    MAX_BUFFER_LENGTH,
};

use crate::protocol::{MmapShared, MAX_RESP_PAYLOAD};

struct IndexPool {
    first: u32,
    next: u32,
    end: u32,
    free: VecDeque<u32>,
}

impl IndexPool {
    fn new(grant: IndexGrant) -> Self {
        let end = grant.first.saturating_add(grant.count);
        Self {
            first: grant.first,
            next: grant.first,
            end,
            free: VecDeque::new(),
        }
    }

    fn alloc(&mut self) -> Result<u32, String> {
        if let Some(idx) = self.free.pop_front() {
            return Ok(idx);
        }
        if self.next < self.end {
            let idx = self.next;
            self.next += 1;
            return Ok(idx);
        }
        Err(format!(
            "exhausted granted indices in range {}..{}",
            self.first, self.end
        ))
    }

    fn release(&mut self, idx: u32) {
        if (self.first..self.end).contains(&idx) {
            self.free.push_back(idx);
        }
    }
}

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

struct HostedTexture {
    texture: Texture,
    index: Option<u32>,
    descriptor: TextureDescriptor,
}

struct HostedSampler {
    #[allow(dead_code)]
    sampler: SamplerState,
    index: u32,
}

struct HostedFunction {
    #[allow(dead_code)]
    function: Function,
    #[allow(dead_code)]
    name: String,
    #[allow(dead_code)]
    stage: FunctionStage,
}

struct ProcessState {
    next_ref: u32,
    buffers: HashMap<u32, HostedBuffer>,
    textures: HashMap<u32, HostedTexture>,
    samplers: HashMap<u32, HostedSampler>,
    depth_stencils: HashMap<u32, DepthStencilState>,
    functions: HashMap<u32, HostedFunction>,
    queues: HashMap<u32, CommandQueue>,
}

impl ProcessState {
    fn new() -> Self {
        Self {
            next_ref: 1,
            buffers: HashMap::new(),
            textures: HashMap::new(),
            samplers: HashMap::new(),
            depth_stencils: HashMap::new(),
            functions: HashMap::new(),
            queues: HashMap::new(),
        }
    }

    fn contains_ref(&self, id: u32) -> bool {
        self.buffers.contains_key(&id)
            || self.textures.contains_key(&id)
            || self.samplers.contains_key(&id)
            || self.depth_stencils.contains_key(&id)
            || self.functions.contains_key(&id)
            || self.queues.contains_key(&id)
    }

    fn alloc_ref(&mut self) -> Result<u32, String> {
        for _ in 0..u32::MAX {
            let candidate = self.next_ref;
            self.next_ref = self.next_ref.wrapping_add(1);
            if self.next_ref == 0 {
                self.next_ref = 1;
            }
            if candidate != 0 && !self.contains_ref(candidate) {
                return Ok(candidate);
            }
        }
        Err("exhausted per-process object references".to_string())
    }
}

fn read_u16_le(bytes: &[u8], off: usize) -> u16 {
    u16::from_le_bytes([bytes[off], bytes[off + 1]])
}

fn read_u32_le(bytes: &[u8], off: usize) -> u32 {
    u32::from_le_bytes([bytes[off], bytes[off + 1], bytes[off + 2], bytes[off + 3]])
}

fn read_u64_le(bytes: &[u8], off: usize) -> u64 {
    u64::from_le_bytes([
        bytes[off],
        bytes[off + 1],
        bytes[off + 2],
        bytes[off + 3],
        bytes[off + 4],
        bytes[off + 5],
        bytes[off + 6],
        bytes[off + 7],
    ])
}

fn read_f32_le(bytes: &[u8], off: usize) -> f32 {
    f32::from_le_bytes([bytes[off], bytes[off + 1], bytes[off + 2], bytes[off + 3]])
}

fn u64_to_u32(val: u64, field: &str) -> Result<u32, String> {
    u32::try_from(val).map_err(|_| format!("{field} value {val} exceeds u32::MAX"))
}

pub fn decode_texture_descriptor(raw: &[u8]) -> Result<TextureDescriptor, String> {
    if raw.len() != 32 {
        return Err(format!(
            "decode_texture_descriptor: expected 32 bytes, got {}",
            raw.len()
        ));
    }
    let packed = read_u32_le(raw, 0x00);
    let texture_type = TextureType::try_from(packed & 0xf)
        .map_err(|e| format!("decode_texture_descriptor: invalid textureType: {e}"))?;
    let usage = TextureUsage::try_from((packed >> 8) & 0xff)
        .map_err(|e| format!("decode_texture_descriptor: invalid usage: {e}"))?;
    let pixel_format = PixelFormat::try_from((packed >> 16) & 0xffff)
        .map_err(|e| format!("decode_texture_descriptor: invalid pixelFormat: {e}"))?;
    let width = read_u32_le(raw, 0x04);
    let height = read_u32_le(raw, 0x08);
    let depth = read_u32_le(raw, 0x0c);
    let mipmap_level_count = u32::from(read_u16_le(raw, 0x10));
    let sample_count = u32::from(read_u16_le(raw, 0x12));
    let array_length = u32::from(read_u16_le(raw, 0x14));
    let resource_options = read_u16_le(raw, 0x16);
    let storage_mode = match (resource_options >> 4) & 0xf {
        0 => StorageMode::Shared,
        1 => StorageMode::Managed,
        2 => StorageMode::Private,
        3 => StorageMode::Memoryless,
        other => {
            return Err(format!(
                "decode_texture_descriptor: unsupported storageMode {other}"
            ))
        }
    };

    let mut desc = TextureDescriptor::new(texture_type, pixel_format, width, height);
    desc.depth = depth;
    desc.mipmap_level_count = mipmap_level_count;
    desc.sample_count = sample_count;
    desc.array_length = array_length;
    desc.usage = usage;
    desc.storage_mode = storage_mode;
    Ok(desc)
}

pub fn decode_sampler_descriptor(raw: &[u8]) -> Result<SamplerDescriptor, String> {
    if raw.len() != 24 {
        return Err(format!(
            "decode_sampler_descriptor: expected 24 bytes, got {}",
            raw.len()
        ));
    }
    let packed = read_u64_le(raw, 0x00);
    let mut desc = SamplerDescriptor::new();
    desc.min_filter = SamplerMinMagFilter::try_from((packed & 0x3) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid minFilter: {e}"))?;
    desc.mag_filter = SamplerMinMagFilter::try_from(((packed >> 2) & 0x3) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid magFilter: {e}"))?;
    desc.lod_average = ((packed >> 4) & 1) != 0;
    desc.compare_function = CompareFunction::try_from(((packed >> 5) & 0x7) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid compareFunction: {e}"))?;
    desc.s_address_mode = SamplerAddressMode::try_from(((packed >> 8) & 0xf) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid sAddressMode: {e}"))?;
    desc.t_address_mode = SamplerAddressMode::try_from(((packed >> 12) & 0xf) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid tAddressMode: {e}"))?;
    desc.r_address_mode = SamplerAddressMode::try_from(((packed >> 16) & 0xf) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid rAddressMode: {e}"))?;
    desc.border_color = SamplerBorderColor::try_from(((packed >> 20) & 0xf) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid borderColor: {e}"))?;
    desc.mip_filter = SamplerMipFilter::try_from(((packed >> 24) & 0x3) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid mipFilter: {e}"))?;
    let raw_aniso = ((packed >> 26) & 0x1f) as u32;
    desc.max_anisotropy = if raw_aniso == 0 { 1 } else { raw_aniso };
    desc.normalized_coordinates = ((packed >> 31) & 1) != 0;
    desc.reduction_mode = SamplerReductionMode::try_from(((packed >> 33) & 0x7) as u32)
        .map_err(|e| format!("decode_sampler_descriptor: invalid reductionMode: {e}"))?;
    desc.lod_min_clamp = read_f32_le(raw, 0x08);
    desc.lod_max_clamp = read_f32_le(raw, 0x0c);
    Ok(desc)
}

fn decode_stencil_descriptor(raw: &[u8]) -> Result<StencilDescriptor, String> {
    if raw.len() != 12 {
        return Err(format!(
            "decode_stencil_descriptor: expected 12 bytes, got {}",
            raw.len()
        ));
    }
    let s_packed = read_u32_le(raw, 0x00);
    let mut desc = StencilDescriptor::default();
    desc.stencil_compare_function = CompareFunction::try_from(s_packed & 0x7)
        .map_err(|e| format!("decode_stencil_descriptor: invalid stencilCompareFunction: {e}"))?;
    desc.stencil_failure_operation = StencilOperation::try_from((s_packed >> 3) & 0x7)
        .map_err(|e| format!("decode_stencil_descriptor: invalid stencilFailureOperation: {e}"))?;
    desc.depth_failure_operation = StencilOperation::try_from((s_packed >> 6) & 0x7)
        .map_err(|e| format!("decode_stencil_descriptor: invalid depthFailureOperation: {e}"))?;
    desc.depth_stencil_pass_operation = StencilOperation::try_from((s_packed >> 9) & 0x7).map_err(
        |e| format!("decode_stencil_descriptor: invalid depthStencilPassOperation: {e}"),
    )?;
    desc.read_mask = read_u32_le(raw, 0x04);
    desc.write_mask = read_u32_le(raw, 0x08);
    Ok(desc)
}

pub fn decode_depth_stencil_descriptor(raw: &[u8]) -> Result<DepthStencilDescriptor, String> {
    if raw.len() != 28 {
        return Err(format!(
            "decode_depth_stencil_descriptor: expected 28 bytes, got {}",
            raw.len()
        ));
    }
    let flags = read_u32_le(raw, 0x00);
    let mut desc = DepthStencilDescriptor::default();
    desc.depth_compare_function = CompareFunction::try_from(flags & 0x7).map_err(|e| {
        format!("decode_depth_stencil_descriptor: invalid depthCompareFunction: {e}")
    })?;
    desc.depth_write_enabled = ((flags >> 3) & 1) != 0;
    let has_front = ((flags >> 4) & 1) != 0;
    let has_back = ((flags >> 5) & 1) != 0;
    if has_front {
        desc.front_face_stencil = decode_stencil_descriptor(&raw[4..16])?;
    }
    if has_back {
        desc.back_face_stencil = decode_stencil_descriptor(&raw[16..28])?;
    }
    Ok(desc)
}

struct TextureRegionCmd {
    tex_ref: u32,
    region: Region,
    level: u32,
    slice: u32,
    bytes_per_row: u64,
    bytes_per_image: u64,
}

fn decode_texture_region_cmd(
    cmd_bytes: &[u8],
    expected_op: u32,
) -> Result<TextureRegionCmd, String> {
    if cmd_bytes.len() < 92 {
        return Err(format!(
            "texture region cmd (op={expected_op}): expected >= 92 bytes, got {}",
            cmd_bytes.len()
        ));
    }
    let op = read_u32_le(cmd_bytes, 0x00);
    if op != expected_op {
        return Err(format!(
            "texture region cmd: expected op {expected_op}, got {op}"
        ));
    }
    let tex_ref = read_u32_le(cmd_bytes, 0x08);
    let region = Region {
        origin: [
            u64_to_u32(read_u64_le(cmd_bytes, 12), "origin.x")?,
            u64_to_u32(read_u64_le(cmd_bytes, 20), "origin.y")?,
            u64_to_u32(read_u64_le(cmd_bytes, 28), "origin.z")?,
        ],
        size: [
            u64_to_u32(read_u64_le(cmd_bytes, 36), "size.width")?,
            u64_to_u32(read_u64_le(cmd_bytes, 44), "size.height")?,
            u64_to_u32(read_u64_le(cmd_bytes, 52), "size.depth")?,
        ],
    };
    let level = u64_to_u32(read_u64_le(cmd_bytes, 60), "mipmapLevel")?;
    let slice = u64_to_u32(read_u64_le(cmd_bytes, 68), "slice")?;
    let bytes_per_row = read_u64_le(cmd_bytes, 76);
    let bytes_per_image = read_u64_le(cmd_bytes, 84);
    Ok(TextureRegionCmd {
        tex_ref,
        region,
        level,
        slice,
        bytes_per_row,
        bytes_per_image,
    })
}

/// Real `metal2vulkan-runtime` host state backed by Vulkan (`lavapipe` or any device passing
/// `PhysicalDevice::check`). Declaration order drops `processes` before `device` before `instance`.
pub struct VulkanHost {
    processes: HashMap<u64, ProcessState>,
    device: Device,
    instance: Instance,
    _texture_grant: IndexGrant,
    _sampler_grant: IndexGrant,
    texture_indices: IndexPool,
    sampler_indices: IndexPool,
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

        let texture_grant = device
            .grant_indices(IndexClass::Texture, 1, 65535)
            .map_err(|e| format!("grant_indices(Texture) failed: {e}"))?;
        let sampler_grant = device
            .grant_indices(IndexClass::Sampler, 1, 3999)
            .map_err(|e| format!("grant_indices(Sampler) failed: {e}"))?;
        let texture_indices = IndexPool::new(texture_grant);
        let sampler_indices = IndexPool::new(sampler_grant);

        Ok(Self {
            processes: HashMap::new(),
            device,
            instance,
            _texture_grant: texture_grant,
            _sampler_grant: sampler_grant,
            texture_indices,
            sampler_indices,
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
        let Some(proc) = self.processes.remove(&pref) else {
            return false;
        };
        let tex_indices: Vec<u32> = proc.textures.values().filter_map(|t| t.index).collect();
        let sampler_indices: Vec<u32> = proc.samplers.values().map(|s| s.index).collect();
        drop(proc);
        for idx in tex_indices {
            self.texture_indices.release(idx);
        }
        for idx in sampler_indices {
            self.sampler_indices.release(idx);
        }
        true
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

    pub fn new_texture(
        &mut self,
        process_ref: u64,
        raw_desc: &[u8],
    ) -> Result<(u32, TextureDescriptor, Option<u32>), String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let desc = decode_texture_descriptor(raw_desc)?;
        let idx = self.texture_indices.alloc()?;
        let (texture, assigned_idx) = match self.device.new_texture(&desc, Some(idx)) {
            Ok(texture) => (texture, Some(idx)),
            Err(metal2vulkan_runtime::Error::Refused(
                metal2vulkan_runtime::Refusal::TextureIndex { .. },
            )) => {
                self.texture_indices.release(idx);
                let texture = self
                    .device
                    .new_texture(&desc, None)
                    .map_err(|e| format!("new_texture(no index) failed: {e}"))?;
                (texture, None)
            }
            Err(e) => {
                self.texture_indices.release(idx);
                return Err(format!("new_texture failed: {e}"));
            }
        };

        let proc = match self.processes.get_mut(&process_ref) {
            Some(proc) => proc,
            None => {
                drop(texture);
                if let Some(i) = assigned_idx {
                    self.texture_indices.release(i);
                }
                return Err(format!("unknown process_ref {process_ref}"));
            }
        };
        let ref_id = match proc.alloc_ref() {
            Ok(id) => id,
            Err(e) => {
                drop(texture);
                if let Some(i) = assigned_idx {
                    self.texture_indices.release(i);
                }
                return Err(e);
            }
        };
        proc.textures.insert(
            ref_id,
            HostedTexture {
                texture,
                index: assigned_idx,
                descriptor: desc,
            },
        );
        Ok((ref_id, desc, assigned_idx))
    }

    pub fn new_sampler(&mut self, process_ref: u64, raw_desc: &[u8]) -> Result<(u32, u32), String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let desc = decode_sampler_descriptor(raw_desc)?;
        let idx = self.sampler_indices.alloc()?;
        let sampler = match self.device.new_sampler_state(&desc, idx) {
            Ok(sampler) => sampler,
            Err(e) => {
                self.sampler_indices.release(idx);
                return Err(format!("new_sampler_state failed: {e}"));
            }
        };
        let proc = match self.processes.get_mut(&process_ref) {
            Some(proc) => proc,
            None => {
                drop(sampler);
                self.sampler_indices.release(idx);
                return Err(format!("unknown process_ref {process_ref}"));
            }
        };
        let ref_id = match proc.alloc_ref() {
            Ok(id) => id,
            Err(e) => {
                drop(sampler);
                self.sampler_indices.release(idx);
                return Err(e);
            }
        };
        proc.samplers.insert(ref_id, HostedSampler { sampler, index: idx });
        Ok((ref_id, idx))
    }

    pub fn new_depth_stencil(&mut self, process_ref: u64, raw_desc: &[u8]) -> Result<u32, String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let desc = decode_depth_stencil_descriptor(raw_desc)?;
        let ds = self.device.new_depth_stencil_state(&desc);
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let ref_id = proc.alloc_ref()?;
        proc.depth_stencils.insert(ref_id, ds);
        Ok(ref_id)
    }

    pub fn new_function(
        &mut self,
        process_ref: u64,
        ir_bytes: &[u8],
    ) -> Result<(u32, String, FunctionStage), String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let lib = Library::parse(ir_bytes).map_err(|e| format!("Library::parse failed: {e}"))?;
        let infos: Vec<_> = lib.functions().collect();
        if infos.len() != 1 {
            return Err(format!(
                "new_function: expected single-function metallib, found {} functions",
                infos.len()
            ));
        }
        let name = infos[0].name.to_string();
        let stage = infos[0].stage;
        let function = lib
            .function(&name)
            .map_err(|e| format!("Library::function({name:?}) failed: {e}"))?;
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let ref_id = proc.alloc_ref()?;
        proc.functions.insert(
            ref_id,
            HostedFunction {
                function,
                name: name.clone(),
                stage,
            },
        );
        Ok((ref_id, name, stage))
    }

    pub fn replace_region(
        &mut self,
        process_ref: u64,
        cmd_bytes: &[u8],
    ) -> Result<(u32, usize), String> {
        let cmd = decode_texture_region_cmd(cmd_bytes, 2)?;
        let pixels = &cmd_bytes[92..];
        let proc = self
            .processes
            .get(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let hosted = proc
            .textures
            .get(&cmd.tex_ref)
            .ok_or_else(|| format!("unknown texture ref {}", cmd.tex_ref))?;
        hosted
            .texture
            .replace_region(
                cmd.region,
                cmd.level,
                cmd.slice,
                HostBytes::from(pixels),
                cmd.bytes_per_row,
                cmd.bytes_per_image,
            )
            .map_err(|e| format!("Texture::replace_region failed: {e}"))?;
        Ok((cmd.tex_ref, pixels.len()))
    }

    pub fn get_bytes(
        &mut self,
        process_ref: u64,
        cmd_bytes: &[u8],
        max_bytes: u64,
    ) -> Result<(u32, Vec<u8>), String> {
        let cmd = decode_texture_region_cmd(cmd_bytes, 5)?;
        let proc = self
            .processes
            .get(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let hosted = proc
            .textures
            .get(&cmd.tex_ref)
            .ok_or_else(|| format!("unknown texture ref {}", cmd.tex_ref))?;

        let read_len = if cmd.region.size.contains(&0) {
            0usize
        } else {
            let info = self.device.texture_level_info(&TextureLevelQuery {
                pixel_format: u64::from(hosted.descriptor.pixel_format.as_raw()),
                width: u64::from(cmd.region.size[0]),
                height: u64::from(cmd.region.size[1]),
                depth: u64::from(cmd.region.size[2]),
                array_length: 1,
                level: 0,
                planes: 0,
            });
            let row = info.bytes_per_row;
            let rows = info.blocks_down;
            let images = info.blocks_deep;
            let image_span = rows
                .saturating_sub(1)
                .checked_mul(cmd.bytes_per_row)
                .and_then(|s| s.checked_add(row))
                .ok_or_else(|| "get_bytes: image byte span overflows u64".to_string())?;
            let span = images
                .saturating_sub(1)
                .checked_mul(cmd.bytes_per_image)
                .and_then(|s| s.checked_add(image_span))
                .ok_or_else(|| "get_bytes: total byte span overflows u64".to_string())?;
            if span > max_bytes {
                return Err(format!(
                    "get_bytes: required {span} bytes exceeds max_bytes ({max_bytes})"
                ));
            }
            if span > MAX_RESP_PAYLOAD as u64 {
                return Err(format!(
                    "get_bytes: required {span} bytes exceeds MAX_RESP_PAYLOAD ({MAX_RESP_PAYLOAD})"
                ));
            }
            usize::try_from(span)
                .map_err(|_| format!("get_bytes: required {span} bytes exceeds usize"))?
        };

        let mut buf = vec![0u8; read_len];
        hosted
            .texture
            .get_bytes(
                &mut buf,
                cmd.bytes_per_row,
                cmd.bytes_per_image,
                cmd.region,
                cmd.level,
                cmd.slice,
            )
            .map_err(|e| format!("Texture::get_bytes failed: {e}"))?;
        Ok((cmd.tex_ref, buf))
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
            1001 => {
                let removed = obj_id.and_then(|id| proc.textures.remove(&id));
                if let Some(hosted) = removed {
                    let idx = hosted.index;
                    drop(hosted);
                    if let Some(i) = idx {
                        self.texture_indices.release(i);
                    }
                    Ok(true)
                } else {
                    Ok(false)
                }
            }
            1002 => Ok(obj_id.is_some_and(|id| proc.depth_stencils.remove(&id).is_some())),
            1003 => {
                let removed = obj_id.and_then(|id| proc.samplers.remove(&id));
                if let Some(hosted) = removed {
                    let idx = hosted.index;
                    drop(hosted);
                    self.sampler_indices.release(idx);
                    Ok(true)
                } else {
                    Ok(false)
                }
            }
            1005 => Ok(obj_id.is_some_and(|id| proc.functions.remove(&id).is_some())),
            1008 => Ok(obj_id.is_some_and(|id| proc.queues.remove(&id).is_some())),
            1006..=1007 | 1009..=1013 => Ok(false),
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
pub(crate) fn build_test_metallib(functions: &[(&str, u8)]) -> Vec<u8> {
    const EMPTY_SHA256: [u8; 32] = [
        0xe3, 0xb0, 0xc4, 0x42, 0x98, 0xfc, 0x1c, 0x14, 0x9a, 0xfb, 0xf4, 0xc8, 0x99, 0x6f, 0xb9,
        0x24, 0x27, 0xae, 0x41, 0xe4, 0x64, 0x9b, 0x93, 0x4c, 0xa4, 0x95, 0x99, 0x1b, 0x78, 0x52,
        0xb8, 0x55,
    ];
    fn push_tag(out: &mut Vec<u8>, fourcc: &[u8; 4], bytes: &[u8]) {
        out.extend_from_slice(fourcc);
        out.extend_from_slice(&(bytes.len() as u16).to_le_bytes());
        out.extend_from_slice(bytes);
    }

    let mut entries = Vec::new();
    let mut public = Vec::new();
    let mut private = Vec::new();
    for (i, (name, type_code)) in functions.iter().enumerate() {
        let mut list = Vec::new();
        let mut name_bytes = name.as_bytes().to_vec();
        name_bytes.push(0);
        push_tag(&mut list, b"NAME", &name_bytes);
        push_tag(&mut list, b"TYPE", &[*type_code]);
        push_tag(&mut list, b"HASH", &EMPTY_SHA256);
        push_tag(&mut list, b"MDSZ", &0u64.to_le_bytes());
        let rec_off = (i as u64) * 8;
        let mut offt = [0u8; 24];
        offt[0..8].copy_from_slice(&rec_off.to_le_bytes());
        offt[8..16].copy_from_slice(&rec_off.to_le_bytes());
        push_tag(&mut list, b"OFFT", &offt);
        push_tag(&mut list, b"VERS", &[2, 0, 8, 0, 4, 0, 0, 0]);
        list.extend_from_slice(b"ENDT");
        entries.extend_from_slice(&((list.len() + 4) as u32).to_le_bytes());
        entries.extend(list);

        public.extend_from_slice(&4u32.to_le_bytes());
        public.extend_from_slice(b"ENDT");
        private.extend_from_slice(&4u32.to_le_bytes());
        private.extend_from_slice(b"ENDT");
    }
    entries.extend_from_slice(b"ENDT");

    let list_off = 0x58usize;
    let list_len = entries.len() - 4;
    let pub_off = list_off + 4 + entries.len();
    let priv_off = pub_off + public.len();
    let bc_off = priv_off + private.len();
    let file_size = bc_off;

    let mut out = Vec::with_capacity(file_size);
    out.extend_from_slice(b"MTLB");
    out.extend_from_slice(&0x8001u16.to_le_bytes());
    out.extend_from_slice(&2u16.to_le_bytes());
    out.extend_from_slice(&9u16.to_le_bytes());
    out.push(0);
    out.push(0x81);
    out.extend_from_slice(&26u16.to_le_bytes());
    out.extend_from_slice(&0u16.to_le_bytes());
    for v in [
        file_size,
        list_off,
        list_len,
        pub_off,
        public.len(),
        priv_off,
        private.len(),
        bc_off,
        0,
    ] {
        out.extend_from_slice(&(v as u64).to_le_bytes());
    }
    out.extend_from_slice(&(functions.len() as u32).to_le_bytes());
    out.extend(entries);
    out.extend(public);
    out.extend(private);
    out
}

#[cfg(test)]
pub(crate) fn build_texture_region_cmd(
    op: u32,
    tex_ref: u32,
    origin: [u32; 3],
    size: [u32; 3],
    level: u32,
    slice: u32,
    bytes_per_row: u64,
    bytes_per_image: u64,
    tail: &[u8],
) -> Vec<u8> {
    let total_size = 92 + tail.len();
    let mut cmd = Vec::with_capacity(total_size);
    cmd.extend_from_slice(&op.to_le_bytes());
    cmd.extend_from_slice(&(total_size as u32).to_le_bytes());
    cmd.extend_from_slice(&tex_ref.to_le_bytes());
    for v in origin {
        cmd.extend_from_slice(&u64::from(v).to_le_bytes());
    }
    for v in size {
        cmd.extend_from_slice(&u64::from(v).to_le_bytes());
    }
    cmd.extend_from_slice(&u64::from(level).to_le_bytes());
    cmd.extend_from_slice(&u64::from(slice).to_le_bytes());
    cmd.extend_from_slice(&bytes_per_row.to_le_bytes());
    cmd.extend_from_slice(&bytes_per_image.to_le_bytes());
    cmd.extend_from_slice(tail);
    cmd
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::protocol::create_memfd_with_bytes;

    // All 10 unique 32-byte texture descriptor slices ([12..44]) from captured op=1 packets.
    const CAPTURED_TEXTURES: &[(&str, [u8; 32], PixelFormat, u32, u32)] = &[
        (
            "msg-000006",
            [
                0x42, 0x07, 0x5a, 0x00, 0xc2, 0x00, 0x00, 0x00, 0xc2, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::RGB10A2Unorm,
            194,
            0x07,
        ),
        (
            "msg-000007",
            [
                0x42, 0x07, 0x50, 0x00, 0xc0, 0x00, 0x00, 0x00, 0xc0, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::BGRA8Unorm,
            192,
            0x07,
        ),
        (
            "msg-000008",
            [
                0x42, 0x17, 0x0a, 0x00, 0xc0, 0x00, 0x00, 0x00, 0xc0, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::R8Unorm,
            192,
            0x17,
        ),
        (
            "msg-000040",
            [
                0x42, 0x07, 0x5a, 0x00, 0x59, 0x00, 0x00, 0x00, 0x59, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::RGB10A2Unorm,
            89,
            0x07,
        ),
        (
            "msg-000041",
            [
                0x42, 0x07, 0x50, 0x00, 0x57, 0x00, 0x00, 0x00, 0x57, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::BGRA8Unorm,
            87,
            0x07,
        ),
        (
            "msg-000047",
            [
                0x42, 0x17, 0x0a, 0x00, 0x57, 0x00, 0x00, 0x00, 0x57, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::R8Unorm,
            87,
            0x17,
        ),
        (
            "msg-000159",
            [
                0x42, 0x07, 0x5a, 0x00, 0x7a, 0x00, 0x00, 0x00, 0x7a, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::RGB10A2Unorm,
            122,
            0x07,
        ),
        (
            "msg-000160",
            [
                0x42, 0x17, 0x0a, 0x00, 0x78, 0x00, 0x00, 0x00, 0x78, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::R8Unorm,
            120,
            0x17,
        ),
        (
            "msg-000230",
            [
                0x42, 0x07, 0x5a, 0x00, 0x3e, 0x00, 0x00, 0x00, 0x3e, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::RGB10A2Unorm,
            62,
            0x07,
        ),
        (
            "msg-000231",
            [
                0x42, 0x17, 0x0a, 0x00, 0x3c, 0x00, 0x00, 0x00, 0x3c, 0x00, 0x00, 0x00, 0x01, 0x00,
                0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00,
            ],
            PixelFormat::R8Unorm,
            60,
            0x17,
        ),
    ];

    // All 4 unique 24-byte sampler descriptor slices ([12..36]) from captured op=3 packets.
    const CAPTURED_SAMPLERS: &[(&str, [u8; 24], SamplerMinMagFilter, SamplerAddressMode)] = &[
        (
            "msg-000151",
            [
                0x00, 0x44, 0x00, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff,
                0x7f, 0x7f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            ],
            SamplerMinMagFilter::Nearest,
            SamplerAddressMode::ClampToZero,
        ),
        (
            "msg-000153",
            [
                0x00, 0x00, 0x00, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff,
                0x7f, 0x7f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            ],
            SamplerMinMagFilter::Nearest,
            SamplerAddressMode::ClampToEdge,
        ),
        (
            "msg-000155",
            [
                0x05, 0x44, 0x00, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff,
                0x7f, 0x7f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            ],
            SamplerMinMagFilter::Linear,
            SamplerAddressMode::ClampToZero,
        ),
        (
            "msg-000157",
            [
                0x05, 0x00, 0x00, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff,
                0x7f, 0x7f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            ],
            SamplerMinMagFilter::Linear,
            SamplerAddressMode::ClampToEdge,
        ),
    ];

    fn make_raw_texture_desc(
        tex_type: u32,
        usage: u32,
        pixel_format: u32,
        width: u32,
        height: u32,
        depth: u32,
        storage_mode: u16,
    ) -> [u8; 32] {
        let mut raw = [0u8; 32];
        let packed = (tex_type & 0xf) | ((usage & 0xff) << 8) | ((pixel_format & 0xffff) << 16);
        raw[0..4].copy_from_slice(&packed.to_le_bytes());
        raw[4..8].copy_from_slice(&width.to_le_bytes());
        raw[8..12].copy_from_slice(&height.to_le_bytes());
        raw[12..16].copy_from_slice(&depth.to_le_bytes());
        raw[16..18].copy_from_slice(&1u16.to_le_bytes());
        raw[18..20].copy_from_slice(&1u16.to_le_bytes());
        raw[20..22].copy_from_slice(&1u16.to_le_bytes());
        raw[22..24].copy_from_slice(&((storage_mode & 0xf) << 4).to_le_bytes());
        raw
    }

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

    #[test]
    fn decode_descriptors_validation() {
        assert!(decode_texture_descriptor(&[0u8; 31]).is_err());
        assert!(decode_sampler_descriptor(&[0u8; 23]).is_err());
        assert!(decode_depth_stencil_descriptor(&[0u8; 27]).is_err());
        assert!(decode_texture_region_cmd(&[0u8; 91], 2).is_err());

        // Invalid textureType = 15
        let bad_tex = make_raw_texture_desc(15, 0x01, 80, 4, 4, 1, 0);
        assert!(decode_texture_descriptor(&bad_tex).is_err());

        // Invalid storageMode = 4
        let bad_sm = make_raw_texture_desc(2, 0x01, 80, 4, 4, 1, 4);
        assert!(decode_texture_descriptor(&bad_sm).is_err());

        // Wrong op in region cmd
        let cmd = build_texture_region_cmd(5, 1, [0; 3], [4, 4, 1], 0, 0, 16, 0, &[]);
        assert!(decode_texture_region_cmd(&cmd, 2).is_err());
    }

    #[test]
    fn live_lavapipe_captured_textures_and_samplers_and_reclaim() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let mut tex_refs = Vec::new();
        for (i, &(label, ref raw, exp_pf, exp_side, exp_usage)) in
            CAPTURED_TEXTURES.iter().enumerate()
        {
            let (ref_id, desc, assigned_idx) = host
                .new_texture(pref, raw)
                .unwrap_or_else(|e| panic!("{label}: {e}"));
            assert_eq!(desc.texture_type, TextureType::Type2D, "{label}");
            assert_eq!(desc.pixel_format, exp_pf, "{label}");
            assert_eq!(desc.width, exp_side, "{label}");
            assert_eq!(desc.height, exp_side, "{label}");
            assert_eq!(desc.depth, 1, "{label}");
            assert_eq!(desc.usage.as_raw(), exp_usage, "{label}");
            assert_eq!(desc.storage_mode, StorageMode::Shared, "{label}");
            assert_eq!(assigned_idx, Some((i + 1) as u32), "{label}");
            tex_refs.push(ref_id);
        }

        let mut sampler_refs = Vec::new();
        for (i, &(label, ref raw, exp_filter, exp_addr)) in CAPTURED_SAMPLERS.iter().enumerate() {
            let decoded = decode_sampler_descriptor(raw).expect(label);
            assert_eq!(decoded.min_filter, exp_filter, "{label}");
            assert_eq!(decoded.mag_filter, exp_filter, "{label}");
            assert_eq!(decoded.s_address_mode, exp_addr, "{label}");
            assert_eq!(decoded.t_address_mode, exp_addr, "{label}");
            assert_eq!(decoded.r_address_mode, SamplerAddressMode::ClampToEdge, "{label}");
            assert!(decoded.normalized_coordinates, "{label}");
            assert_eq!(decoded.max_anisotropy, 1, "{label}");
            assert_eq!(decoded.lod_min_clamp, 0.0, "{label}");
            assert_eq!(decoded.lod_max_clamp, f32::MAX, "{label}");

            let (ref_id, idx) = host
                .new_sampler(pref, raw)
                .unwrap_or_else(|e| panic!("{label}: {e}"));
            assert_eq!(idx, (i + 1) as u32, "{label}");
            sampler_refs.push(ref_id);
        }

        // Delete one texture & one sampler and verify index reuse on reallocation.
        assert_eq!(host.delete_object(pref, 1001, u64::from(tex_refs[0])), Ok(true));
        assert_eq!(host.delete_object(pref, 1001, u64::from(tex_refs[0])), Ok(false));
        let (reused_tex_ref, _, reused_tex_idx) = host
            .new_texture(pref, &CAPTURED_TEXTURES[0].1)
            .expect("reallocate deleted texture");
        assert_ne!(reused_tex_ref, 0);
        assert_eq!(reused_tex_idx, Some(1));

        assert_eq!(
            host.delete_object(pref, 1003, u64::from(sampler_refs[0])),
            Ok(true)
        );
        assert_eq!(
            host.delete_object(pref, 1003, u64::from(sampler_refs[0])),
            Ok(false)
        );
        let (reused_samp_ref, reused_samp_idx) = host
            .new_sampler(pref, &CAPTURED_SAMPLERS[0].1)
            .expect("reallocate deleted sampler");
        assert_ne!(reused_samp_ref, 0);
        assert_eq!(reused_samp_idx, 1);

        // release_process must drop handles first, then reclaim remaining indices for next process.
        assert!(host.release_process(pref));
        assert_eq!(host.texture_indices.free.len(), 10);
        assert_eq!(host.sampler_indices.free.len(), 4);

        let pref2 = host.new_process();
        let (_, _, idx2) = host
            .new_texture(pref2, &CAPTURED_TEXTURES[0].1)
            .expect("realloc texture after release_process");
        assert!(matches!(idx2, Some(1..=10)));
        let (_, sidx2) = host
            .new_sampler(pref2, &CAPTURED_SAMPLERS[0].1)
            .expect("realloc sampler after release_process");
        assert!((1..=4).contains(&sidx2));

        assert!(host.release_process(pref2));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_depth_fallback_depth_stencil_and_function() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        // Depth32Float (252) with RENDER_TARGET (4) and Private (2): triggers Refusal::TextureIndex fallback.
        let depth_raw = make_raw_texture_desc(2, 0x04, 252, 32, 32, 1, 2);
        let (depth_ref, depth_desc, depth_idx) = host
            .new_texture(pref, &depth_raw)
            .expect("depth-only texture fallback");
        assert_eq!(depth_desc.pixel_format, PixelFormat::Depth32Float);
        assert_eq!(depth_desc.storage_mode, StorageMode::Private);
        assert_eq!(depth_idx, None);

        // The unused index (1) must have been returned to texture_indices.
        let (_, _, color_idx) = host
            .new_texture(pref, &CAPTURED_TEXTURES[1].1)
            .expect("color texture after depth fallback");
        assert_eq!(color_idx, Some(1));
        assert_eq!(host.delete_object(pref, 1001, u64::from(depth_ref)), Ok(true));

        // DepthStencilState: default flags = 0
        let ds_default_raw = [0u8; 28];
        let ds0_ref = host
            .new_depth_stencil(pref, &ds_default_raw)
            .expect("default depth stencil");
        assert_eq!(host.delete_object(pref, 1002, u64::from(ds0_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1002, u64::from(ds0_ref)), Ok(false));

        // DepthStencilState: front + back stencils enabled
        let mut ds_raw = [0u8; 28];
        // depth_compare = Less(1), depth_write = 1 (bit3=8), has_front (bit4=16), has_back (bit5=32) -> 0x39
        let flags: u32 = 1 | (1 << 3) | (1 << 4) | (1 << 5);
        ds_raw[0..4].copy_from_slice(&flags.to_le_bytes());
        // front: cmp=Equal(2), sFail=Keep(0), dFail=Zero(1), pass=Replace(2)
        let front_packed: u32 = 2 | (0 << 3) | (1 << 6) | (2 << 9);
        ds_raw[4..8].copy_from_slice(&front_packed.to_le_bytes());
        ds_raw[8..12].copy_from_slice(&0xffu32.to_le_bytes());
        ds_raw[12..16].copy_from_slice(&0x0fu32.to_le_bytes());
        // back: cmp=Always(7), sFail=Invert(5), dFail=IncrementClamp(3), pass=DecrementWrap(7)
        let back_packed: u32 = 7 | (5 << 3) | (3 << 6) | (7 << 9);
        ds_raw[16..20].copy_from_slice(&back_packed.to_le_bytes());
        ds_raw[20..24].copy_from_slice(&0x0au32.to_le_bytes());
        ds_raw[24..28].copy_from_slice(&0xf0u32.to_le_bytes());
        let ds1_ref = host
            .new_depth_stencil(pref, &ds_raw)
            .expect("front/back depth stencil");
        let ds1_desc = host.processes[&pref].depth_stencils[&ds1_ref].descriptor();
        assert_eq!(ds1_desc.depth_compare_function, CompareFunction::Less);
        assert!(ds1_desc.depth_write_enabled);
        assert_eq!(
            ds1_desc.front_face_stencil.stencil_compare_function,
            CompareFunction::Equal
        );
        assert_eq!(
            ds1_desc.front_face_stencil.depth_stencil_pass_operation,
            StencilOperation::Replace
        );
        assert_eq!(ds1_desc.front_face_stencil.write_mask, 0x0f);
        assert_eq!(
            ds1_desc.back_face_stencil.stencil_failure_operation,
            StencilOperation::Invert
        );
        assert_eq!(ds1_desc.back_face_stencil.read_mask, 0x0a);
        assert_eq!(host.delete_object(pref, 1002, u64::from(ds1_ref)), Ok(true));

        // new_function: invalid bytes, 0-fn MTLB, 2-fn MTLB, and valid 1-fn MTLB
        assert!(host.new_function(pref, b"NOT_MTLB").is_err());
        assert!(host.new_function(pref, &build_test_metallib(&[])).is_err());
        assert!(host
            .new_function(pref, &build_test_metallib(&[("a", 0), ("b", 1)]))
            .is_err());

        let mtlb1 = build_test_metallib(&[("rb_kernel", 2)]);
        let (fn_ref, fn_name, fn_stage) = host
            .new_function(pref, &mtlb1)
            .expect("single-function metallib");
        assert_eq!(fn_name, "rb_kernel");
        assert_eq!(fn_stage, FunctionStage::Kernel);
        assert_eq!(host.delete_object(pref, 1005, u64::from(fn_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1005, u64::from(fn_ref)), Ok(false));

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_replace_region_and_get_bytes_roundtrip() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        // 4x4 BGRA8Unorm Shared texture
        let tex_raw = make_raw_texture_desc(2, 0x01, 80, 4, 4, 1, 0);
        let (tex_ref, _, _) = host.new_texture(pref, &tex_raw).expect("4x4 BGRA8Unorm");

        let pixels: Vec<u8> = (0..64u8).map(|i| i.wrapping_mul(7).wrapping_add(3)).collect();
        let replace_cmd =
            build_texture_region_cmd(2, tex_ref, [0, 0, 0], [4, 4, 1], 0, 0, 16, 0, &pixels);
        let (got_ref, written) = host
            .replace_region(pref, &replace_cmd)
            .expect("replace_region 4x4");
        assert_eq!(got_ref, tex_ref);
        assert_eq!(written, 64);

        // 100-byte op=5 command (matching MTLSerializer's 92B header + 8B outDataSize)
        let get_cmd = build_texture_region_cmd(
            5,
            tex_ref,
            [0, 0, 0],
            [4, 4, 1],
            0,
            0,
            16,
            0,
            &64u64.to_le_bytes(),
        );
        let (got_ref, read_back) = host
            .get_bytes(pref, &get_cmd, 4096)
            .expect("get_bytes 4x4");
        assert_eq!(got_ref, tex_ref);
        assert_eq!(read_back, pixels);

        // Padded bytes_per_row = 32 -> span = (4 - 1) * 32 + 16 = 112 bytes
        let get_padded_cmd =
            build_texture_region_cmd(5, tex_ref, [0, 0, 0], [4, 4, 1], 0, 0, 32, 0, &[]);
        let (_, padded_back) = host
            .get_bytes(pref, &get_padded_cmd, 4096)
            .expect("get_bytes padded");
        assert_eq!(padded_back.len(), 112);
        for row in 0..4usize {
            assert_eq!(
                &padded_back[row * 32..row * 32 + 16],
                &pixels[row * 16..(row + 1) * 16]
            );
        }

        // Empty region succeeds with 0 bytes even when max_bytes == 0
        let empty_get = build_texture_region_cmd(5, tex_ref, [0, 0, 0], [0, 4, 1], 0, 0, 16, 0, &[]);
        let (_, empty_back) = host.get_bytes(pref, &empty_get, 0).expect("empty get_bytes");
        assert!(empty_back.is_empty());

        // Error paths: max_bytes too small, bytes_per_row = 0 on 4 rows, out-of-bounds region
        assert!(host.get_bytes(pref, &get_cmd, 32).is_err());
        let bad_bpr = build_texture_region_cmd(5, tex_ref, [0, 0, 0], [4, 4, 1], 0, 0, 0, 0, &[]);
        assert!(host.get_bytes(pref, &bad_bpr, 4096).is_err());
        let oob = build_texture_region_cmd(5, tex_ref, [2, 0, 0], [4, 4, 1], 0, 0, 16, 0, &[]);
        assert!(host.get_bytes(pref, &oob, 4096).is_err());

        // 3D 2x2x2 RGBA8Unorm multi-image round-trip
        let vol_raw = make_raw_texture_desc(7, 0x01, 70, 2, 2, 2, 0);
        let (vol_ref, _, _) = host.new_texture(pref, &vol_raw).expect("3D volume");
        let vol_pixels: Vec<u8> = (0..32u8).map(|i| i.wrapping_mul(11).wrapping_add(1)).collect();
        let vol_rep =
            build_texture_region_cmd(2, vol_ref, [0, 0, 0], [2, 2, 2], 0, 0, 8, 16, &vol_pixels);
        host.replace_region(pref, &vol_rep).expect("replace 3D");
        let vol_get = build_texture_region_cmd(5, vol_ref, [0, 0, 0], [2, 2, 2], 0, 0, 8, 16, &[]);
        let (_, vol_back) = host.get_bytes(pref, &vol_get, 4096).expect("get 3D");
        assert_eq!(vol_back, vol_pixels);

        // Private texture refuses get_bytes
        let priv_raw = make_raw_texture_desc(2, 0x01, 80, 4, 4, 1, 2);
        let (priv_ref, _, _) = host.new_texture(pref, &priv_raw).expect("private texture");
        let priv_get = build_texture_region_cmd(5, priv_ref, [0, 0, 0], [4, 4, 1], 0, 0, 16, 0, &[]);
        assert!(host.get_bytes(pref, &priv_get, 4096).is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }
}
