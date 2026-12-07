use std::collections::{BTreeMap, HashMap, VecDeque};
use std::os::fd::OwnedFd;
use std::path::PathBuf;
use std::time::Duration;

use metal2vulkan::library::{Function, FunctionStage, Library};
use metal2vulkan::metal::{Mutability, TextureWriteRoundingMode, VertexFormat, VertexStepFunction};
use metal2vulkan::pipeline::{
    TessellationDescriptor, VertexAttributeDescriptor, VertexBufferLayoutDescriptor,
};
use metal2vulkan_runtime::{
    Block, Buffer, ColorAttachmentDescriptor, CommandBufferStatus, CommandQueue, CompareFunction,
    ComputePipelineDescriptor, ComputePipelineState, DepthStencilDescriptor, DepthStencilState,
    Device, DeviceOptions, Fence, FunctionDescriptor, HostBytes, IndexClass, IndexGrant, Instance,
    Limit, MemoryClass, NumberedSampler, PixelFormat, Region, RenderPipelineDescriptor,
    RenderPipelineState, SamplerAddressMode, SamplerBorderColor, SamplerDescriptor,
    SamplerMinMagFilter, SamplerMipFilter, SamplerReductionMode, SamplerState, StageSource,
    StencilDescriptor, StencilOperation, StorageMode, Texture, TextureDescriptor, TextureLevelQuery,
    TextureType, TextureUsage, VertexDescriptor, MAX_BUFFER_LENGTH,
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
pub(crate) struct HostedBuffer {
    pub(crate) buffer: Buffer,
    _block: Block,
    guest_shmem: Option<MmapShared>,
    #[allow(dead_code)]
    options: u64,
}

impl HostedBuffer {
    fn shmem_copy_params(&self, shmem: &MmapShared) -> Result<(usize, std::ptr::NonNull<u8>), String> {
        let len = usize::try_from(self.buffer.length())
            .map_err(|_| format!("buffer length {} overflows usize", self.buffer.length()))?;
        if shmem.len() < len {
            return Err(format!(
                "shmem len {} is smaller than buffer length {len}",
                shmem.len()
            ));
        }
        let contents = self
            .buffer
            .contents()
            .ok_or_else(|| "Shared buffer unexpectedly has no host mapping".to_string())?;
        Ok((len, contents))
    }

    pub(crate) fn sync_from_guest_shmem(&self) -> Result<usize, String> {
        let Some(shmem) = &self.guest_shmem else {
            return Ok(0);
        };
        let (len, contents) = self.shmem_copy_params(shmem)?;
        // SAFETY: `contents` points to `len` bytes of the Shared Vulkan buffer,
        // disjoint from `shmem`'s guest mmap range.
        unsafe {
            std::ptr::copy_nonoverlapping(shmem.as_slice().as_ptr(), contents.as_ptr(), len);
        }
        Ok(len)
    }

    pub(crate) fn sync_to_guest_shmem(&mut self) -> Result<usize, String> {
        let len = usize::try_from(self.buffer.length())
            .map_err(|_| format!("buffer length {} overflows usize", self.buffer.length()))?;
        let Some(shmem) = self.guest_shmem.as_mut() else {
            return Ok(0);
        };
        if shmem.len() < len {
            return Err(format!(
                "shmem len {} is smaller than buffer length {len}",
                shmem.len()
            ));
        }
        let contents = self
            .buffer
            .contents()
            .ok_or_else(|| "Shared buffer unexpectedly has no host mapping".to_string())?;
        // SAFETY: `contents` points to `len` bytes of the Shared Vulkan buffer,
        // disjoint from `shmem`'s guest mmap range.
        unsafe {
            std::ptr::copy_nonoverlapping(
                contents.as_ptr(),
                shmem.as_mut_slice().as_mut_ptr(),
                len,
            );
        }
        Ok(len)
    }
}

pub(crate) struct HostedTexture {
    pub(crate) texture: Texture,
    index: Option<u32>,
    descriptor: TextureDescriptor,
    parent_ref: Option<u32>,
}

pub(crate) struct HostedSampler {
    pub(crate) sampler: SamplerState,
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

pub(crate) struct HostedRenderPipeline {
    pub(crate) state: RenderPipelineState,
    constexpr_sampler_indices: Vec<u32>,
    #[allow(dead_code)]
    label: String,
}

pub(crate) struct HostedComputePipeline {
    pub(crate) state: ComputePipelineState,
    constexpr_sampler_indices: Vec<u32>,
    #[allow(dead_code)]
    label: String,
}

pub(crate) struct ProcessState {
    next_ref: u32,
    pub(crate) buffers: HashMap<u32, HostedBuffer>,
    pub(crate) textures: HashMap<u32, HostedTexture>,
    pub(crate) samplers: HashMap<u32, HostedSampler>,
    pub(crate) depth_stencils: HashMap<u32, DepthStencilState>,
    pub(crate) fences: HashMap<u32, Fence>,
    functions: HashMap<u32, HostedFunction>,
    pub(crate) render_pipelines: HashMap<u32, HostedRenderPipeline>,
    pub(crate) compute_pipelines: HashMap<u32, HostedComputePipeline>,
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
            fences: HashMap::new(),
            functions: HashMap::new(),
            render_pipelines: HashMap::new(),
            compute_pipelines: HashMap::new(),
            queues: HashMap::new(),
        }
    }

    fn contains_ref(&self, id: u32) -> bool {
        self.buffers.contains_key(&id)
            || self.textures.contains_key(&id)
            || self.samplers.contains_key(&id)
            || self.depth_stencils.contains_key(&id)
            || self.fences.contains_key(&id)
            || self.functions.contains_key(&id)
            || self.render_pipelines.contains_key(&id)
            || self.compute_pipelines.contains_key(&id)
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

pub(crate) fn read_u16_le(bytes: &[u8], off: usize) -> u16 {
    u16::from_le_bytes([bytes[off], bytes[off + 1]])
}

pub(crate) fn read_i16_le(bytes: &[u8], off: usize) -> i16 {
    i16::from_le_bytes([bytes[off], bytes[off + 1]])
}

pub(crate) fn read_u32_le(bytes: &[u8], off: usize) -> u32 {
    u32::from_le_bytes([bytes[off], bytes[off + 1], bytes[off + 2], bytes[off + 3]])
}

pub(crate) fn read_u64_le(bytes: &[u8], off: usize) -> u64 {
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

pub(crate) fn read_i64_le(bytes: &[u8], off: usize) -> i64 {
    i64::from_le_bytes([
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

pub(crate) fn read_f32_le(bytes: &[u8], off: usize) -> f32 {
    f32::from_le_bytes([bytes[off], bytes[off + 1], bytes[off + 2], bytes[off + 3]])
}

pub(crate) fn read_f64_le(bytes: &[u8], off: usize) -> f64 {
    f64::from_le_bytes([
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

pub(crate) fn u64_to_u32(val: u64, field: &str) -> Result<u32, String> {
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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TextureViewExReq {
    pub base_ref: u32,
    pub pixel_format: u32,
    pub texture_type: u32,
    #[allow(dead_code)]
    pub reserved: u32,
    pub level_start: u32,
    pub level_len: u32,
    pub slice_start: u32,
    pub slice_len: u32,
}

pub fn decode_texture_view_ex_req(raw: &[u8]) -> Result<TextureViewExReq, String> {
    if raw.len() != 32 {
        return Err(format!(
            "decode_texture_view_ex_req: expected 32 bytes, got {}",
            raw.len()
        ));
    }
    Ok(TextureViewExReq {
        base_ref: read_u32_le(raw, 0x00),
        pixel_format: read_u32_le(raw, 0x04),
        texture_type: read_u32_le(raw, 0x08),
        reserved: read_u32_le(raw, 0x0c),
        level_start: read_u32_le(raw, 0x10),
        level_len: read_u32_le(raw, 0x14),
        slice_start: read_u32_le(raw, 0x18),
        slice_len: read_u32_le(raw, 0x1c),
    })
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

/// Parse one Metal `CompactPropertyList`: `[count: u8, (tag: u8, len: u8, val: [u8; len]) * count]`.
fn parse_compact_property_list<'a>(
    buf: &'a [u8],
    context: &str,
) -> Result<Vec<(u8, &'a [u8])>, String> {
    let Some(&count) = buf.first() else {
        return Err(format!("{context}: empty compact property list"));
    };
    let count = usize::from(count);
    let mut props = Vec::with_capacity(count);
    let mut pos = 1usize;
    for i in 0..count {
        let Some(&tag) = buf.get(pos) else {
            return Err(format!(
                "{context}: truncated compact property list entry {i}/{count} at {pos}"
            ));
        };
        let Some(&len) = buf.get(pos + 1) else {
            return Err(format!(
                "{context}: truncated compact property list length for tag {tag}"
            ));
        };
        pos += 2;
        let len = usize::from(len);
        let end = pos
            .checked_add(len)
            .ok_or_else(|| format!("{context}: property length overflow for tag {tag}"))?;
        if end > buf.len() {
            return Err(format!(
                "{context}: truncated property value for tag {tag}: need {len} bytes at {pos}, buf len {}",
                buf.len()
            ));
        }
        props.push((tag, &buf[pos..end]));
        pos = end;
    }
    Ok(props)
}

fn read_cpl_u32(data: &[u8], field: &str) -> Result<u32, String> {
    if data.len() > 4 {
        return Err(format!("{field}: invalid u32 byte length {}", data.len()));
    }
    let mut buf = [0u8; 4];
    buf[..data.len()].copy_from_slice(data);
    Ok(u32::from_le_bytes(buf))
}

fn read_cpl_u64(data: &[u8], field: &str) -> Result<u64, String> {
    if data.len() > 8 {
        return Err(format!("{field}: invalid u64 byte length {}", data.len()));
    }
    let mut buf = [0u8; 8];
    buf[..data.len()].copy_from_slice(data);
    Ok(u64::from_le_bytes(buf))
}

fn read_cpl_f32(data: &[u8], field: &str) -> Result<f32, String> {
    if data.len() > 4 {
        return Err(format!("{field}: invalid f32 byte length {}", data.len()));
    }
    let mut buf = [0u8; 4];
    buf[..data.len()].copy_from_slice(data);
    Ok(f32::from_le_bytes(buf))
}

fn read_cpl_bool(data: &[u8], field: &str) -> Result<bool, String> {
    Ok(read_cpl_u32(data, field)? != 0)
}

fn read_cpl_enum<T>(data: &[u8], field: &str) -> Result<T, String>
where
    T: TryFrom<u32>,
    T::Error: std::fmt::Display,
{
    let raw = read_cpl_u32(data, field)?;
    T::try_from(raw).map_err(|e| format!("invalid {field} {raw}: {e}"))
}

fn get_property_as_object<'a>(
    base: &'a [u8],
    data: &[u8],
    field: &str,
) -> Result<Option<&'a [u8]>, String> {
    let off = read_cpl_u32(data, field)? as usize;
    if off == 0 {
        return Ok(None);
    }
    if off >= base.len() {
        return Err(format!(
            "{field}: object offset {off} out of bounds for slice len {}",
            base.len()
        ));
    }
    Ok(Some(&base[off..]))
}

fn read_cpl_cstr(base: &[u8], data: &[u8], field: &str) -> Result<String, String> {
    let Some(slice) = get_property_as_object(base, data, field)? else {
        return Ok(String::new());
    };
    let end = slice
        .iter()
        .position(|&b| b == 0)
        .ok_or_else(|| format!("{field}: C-string missing NUL terminator"))?;
    Ok(String::from_utf8_lossy(&slice[..end]).into_owned())
}

/// Parse one Metal `SerializedObjectList`: `[count: u32, offsets: [u32; count]]`,
/// where non-zero offsets are relative to the start of `buf`.
fn parse_object_list<'a>(buf: &'a [u8], field: &str) -> Result<Vec<Option<&'a [u8]>>, String> {
    if buf.len() < 4 {
        return Err(format!(
            "{field}: truncated object list header (len {})",
            buf.len()
        ));
    }
    let count = read_u32_le(buf, 0) as usize;
    let header_bytes = count
        .checked_add(1)
        .and_then(|n| n.checked_mul(4))
        .ok_or_else(|| format!("{field}: object list count {count} overflows"))?;
    if header_bytes > buf.len() {
        return Err(format!(
            "{field}: truncated object list table for {count} entries (need {header_bytes}, len {})",
            buf.len()
        ));
    }
    let mut entries = Vec::with_capacity(count);
    for i in 0..count {
        let off = read_u32_le(buf, 4 + i * 4) as usize;
        if off == 0 {
            entries.push(None);
        } else if off < header_bytes || off >= buf.len() {
            return Err(format!(
                "{field}: object list entry {i} offset {off} out of range {header_bytes}..{}",
                buf.len()
            ));
        } else {
            entries.push(Some(&buf[off..]));
        }
    }
    Ok(entries)
}

/// Decode a serialized `MTLVertexDescriptor`. Offsets inside `vd_slice` are relative to
/// `vd_slice` itself, matching `PipelineDescriptorBinaryDeserializer::deserializeVertexDescriptor`.
fn decode_vertex_descriptor(vd_slice: &[u8]) -> Result<VertexDescriptor, String> {
    let mut vd = VertexDescriptor::new();
    for (tag, val) in parse_compact_property_list(vd_slice, "vertexDescriptor")? {
        match tag {
            0 => {
                if let Some(list_buf) =
                    get_property_as_object(vd_slice, val, "vertexDescriptor.attributes")?
                {
                    for entry in parse_object_list(list_buf, "vertexDescriptor.attributes")?
                        .into_iter()
                        .flatten()
                    {
                        let (idx, attr) = decode_vertex_attribute(entry)?;
                        if let Some(attr) = attr {
                            vd.attributes.insert(idx, attr);
                        }
                    }
                }
            }
            1 => {
                if let Some(list_buf) =
                    get_property_as_object(vd_slice, val, "vertexDescriptor.layouts")?
                {
                    for entry in parse_object_list(list_buf, "vertexDescriptor.layouts")?
                        .into_iter()
                        .flatten()
                    {
                        let (idx, layout) = decode_vertex_layout(entry)?;
                        vd.layouts.insert(idx, layout);
                    }
                }
            }
            _ => {}
        }
    }
    Ok(vd)
}

fn decode_vertex_attribute(
    entry: &[u8],
) -> Result<(u32, Option<VertexAttributeDescriptor>), String> {
    let mut index: Option<u32> = None;
    let mut format = VertexFormat::Invalid;
    let mut offset = 0u32;
    let mut buffer_index = 0u32;
    for (tag, val) in parse_compact_property_list(entry, "vertexAttribute")? {
        match tag {
            0 => index = Some(read_cpl_u32(val, "vertexAttribute.index")?),
            1 => format = read_cpl_enum(val, "vertexAttribute.format")?,
            2 => offset = read_cpl_u32(val, "vertexAttribute.offset")?,
            3 => buffer_index = read_cpl_u32(val, "vertexAttribute.bufferIndex")?,
            _ => {}
        }
    }
    let idx = index.ok_or_else(|| "vertexAttribute missing index (tag 0)".to_string())?;
    let attr = (format != VertexFormat::Invalid)
        .then(|| VertexAttributeDescriptor::new(format, offset, buffer_index));
    Ok((idx, attr))
}

fn decode_vertex_layout(entry: &[u8]) -> Result<(u32, VertexBufferLayoutDescriptor), String> {
    let mut index: Option<u32> = None;
    let mut step_function: Option<VertexStepFunction> = None;
    let mut step_rate: Option<u32> = None;
    let mut stride = Some(0u32);
    for (tag, val) in parse_compact_property_list(entry, "vertexBufferLayout")? {
        match tag {
            0 => index = Some(read_cpl_u32(val, "vertexBufferLayout.index")?),
            1 => step_function = Some(read_cpl_enum(val, "vertexBufferLayout.stepFunction")?),
            2 => step_rate = Some(read_cpl_u32(val, "vertexBufferLayout.stepRate")?),
            3 => {
                let raw = read_cpl_u64(val, "vertexBufferLayout.stride")?;
                stride = if raw == u64::from(u32::MAX) || raw == u64::MAX {
                    None
                } else {
                    Some(u64_to_u32(raw, "vertexBufferLayout.stride")?)
                };
            }
            _ => {}
        }
    }
    let idx = index.ok_or_else(|| "vertexBufferLayout missing index (tag 0)".to_string())?;
    let mut layout = VertexBufferLayoutDescriptor::new(stride);
    if let Some(sf) = step_function {
        layout.step_function = sf;
    }
    if let Some(sr) = step_rate {
        layout.step_rate = sr;
    }
    Ok((idx, layout))
}

fn decode_color_attachment(
    entry: &[u8],
) -> Result<(usize, Option<ColorAttachmentDescriptor>), String> {
    let mut index: Option<usize> = None;
    let mut ca = ColorAttachmentDescriptor::new(PixelFormat::Invalid);
    for (tag, val) in parse_compact_property_list(entry, "colorAttachment")? {
        match tag {
            0 => {
                let idx = read_cpl_u32(val, "colorAttachment.index")? as usize;
                if idx >= 8 {
                    return Err(format!("colorAttachment index {idx} out of range 0..8"));
                }
                index = Some(idx);
            }
            1 => ca.pixel_format = read_cpl_enum(val, "colorAttachment.pixelFormat")?,
            2 => ca.blending_enabled = read_cpl_bool(val, "colorAttachment.blendingEnabled")?,
            3 => {
                ca.source_rgb_blend_factor =
                    read_cpl_enum(val, "colorAttachment.sourceRGBBlendFactor")?
            }
            4 => {
                ca.destination_rgb_blend_factor =
                    read_cpl_enum(val, "colorAttachment.destinationRGBBlendFactor")?
            }
            5 => ca.rgb_blend_operation = read_cpl_enum(val, "colorAttachment.rgbBlendOperation")?,
            6 => {
                ca.source_alpha_blend_factor =
                    read_cpl_enum(val, "colorAttachment.sourceAlphaBlendFactor")?
            }
            7 => {
                ca.destination_alpha_blend_factor =
                    read_cpl_enum(val, "colorAttachment.destinationAlphaBlendFactor")?
            }
            8 => {
                ca.alpha_blend_operation =
                    read_cpl_enum(val, "colorAttachment.alphaBlendOperation")?
            }
            9 => ca.write_mask = read_cpl_enum(val, "colorAttachment.writeMask")?,
            _ => {}
        }
    }
    let idx = index.ok_or_else(|| "colorAttachment missing index (tag 0)".to_string())?;
    Ok((idx, (ca.pixel_format != PixelFormat::Invalid).then_some(ca)))
}

fn decode_pipeline_buffers(
    list_buf: &[u8],
    field: &str,
) -> Result<BTreeMap<u32, Mutability>, String> {
    let mut out = BTreeMap::new();
    for entry in parse_object_list(list_buf, field)?.into_iter().flatten() {
        let mut index: Option<u32> = None;
        let mut mutability = Mutability::Default;
        for (tag, val) in parse_compact_property_list(entry, field)? {
            match tag {
                0 => index = Some(read_cpl_u32(val, &format!("{field}.index"))?),
                1 => mutability = read_cpl_enum(val, &format!("{field}.mutability"))?,
                _ => {}
            }
        }
        let idx = index.ok_or_else(|| format!("{field} entry missing index (tag 0)"))?;
        out.insert(idx, mutability);
    }
    Ok(out)
}

fn lookup_stage_function<'a>(
    functions: &'a HashMap<u32, HostedFunction>,
    fn_ref: u32,
    expected_stage: FunctionStage,
    field: &str,
) -> Result<&'a HostedFunction, String> {
    let hosted = functions
        .get(&fn_ref)
        .ok_or_else(|| format!("unknown {field} ref {fn_ref}"))?;
    if hosted.stage != expected_stage {
        return Err(format!(
            "{field} ref {fn_ref} ({}) has stage {:?}, expected {:?}",
            hosted.name, hosted.stage, expected_stage
        ));
    }
    Ok(hosted)
}

fn decode_render_pipeline_descriptor(
    raw_cpl: &[u8],
    functions: &HashMap<u32, HostedFunction>,
) -> Result<(RenderPipelineDescriptor, String), String> {
    let props = parse_compact_property_list(raw_cpl, "renderPipeline")?;
    let vert_val = props
        .iter()
        .rfind(|&&(tag, _)| tag == 1)
        .map(|&(_, val)| val)
        .ok_or_else(|| "renderPipeline missing vertexFunction (tag 1)".to_string())?;
    let vert_ref = read_cpl_u32(vert_val, "renderPipeline.vertexFunction")?;
    if vert_ref == 0 {
        return Err("renderPipeline has null vertexFunction ref 0".to_string());
    }
    let vert_fn = lookup_stage_function(
        functions,
        vert_ref,
        FunctionStage::Vertex,
        "renderPipeline.vertexFunction",
    )?;
    let mut desc = RenderPipelineDescriptor::new(StageSource::Function(FunctionDescriptor::new(
        vert_fn.function.clone(),
    )));
    let mut label = String::new();

    for (tag, val) in props {
        match tag {
            0 => label = read_cpl_cstr(raw_cpl, val, "renderPipeline.label")?,
            1 => {}
            2 => {
                let frag_ref = read_cpl_u32(val, "renderPipeline.fragmentFunction")?;
                if frag_ref == 0 {
                    desc.fragment = None;
                } else {
                    let frag_fn = lookup_stage_function(
                        functions,
                        frag_ref,
                        FunctionStage::Fragment,
                        "renderPipeline.fragmentFunction",
                    )?;
                    desc.fragment = Some(StageSource::Function(FunctionDescriptor::new(
                        frag_fn.function.clone(),
                    )));
                }
            }
            3 => {
                desc.vertex_descriptor =
                    get_property_as_object(raw_cpl, val, "renderPipeline.vertexDescriptor")?
                        .map(decode_vertex_descriptor)
                        .transpose()?;
            }
            4 => desc.raster_sample_count = read_cpl_u32(val, "renderPipeline.sampleCount")?,
            5 => {
                desc.alpha_to_coverage =
                    read_cpl_bool(val, "renderPipeline.alphaToCoverageEnabled")?
            }
            6 => desc.alpha_to_one = read_cpl_bool(val, "renderPipeline.alphaToOneEnabled")?,
            7 => {
                desc.rasterization_enabled =
                    read_cpl_bool(val, "renderPipeline.rasterizationEnabled")?
            }
            8 => {
                if let Some(list_buf) =
                    get_property_as_object(raw_cpl, val, "renderPipeline.colorAttachments")?
                {
                    for entry in parse_object_list(list_buf, "renderPipeline.colorAttachments")?
                        .into_iter()
                        .flatten()
                    {
                        let (idx, ca) = decode_color_attachment(entry)?;
                        desc.color_attachments[idx] = ca;
                    }
                }
            }
            9 => {
                let pf: PixelFormat =
                    read_cpl_enum(val, "renderPipeline.depthAttachmentPixelFormat")?;
                desc.depth_format = (pf != PixelFormat::Invalid).then_some(pf);
            }
            10 => {
                let pf: PixelFormat =
                    read_cpl_enum(val, "renderPipeline.stencilAttachmentPixelFormat")?;
                desc.stencil_format = (pf != PixelFormat::Invalid).then_some(pf);
            }
            11 => {
                desc.input_primitive_topology =
                    read_cpl_enum(val, "renderPipeline.inputPrimitiveTopology")?
            }
            12..=18 => {
                let tess = desc
                    .tessellation
                    .get_or_insert_with(TessellationDescriptor::default);
                match tag {
                    12 => tess.partition_mode = read_cpl_enum(val, "tessellation.partitionMode")?,
                    13 => {
                        tess.max_tessellation_factor =
                            read_cpl_u32(val, "tessellation.maxTessellationFactor")?
                    }
                    14 => {
                        tess.factor_scale_enabled =
                            read_cpl_bool(val, "tessellation.factorScaleEnabled")?
                    }
                    15 => tess.factor_format = read_cpl_enum(val, "tessellation.factorFormat")?,
                    16 => {
                        tess.control_point_index_type =
                            read_cpl_enum(val, "tessellation.controlPointIndexType")?
                    }
                    17 => {
                        tess.factor_step_function =
                            read_cpl_enum(val, "tessellation.factorStepFunction")?
                    }
                    18 => {
                        tess.output_winding_order =
                            read_cpl_enum(val, "tessellation.outputWindingOrder")?
                    }
                    _ => unreachable!(),
                }
            }
            21 => {
                if let Some(list_buf) =
                    get_property_as_object(raw_cpl, val, "renderPipeline.vertexBuffers")?
                {
                    desc.vertex_buffers =
                        decode_pipeline_buffers(list_buf, "renderPipeline.vertexBuffers")?;
                }
            }
            22 => {
                if let Some(list_buf) =
                    get_property_as_object(raw_cpl, val, "renderPipeline.fragmentBuffers")?
                {
                    desc.fragment_buffers =
                        decode_pipeline_buffers(list_buf, "renderPipeline.fragmentBuffers")?;
                }
            }
            24 => {
                desc.private.vertex_amplification_mode =
                    read_cpl_u64(val, "renderPipeline.vertexAmplificationMode")?
            }
            25 => {
                desc.support_indirect_command_buffers =
                    read_cpl_bool(val, "renderPipeline.supportIndirectCommandBuffers")?
            }
            26 => {
                desc.max_vertex_amplification_count =
                    read_cpl_u32(val, "renderPipeline.maxVertexAmplificationCount")?
            }
            27 => desc.private.sample_coverage = read_cpl_f32(val, "renderPipeline.sampleCoverage")?,
            28 => desc.private.sample_mask = read_cpl_u64(val, "renderPipeline.sampleMask")?,
            30 => {
                let raw = read_cpl_u64(val, "renderPipeline.textureWriteRoundingMode")?;
                desc.texture_write_rounding_mode = TextureWriteRoundingMode::from_raw(raw)
                    .map_err(|e| format!("invalid renderPipeline.textureWriteRoundingMode: {e}"))?;
            }
            45 => {
                desc.private.alpha_test_enabled =
                    read_cpl_bool(val, "renderPipeline.alphaTestEnabled")?
            }
            46 => {
                desc.private.alpha_test_function =
                    read_cpl_u64(val, "renderPipeline.alphaTestFunction")?
            }
            47 => {
                desc.private.logic_operation_enabled =
                    read_cpl_bool(val, "renderPipeline.logicOperationEnabled")?
            }
            48 => {
                let mask = read_cpl_u32(val, "renderPipeline.clipDistanceEnableMask")?;
                desc.private.clip_distance_enable_mask = u8::try_from(mask).map_err(|_| {
                    format!("renderPipeline.clipDistanceEnableMask {mask} exceeds u8::MAX")
                })?;
            }
            49 => {
                desc.private.point_smooth_enabled =
                    read_cpl_bool(val, "renderPipeline.pointSmoothEnabled")?
            }
            50 => {
                desc.private.point_coord_lower_left =
                    read_cpl_bool(val, "renderPipeline.pointCoordLowerLeft")?
            }
            51 => {
                desc.private.point_size_output_vs =
                    read_cpl_bool(val, "renderPipeline.pointSizeOutputVS")?
            }
            52 => {
                desc.private.two_side_enabled = read_cpl_bool(val, "renderPipeline.twoSideEnabled")?
            }
            53 => {
                desc.private.vertex_depth_compare_clamp_mask =
                    read_cpl_u32(val, "renderPipeline.vertexDepthCompareClampMask")?
            }
            54 => {
                desc.private.fragment_depth_compare_clamp_mask =
                    read_cpl_u32(val, "renderPipeline.fragmentDepthCompareClampMask")?
            }
            55 => {
                desc.private.logic_operation = read_cpl_u64(val, "renderPipeline.logicOperation")?
            }
            56 => {
                desc.private.depth_stencil_write_disabled =
                    read_cpl_bool(val, "renderPipeline.depthStencilWriteDisabled")?
            }
            57 => {
                desc.private.needs_custom_border_color_samplers =
                    read_cpl_bool(val, "renderPipeline.needsCustomBorderColorSamplers")?
            }
            58 => {
                desc.private.explicit_visibility_group_id =
                    read_cpl_u32(val, "renderPipeline.explicitVisibilityGroupID")?
            }
            19 | 20 | 23 | 29 | 31..=44 => {}
            _ => {}
        }
    }

    Ok((desc, label))
}

fn decode_compute_pipeline_descriptor(
    raw_cpl: &[u8],
    functions: &HashMap<u32, HostedFunction>,
) -> Result<(ComputePipelineDescriptor, String), String> {
    let props = parse_compact_property_list(raw_cpl, "computePipeline")?;
    let fn_val = props
        .iter()
        .rfind(|&&(tag, _)| tag == 0)
        .map(|&(_, val)| val)
        .ok_or_else(|| "computePipeline missing computeFunction (tag 0)".to_string())?;
    let fn_ref = read_cpl_u32(fn_val, "computePipeline.computeFunction")?;
    if fn_ref == 0 {
        return Err("computePipeline has null computeFunction ref 0".to_string());
    }
    let kernel_fn = lookup_stage_function(
        functions,
        fn_ref,
        FunctionStage::Kernel,
        "computePipeline.computeFunction",
    )?;
    let mut desc = ComputePipelineDescriptor::new(StageSource::Function(
        FunctionDescriptor::new(kernel_fn.function.clone()),
    ));
    let mut label = String::new();

    for (tag, val) in props {
        match tag {
            0 => {}
            1 => {
                desc.threadgroup_size_is_multiple_of_execution_width = read_cpl_bool(
                    val,
                    "computePipeline.threadGroupSizeIsMultipleOfThreadExecutionWidth",
                )?;
            }
            2 => label = read_cpl_cstr(raw_cpl, val, "computePipeline.label")?,
            3 => {
                if get_property_as_object(raw_cpl, val, "computePipeline.stageInputDescriptor")?
                    .is_some()
                {
                    return Err(
                        "computePipeline.stageInputDescriptor is not yet supported".to_string()
                    );
                }
            }
            6 => {
                if let Some(list_buf) =
                    get_property_as_object(raw_cpl, val, "computePipeline.buffers")?
                {
                    desc.buffers = decode_pipeline_buffers(list_buf, "computePipeline.buffers")?;
                }
            }
            7 => {
                desc.support_indirect_command_buffers =
                    read_cpl_bool(val, "computePipeline.supportIndirectCommandBuffers")?;
            }
            8 => {
                let raw_max = read_cpl_u64(val, "computePipeline.maxTotalThreadsPerThreadgroup")?;
                desc.max_total_threads_per_threadgroup = (raw_max != 0)
                    .then(|| u64_to_u32(raw_max, "computePipeline.maxTotalThreadsPerThreadgroup"))
                    .transpose()?;
            }
            12 => {
                desc.needs_custom_border_color_samplers =
                    read_cpl_bool(val, "computePipeline.needsCustomBorderColorSamplers")?;
            }
            4 | 5 | 9 | 10 | 11 => {}
            _ => {}
        }
    }

    Ok((desc, label))
}

fn alloc_constexpr_samplers(
    sampler_pool: &mut IndexPool,
    allocated: &mut Vec<u32>,
    samplers: &[NumberedSampler],
) -> Result<Vec<u32>, metal2vulkan_runtime::Error> {
    let max_samplers = sampler_pool.end.saturating_sub(sampler_pool.first);
    let mut ids = Vec::with_capacity(samplers.len());
    for _ in samplers {
        match sampler_pool.alloc() {
            Ok(id) => {
                allocated.push(id);
                ids.push(id);
            }
            Err(_) => {
                for id in allocated.drain(..) {
                    sampler_pool.release(id);
                }
                return Err(metal2vulkan_runtime::Error::Limit(
                    Limit::DeviceSamplers { max: max_samplers },
                ));
            }
        }
    }
    Ok(ids)
}

fn release_sampler_indices(pool: &mut IndexPool, indices: Vec<u32>) {
    for idx in indices {
        pool.release(idx);
    }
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

fn texture_needs_index(pixel_format: PixelFormat, usage: TextureUsage) -> Result<bool, String> {
    let effective = if usage.is_empty() {
        TextureUsage::SHADER_READ
            | TextureUsage::SHADER_WRITE
            | TextureUsage::RENDER_TARGET
            | TextureUsage::PIXEL_FORMAT_VIEW
    } else {
        usage
    };
    Ok(
        effective.intersects(TextureUsage::SHADER_READ | TextureUsage::SHADER_WRITE)
            || (effective.contains(TextureUsage::RENDER_TARGET)
                && !metal2vulkan::metal::format::is_depth_stencil(pixel_format)),
    )
}

#[derive(Debug)]
pub struct SubmitResult {
    pub status: u32,
    pub error: u32,
    pub passes: usize,
    pub draws: usize,
    pub blits: usize,
    pub dispatches: usize,
    pub gpu_written_buffers: Vec<u32>,
    pub gpu_written_textures: Vec<u32>,
    pub sync_in_us: u64,
    pub encode_us: u64,
    pub wait_us: u64,
    pub sync_out_us: u64,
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
        let sampler_indices: Vec<u32> = proc
            .samplers
            .values()
            .map(|s| s.index)
            .chain(
                proc.render_pipelines
                    .values()
                    .flat_map(|p| p.constexpr_sampler_indices.iter().copied()),
            )
            .chain(
                proc.compute_pipelines
                    .values()
                    .flat_map(|p| p.constexpr_sampler_indices.iter().copied()),
            )
            .collect();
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
        is_iosurface: bool,
    ) -> Result<(u32, TextureDescriptor, Option<u32>), String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let mut desc = decode_texture_descriptor(raw_desc)?;
        if is_iosurface && desc.storage_mode != StorageMode::Shared {
            desc.storage_mode = StorageMode::Shared;
        }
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
                parent_ref: None,
            },
        );
        Ok((ref_id, desc, assigned_idx))
    }

    fn create_texture_view_inner(
        &mut self,
        process_ref: u64,
        base_tex_ref: u32,
        raw_pixel_format: u32,
        explicit: Option<(u32, u32, u32, u32, u32)>,
    ) -> Result<(u32, Option<u32>, TextureDescriptor), String> {
        let ctx = if explicit.is_some() {
            "new_texture_view_ex"
        } else {
            "new_texture_view"
        };
        let pixel_format = PixelFormat::try_from(raw_pixel_format)
            .map_err(|e| format!("{ctx}: invalid pixelFormat {raw_pixel_format}: {e}"))?;
        let parsed_texture_type = match explicit {
            Some((raw_tt, ..)) => Some(
                TextureType::try_from(raw_tt)
                    .map_err(|e| format!("{ctx}: invalid textureType {raw_tt}: {e}"))?,
            ),
            None => None,
        };

        let (base_texture, base_desc) = {
            let proc = self
                .processes
                .get(&process_ref)
                .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
            let base = proc
                .textures
                .get(&base_tex_ref)
                .ok_or_else(|| format!("unknown base texture ref {base_tex_ref}"))?;
            (base.texture.clone(), base.descriptor)
        };

        let base_slice_count = match base_desc.texture_type {
            TextureType::Cube | TextureType::CubeArray => base_desc
                .array_length
                .checked_mul(6)
                .ok_or_else(|| format!("{ctx}: base texture slice count overflows u32"))?,
            TextureType::Type3D => 1,
            _ => base_desc.array_length,
        };

        let (texture_type, level_start, level_len, slice_start, slice_len) = match explicit {
            Some((_, level_start, level_len, slice_start, slice_len)) => {
                let tt = parsed_texture_type.expect("parsed when explicit is Some");
                if level_len == 0 {
                    return Err(format!("{ctx}: level_len must be > 0"));
                }
                let level_end = level_start.checked_add(level_len).ok_or_else(|| {
                    format!("{ctx}: level range {level_start}+{level_len} overflows u32")
                })?;
                if level_end > base_desc.mipmap_level_count {
                    return Err(format!(
                        "{ctx}: level range {level_start}..{level_end} exceeds base mipmap_level_count {}",
                        base_desc.mipmap_level_count
                    ));
                }
                if slice_len == 0 {
                    return Err(format!("{ctx}: slice_len must be > 0"));
                }
                let slice_end = slice_start.checked_add(slice_len).ok_or_else(|| {
                    format!("{ctx}: slice range {slice_start}+{slice_len} overflows u32")
                })?;
                if slice_end > base_slice_count {
                    return Err(format!(
                        "{ctx}: slice range {slice_start}..{slice_end} exceeds base slice count {base_slice_count}"
                    ));
                }
                (tt, level_start, level_len, slice_start, slice_len)
            }
            None => (
                base_desc.texture_type,
                0,
                base_desc.mipmap_level_count.max(1),
                0,
                base_slice_count.max(1),
            ),
        };

        let levels = level_start..(level_start + level_len);
        let slices = slice_start..(slice_start + slice_len);

        let need_idx = texture_needs_index(pixel_format, base_desc.usage)?;
        let idx = if need_idx {
            Some(self.texture_indices.alloc()?)
        } else {
            None
        };

        let view = match base_texture.new_texture_view(
            pixel_format,
            texture_type,
            levels,
            slices,
            idx,
        ) {
            Ok(view) => view,
            Err(e) => {
                if let Some(i) = idx {
                    self.texture_indices.release(i);
                }
                return Err(format!("{ctx} failed: {e}"));
            }
        };

        let mut desc = base_desc;
        desc.pixel_format = pixel_format;
        desc.texture_type = texture_type;
        desc.width = base_desc.width.checked_shr(level_start).unwrap_or(0).max(1);
        desc.height = match texture_type {
            TextureType::Type1D | TextureType::Type1DArray => 1,
            _ => base_desc.height.checked_shr(level_start).unwrap_or(0).max(1),
        };
        desc.depth = match texture_type {
            TextureType::Type3D => base_desc.depth.checked_shr(level_start).unwrap_or(0).max(1),
            _ => 1,
        };
        desc.mipmap_level_count = level_len;
        desc.array_length = match texture_type {
            TextureType::Cube | TextureType::CubeArray => slice_len / 6,
            TextureType::Type3D => 1,
            _ => slice_len,
        };

        let Some(proc) = self.processes.get_mut(&process_ref) else {
            drop(view);
            if let Some(i) = idx {
                self.texture_indices.release(i);
            }
            return Err(format!("unknown process_ref {process_ref}"));
        };
        let ref_id = match proc.alloc_ref() {
            Ok(id) => id,
            Err(e) => {
                drop(view);
                if let Some(i) = idx {
                    self.texture_indices.release(i);
                }
                return Err(e);
            }
        };
        proc.textures.insert(
            ref_id,
            HostedTexture {
                texture: view,
                index: idx,
                descriptor: desc,
                parent_ref: Some(base_tex_ref),
            },
        );
        Ok((ref_id, idx, desc))
    }

    pub fn new_texture_view(
        &mut self,
        process_ref: u64,
        base_tex_ref: u32,
        raw_pixel_format: u32,
    ) -> Result<(u32, Option<u32>, PixelFormat), String> {
        let (ref_id, idx, desc) =
            self.create_texture_view_inner(process_ref, base_tex_ref, raw_pixel_format, None)?;
        Ok((ref_id, idx, desc.pixel_format))
    }

    pub fn new_texture_view_ex(
        &mut self,
        process_ref: u64,
        req: &TextureViewExReq,
    ) -> Result<(u32, Option<u32>, TextureDescriptor), String> {
        self.create_texture_view_inner(
            process_ref,
            req.base_ref,
            req.pixel_format,
            Some((
                req.texture_type,
                req.level_start,
                req.level_len,
                req.slice_start,
                req.slice_len,
            )),
        )
    }

    pub fn sync_buffer_in(
        &mut self,
        process_ref: u64,
        buffer_ref: u32,
        offset: u64,
        bytes: &[u8],
    ) -> Result<usize, String> {
        let proc = self
            .processes
            .get(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let hosted = proc
            .buffers
            .get(&buffer_ref)
            .ok_or_else(|| format!("unknown buffer ref {buffer_ref}"))?;
        let contents = hosted
            .buffer
            .contents()
            .ok_or_else(|| format!("sync_buffer_in: buffer ref {buffer_ref} is not host-visible"))?;
        let buf_len = hosted.buffer.length();
        let end = offset
            .checked_add(bytes.len() as u64)
            .ok_or_else(|| "sync_buffer_in: offset + len overflows u64".to_string())?;
        if end > buf_len {
            return Err(format!(
                "sync_buffer_in: range {offset}..{end} exceeds buffer length {buf_len}"
            ));
        }
        if !bytes.is_empty() {
            let off_usize = usize::try_from(offset)
                .map_err(|_| format!("sync_buffer_in: offset {offset} exceeds usize"))?;
            // SAFETY: `contents` points to `buf_len` host-mapped bytes and `off_usize + bytes.len() <= buf_len`.
            unsafe {
                std::ptr::copy_nonoverlapping(
                    bytes.as_ptr(),
                    contents.as_ptr().add(off_usize),
                    bytes.len(),
                );
            }
        }
        Ok(bytes.len())
    }

    pub fn sync_buffer_out(
        &mut self,
        process_ref: u64,
        buffer_ref: u32,
        max_bytes: u64,
    ) -> Result<Vec<u8>, String> {
        let proc = self
            .processes
            .get(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let hosted = proc
            .buffers
            .get(&buffer_ref)
            .ok_or_else(|| format!("unknown buffer ref {buffer_ref}"))?;
        let contents = hosted
            .buffer
            .contents()
            .ok_or_else(|| format!("sync_buffer_out: buffer ref {buffer_ref} is not host-visible"))?;
        let buf_len = hosted.buffer.length();
        if buf_len > max_bytes {
            return Err(format!(
                "sync_buffer_out: buffer length {buf_len} exceeds max_bytes ({max_bytes})"
            ));
        }
        if buf_len > MAX_RESP_PAYLOAD as u64 {
            return Err(format!(
                "sync_buffer_out: buffer length {buf_len} exceeds MAX_RESP_PAYLOAD ({MAX_RESP_PAYLOAD})"
            ));
        }
        let len = usize::try_from(buf_len)
            .map_err(|_| format!("sync_buffer_out: buffer length {buf_len} exceeds usize"))?;
        // SAFETY: `contents` points to `len` host-mapped bytes of the Shared Vulkan buffer.
        let slice = unsafe { std::slice::from_raw_parts(contents.as_ptr(), len) };
        Ok(slice.to_vec())
    }

    pub fn submit_command_buffer(
        &mut self,
        process_ref: u64,
        queue_ref: u32,
        _cmd_buf_ref: u32,
        segment_count: usize,
        payload: &[u8],
    ) -> Result<SubmitResult, String> {
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let t_sync_in = std::time::Instant::now();
        for (&buf_ref, hosted) in &proc.buffers {
            hosted
                .sync_from_guest_shmem()
                .map_err(|e| format!("sync_from_guest_shmem(buf_ref={buf_ref}) failed: {e}"))?;
        }
        let sync_in_us = t_sync_in.elapsed().as_micros() as u64;
        let t_encode = std::time::Instant::now();
        let queue = proc
            .queues
            .get(&queue_ref)
            .ok_or_else(|| format!("unknown commandQueue ref {queue_ref}"))?;
        let cb = queue
            .command_buffer()
            .map_err(|e| format!("CommandQueue::command_buffer failed: {e}"))?;
        let report = crate::command_buffer::execute_segments(&cb, proc, segment_count, payload)?;
        cb.commit()
            .map_err(|e| format!("CommandBuffer::commit failed: {e}"))?;
        let encode_us = t_encode.elapsed().as_micros() as u64;
        let t_wait = std::time::Instant::now();
        let wait_res = cb.wait_until_completed();
        let wait_us = t_wait.elapsed().as_micros() as u64;
        let (status, error) = match (wait_res, cb.status(), cb.error()) {
            (Ok(()), CommandBufferStatus::Completed, _) => (4u32, 0u32),
            _ => (5u32, 1u32),
        };
        if status != 4 {
            return Ok(SubmitResult {
                status,
                error,
                passes: report.passes,
                draws: report.draws,
                blits: report.blits,
                dispatches: report.dispatches,
                gpu_written_buffers: Vec::new(),
                gpu_written_textures: Vec::new(),
                sync_in_us,
                encode_us,
                wait_us,
                sync_out_us: 0,
            });
        }
        let t_sync_out = std::time::Instant::now();
        let mut dedup = Vec::with_capacity(report.gpu_written_buffers.len());
        for buf_ref in report.gpu_written_buffers {
            if !dedup.contains(&buf_ref) {
                dedup.push(buf_ref);
            }
        }
        let mut dedup_tex = Vec::with_capacity(report.gpu_written_textures.len());
        for tex_ref in report.gpu_written_textures {
            if !dedup_tex.contains(&tex_ref) {
                dedup_tex.push(tex_ref);
            }
            let mut cur = tex_ref;
            for _ in 0..8 {
                let Some(parent) = proc.textures.get(&cur).and_then(|t| t.parent_ref) else {
                    break;
                };
                if !dedup_tex.contains(&parent) {
                    dedup_tex.push(parent);
                }
                cur = parent;
            }
        }
        for &buf_ref in &dedup {
            if let Some(hosted) = proc.buffers.get_mut(&buf_ref) {
                hosted
                    .sync_to_guest_shmem()
                    .map_err(|e| format!("sync_to_guest_shmem(buf_ref={buf_ref}) failed: {e}"))?;
            }
        }
        let sync_out_us = t_sync_out.elapsed().as_micros() as u64;
        Ok(SubmitResult {
            status,
            error,
            passes: report.passes,
            draws: report.draws,
            blits: report.blits,
            dispatches: report.dispatches,
            gpu_written_buffers: dedup,
            gpu_written_textures: dedup_tex,
            sync_in_us,
            encode_us,
            wait_us,
            sync_out_us,
        })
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

    pub fn new_fence(&mut self, process_ref: u64) -> Result<u32, String> {
        let fence = self.device.new_fence();
        let proc = self
            .processes
            .get_mut(&process_ref)
            .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
        let ref_id = proc.alloc_ref()?;
        proc.fences.insert(ref_id, fence);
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

    pub fn new_render_pipeline(
        &mut self,
        process_ref: u64,
        raw_cpl: &[u8],
    ) -> Result<(u32, String), String> {
        let (desc, label) = {
            let proc = self
                .processes
                .get(&process_ref)
                .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
            decode_render_pipeline_descriptor(raw_cpl, &proc.functions)?
        };
        let mut allocated: Vec<u32> = Vec::new();
        let sampler_pool = &mut self.sampler_indices;
        let state = match self.device.new_render_pipeline_state(&desc, |samplers| {
            alloc_constexpr_samplers(sampler_pool, &mut allocated, samplers)
        }) {
            Ok(state) => state,
            Err(e) => {
                release_sampler_indices(&mut self.sampler_indices, allocated);
                return Err(format!("new_render_pipeline_state failed: {e}"));
            }
        };
        if let Err(e) = state.finish_pipeline() {
            drop(state);
            release_sampler_indices(&mut self.sampler_indices, allocated);
            return Err(format!("render pipeline compilation failed: {e}"));
        }
        let Some(proc) = self.processes.get_mut(&process_ref) else {
            drop(state);
            release_sampler_indices(&mut self.sampler_indices, allocated);
            return Err(format!("unknown process_ref {process_ref}"));
        };
        let ref_id = match proc.alloc_ref() {
            Ok(id) => id,
            Err(e) => {
                drop(state);
                release_sampler_indices(&mut self.sampler_indices, allocated);
                return Err(e);
            }
        };
        proc.render_pipelines.insert(
            ref_id,
            HostedRenderPipeline {
                state,
                constexpr_sampler_indices: allocated,
                label: label.clone(),
            },
        );
        Ok((ref_id, label))
    }

    pub fn new_compute_pipeline(
        &mut self,
        process_ref: u64,
        raw_cpl: &[u8],
    ) -> Result<(u32, String, [u8; 24]), String> {
        let (desc, label) = {
            let proc = self
                .processes
                .get(&process_ref)
                .ok_or_else(|| format!("unknown process_ref {process_ref}"))?;
            decode_compute_pipeline_descriptor(raw_cpl, &proc.functions)?
        };
        let mut allocated: Vec<u32> = Vec::new();
        let sampler_pool = &mut self.sampler_indices;
        let state = match self.device.new_compute_pipeline_state(&desc, |samplers| {
            alloc_constexpr_samplers(sampler_pool, &mut allocated, samplers)
        }) {
            Ok(state) => state,
            Err(e) => {
                release_sampler_indices(&mut self.sampler_indices, allocated);
                return Err(format!("new_compute_pipeline_state failed: {e}"));
            }
        };
        if let Err(e) = state.finish_pipeline() {
            drop(state);
            release_sampler_indices(&mut self.sampler_indices, allocated);
            return Err(format!("compute pipeline compilation failed: {e}"));
        }
        let Some(proc) = self.processes.get_mut(&process_ref) else {
            drop(state);
            release_sampler_indices(&mut self.sampler_indices, allocated);
            return Err(format!("unknown process_ref {process_ref}"));
        };
        let ref_id = match proc.alloc_ref() {
            Ok(id) => id,
            Err(e) => {
                drop(state);
                release_sampler_indices(&mut self.sampler_indices, allocated);
                return Err(e);
            }
        };
        let max_threads = state
            .max_total_threads_per_threadgroup()
            .min(u32::from(u16::MAX)) as u16;
        let exec_width = state.thread_execution_width();
        let static_tg_mem = u64::from(state.static_threadgroup_memory_length());
        let mut reply24 = [0u8; 24];
        reply24[0..4].copy_from_slice(&ref_id.to_le_bytes());
        reply24[4..8].copy_from_slice(&0u32.to_le_bytes());
        reply24[8..10].copy_from_slice(&max_threads.to_le_bytes());
        reply24[10..14].copy_from_slice(&exec_width.to_le_bytes());
        reply24[14..22].copy_from_slice(&static_tg_mem.to_le_bytes());
        reply24[22..24].copy_from_slice(&0u16.to_le_bytes());

        proc.compute_pipelines.insert(
            ref_id,
            HostedComputePipeline {
                state,
                constexpr_sampler_indices: allocated,
                label: label.clone(),
            },
        );
        Ok((ref_id, label, reply24))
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
            1006 => {
                if let Some(mut hosted) = obj_id.and_then(|id| proc.compute_pipelines.remove(&id)) {
                    let indices = std::mem::take(&mut hosted.constexpr_sampler_indices);
                    drop(hosted);
                    release_sampler_indices(&mut self.sampler_indices, indices);
                    Ok(true)
                } else {
                    Ok(false)
                }
            }
            1007 => {
                if let Some(mut hosted) = obj_id.and_then(|id| proc.render_pipelines.remove(&id)) {
                    let indices = std::mem::take(&mut hosted.constexpr_sampler_indices);
                    drop(hosted);
                    release_sampler_indices(&mut self.sampler_indices, indices);
                    Ok(true)
                } else {
                    Ok(false)
                }
            }
            1008 => Ok(obj_id.is_some_and(|id| proc.queues.remove(&id).is_some())),
            1009 => Ok(obj_id.is_some_and(|id| proc.fences.remove(&id).is_some())),
            1010..=1013 => Ok(false),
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

    pub fn texture_alignment(
        &self,
        process_ref: u64,
        kind: u32,
        raw_pixel_format: u32,
    ) -> Result<u64, String> {
        if !self.processes.contains_key(&process_ref) {
            return Err(format!("unknown process_ref {process_ref}"));
        }
        let pf = PixelFormat::try_from(raw_pixel_format)
            .map_err(|_| format!("texture_alignment: unsupported pixelFormat {raw_pixel_format}"))?;
        match kind {
            0 => self
                .device
                .minimum_linear_texture_alignment(pf)
                .map_err(|e| format!("minimum_linear_texture_alignment({pf:?}) failed: {e}")),
            1 => self
                .device
                .minimum_texture_buffer_alignment(pf)
                .map_err(|e| format!("minimum_texture_buffer_alignment({pf:?}) failed: {e}")),
            _ => Err(format!("invalid texture_alignment kind {kind}")),
        }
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
pub(crate) fn captured_step3b_dumps_dir() -> PathBuf {
    std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../.cache/evidence/metal/20261203-step3b-pass1-textures-samplers-r1/metal-dumps")
}

#[cfg(test)]
pub(crate) fn extract_cpl_from_t12(raw: &[u8]) -> Result<&[u8], String> {
    if raw.len() < 16 {
        return Err(format!("t12 command too short: {}", raw.len()));
    }
    let op = read_u32_le(raw, 0);
    if op != 14 {
        return Err(format!("expected t12 op=14, got {op}"));
    }
    let cpl_len = read_u32_le(raw, 12) as usize;
    let end = 16usize
        .checked_add(cpl_len)
        .ok_or_else(|| "t12 cpl_len overflow".to_string())?;
    if end > raw.len() {
        return Err(format!(
            "t12 cpl_len {cpl_len} exceeds dump len {}",
            raw.len()
        ));
    }
    Ok(&raw[16..end])
}

#[cfg(test)]
pub(crate) fn remap_cpl_function_refs(
    cpl: &[u8],
    remap: &HashMap<u32, u32>,
) -> Result<Vec<u8>, String> {
    let Some(&count) = cpl.first() else {
        return Err("empty cpl".to_string());
    };
    let mut out = cpl.to_vec();
    let mut pos = 1usize;
    for _ in 0..usize::from(count) {
        if pos + 2 > out.len() {
            return Err("truncated cpl entry header".to_string());
        }
        let tag = out[pos];
        let len = usize::from(out[pos + 1]);
        pos += 2;
        if pos + len > out.len() {
            return Err("truncated cpl entry value".to_string());
        }
        if tag == 1 || tag == 2 {
            if len != 4 {
                return Err(format!("tag {tag} expected 4-byte ref, got {len}"));
            }
            let old_ref = read_u32_le(&out, pos);
            if old_ref != 0 {
                let &new_ref = remap.get(&old_ref).ok_or_else(|| {
                    format!("missing host function mapping for client ref {old_ref}")
                })?;
                out[pos..pos + 4].copy_from_slice(&new_ref.to_le_bytes());
            }
        }
        pos += len;
    }
    Ok(out)
}

#[cfg(test)]
pub(crate) fn build_test_render_pass_clear_cmd(
    tex_ref: u32,
    width: u64,
    height: u64,
    clear_rgba: [f64; 4],
) -> Vec<u8> {
    let mut cmd = vec![0u8; 592];
    cmd[0..4].copy_from_slice(&26u32.to_le_bytes());
    cmd[4..8].copy_from_slice(&592u32.to_le_bytes());
    let c0 = 8 + 0x4c;
    cmd[c0..c0 + 4].copy_from_slice(&tex_ref.to_le_bytes());
    cmd[c0 + 0x14..c0 + 0x16].copy_from_slice(&2u16.to_le_bytes()); // Clear
    cmd[c0 + 0x16..c0 + 0x18].copy_from_slice(&1u16.to_le_bytes()); // Store
    for (i, v) in clear_rgba.iter().enumerate() {
        let off = c0 + 0x1c + i * 8;
        cmd[off..off + 8].copy_from_slice(&v.to_le_bytes());
    }
    cmd[8 + 0x238..8 + 0x240].copy_from_slice(&width.to_le_bytes());
    cmd[8 + 0x240..8 + 0x248].copy_from_slice(&height.to_le_bytes());
    cmd
}

#[cfg(test)]
pub(crate) fn build_test_blit_copy_tex_to_buf_cmd(
    src_tex_ref: u32,
    dst_buf_ref: u32,
    size: [u64; 3],
    dst_off: u64,
    dst_bpr: u64,
    dst_bpi: u64,
) -> Vec<u8> {
    let mut cmd = vec![0u8; 96];
    cmd[0..4].copy_from_slice(&302u32.to_le_bytes());
    cmd[4..8].copy_from_slice(&96u32.to_le_bytes());
    let p = 8;
    cmd[p..p + 4].copy_from_slice(&src_tex_ref.to_le_bytes());
    cmd[p + 4..p + 8].copy_from_slice(&dst_buf_ref.to_le_bytes());
    for (i, v) in size.iter().enumerate() {
        let off = p + 32 + i * 8;
        cmd[off..off + 8].copy_from_slice(&v.to_le_bytes());
    }
    cmd[p + 56..p + 64].copy_from_slice(&dst_off.to_le_bytes());
    cmd[p + 64..p + 72].copy_from_slice(&dst_bpr.to_le_bytes());
    cmd[p + 72..p + 80].copy_from_slice(&dst_bpi.to_le_bytes());
    cmd
}

#[cfg(test)]
pub(crate) fn build_test_segment_block(
    encoder_type: u8,
    is_continuation: u8,
    keep_open: u8,
    cmds: &[u8],
) -> Vec<u8> {
    let used_bytes = (8 + cmds.len()) as u32;
    let mut seg = Vec::with_capacity(used_bytes as usize);
    seg.extend_from_slice(&used_bytes.to_le_bytes());
    seg.push(encoder_type);
    seg.push(is_continuation);
    seg.push(keep_open);
    seg.push(0);
    seg.extend_from_slice(cmds);
    seg
}

#[cfg(test)]
pub(crate) fn pack_test_segments(segments: &[Vec<u8>]) -> Vec<u8> {
    let mut out = Vec::new();
    for seg in segments {
        out.extend_from_slice(&(seg.len() as u32).to_le_bytes());
        out.extend_from_slice(seg);
    }
    out
}

#[cfg(test)]
pub(crate) fn remap_t6_segment_refs(
    seg: &[u8],
    remap: &HashMap<u32, u32>,
) -> Result<Vec<u8>, String> {
    let mut out = seg.to_vec();
    let map_ref = |buf: &mut [u8], off: usize| -> Result<(), String> {
        let old = read_u32_le(buf, off);
        if old != 0 {
            let new = remap
                .get(&old)
                .copied()
                .ok_or_else(|| format!("missing remap for client ref {old}"))?;
            buf[off..off + 4].copy_from_slice(&new.to_le_bytes());
        }
        Ok(())
    };

    let mut off = 0usize;
    while off + 8 <= out.len() {
        let used_bytes = read_u32_le(&out, off) as usize;
        let encoder_type = out[off + 4];
        if used_bytes < 8 || off + used_bytes > out.len() {
            return Err(format!("invalid block used_bytes {used_bytes} at {off}"));
        }
        if encoder_type == 0 {
            let mut boff = off + 8;
            let block_end = off + used_bytes;
            while boff + 8 <= block_end {
                let cid = read_u32_le(&out, boff);
                let csz = read_u32_le(&out, boff + 4) as usize;
                if csz < 8 || boff + csz > block_end {
                    return Err(format!("invalid cmd {cid} size {csz}"));
                }
                let pay_off = boff + 8;
                match cid {
                    26 => {
                        map_ref(&mut out, pay_off)?;
                        map_ref(&mut out, pay_off + 4)?;
                        map_ref(&mut out, pay_off + 0x28)?;
                        map_ref(&mut out, pay_off + 0x2c)?;
                        for c in 0..8 {
                            map_ref(&mut out, pay_off + 0x4c + c * 60)?;
                            map_ref(&mut out, pay_off + 0x4c + c * 60 + 4)?;
                        }
                        map_ref(&mut out, pay_off + 0x22c)?;
                    }
                    6..=11 | 28 | 29 => map_ref(&mut out, pay_off + 4)?,
                    104 | 116 => map_ref(&mut out, pay_off)?,
                    110 | 125 => {
                        let len = read_u32_le(&out, pay_off + 4) as usize;
                        for i in 0..len {
                            map_ref(&mut out, pay_off + 8 + i * 12)?;
                        }
                    }
                    112 | 114 | 127 | 129 => {
                        let len = read_u32_le(&out, pay_off + 4) as usize;
                        for i in 0..len {
                            map_ref(&mut out, pay_off + 8 + i * 4)?;
                        }
                    }
                    _ => {}
                }
                boff += csz;
            }
        }
        off += used_bytes;
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::protocol::create_memfd_with_bytes;
    use metal2vulkan::metal::{
        BlendFactor, BlendOperation, ColorWriteMask, PrimitiveTopologyClass,
        TessellationControlPointIndexType, TessellationFactorFormat,
        TessellationFactorStepFunction, TessellationPartitionMode, Winding,
    };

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

    fn make_raw_texture_desc_ex(
        tex_type: u32,
        usage: u32,
        pixel_format: u32,
        width: u32,
        height: u32,
        depth: u32,
        mipmap_levels: u16,
        array_length: u16,
        storage_mode: u16,
    ) -> [u8; 32] {
        let mut raw = [0u8; 32];
        let packed = (tex_type & 0xf) | ((usage & 0xff) << 8) | ((pixel_format & 0xffff) << 16);
        raw[0..4].copy_from_slice(&packed.to_le_bytes());
        raw[4..8].copy_from_slice(&width.to_le_bytes());
        raw[8..12].copy_from_slice(&height.to_le_bytes());
        raw[12..16].copy_from_slice(&depth.to_le_bytes());
        raw[16..18].copy_from_slice(&mipmap_levels.to_le_bytes());
        raw[18..20].copy_from_slice(&1u16.to_le_bytes());
        raw[20..22].copy_from_slice(&array_length.to_le_bytes());
        raw[22..24].copy_from_slice(&((storage_mode & 0xf) << 4).to_le_bytes());
        raw
    }

    fn make_raw_texture_desc(
        tex_type: u32,
        usage: u32,
        pixel_format: u32,
        width: u32,
        height: u32,
        depth: u32,
        storage_mode: u16,
    ) -> [u8; 32] {
        make_raw_texture_desc_ex(
            tex_type,
            usage,
            pixel_format,
            width,
            height,
            depth,
            1,
            1,
            storage_mode,
        )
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
                .new_texture(pref, raw, false)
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
            .new_texture(pref, &CAPTURED_TEXTURES[0].1, false)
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
            .new_texture(pref2, &CAPTURED_TEXTURES[0].1, false)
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
            .new_texture(pref, &depth_raw, false)
            .expect("depth-only texture fallback");
        assert_eq!(depth_desc.pixel_format, PixelFormat::Depth32Float);
        assert_eq!(depth_desc.storage_mode, StorageMode::Private);
        assert_eq!(depth_idx, None);

        // The unused index (1) must have been returned to texture_indices.
        let (_, _, color_idx) = host
            .new_texture(pref, &CAPTURED_TEXTURES[1].1, false)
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
        let (tex_ref, _, _) = host.new_texture(pref, &tex_raw, false).expect("4x4 BGRA8Unorm");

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
        let (vol_ref, _, _) = host.new_texture(pref, &vol_raw, false).expect("3D volume");
        let vol_pixels: Vec<u8> = (0..32u8).map(|i| i.wrapping_mul(11).wrapping_add(1)).collect();
        let vol_rep =
            build_texture_region_cmd(2, vol_ref, [0, 0, 0], [2, 2, 2], 0, 0, 8, 16, &vol_pixels);
        host.replace_region(pref, &vol_rep).expect("replace 3D");
        let vol_get = build_texture_region_cmd(5, vol_ref, [0, 0, 0], [2, 2, 2], 0, 0, 8, 16, &[]);
        let (_, vol_back) = host.get_bytes(pref, &vol_get, 4096).expect("get 3D");
        assert_eq!(vol_back, vol_pixels);

        // Private texture refuses get_bytes
        let priv_raw = make_raw_texture_desc(2, 0x01, 80, 4, 4, 1, 2);
        let (priv_ref, _, _) = host.new_texture(pref, &priv_raw, false).expect("private texture");
        let priv_get = build_texture_region_cmd(5, priv_ref, [0, 0, 0], [4, 4, 1], 0, 0, 16, 0, &[]);
        assert!(host.get_bytes(pref, &priv_get, 4096).is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[derive(Default)]
    struct TestCplBuilder {
        entries: Vec<(u8, Vec<u8>)>,
        relocs: Vec<(usize, Vec<u8>)>,
    }

    impl TestCplBuilder {
        fn push(&mut self, tag: u8, bytes: &[u8]) {
            self.entries.push((tag, bytes.to_vec()));
        }

        fn push_object(&mut self, tag: u8, blob: Vec<u8>) {
            let idx = self.entries.len();
            self.entries.push((tag, vec![0u8; 4]));
            self.relocs.push((idx, blob));
        }

        fn build(self) -> Vec<u8> {
            let mut offsets = vec![0usize; self.entries.len()];
            let mut out = Vec::new();
            out.push(self.entries.len() as u8);
            for (i, (tag, val)) in self.entries.iter().enumerate() {
                out.push(*tag);
                out.push(val.len() as u8);
                offsets[i] = out.len();
                out.extend_from_slice(val);
            }
            for (entry_idx, blob) in self.relocs {
                let blob_off = out.len() as u32;
                let off_pos = offsets[entry_idx];
                out[off_pos..off_pos + 4].copy_from_slice(&blob_off.to_le_bytes());
                out.extend_from_slice(&blob);
            }
            out
        }
    }

    fn build_test_object_list(entries: &[Option<&[u8]>]) -> Vec<u8> {
        let header_bytes = (entries.len() + 1) * 4;
        let mut out = vec![0u8; header_bytes];
        out[0..4].copy_from_slice(&(entries.len() as u32).to_le_bytes());
        for (i, entry) in entries.iter().enumerate() {
            if let Some(bytes) = entry {
                let off = out.len() as u32;
                out[4 + i * 4..8 + i * 4].copy_from_slice(&off.to_le_bytes());
                out.extend_from_slice(bytes);
            }
        }
        out
    }

    fn make_hosted_stub_function(name: &str, stage_code: u8) -> HostedFunction {
        let mtlb = build_test_metallib(&[(name, stage_code)]);
        let lib = Library::parse(&mtlb).expect("Library::parse");
        let info = lib.functions().next().expect("single function info");
        let stage = info.stage;
        let fn_name = info.name.to_string();
        let function = lib.function(&fn_name).expect("Library::function");
        HostedFunction {
            function,
            name: fn_name,
            stage,
        }
    }

    #[test]
    fn decode_render_pipeline_full_synthesized_tags_and_errors() {
        let mut functions = HashMap::new();
        functions.insert(10, make_hosted_stub_function("vs_main", 0));
        functions.insert(20, make_hosted_stub_function("fs_main", 1));
        functions.insert(30, make_hosted_stub_function("cs_main", 2));

        // Build nested vertexDescriptor (offsets inside are relative to vd_blob itself).
        let attr0 = {
            let mut b = TestCplBuilder::default();
            b.push(0, &0u32.to_le_bytes());
            b.push(1, &VertexFormat::Float3.as_raw().to_le_bytes());
            b.push(2, &4u32.to_le_bytes());
            b.push(3, &30u32.to_le_bytes());
            b.build()
        };
        let attr1_invalid = {
            let mut b = TestCplBuilder::default();
            b.push(0, &1u32.to_le_bytes());
            b.push(1, &VertexFormat::Invalid.as_raw().to_le_bytes());
            b.push(2, &16u32.to_le_bytes());
            b.push(3, &30u32.to_le_bytes());
            b.build()
        };
        let layout0 = {
            let mut b = TestCplBuilder::default();
            b.push(0, &30u32.to_le_bytes());
            b.push(1, &VertexStepFunction::PerInstance.as_raw().to_le_bytes());
            b.push(2, &4u32.to_le_bytes());
            b.push(3, &32u64.to_le_bytes());
            b.build()
        };
        let layout1_dynamic = {
            let mut b = TestCplBuilder::default();
            b.push(0, &29u32.to_le_bytes());
            b.push(3, &u64::from(u32::MAX).to_le_bytes());
            b.build()
        };
        let attrs_list = build_test_object_list(&[None, Some(&attr0), Some(&attr1_invalid)]);
        let layouts_list = build_test_object_list(&[Some(&layout0), Some(&layout1_dynamic)]);
        let vd_blob = {
            let mut b = TestCplBuilder::default();
            b.push_object(0, attrs_list);
            b.push_object(1, layouts_list);
            b.build()
        };

        // Color attachments with deliberately shuffled tag order + an Invalid slot.
        let ca0 = {
            let mut b = TestCplBuilder::default();
            b.push(
                9,
                &(ColorWriteMask::RED | ColorWriteMask::ALPHA)
                    .as_raw()
                    .to_le_bytes(),
            );
            b.push(1, &PixelFormat::BGRA8Unorm.as_raw().to_le_bytes());
            b.push(2, &[1]);
            b.push(3, &BlendFactor::SourceAlpha.as_raw().to_le_bytes());
            b.push(4, &BlendFactor::OneMinusSourceAlpha.as_raw().to_le_bytes());
            b.push(5, &BlendOperation::Subtract.as_raw().to_le_bytes());
            b.push(6, &BlendFactor::One.as_raw().to_le_bytes());
            b.push(7, &BlendFactor::Zero.as_raw().to_le_bytes());
            b.push(8, &BlendOperation::Max.as_raw().to_le_bytes());
            b.push(0, &0u32.to_le_bytes());
            b.build()
        };
        let ca2_invalid = {
            let mut b = TestCplBuilder::default();
            b.push(0, &2u32.to_le_bytes());
            b.push(1, &PixelFormat::Invalid.as_raw().to_le_bytes());
            b.build()
        };
        let ca_list = build_test_object_list(&[Some(&ca0), None, Some(&ca2_invalid)]);

        let vb0 = {
            let mut b = TestCplBuilder::default();
            b.push(0, &0u32.to_le_bytes());
            b.push(1, &Mutability::Immutable.as_raw().to_le_bytes());
            b.build()
        };
        let fb1 = {
            let mut b = TestCplBuilder::default();
            b.push(0, &1u32.to_le_bytes());
            b.push(1, &Mutability::Mutable.as_raw().to_le_bytes());
            b.build()
        };

        let mut root = TestCplBuilder::default();
        // Exercise sampleCount before vertexFunction to confirm order independence.
        root.push(4, &4u32.to_le_bytes());
        root.push_object(0, b"synthetic_pipeline\0".to_vec());
        root.push(1, &10u32.to_le_bytes());
        root.push(2, &20u32.to_le_bytes());
        root.push_object(3, vd_blob);
        root.push(5, &[1]);
        root.push(6, &[1]);
        root.push(7, &[0]);
        root.push_object(8, ca_list);
        root.push(9, &PixelFormat::Depth32Float.as_raw().to_le_bytes());
        root.push(10, &PixelFormat::Stencil8.as_raw().to_le_bytes());
        root.push(11, &PrimitiveTopologyClass::Triangle.as_raw().to_le_bytes());
        root.push(12, &TessellationPartitionMode::FractionalEven.as_raw().to_le_bytes());
        root.push(13, &32u32.to_le_bytes());
        root.push(14, &[1]);
        root.push(15, &TessellationFactorFormat::Half.as_raw().to_le_bytes());
        root.push(
            16,
            &TessellationControlPointIndexType::UInt32
                .as_raw()
                .to_le_bytes(),
        );
        root.push(
            17,
            &TessellationFactorStepFunction::PerPatch
                .as_raw()
                .to_le_bytes(),
        );
        root.push(18, &Winding::CounterClockwise.as_raw().to_le_bytes());
        // Ignored tags must not fail decoding.
        root.push(19, &[1, 2, 3, 4]);
        root.push(20, &[0]);
        root.push_object(21, build_test_object_list(&[Some(&vb0)]));
        root.push_object(22, build_test_object_list(&[Some(&fb1)]));
        root.push(23, &[9]);
        root.push(24, &2u64.to_le_bytes());
        root.push(25, &[1]);
        root.push(26, &2u32.to_le_bytes());
        root.push(27, &0.5f32.to_le_bytes());
        root.push(28, &0x00ff_55aa_u64.to_le_bytes());
        root.push(29, &[7]);
        root.push(30, &2u64.to_le_bytes());
        root.push(31, &[0]);
        root.push(44, &[0]);
        // PrivateRenderState SPI tags 45..=58
        root.push(45, &[1]);
        root.push(46, &3u64.to_le_bytes());
        root.push(47, &[1]);
        root.push(48, &[0x3c]);
        root.push(49, &[1]);
        root.push(50, &[1]);
        root.push(51, &[1]);
        root.push(52, &[1]);
        root.push(53, &0x11u32.to_le_bytes());
        root.push(54, &0x22u32.to_le_bytes());
        root.push(55, &5u64.to_le_bytes());
        root.push(56, &[1]);
        root.push(57, &[1]);
        root.push(58, &77u32.to_le_bytes());

        let raw_cpl = root.build();
        let (desc, label) =
            decode_render_pipeline_descriptor(&raw_cpl, &functions).expect("decode synthetic CPL");

        assert_eq!(label, "synthetic_pipeline");
        assert!(desc.fragment.is_some());
        assert_eq!(desc.raster_sample_count, 4);
        assert!(desc.alpha_to_coverage);
        assert!(desc.alpha_to_one);
        assert!(!desc.rasterization_enabled);
        assert_eq!(desc.depth_format, Some(PixelFormat::Depth32Float));
        assert_eq!(desc.stencil_format, Some(PixelFormat::Stencil8));
        assert_eq!(
            desc.input_primitive_topology,
            PrimitiveTopologyClass::Triangle
        );
        assert!(desc.support_indirect_command_buffers);
        assert_eq!(desc.max_vertex_amplification_count, 2);
        assert_eq!(
            desc.texture_write_rounding_mode,
            TextureWriteRoundingMode::NearestEven
        );

        let vd = desc.vertex_descriptor.as_ref().expect("vertex_descriptor");
        assert_eq!(vd.attributes.len(), 1);
        let a0 = &vd.attributes[&0];
        assert_eq!(a0.format, VertexFormat::Float3);
        assert_eq!(a0.offset, 4);
        assert_eq!(a0.buffer_index, 30);
        assert_eq!(vd.layouts.len(), 2);
        assert_eq!(vd.layouts[&30].stride, Some(32));
        assert_eq!(
            vd.layouts[&30].step_function,
            VertexStepFunction::PerInstance
        );
        assert_eq!(vd.layouts[&30].step_rate, 4);
        assert_eq!(vd.layouts[&29].stride, None);

        let ca0_dec = desc.color_attachments[0]
            .as_ref()
            .expect("color_attachments[0]");
        assert_eq!(ca0_dec.pixel_format, PixelFormat::BGRA8Unorm);
        assert!(ca0_dec.blending_enabled);
        assert_eq!(ca0_dec.source_rgb_blend_factor, BlendFactor::SourceAlpha);
        assert_eq!(
            ca0_dec.destination_rgb_blend_factor,
            BlendFactor::OneMinusSourceAlpha
        );
        assert_eq!(ca0_dec.rgb_blend_operation, BlendOperation::Subtract);
        assert_eq!(ca0_dec.source_alpha_blend_factor, BlendFactor::One);
        assert_eq!(ca0_dec.destination_alpha_blend_factor, BlendFactor::Zero);
        assert_eq!(ca0_dec.alpha_blend_operation, BlendOperation::Max);
        assert_eq!(
            ca0_dec.write_mask,
            ColorWriteMask::RED | ColorWriteMask::ALPHA
        );
        assert!(desc.color_attachments[1].is_none());
        assert!(desc.color_attachments[2].is_none());

        let tess = desc.tessellation.as_ref().expect("tessellation");
        assert_eq!(tess.partition_mode, TessellationPartitionMode::FractionalEven);
        assert_eq!(tess.max_tessellation_factor, 32);
        assert!(tess.factor_scale_enabled);
        assert_eq!(tess.factor_format, TessellationFactorFormat::Half);
        assert_eq!(
            tess.control_point_index_type,
            TessellationControlPointIndexType::UInt32
        );
        assert_eq!(
            tess.factor_step_function,
            TessellationFactorStepFunction::PerPatch
        );
        assert_eq!(tess.output_winding_order, Winding::CounterClockwise);

        assert_eq!(desc.vertex_buffers.get(&0), Some(&Mutability::Immutable));
        assert_eq!(desc.fragment_buffers.get(&1), Some(&Mutability::Mutable));

        assert_eq!(desc.private.vertex_amplification_mode, 2);
        assert!((desc.private.sample_coverage - 0.5).abs() < 1e-6);
        assert_eq!(desc.private.sample_mask, 0x00ff_55aa);
        assert!(desc.private.alpha_test_enabled);
        assert_eq!(desc.private.alpha_test_function, 3);
        assert!(desc.private.logic_operation_enabled);
        assert_eq!(desc.private.clip_distance_enable_mask, 0x3c);
        assert!(desc.private.point_smooth_enabled);
        assert!(desc.private.point_coord_lower_left);
        assert!(desc.private.point_size_output_vs);
        assert!(desc.private.two_side_enabled);
        assert_eq!(desc.private.vertex_depth_compare_clamp_mask, 0x11);
        assert_eq!(desc.private.fragment_depth_compare_clamp_mask, 0x22);
        assert_eq!(desc.private.logic_operation, 5);
        assert!(desc.private.depth_stencil_write_disabled);
        assert!(desc.private.needs_custom_border_color_samplers);
        assert_eq!(desc.private.explicit_visibility_group_id, 77);

        // Null fragmentFunction (fn_ref=0) yields desc.fragment == None.
        let vert_only = {
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push(2, &0u32.to_le_bytes());
            b.build()
        };
        let (vo_desc, vo_label) =
            decode_render_pipeline_descriptor(&vert_only, &functions).expect("vert-only CPL");
        assert!(vo_desc.fragment.is_none());
        assert!(vo_label.is_empty());

        // Malformed / invalid error paths:
        assert!(decode_render_pipeline_descriptor(&[], &functions).is_err());
        assert!(decode_render_pipeline_descriptor(&[2, 1, 4], &functions).is_err());
        assert!(decode_render_pipeline_descriptor(&[0], &functions).is_err());
        // vertexFunction == 0
        assert!(decode_render_pipeline_descriptor(&[1, 1, 4, 0, 0, 0, 0], &functions).is_err());
        // Unknown vertexFunction ref
        assert!(decode_render_pipeline_descriptor(&[1, 1, 4, 99, 0, 0, 0], &functions).is_err());
        // Wrong stage for vertexFunction (fragment=20)
        assert!(decode_render_pipeline_descriptor(&[1, 1, 4, 20, 0, 0, 0], &functions).is_err());
        // Wrong stage for fragmentFunction (vertex=10)
        let bad_frag = {
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push(2, &10u32.to_le_bytes());
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&bad_frag, &functions).is_err());
        // Bad label offset and unterminated label string
        let bad_off = {
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push(0, &9999u32.to_le_bytes());
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&bad_off, &functions).is_err());
        let no_nul = {
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push_object(0, b"abc".to_vec());
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&no_nul, &functions).is_err());
        // Out-of-range colorAttachment index (8)
        let bad_ca_idx = {
            let ca8 = {
                let mut b = TestCplBuilder::default();
                b.push(0, &8u32.to_le_bytes());
                b.build()
            };
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push_object(8, build_test_object_list(&[Some(&ca8)]));
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&bad_ca_idx, &functions).is_err());
        // clipDistanceEnableMask > u8::MAX
        let bad_clip = {
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push(48, &0x100u32.to_le_bytes());
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&bad_clip, &functions).is_err());
        // Self-pointing object list offset inside header table
        let bad_obj_list = {
            let mut list = vec![0u8; 8];
            list[0..4].copy_from_slice(&1u32.to_le_bytes());
            list[4..8].copy_from_slice(&4u32.to_le_bytes());
            let mut b = TestCplBuilder::default();
            b.push(1, &10u32.to_le_bytes());
            b.push_object(8, list);
            b.build()
        };
        assert!(decode_render_pipeline_descriptor(&bad_obj_list, &functions).is_err());
        // Oversized scalar (> 4 bytes for u32 tag)
        let bad_scalar = [1, 4, 5, 1, 2, 3, 4, 5];
        assert!(decode_render_pipeline_descriptor(&bad_scalar, &functions).is_err());
    }

    #[test]
    fn live_lavapipe_captured_step3b_render_pipelines() {
        let dumps_dir = captured_step3b_dumps_dir();
        assert!(
            dumps_dir.is_dir(),
            "missing captured Step 3b evidence dumps at {}",
            dumps_dir.display()
        );

        enum CapturedEvent {
            NewFn { seq: u32, client_ref: u32 },
            NewPipeline { seq: u32, expected_label: &'static str },
            DeleteFn { seq: u32 },
        }

        const TRACE: &[CapturedEvent] = &[
            CapturedEvent::NewFn { seq: 11, client_ref: 8 },
            CapturedEvent::NewFn { seq: 12, client_ref: 9 },
            CapturedEvent::NewPipeline { seq: 13, expected_label: "plane_color" },
            CapturedEvent::DeleteFn { seq: 14 },
            CapturedEvent::NewFn { seq: 18, client_ref: 13 },
            CapturedEvent::NewPipeline { seq: 19, expected_label: "plane_color" },
            CapturedEvent::DeleteFn { seq: 20 },
            CapturedEvent::NewFn { seq: 25, client_ref: 17 },
            CapturedEvent::NewPipeline { seq: 26, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 27 },
            CapturedEvent::NewFn { seq: 28, client_ref: 18 },
            CapturedEvent::NewPipeline { seq: 29, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 30 },
            CapturedEvent::NewFn { seq: 31, client_ref: 19 },
            CapturedEvent::NewPipeline { seq: 32, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 33 },
            CapturedEvent::NewFn { seq: 34, client_ref: 20 },
            CapturedEvent::NewPipeline { seq: 35, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 36 },
            CapturedEvent::NewFn { seq: 37, client_ref: 21 },
            CapturedEvent::NewPipeline { seq: 38, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 39 },
            CapturedEvent::NewFn { seq: 40, client_ref: 22 },
            CapturedEvent::NewPipeline { seq: 41, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 42 },
            CapturedEvent::NewFn { seq: 43, client_ref: 23 },
            CapturedEvent::NewPipeline { seq: 44, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 45 },
            CapturedEvent::NewFn { seq: 46, client_ref: 24 },
            CapturedEvent::NewPipeline { seq: 47, expected_label: "filter_blur" },
            CapturedEvent::DeleteFn { seq: 48 },
            CapturedEvent::NewFn { seq: 49, client_ref: 25 },
            CapturedEvent::NewPipeline { seq: 50, expected_label: "filter_blur" },
            CapturedEvent::DeleteFn { seq: 51 },
            CapturedEvent::NewFn { seq: 52, client_ref: 26 },
            CapturedEvent::NewPipeline { seq: 53, expected_label: "filter_blur" },
            CapturedEvent::DeleteFn { seq: 54 },
            CapturedEvent::NewFn { seq: 55, client_ref: 27 },
            CapturedEvent::NewPipeline { seq: 56, expected_label: "filter_blur" },
            CapturedEvent::DeleteFn { seq: 57 },
            CapturedEvent::NewFn { seq: 58, client_ref: 28 },
            CapturedEvent::NewPipeline { seq: 59, expected_label: "filter_distance" },
            CapturedEvent::DeleteFn { seq: 60 },
            CapturedEvent::NewFn { seq: 64, client_ref: 32 },
            CapturedEvent::NewFn { seq: 65, client_ref: 33 },
            CapturedEvent::NewPipeline { seq: 66, expected_label: "primitive_image" },
            CapturedEvent::DeleteFn { seq: 67 },
            CapturedEvent::DeleteFn { seq: 68 },
        ];

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        // Unknown process / bad ref / wrong stage rejections before replay
        assert!(host.new_render_pipeline(999_999, &[0]).is_err());
        assert!(host.new_render_pipeline(pref, &[]).is_err());
        assert_eq!(host.delete_object(pref, 1007, 4242), Ok(false));

        let mut fn_remap: HashMap<u32, u32> = HashMap::new();
        let mut created_pipelines: Vec<(u32, String)> = Vec::new();
        let mut fn_count = 0usize;
        let mut del_count = 0usize;

        for ev in TRACE {
            match ev {
                CapturedEvent::NewFn { seq, client_ref } => {
                    let path = dumps_dir.join(format!("msg-{seq:06}-t15-functionIR.bin"));
                    let ir = std::fs::read(&path)
                        .unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
                    let (host_ref, name, stage) = host
                        .new_function(pref, &ir)
                        .unwrap_or_else(|e| panic!("new_function seq {seq}: {e}"));
                    eprintln!(
                        "captured fn seq={seq:02} client_ref={client_ref} host_ref={host_ref} name={name} stage={stage:?}"
                    );
                    fn_remap.insert(*client_ref, host_ref);
                    fn_count += 1;
                }
                CapturedEvent::NewPipeline {
                    seq,
                    expected_label,
                } => {
                    let path = dumps_dir.join(format!("msg-{seq:06}-t12-command.bin"));
                    let raw = std::fs::read(&path)
                        .unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
                    let raw_cpl = extract_cpl_from_t12(&raw)
                        .unwrap_or_else(|e| panic!("extract seq {seq}: {e}"));
                    let remapped = remap_cpl_function_refs(raw_cpl, &fn_remap)
                        .unwrap_or_else(|e| panic!("remap seq {seq}: {e}"));
                    let (pipe_ref, label) = host
                        .new_render_pipeline(pref, &remapped)
                        .unwrap_or_else(|e| {
                            panic!("new_render_pipeline seq {seq} ({expected_label}): {e}")
                        });
                    assert_eq!(label, *expected_label, "seq {seq} label mismatch");
                    let constexpr_cnt =
                        host.processes[&pref].render_pipelines[&pipe_ref]
                            .constexpr_sampler_indices
                            .len();
                    eprintln!(
                        "captured pipeline seq={seq:02} pipe_ref={pipe_ref} label={label} constexpr_samplers={constexpr_cnt}"
                    );
                    created_pipelines.push((pipe_ref, label));
                }
                CapturedEvent::DeleteFn { seq } => {
                    let path = dumps_dir.join(format!("msg-{seq:06}-t14-command.bin"));
                    let raw = std::fs::read(&path)
                        .unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
                    assert!(raw.len() >= 12, "short t14 dump seq {seq}");
                    assert_eq!(read_u32_le(&raw, 0), 1005, "expected op=1005 in seq {seq}");
                    let client_ref = read_u32_le(&raw, 8);
                    let host_ref = fn_remap
                        .remove(&client_ref)
                        .unwrap_or_else(|| panic!("missing fn client_ref {client_ref} at seq {seq}"));
                    assert_eq!(
                        host.delete_object(pref, 1005, u64::from(host_ref)),
                        Ok(true),
                        "delete fn seq {seq}"
                    );
                    del_count += 1;
                }
            }
        }

        assert_eq!(fn_count, 17);
        assert_eq!(del_count, 16);
        assert_eq!(created_pipelines.len(), 15);
        // Client function ref 9 (plane__vertex) stays alive across all 15 pipelines in capture.
        assert_eq!(host.processes[&pref].functions.len(), 1);

        // Delete 13 of 15 pipelines via 1007, checking constexpr sampler index return & double-delete.
        for &(pipe_ref, _) in &created_pipelines[..13] {
            let cidx = host.processes[&pref].render_pipelines[&pipe_ref]
                .constexpr_sampler_indices
                .clone();
            assert_eq!(host.delete_object(pref, 1007, u64::from(pipe_ref)), Ok(true));
            assert_eq!(
                host.delete_object(pref, 1007, u64::from(pipe_ref)),
                Ok(false)
            );
            for idx in cidx {
                assert!(
                    host.sampler_indices.free.contains(&idx),
                    "constexpr sampler idx {idx} was not returned on delete_object(1007)"
                );
            }
        }
        assert_eq!(host.processes[&pref].render_pipelines.len(), 2);

        // Verify DeviceSamplers exhaustion during a 2-sampler pipeline rolls back cleanly with no leaked index.
        let mut drained = Vec::new();
        while let Ok(idx) = host.sampler_indices.alloc() {
            drained.push(idx);
        }
        let one_left = drained.pop().expect("sampler pool has >= 1 index");
        host.sampler_indices.release(one_left);
        let ir25 = std::fs::read(dumps_dir.join("msg-000025-t15-functionIR.bin"))
            .expect("read msg-000025-t15");
        let (fn25_host, _, _) = host.new_function(pref, &ir25).expect("reload fn25");
        fn_remap.insert(17, fn25_host);
        let raw26 = std::fs::read(dumps_dir.join("msg-000026-t12-command.bin"))
            .expect("read msg-000026-t12");
        let cpl26 = remap_cpl_function_refs(extract_cpl_from_t12(&raw26).unwrap(), &fn_remap)
            .expect("remap seq 26");
        let exhaust_err = host
            .new_render_pipeline(pref, &cpl26)
            .expect_err("2-sampler pipeline must fail with 1 sampler slot left");
        assert!(
            exhaust_err.contains("3999"),
            "unexpected Limit::DeviceSamplers error: {exhaust_err}"
        );
        assert_eq!(host.processes[&pref].render_pipelines.len(), 2);
        let reclaimed_one = host
            .sampler_indices
            .alloc()
            .expect("partial sampler allocation must roll back on Limit::DeviceSamplers");
        assert_eq!(reclaimed_one, one_left);
        host.sampler_indices.release(reclaimed_one);
        for idx in drained {
            host.sampler_indices.release(idx);
        }
        assert_eq!(host.delete_object(pref, 1005, u64::from(fn25_host)), Ok(true));

        // Collect remaining constexpr indices from last 2 pipelines to confirm release_process frees them.
        let tail_cidx: Vec<u32> = created_pipelines[13..]
            .iter()
            .flat_map(|&(r, _)| {
                host.processes[&pref].render_pipelines[&r]
                    .constexpr_sampler_indices
                    .iter()
                    .copied()
            })
            .collect();
        assert!(host.release_process(pref));
        for idx in tail_cidx {
            assert!(
                host.sampler_indices.free.contains(&idx),
                "constexpr sampler idx {idx} was not returned on release_process"
            );
        }
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_texture_view_and_sync_buffer() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        // 1. R8Unorm 192x192 usage=0x17 -> A8Unorm(1) texture view + delete + index reuse
        let r8_raw = make_raw_texture_desc(2, 0x17, 10, 192, 192, 1, 0);
        let (base_ref, _, base_idx) = host.new_texture(pref, &r8_raw, false).expect("base R8Unorm");
        assert_eq!(base_idx, Some(1));

        let (view_ref, view_idx, view_pf) = host
            .new_texture_view(pref, base_ref, 1)
            .expect("new_texture_view A8Unorm");
        assert_ne!(view_ref, base_ref);
        assert_eq!(view_idx, Some(2));
        assert_eq!(view_pf, PixelFormat::A8Unorm);

        // Error paths for new_texture_view
        assert!(host.new_texture_view(999_999, base_ref, 1).is_err());
        assert!(host.new_texture_view(pref, 999_999, 1).is_err());
        assert!(host.new_texture_view(pref, base_ref, 0xdead).is_err());

        // Delete base first -> view remains usable and base's index (1) is reclaimed
        assert_eq!(host.delete_object(pref, 1001, u64::from(base_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1001, u64::from(base_ref)), Ok(false));
        let get_view_cmd =
            build_texture_region_cmd(5, view_ref, [0, 0, 0], [4, 4, 1], 0, 0, 4, 0, &[]);
        let (_, view_bytes) = host
            .get_bytes(pref, &get_view_cmd, 64)
            .expect("get_bytes on view after base deleted");
        assert_eq!(view_bytes, vec![0u8; 16]);

        // Delete view -> index 2 is reclaimed too
        assert_eq!(host.delete_object(pref, 1001, u64::from(view_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1001, u64::from(view_ref)), Ok(false));
        let (_, _, reused1) = host.new_texture(pref, &r8_raw, false).expect("reuse idx 1");
        let (_, _, reused2) = host.new_texture(pref, &r8_raw, false).expect("reuse idx 2");
        assert_eq!(reused1, Some(1));
        assert_eq!(reused2, Some(2));

        // Depth-only texture and view allocate no texture index
        let depth_raw = make_raw_texture_desc(2, 0x04, 252, 16, 16, 1, 2);
        let (depth_ref, _, depth_idx) = host.new_texture(pref, &depth_raw, false).expect("depth texture");
        assert_eq!(depth_idx, None);
        let (depth_view_ref, depth_view_idx, depth_view_pf) = host
            .new_texture_view(pref, depth_ref, 252)
            .expect("depth view");
        assert_eq!(depth_view_idx, None);
        assert_eq!(depth_view_pf, PixelFormat::Depth32Float);
        assert_eq!(host.delete_object(pref, 1001, u64::from(depth_view_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1001, u64::from(depth_ref)), Ok(true));

        // 2. sync_buffer_in / sync_buffer_out roundtrip and validation
        let (buf_ref, _) = host
            .new_buffer(pref, 256, 0, 0, None, &[])
            .expect("shared zero buffer");
        assert_eq!(
            host.sync_buffer_in(pref, buf_ref, 16, &[0xde, 0xad, 0xbe, 0xef]),
            Ok(4)
        );
        let got = host
            .sync_buffer_out(pref, buf_ref, 256)
            .expect("sync_buffer_out");
        assert_eq!(got.len(), 256);
        assert_eq!(&got[16..20], &[0xde, 0xad, 0xbe, 0xef]);
        assert!(got[..16].iter().all(|&b| b == 0));

        assert!(host.sync_buffer_in(pref, buf_ref, 254, &[1, 2, 3]).is_err());
        assert!(host.sync_buffer_out(pref, buf_ref, 255).is_err());
        let (priv_ref, _) = host
            .new_buffer(pref, 128, 2 << 4, 0, None, &[])
            .expect("private buffer");
        assert!(host.sync_buffer_in(pref, priv_ref, 0, &[1]).is_err());
        assert!(host.sync_buffer_out(pref, priv_ref, 128).is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_render_clear_blit_copy_and_continuations() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let queue_ref = host.new_command_queue(pref, 64).expect("queue");
        let tex_raw = make_raw_texture_desc(2, 0x07, 80, 4, 4, 1, 0); // BGRA8Unorm 4x4
        let (tex_ref, _, _) = host.new_texture(pref, &tex_raw, false).expect("4x4 BGRA8Unorm");

        // Destination buffer backed by guest shmem memfd so we verify sync_to_guest_shmem too.
        let memfd = create_memfd_with_bytes("blit-dst-shmem", &vec![0u8; 64], 4096);
        let (dst_buf_ref, mode) = host
            .new_buffer(pref, 64, 0, 4096, Some(memfd), &[])
            .expect("memfd dst buffer");
        assert_eq!(mode, "fd");

        // Second buffer for Blit 306 (fill) + 301 (buffer-to-buffer copy) + continuation
        let (src_buf_ref, _) = host
            .new_buffer(pref, 64, 0, 0, None, &[])
            .expect("src zero buf");
        let (copy_buf_ref, _) = host
            .new_buffer(pref, 64, 0, 0, None, &[])
            .expect("copy dst buf");

        let clear = [
            f64::from(0x11u8) / 255.0,
            f64::from(0x22u8) / 255.0,
            f64::from(0x33u8) / 255.0,
            1.0,
        ];
        let rp_cmd = build_test_render_pass_clear_cmd(tex_ref, 4, 4, clear);
        let seg0 = build_test_segment_block(0, 0, 0, &rp_cmd);

        let blit_tex_to_buf =
            build_test_blit_copy_tex_to_buf_cmd(tex_ref, dst_buf_ref, [4, 4, 1], 0, 16, 64);
        // Split blit encoder across seg1 (keep_open=1) and seg2 (is_continuation=1, keep_open=0)
        let mut fill_cmd = vec![0u8; 32];
        fill_cmd[0..4].copy_from_slice(&306u32.to_le_bytes());
        fill_cmd[4..8].copy_from_slice(&32u32.to_le_bytes());
        fill_cmd[8..12].copy_from_slice(&src_buf_ref.to_le_bytes());
        fill_cmd[12..20].copy_from_slice(&0u64.to_le_bytes());
        fill_cmd[20..28].copy_from_slice(&64u64.to_le_bytes());
        fill_cmd[28] = 0x5au8;
        let seg1 = build_test_segment_block(2, 0, 1, &[blit_tex_to_buf, fill_cmd].concat());

        let mut b2b_cmd = vec![0u8; 40];
        b2b_cmd[0..4].copy_from_slice(&301u32.to_le_bytes());
        b2b_cmd[4..8].copy_from_slice(&40u32.to_le_bytes());
        b2b_cmd[8..12].copy_from_slice(&src_buf_ref.to_le_bytes());
        b2b_cmd[12..16].copy_from_slice(&copy_buf_ref.to_le_bytes());
        b2b_cmd[16..24].copy_from_slice(&0u64.to_le_bytes());
        b2b_cmd[24..32].copy_from_slice(&0u64.to_le_bytes());
        b2b_cmd[32..40].copy_from_slice(&64u64.to_le_bytes());
        let seg2 = build_test_segment_block(2, 1, 0, &b2b_cmd);

        let payload = pack_test_segments(&[seg0, seg1, seg2]);
        let res = host
            .submit_command_buffer(pref, queue_ref, 1, 3, &payload)
            .expect("submit render clear + blit copies");
        assert_eq!(res.status, 4);
        assert_eq!(res.error, 0);
        assert_eq!(res.passes, 2);
        assert_eq!(res.draws, 0);
        assert_eq!(res.blits, 3);
        assert_eq!(
            res.gpu_written_buffers,
            vec![dst_buf_ref, src_buf_ref, copy_buf_ref]
        );

        let expected_pixel = [0x33u8, 0x22, 0x11, 0xff]; // BGRA8Unorm
        let expected_pixels: Vec<u8> = expected_pixel.iter().copied().cycle().take(64).collect();

        let get_cmd =
            build_texture_region_cmd(5, tex_ref, [0, 0, 0], [4, 4, 1], 0, 0, 16, 0, &[]);
        let (_, tex_pixels) = host.get_bytes(pref, &get_cmd, 64).expect("get_bytes");
        assert_eq!(tex_pixels, expected_pixels);

        let synced_dst = host
            .sync_buffer_out(pref, dst_buf_ref, 64)
            .expect("sync_buffer_out dst_buf");
        assert_eq!(synced_dst, expected_pixels);

        // Verify guest_shmem mmap on dst_buf_ref was updated by sync_to_guest_shmem
        let shmem_slice = &host.processes[&pref].buffers[&dst_buf_ref]
            .guest_shmem
            .as_ref()
            .expect("guest_shmem present")
            .as_slice()[..64];
        assert_eq!(shmem_slice, expected_pixels.as_slice());

        let copied = host
            .sync_buffer_out(pref, copy_buf_ref, 64)
            .expect("sync_buffer_out copy_buf");
        assert!(copied.iter().all(|&b| b == 0x5a));

        // Empty compute encoder (type=1) succeeds; unsupported encoder type (Event=3) & malformed segments fail truthfully
        let empty_compute = pack_test_segments(&[build_test_segment_block(1, 0, 0, &[])]);
        let compute_res = host
            .submit_command_buffer(pref, queue_ref, 2, 1, &empty_compute)
            .expect("empty compute encoder succeeds");
        assert_eq!(compute_res.status, 4);
        assert_eq!(compute_res.passes, 1);
        assert_eq!(compute_res.dispatches, 0);
        let bad_event = pack_test_segments(&[build_test_segment_block(3, 0, 0, &[])]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 3, 1, &bad_event)
            .unwrap_err()
            .contains("unsupported encoder_type 3"));
        let bad_used = pack_test_segments(&[vec![4, 0, 0, 0, 0, 0, 0, 0]]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 4, 1, &bad_used)
            .is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_captured_step3b_command_buffers() {
        let evidence_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../.cache/evidence/metal/20261203-step3b-pass2-render-pipelines-r1");
        let summary_path = evidence_dir.join("summary.json");
        assert!(
            summary_path.is_file(),
            "missing captured summary.json at {}",
            summary_path.display()
        );
        let dumps_dir = evidence_dir.join("metal-dumps");
        assert!(
            dumps_dir.is_dir(),
            "missing captured metal-dumps at {}",
            dumps_dir.display()
        );

        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let mut remap: HashMap<u32, u32> = HashMap::new();
        let mut next_pass2_ref = 1u32;
        let mut op7_views: Vec<u32> = Vec::new();
        let mut submitted_seqs: Vec<u32> = Vec::new();

        for seq in 1u32..=141 {
            match seq {
                1 | 2 | 3 => {}
                4 => {
                    let raw = std::fs::read(dumps_dir.join("msg-000004-t1-shmem-sharedMem.bin"))
                        .expect("read msg-000004-t1");
                    let (host_ref, mode) = host
                        .new_buffer(pref, 1032, 0, 0, None, &raw[..1032])
                        .expect("new_buffer seq 4");
                    assert_eq!(mode, "inline");
                    remap.insert(next_pass2_ref, host_ref);
                    next_pass2_ref += 1;
                }
                5 => {
                    let host_ref = host
                        .new_command_queue(pref, 64)
                        .expect("new_command_queue seq 5");
                    remap.insert(next_pass2_ref, host_ref);
                    next_pass2_ref += 1;
                }
                10 | 83 | 112 => {
                    let (host_ref, mode) = host
                        .new_buffer(pref, 65536, 0, 0, None, &[])
                        .unwrap_or_else(|e| panic!("new_buffer seq {seq}: {e}"));
                    assert_eq!(mode, "zero");
                    remap.insert(next_pass2_ref, host_ref);
                    next_pass2_ref += 1;
                }
                77 | 104 | 140 => {
                    let seg_count = match seq {
                        77 => 19usize,
                        104 => 4usize,
                        140 => 37usize,
                        _ => unreachable!(),
                    };
                    let mut trimmed_segs = Vec::with_capacity(seg_count);
                    for i in 0..seg_count {
                        let p = dumps_dir.join(format!("msg-{seq:06}-t6-segments-{i}.bin"));
                        let raw = std::fs::read(&p)
                            .unwrap_or_else(|e| panic!("read {}: {e}", p.display()));
                        let used = read_u32_le(&raw, 0) as usize;
                        assert!(
                            used >= 8 && used <= raw.len(),
                            "bad used_bytes {used} in {}",
                            p.display()
                        );
                        assert!(
                            raw[used..].iter().all(|&b| b == 0),
                            "unexpected non-zero tail in {}",
                            p.display()
                        );
                        let remapped = remap_t6_segment_refs(&raw[..used], &remap)
                            .unwrap_or_else(|e| panic!("remap seg {seq}/{i}: {e}"));
                        trimmed_segs.push(remapped);
                    }
                    let payload = pack_test_segments(&trimmed_segs);
                    let q_host_ref = remap[&2];
                    let res = host
                        .submit_command_buffer(pref, q_host_ref, seq, seg_count, &payload)
                        .unwrap_or_else(|e| panic!("submit_command_buffer seq {seq}: {e}"));
                    eprintln!(
                        "captured submit seq={seq:3} segs={seg_count:2} passes={} draws={} blits={} status={} error={}",
                        res.passes, res.draws, res.blits, res.status, res.error
                    );
                    assert_eq!(res.status, 4, "seq {seq} status != Completed");
                    assert_eq!(res.error, 0, "seq {seq} error != 0");
                    assert!(res.passes > 0 && res.draws > 0);
                    submitted_seqs.push(seq);
                }
                _ => {
                    let t8 = dumps_dir.join(format!("msg-{seq:06}-t8-command.bin"));
                    let t9 = dumps_dir.join(format!("msg-{seq:06}-t9-command.bin"));
                    let t12 = dumps_dir.join(format!("msg-{seq:06}-t12-command.bin"));
                    let t14 = dumps_dir.join(format!("msg-{seq:06}-t14-command.bin"));
                    let t15_ir = dumps_dir.join(format!("msg-{seq:06}-t15-functionIR.bin"));

                    if t8.is_file() {
                        let raw = std::fs::read(&t8).expect("read t8");
                        let op = read_u32_le(&raw, 0);
                        let host_ref = match op {
                            1 => {
                                host.new_texture(pref, &raw[12..44], false)
                                    .unwrap_or_else(|e| panic!("new_texture seq {seq}: {e}"))
                                    .0
                            }
                            3 => {
                                host.new_sampler(pref, &raw[12..36])
                                    .unwrap_or_else(|e| panic!("new_sampler seq {seq}: {e}"))
                                    .0
                            }
                            4 => host
                                .new_depth_stencil(pref, &raw[12..40])
                                .unwrap_or_else(|e| panic!("new_depth_stencil seq {seq}: {e}")),
                            other => panic!("unexpected t8 op {other} at seq {seq}"),
                        };
                        remap.insert(next_pass2_ref, host_ref);
                        next_pass2_ref += 1;
                    } else if t15_ir.is_file() {
                        let ir = std::fs::read(&t15_ir).expect("read t15 IR");
                        let (host_ref, _, _) = host
                            .new_function(pref, &ir)
                            .unwrap_or_else(|e| panic!("new_function seq {seq}: {e}"));
                        remap.insert(next_pass2_ref, host_ref);
                        next_pass2_ref += 1;
                    } else if t12.is_file() {
                        let raw = std::fs::read(&t12).expect("read t12");
                        let op = read_u32_le(&raw, 0);
                        match op {
                            14 => {
                                let raw_cpl = extract_cpl_from_t12(&raw).expect("extract cpl");
                                let remapped = remap_cpl_function_refs(raw_cpl, &remap)
                                    .unwrap_or_else(|e| panic!("remap cpl seq {seq}: {e}"));
                                let (host_ref, _) = host
                                    .new_render_pipeline(pref, &remapped)
                                    .unwrap_or_else(|e| {
                                        panic!("new_render_pipeline seq {seq}: {e}")
                                    });
                                remap.insert(next_pass2_ref, host_ref);
                                next_pass2_ref += 1;
                            }
                            7 => {
                                assert!(raw.len() >= 20, "short op=7 at seq {seq}");
                                let base_client_ref = read_u32_le(&raw, 12);
                                let raw_pf = read_u32_le(&raw, 16);
                                let base_host_ref = remap[&base_client_ref];
                                let (view_ref, idx, pf) = host
                                    .new_texture_view(pref, base_host_ref, raw_pf)
                                    .unwrap_or_else(|e| panic!("op=7 seq {seq}: {e}"));
                                assert!(idx.is_some());
                                assert_eq!(pf, PixelFormat::A8Unorm);
                                op7_views.push(view_ref);
                            }
                            other => panic!("unexpected t12 op {other} at seq {seq}"),
                        }
                    } else if t9.is_file() {
                        let mut raw = std::fs::read(&t9).expect("read t9");
                        let old_tex = read_u32_le(&raw, 8);
                        let host_tex = remap[&old_tex];
                        raw[8..12].copy_from_slice(&host_tex.to_le_bytes());
                        host.replace_region(pref, &raw)
                            .unwrap_or_else(|e| panic!("replace_region seq {seq}: {e}"));
                    } else if t14.is_file() {
                        let raw = std::fs::read(&t14).expect("read t14");
                        let del_op = read_u32_le(&raw, 0);
                        let old_ref = read_u32_le(&raw, 8);
                        let host_ref = remap
                            .remove(&old_ref)
                            .unwrap_or_else(|| panic!("missing remap for delete seq {seq}"));
                        assert_eq!(
                            host.delete_object(pref, u64::from(del_op), u64::from(host_ref)),
                            Ok(true),
                            "delete seq {seq}"
                        );
                    } else {
                        panic!("missing dump for seq {seq}");
                    }
                }
            }
        }

        assert_eq!(submitted_seqs, vec![77, 104, 140]);
        assert_eq!(op7_views.len(), 2);

        // Verify non-failing get_bytes on target BGRA8Unorm 192x192 texture (client_ref = 56).
        let tex56_host_ref = remap[&56];
        let get_56 = build_texture_region_cmd(
            5,
            tex56_host_ref,
            [0, 0, 0],
            [192, 192, 1],
            0,
            0,
            192 * 4,
            0,
            &[],
        );
        let (got_ref, pixels) = host
            .get_bytes(pref, &get_56, 192 * 192 * 4)
            .expect("get_bytes on BGRA8Unorm 192x192 target");
        assert_eq!(got_ref, tex56_host_ref);
        assert_eq!(pixels.len(), 192 * 192 * 4);

        for view_ref in op7_views {
            assert_eq!(host.delete_object(pref, 1001, u64::from(view_ref)), Ok(true));
        }

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_dirty_segment_tail_and_alignment() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let queue_ref = host.new_command_queue(pref, 64).expect("queue");
        let tex_raw = make_raw_texture_desc(2, 0x07, 80, 4, 4, 1, 0);
        let (tex_ref, _, _) = host.new_texture(pref, &tex_raw, false).expect("4x4 BGRA8Unorm");
        let (dst_buf_ref, _) = host.new_buffer(pref, 64, 0, 0, None, &[]).expect("dst buf");

        let clear = [
            f64::from(0x44u8) / 255.0,
            f64::from(0x55u8) / 255.0,
            f64::from(0x66u8) / 255.0,
            1.0,
        ];
        let mut seg0 = build_test_segment_block(
            0,
            0,
            0,
            &build_test_render_pass_clear_cmd(tex_ref, 4, 4, clear),
        );
        let used0 = seg0.len();
        seg0.resize(65536, 0);
        // Simulate stale reused slab garbage starting immediately after used0 (`h0`).
        let garbage = [
            0x01u8, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x67, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x7e, 0x00, 0x00, 0x00, 0x14, 0x00, 0x00, 0x00,
        ];
        seg0[used0..used0 + garbage.len()].copy_from_slice(&garbage);

        let mut seg1 = build_test_segment_block(
            2,
            0,
            0,
            &build_test_blit_copy_tex_to_buf_cmd(tex_ref, dst_buf_ref, [4, 4, 1], 0, 16, 64),
        );
        let used1 = seg1.len();
        seg1.resize(65536, 0xaa);
        let _ = used1;

        let payload = pack_test_segments(&[seg0, seg1]);
        let res = host
            .submit_command_buffer(pref, queue_ref, 1, 2, &payload)
            .expect("untrimmed dirty-tail segments must truncate to h0 and succeed");
        assert_eq!(res.status, 4);
        assert_eq!(res.error, 0);
        assert_eq!(res.passes, 2);
        assert_eq!(res.blits, 1);

        let got = host
            .sync_buffer_out(pref, dst_buf_ref, 64)
            .expect("sync_buffer_out");
        let expected: Vec<u8> = [0x66u8, 0x55, 0x44, 0xff]
            .iter()
            .copied()
            .cycle()
            .take(64)
            .collect();
        assert_eq!(got, expected);

        for pf in [90u32, 80, 115, 65, 25, 10] {
            let lin = host
                .texture_alignment(pref, 0, pf)
                .unwrap_or_else(|e| panic!("linear alignment pf={pf}: {e}"));
            let tbuf = host
                .texture_alignment(pref, 1, pf)
                .unwrap_or_else(|e| panic!("texture buffer alignment pf={pf}: {e}"));
            assert!(lin >= 1 && lin.is_power_of_two(), "bad linear align {lin} for pf={pf}");
            assert!(tbuf >= 1 && tbuf.is_power_of_two(), "bad buf align {tbuf} for pf={pf}");
        }
        assert!(host.texture_alignment(pref, 2, 80).is_err());
        assert!(host.texture_alignment(pref, 0, 99999).is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_iosurface_texture_forced_shared_and_view_write_propagation() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let queue_ref = host.new_command_queue(pref, 64).expect("queue");

        // 1. RGBA16Float (115) 5x4 with Private (2) storage mode forced to Shared when is_iosurface=true.
        let iosurf_raw = make_raw_texture_desc(2, 0x07, 115, 5, 4, 1, 2);
        let (iosurf_ref, iosurf_desc, _) = host
            .new_texture(pref, &iosurf_raw, true)
            .expect("RGBA16Float Private descriptor forced Shared for IOSurface");
        assert_eq!(iosurf_desc.pixel_format, PixelFormat::RGBA16Float);
        assert_eq!(iosurf_desc.storage_mode, StorageMode::Shared);

        let clear_fp16 = [1.0f64, 0.5, 0.0, 1.0];
        let seg_clear = build_test_segment_block(
            0,
            0,
            0,
            &build_test_render_pass_clear_cmd(iosurf_ref, 5, 4, clear_fp16),
        );
        let res = host
            .submit_command_buffer(pref, queue_ref, 1, 1, &pack_test_segments(&[seg_clear]))
            .expect("render clear to IOSurface RGBA16Float texture");
        assert_eq!(res.status, 4);
        assert_eq!(res.error, 0);
        assert_eq!(res.gpu_written_textures, vec![iosurf_ref]);

        // Aligned stride: 5 * 8 = 40 -> 64-byte aligned bpr = 64 -> get_bytes span = 3*64 + 40 = 232
        let align = host
            .texture_alignment(pref, 0, 115)
            .expect("linear alignment RGBA16Float");
        let bpr = 40u64.div_ceil(align) * align;
        assert_eq!(bpr % 64, 0);
        let get_cmd =
            build_texture_region_cmd(5, iosurf_ref, [0, 0, 0], [5, 4, 1], 0, 0, bpr, 0, &[]);
        let (got_ref, fp16_bytes) = host
            .get_bytes(pref, &get_cmd, bpr * 4)
            .expect("get_bytes on IOSurface RGBA16Float");
        assert_eq!(got_ref, iosurf_ref);
        assert_eq!(fp16_bytes.len(), (bpr * 3 + 40) as usize);
        let expected_px = [0x00u8, 0x3c, 0x00, 0x38, 0x00, 0x00, 0x00, 0x3c]; // (1.0, 0.5, 0.0, 1.0) in f16
        for row in 0..4usize {
            let row_off = row * bpr as usize;
            for col in 0..5usize {
                let off = row_off + col * 8;
                assert_eq!(
                    &fp16_bytes[off..off + 8],
                    &expected_px,
                    "row={row} col={col}"
                );
            }
        }

        // 2. Rendering into a texture view of an IOSurface texture must report both view_ref and base_ref.
        let bgra_priv = make_raw_texture_desc(2, 0x17, 80, 4, 4, 1, 2);
        let (base_ref, base_desc, _) = host
            .new_texture(pref, &bgra_priv, true)
            .expect("BGRA8Unorm IOSurface base");
        assert_eq!(base_desc.storage_mode, StorageMode::Shared);
        let (view_ref, _, _) = host
            .new_texture_view(pref, base_ref, 80)
            .expect("texture view on IOSurface base");
        let seg_view = build_test_segment_block(
            0,
            0,
            0,
            &build_test_render_pass_clear_cmd(view_ref, 4, 4, [0.0, 0.0, 1.0, 1.0]),
        );
        let res_view = host
            .submit_command_buffer(pref, queue_ref, 2, 1, &pack_test_segments(&[seg_view]))
            .expect("render clear into view");
        assert_eq!(res_view.status, 4);
        assert!(res_view.gpu_written_textures.contains(&view_ref));
        assert!(res_view.gpu_written_textures.contains(&base_ref));

        // 3. Blit cmd 318 (copyFromTextureToTextureWithNumSliceLevel) must also mark dst (and parent) GPU-written.
        let (dst2_base_ref, _, _) = host
            .new_texture(pref, &bgra_priv, true)
            .expect("BGRA8Unorm IOSurface blit318 base");
        let (dst2_view_ref, _, _) = host
            .new_texture_view(pref, dst2_base_ref, 80)
            .expect("BGRA8Unorm IOSurface blit318 view");
        let mut blit318_cmd = Vec::new();
        blit318_cmd.extend_from_slice(&318u32.to_le_bytes());
        blit318_cmd.extend_from_slice(&28u32.to_le_bytes());
        blit318_cmd.extend_from_slice(&view_ref.to_le_bytes());
        blit318_cmd.extend_from_slice(&dst2_view_ref.to_le_bytes());
        blit318_cmd.extend_from_slice(&0u16.to_le_bytes()); // src slice
        blit318_cmd.extend_from_slice(&0u16.to_le_bytes()); // src level
        blit318_cmd.extend_from_slice(&0u16.to_le_bytes()); // dst slice
        blit318_cmd.extend_from_slice(&0u16.to_le_bytes()); // dst level
        blit318_cmd.extend_from_slice(&1u16.to_le_bytes()); // slice count
        blit318_cmd.extend_from_slice(&1u16.to_le_bytes()); // level count
        let seg_blit318 = build_test_segment_block(2, 0, 0, &blit318_cmd);
        let res_blit318 = host
            .submit_command_buffer(pref, queue_ref, 3, 1, &pack_test_segments(&[seg_blit318]))
            .expect("blit 318 copy to IOSurface view");
        assert_eq!(res_blit318.status, 4);
        assert!(res_blit318.gpu_written_textures.contains(&dst2_view_ref));
        assert!(res_blit318.gpu_written_textures.contains(&dst2_base_ref));

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    // Minimal LLVM 19 AIR bitcode compute kernel (`write_tag(device uint *out [[buffer(0)]], uint i [[thread_position_in_grid]])`)
    // writing `i + 4660` (`0x1234 + i`) into `out[i]`.
    const TEST_COMPUTE_WRITE_TAG_AIR: &[u8] = &[
        0xde, 0xc0, 0x17, 0x0b, 0x00, 0x00, 0x00, 0x00, 0x14, 0x00, 0x00, 0x00, 0xd8, 0x0a, 0x00, 0x00,
        0xff, 0xff, 0xff, 0xff, 0x42, 0x43, 0xc0, 0xde, 0x35, 0x14, 0x00, 0x00, 0x05, 0x00, 0x00, 0x00,
        0x62, 0x0c, 0x30, 0x24, 0x4a, 0x59, 0xbe, 0x66, 0xdd, 0xfb, 0xb5, 0x5f, 0x0b, 0x51, 0x80, 0x4c,
        0x01, 0x00, 0x00, 0x00, 0x21, 0x0c, 0x00, 0x00, 0x79, 0x02, 0x00, 0x00, 0x0b, 0x02, 0x21, 0x00,
        0x02, 0x00, 0x00, 0x00, 0x19, 0x00, 0x00, 0x00, 0x07, 0x81, 0x23, 0x91, 0x41, 0xc8, 0x04, 0x49,
        0x06, 0x10, 0x32, 0x39, 0x92, 0x01, 0x84, 0x0c, 0x25, 0x05, 0x08, 0x19, 0x1e, 0x04, 0x8b, 0x62,
        0x80, 0x10, 0x45, 0x02, 0x42, 0x92, 0x0b, 0x42, 0x84, 0x10, 0x32, 0x14, 0x38, 0x08, 0x18, 0x4b,
        0x0a, 0x32, 0x42, 0x88, 0x48, 0x70, 0xc4, 0x21, 0x23, 0x44, 0x12, 0x87, 0x8c, 0x10, 0x41, 0x92,
        0x02, 0x64, 0xc8, 0x08, 0xb1, 0x14, 0x20, 0x43, 0x46, 0x88, 0x20, 0xc9, 0x01, 0x32, 0x42, 0x84,
        0x58, 0x0e, 0x90, 0x11, 0x22, 0x44, 0x90, 0xa1, 0x82, 0xa2, 0x02, 0x19, 0xc3, 0x07, 0xcb, 0x15,
        0x19, 0x42, 0x8c, 0x8c, 0x25, 0x10, 0x1d, 0x3a, 0x74, 0xc8, 0x00, 0x00, 0x89, 0x20, 0x00, 0x00,
        0x0d, 0x00, 0x00, 0x00, 0x22, 0x66, 0x04, 0x10, 0xb2, 0x42, 0x82, 0x09, 0x11, 0x52, 0x42, 0x82,
        0x09, 0x91, 0x71, 0xc2, 0x50, 0x48, 0x0a, 0x09, 0x26, 0x44, 0xc6, 0x05, 0x42, 0x42, 0x26, 0x08,
        0x10, 0x1a, 0x01, 0x98, 0x2c, 0x08, 0xe6, 0x08, 0xc0, 0xa0, 0x0c, 0x21, 0x33, 0x10, 0x90, 0x02,
        0x33, 0x47, 0x00, 0x0a, 0x00, 0x00, 0x00, 0x00, 0x51, 0x18, 0x00, 0x00, 0x26, 0x00, 0x00, 0x00,
        0x1b, 0x52, 0x21, 0xf8, 0xff, 0xff, 0xff, 0xff, 0x01, 0x30, 0x05, 0xc0, 0x0f, 0x80, 0x3f, 0x00,
        0x24, 0xa0, 0x0f, 0x02, 0x5b, 0x10, 0x08, 0x73, 0x90, 0x87, 0x70, 0x68, 0x87, 0x72, 0x68, 0x03,
        0x78, 0x78, 0x87, 0x74, 0x70, 0x07, 0x7a, 0x28, 0x07, 0x79, 0x00, 0xc2, 0x81, 0x1d, 0xd8, 0x01,
        0x20, 0xda, 0x21, 0x1d, 0xdc, 0xa1, 0x0d, 0xd8, 0xa1, 0x1c, 0xce, 0x21, 0x1c, 0xd8, 0xa1, 0x0d,
        0xec, 0xa1, 0x1c, 0xc6, 0x81, 0x1e, 0xde, 0x41, 0x1e, 0xda, 0xe0, 0x1e, 0xd2, 0x81, 0x1c, 0xe8,
        0x01, 0x1d, 0x00, 0x38, 0x00, 0x06, 0x77, 0x78, 0x87, 0x36, 0x10, 0x87, 0x7a, 0x48, 0x07, 0x76,
        0xa0, 0x87, 0x74, 0x70, 0x87, 0x79, 0x00, 0x36, 0x74, 0x42, 0x00, 0x2c, 0x00, 0x29, 0x00, 0x74,
        0x30, 0x84, 0x43, 0x3a, 0xc8, 0x43, 0x1b, 0x88, 0x43, 0x3d, 0x98, 0x83, 0x39, 0x94, 0x83, 0x3c,
        0xb4, 0x81, 0x3b, 0xbc, 0x43, 0x1b, 0x84, 0x03, 0x3b, 0xa4, 0x43, 0x38, 0xcc, 0x03, 0xb0, 0x81,
        0x18, 0x04, 0x80, 0x14, 0x00, 0x00, 0x00, 0x00, 0x49, 0x18, 0x00, 0x00, 0x02, 0x00, 0x00, 0x00,
        0x13, 0x86, 0x40, 0x18, 0x00, 0x00, 0x00, 0x00, 0x13, 0xb8, 0x70, 0x48, 0x07, 0x79, 0xb0, 0x03,
        0x3a, 0xf8, 0x05, 0x7b, 0x90, 0x03, 0x3c, 0x68, 0x83, 0x70, 0x80, 0x07, 0x78, 0x60, 0x87, 0x72,
        0x68, 0x83, 0x76, 0x08, 0x87, 0x71, 0x78, 0x87, 0x79, 0xc0, 0x07, 0x39, 0xb0, 0x03, 0x37, 0x80,
        0x03, 0x37, 0x80, 0x83, 0x0d, 0xb7, 0x51, 0x0e, 0x6d, 0x00, 0x0f, 0x7a, 0x60, 0x07, 0x74, 0xa0,
        0x07, 0x76, 0x40, 0x07, 0x7a, 0x60, 0x07, 0x74, 0xd0, 0x06, 0xe9, 0x10, 0x07, 0x7a, 0x80, 0x07,
        0x7a, 0x80, 0x07, 0x6d, 0x90, 0x0e, 0x78, 0xa0, 0x07, 0x78, 0xa0, 0x07, 0x78, 0xd0, 0x06, 0xe9,
        0x10, 0x07, 0x76, 0xa0, 0x07, 0x71, 0x60, 0x07, 0x7a, 0x10, 0x07, 0x76, 0xd0, 0x06, 0xe9, 0x30,
        0x07, 0x72, 0xa0, 0x07, 0x73, 0x20, 0x07, 0x7a, 0x30, 0x07, 0x72, 0xd0, 0x06, 0xe9, 0x60, 0x07,
        0x74, 0xa0, 0x07, 0x76, 0x40, 0x07, 0x7a, 0x60, 0x07, 0x74, 0xd0, 0x06, 0xe6, 0x30, 0x07, 0x72,
        0xa0, 0x07, 0x73, 0x20, 0x07, 0x7a, 0x30, 0x07, 0x72, 0xd0, 0x06, 0xe6, 0x60, 0x07, 0x74, 0xa0,
        0x07, 0x76, 0x40, 0x07, 0x7a, 0x60, 0x07, 0x74, 0xd0, 0x06, 0xf6, 0x10, 0x07, 0x76, 0xa0, 0x07,
        0x71, 0x60, 0x07, 0x7a, 0x10, 0x07, 0x76, 0xd0, 0x06, 0xf6, 0x20, 0x07, 0x74, 0xa0, 0x07, 0x73,
        0x20, 0x07, 0x7a, 0x30, 0x07, 0x72, 0xd0, 0x06, 0xf6, 0x30, 0x07, 0x72, 0xa0, 0x07, 0x73, 0x20,
        0x07, 0x7a, 0x30, 0x07, 0x72, 0xd0, 0x06, 0xf6, 0x40, 0x07, 0x78, 0xa0, 0x07, 0x76, 0x40, 0x07,
        0x7a, 0x60, 0x07, 0x74, 0xd0, 0x06, 0xf6, 0x60, 0x07, 0x74, 0xa0, 0x07, 0x76, 0x40, 0x07, 0x7a,
        0x60, 0x07, 0x74, 0xd0, 0x06, 0xf6, 0x90, 0x07, 0x76, 0xa0, 0x07, 0x71, 0x20, 0x07, 0x78, 0xa0,
        0x07, 0x71, 0x20, 0x07, 0x78, 0xd0, 0x06, 0xf6, 0x10, 0x07, 0x72, 0x80, 0x07, 0x7a, 0x10, 0x07,
        0x72, 0x80, 0x07, 0x7a, 0x10, 0x07, 0x72, 0x80, 0x07, 0x6d, 0x60, 0x0f, 0x71, 0x90, 0x07, 0x72,
        0xa0, 0x07, 0x72, 0x50, 0x07, 0x76, 0xa0, 0x07, 0x72, 0x50, 0x07, 0x76, 0xd0, 0x06, 0xf6, 0x20,
        0x07, 0x75, 0x60, 0x07, 0x7a, 0x20, 0x07, 0x75, 0x60, 0x07, 0x7a, 0x20, 0x07, 0x75, 0x60, 0x07,
        0x6d, 0x60, 0x0f, 0x75, 0x10, 0x07, 0x72, 0xa0, 0x07, 0x75, 0x10, 0x07, 0x72, 0xa0, 0x07, 0x75,
        0x10, 0x07, 0x72, 0xd0, 0x06, 0xf6, 0x10, 0x07, 0x70, 0x20, 0x07, 0x74, 0xa0, 0x07, 0x71, 0x00,
        0x07, 0x72, 0x40, 0x07, 0x7a, 0x10, 0x07, 0x70, 0x20, 0x07, 0x74, 0xd0, 0x06, 0xee, 0x80, 0x07,
        0x7a, 0x10, 0x07, 0x76, 0xa0, 0x07, 0x73, 0x20, 0x07, 0x1a, 0x21, 0x4c, 0x0e, 0x0f, 0xde, 0x9c,
        0x4e, 0x4e, 0xbb, 0x7d, 0x43, 0x2a, 0x20, 0x21, 0x00, 0x00, 0x08, 0x00, 0x00, 0x00, 0x04, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x12, 0x40, 0x62, 0x83, 0x40, 0xd1, 0x3e, 0x01, 0x00, 0x80, 0x2c, 0x10,
        0x0a, 0x00, 0x00, 0x00, 0x32, 0x1e, 0x98, 0x10, 0x19, 0x11, 0x4c, 0x90, 0x8c, 0x09, 0x26, 0x47,
        0xc6, 0x04, 0x43, 0x9a, 0x22, 0x20, 0x1b, 0x4b, 0xd0, 0x0a, 0x9a, 0x12, 0x28, 0x84, 0x72, 0x28,
        0x9f, 0x02, 0x14, 0x28, 0x88, 0x02, 0x19, 0x01, 0x00, 0x00, 0x00, 0x00, 0xb1, 0x18, 0x00, 0x00,
        0xc3, 0x00, 0x00, 0x00, 0x33, 0x08, 0x80, 0x1c, 0xc4, 0xe1, 0x1c, 0x66, 0x14, 0x01, 0x3d, 0x88,
        0x43, 0x38, 0x84, 0xc3, 0x8c, 0x42, 0x80, 0x07, 0x79, 0x78, 0x07, 0x73, 0x98, 0x71, 0x0c, 0xe6,
        0x00, 0x0f, 0xed, 0x10, 0x0e, 0xf4, 0x80, 0x0e, 0x33, 0x0c, 0x42, 0x1e, 0xc2, 0xc1, 0x1d, 0xce,
        0xa1, 0x1c, 0x66, 0x30, 0x05, 0x3d, 0x88, 0x43, 0x38, 0x84, 0x83, 0x1b, 0xcc, 0x03, 0x3d, 0xc8,
        0x43, 0x3d, 0x8c, 0x03, 0x3d, 0xcc, 0x78, 0x8c, 0x74, 0x70, 0x07, 0x7b, 0x08, 0x07, 0x79, 0x48,
        0x87, 0x70, 0x70, 0x07, 0x7a, 0x70, 0x03, 0x76, 0x78, 0x87, 0x70, 0x20, 0x87, 0x19, 0xcc, 0x11,
        0x0e, 0xec, 0x90, 0x0e, 0xe1, 0x30, 0x0f, 0x6e, 0x30, 0x0f, 0xe3, 0xf0, 0x0e, 0xf0, 0x50, 0x0e,
        0x33, 0x10, 0xc4, 0x1d, 0xde, 0x21, 0x1c, 0xd8, 0x21, 0x1d, 0xc2, 0x61, 0x1e, 0x66, 0x30, 0x89,
        0x3b, 0xbc, 0x83, 0x3b, 0xd0, 0x43, 0x39, 0xb4, 0x03, 0x3c, 0xbc, 0x83, 0x3c, 0x84, 0x03, 0x3b,
        0xcc, 0xf0, 0x14, 0x76, 0x60, 0x07, 0x7b, 0x68, 0x07, 0x37, 0x68, 0x87, 0x72, 0x68, 0x07, 0x37,
        0x80, 0x87, 0x70, 0x90, 0x87, 0x70, 0x60, 0x07, 0x76, 0x28, 0x07, 0x76, 0xf8, 0x05, 0x76, 0x78,
        0x87, 0x77, 0x80, 0x87, 0x5f, 0x08, 0x87, 0x71, 0x18, 0x87, 0x72, 0x98, 0x87, 0x79, 0x98, 0x81,
        0x2c, 0xee, 0xf0, 0x0e, 0xee, 0xe0, 0x0e, 0xf5, 0xc0, 0x0e, 0xec, 0x30, 0x03, 0x62, 0xc8, 0xa1,
        0x1c, 0xe4, 0xa1, 0x1c, 0xcc, 0xa1, 0x1c, 0xe4, 0xa1, 0x1c, 0xdc, 0x61, 0x1c, 0xca, 0x21, 0x1c,
        0xc4, 0x81, 0x1d, 0xca, 0x61, 0x06, 0xd6, 0x90, 0x43, 0x39, 0xc8, 0x43, 0x39, 0x98, 0x43, 0x39,
        0xc8, 0x43, 0x39, 0xb8, 0xc3, 0x38, 0x94, 0x43, 0x38, 0x88, 0x03, 0x3b, 0x94, 0xc3, 0x2f, 0xbc,
        0x83, 0x3c, 0xfc, 0x82, 0x3b, 0xd4, 0x03, 0x3b, 0xb0, 0xc3, 0x0c, 0xc7, 0x69, 0x87, 0x70, 0x58,
        0x87, 0x72, 0x70, 0x83, 0x74, 0x68, 0x07, 0x78, 0x60, 0x87, 0x74, 0x18, 0x87, 0x74, 0xa0, 0x87,
        0x19, 0xce, 0x53, 0x0f, 0xee, 0x00, 0x0f, 0xf2, 0x50, 0x0e, 0xe4, 0x90, 0x0e, 0xe3, 0x40, 0x0f,
        0xe1, 0x20, 0x0e, 0xec, 0x50, 0x0e, 0x33, 0x20, 0x28, 0x1d, 0xdc, 0xc1, 0x1e, 0xc2, 0x41, 0x1e,
        0xd2, 0x21, 0x1c, 0xdc, 0x81, 0x1e, 0xdc, 0xe0, 0x1c, 0xe4, 0xe1, 0x1d, 0xea, 0x01, 0x1e, 0x66,
        0x18, 0x51, 0x38, 0xb0, 0x43, 0x3a, 0x9c, 0x83, 0x3b, 0xcc, 0x50, 0x24, 0x76, 0x60, 0x07, 0x7b,
        0x68, 0x07, 0x37, 0x60, 0x87, 0x77, 0x78, 0x07, 0x78, 0x98, 0x51, 0x4c, 0xf4, 0x90, 0x0f, 0xf0,
        0x50, 0x0e, 0x33, 0x1e, 0x6a, 0x1e, 0xca, 0x61, 0x1c, 0xe8, 0x21, 0x1d, 0xde, 0xc1, 0x1d, 0x7e,
        0x01, 0x1e, 0xe4, 0xa1, 0x1c, 0xcc, 0x21, 0x1d, 0xf0, 0x61, 0x06, 0x54, 0x85, 0x83, 0x38, 0xcc,
        0xc3, 0x3b, 0xb0, 0x43, 0x3d, 0xd0, 0x43, 0x39, 0xfc, 0xc2, 0x3c, 0xe4, 0x43, 0x3b, 0x88, 0xc3,
        0x3b, 0xb0, 0xc3, 0x8c, 0xc5, 0x0a, 0x87, 0x79, 0x98, 0x87, 0x77, 0x18, 0x87, 0x74, 0x08, 0x07,
        0x7a, 0x28, 0x07, 0x72, 0x98, 0x81, 0x5c, 0xe3, 0x10, 0x0e, 0xec, 0xc0, 0x0e, 0xe5, 0x50, 0x0e,
        0xf3, 0x30, 0x23, 0xc1, 0xd2, 0x41, 0x1e, 0xe4, 0xe1, 0x17, 0xd8, 0xe1, 0x1d, 0xde, 0x01, 0x1e,
        0x66, 0x48, 0x19, 0x3b, 0xb0, 0x83, 0x3d, 0xb4, 0x83, 0x1b, 0x84, 0xc3, 0x38, 0x8c, 0x43, 0x39,
        0xcc, 0xc3, 0x3c, 0xb8, 0xc1, 0x39, 0xc8, 0xc3, 0x3b, 0xd4, 0x03, 0x3c, 0xcc, 0x48, 0xb4, 0x71,
        0x08, 0x07, 0x76, 0x60, 0x07, 0x71, 0x08, 0x87, 0x71, 0x58, 0x87, 0x19, 0xdb, 0xc6, 0x0e, 0xec,
        0x60, 0x0f, 0xed, 0xe0, 0x06, 0xf0, 0x20, 0x0f, 0xe5, 0x30, 0x0f, 0xe5, 0x20, 0x0f, 0xf6, 0x50,
        0x0e, 0x6e, 0x10, 0x0e, 0xe3, 0x30, 0x0e, 0xe5, 0x30, 0x0f, 0xf3, 0xe0, 0x06, 0xe9, 0xe0, 0x0e,
        0xe4, 0x50, 0x0e, 0xf8, 0x30, 0x23, 0xe2, 0xec, 0x61, 0x1c, 0xc2, 0x81, 0x1d, 0xd8, 0xe1, 0x17,
        0xec, 0x21, 0x1d, 0xe6, 0x21, 0x1d, 0xc4, 0x21, 0x1d, 0xd8, 0x21, 0x1d, 0xe8, 0x21, 0x1f, 0x66,
        0x20, 0x9d, 0x3b, 0xbc, 0x43, 0x3d, 0xb8, 0x03, 0x39, 0x94, 0x83, 0x39, 0xcc, 0x58, 0xbc, 0x70,
        0x70, 0x07, 0x77, 0x78, 0x07, 0x7a, 0x08, 0x07, 0x7a, 0x48, 0x87, 0x77, 0x70, 0x87, 0x19, 0xcb,
        0xe7, 0x0e, 0xef, 0x30, 0x0f, 0xe1, 0xe0, 0x0e, 0xe9, 0x40, 0x0f, 0xe9, 0xa0, 0x0f, 0xe5, 0x30,
        0xc3, 0x01, 0x03, 0x73, 0xa8, 0x07, 0x77, 0x18, 0x87, 0x5f, 0x98, 0x87, 0x70, 0x70, 0x87, 0x74,
        0xa0, 0x87, 0x74, 0xd0, 0x87, 0x72, 0x98, 0x81, 0x84, 0x41, 0x39, 0xe0, 0xc3, 0x38, 0xb0, 0x43,
        0x3d, 0x90, 0x43, 0x39, 0xcc, 0x40, 0xc4, 0xa0, 0x1d, 0xca, 0xa1, 0x1d, 0xe0, 0x41, 0x1e, 0xde,
        0xc1, 0x1c, 0x66, 0x24, 0x63, 0x30, 0x0e, 0xe1, 0xc0, 0x0e, 0xec, 0x30, 0x0f, 0xe9, 0x40, 0x0f,
        0xe5, 0x30, 0x43, 0x21, 0x83, 0x75, 0x18, 0x07, 0x73, 0x48, 0x87, 0x5f, 0xa0, 0x87, 0x7c, 0x80,
        0x87, 0x72, 0x98, 0xb1, 0x94, 0x01, 0x3c, 0x8c, 0xc3, 0x3c, 0x94, 0xc3, 0x38, 0xd0, 0x43, 0x3a,
        0xbc, 0x83, 0x3b, 0xcc, 0xc3, 0x8c, 0xc5, 0x0c, 0x48, 0x21, 0x15, 0x42, 0x61, 0x1e, 0xe6, 0x21,
        0x1d, 0xce, 0xc1, 0x1d, 0x52, 0x81, 0x14, 0x66, 0x4c, 0x67, 0x30, 0x0e, 0xef, 0x20, 0x0f, 0xef,
        0xe0, 0x06, 0xef, 0x50, 0x0f, 0xf4, 0x30, 0x0f, 0xe9, 0x40, 0x0e, 0xe5, 0xe0, 0x06, 0xe6, 0x20,
        0x0f, 0xe1, 0xd0, 0x0e, 0xe5, 0x30, 0xa3, 0x40, 0x83, 0x76, 0x68, 0x07, 0x79, 0x08, 0x07, 0x00,
        0x79, 0x20, 0x00, 0x00, 0xa3, 0x00, 0x00, 0x00, 0x72, 0x1e, 0x48, 0x20, 0x43, 0x88, 0x0c, 0x19,
        0x09, 0x72, 0x32, 0x48, 0x20, 0x23, 0x81, 0x8c, 0x91, 0x91, 0xd1, 0x44, 0xa0, 0x10, 0x28, 0x64,
        0x3c, 0x31, 0x32, 0x42, 0x8e, 0x90, 0x21, 0xa3, 0x68, 0x51, 0xe2, 0x02, 0x8b, 0xd2, 0x58, 0xd8,
        0x06, 0x6d, 0x90, 0x22, 0x39, 0x51, 0x74, 0x45, 0x04, 0x33, 0x6c, 0x41, 0x01, 0x00, 0x00, 0x00,
        0x53, 0x44, 0x4b, 0x20, 0x56, 0x65, 0x72, 0x73, 0x69, 0x6f, 0x6e, 0x77, 0x63, 0x68, 0x61, 0x72,
        0x5f, 0x73, 0x69, 0x7a, 0x65, 0x66, 0x72, 0x61, 0x6d, 0x65, 0x2d, 0x70, 0x6f, 0x69, 0x6e, 0x74,
        0x65, 0x72, 0x61, 0x69, 0x72, 0x2e, 0x6d, 0x61, 0x78, 0x5f, 0x64, 0x65, 0x76, 0x69, 0x63, 0x65,
        0x5f, 0x62, 0x75, 0x66, 0x66, 0x65, 0x72, 0x73, 0x61, 0x69, 0x72, 0x2e, 0x6d, 0x61, 0x78, 0x5f,
        0x63, 0x6f, 0x6e, 0x73, 0x74, 0x61, 0x6e, 0x74, 0x5f, 0x62, 0x75, 0x66, 0x66, 0x65, 0x72, 0x73,
        0x61, 0x69, 0x72, 0x2e, 0x6d, 0x61, 0x78, 0x5f, 0x74, 0x68, 0x72, 0x65, 0x61, 0x64, 0x67, 0x72,
        0x6f, 0x75, 0x70, 0x5f, 0x62, 0x75, 0x66, 0x66, 0x65, 0x72, 0x73, 0x61, 0x69, 0x72, 0x2e, 0x6d,
        0x61, 0x78, 0x5f, 0x74, 0x65, 0x78, 0x74, 0x75, 0x72, 0x65, 0x73, 0x61, 0x69, 0x72, 0x2e, 0x6d,
        0x61, 0x78, 0x5f, 0x72, 0x65, 0x61, 0x64, 0x5f, 0x77, 0x72, 0x69, 0x74, 0x65, 0x5f, 0x74, 0x65,
        0x78, 0x74, 0x75, 0x72, 0x65, 0x73, 0x61, 0x69, 0x72, 0x2e, 0x6d, 0x61, 0x78, 0x5f, 0x73, 0x61,
        0x6d, 0x70, 0x6c, 0x65, 0x72, 0x73, 0x61, 0x69, 0x72, 0x2e, 0x62, 0x75, 0x66, 0x66, 0x65, 0x72,
        0x61, 0x69, 0x72, 0x2e, 0x6c, 0x6f, 0x63, 0x61, 0x74, 0x69, 0x6f, 0x6e, 0x5f, 0x69, 0x6e, 0x64,
        0x65, 0x78, 0x61, 0x69, 0x72, 0x2e, 0x72, 0x65, 0x61, 0x64, 0x5f, 0x77, 0x72, 0x69, 0x74, 0x65,
        0x61, 0x69, 0x72, 0x2e, 0x61, 0x64, 0x64, 0x72, 0x65, 0x73, 0x73, 0x5f, 0x73, 0x70, 0x61, 0x63,
        0x65, 0x61, 0x69, 0x72, 0x2e, 0x61, 0x72, 0x67, 0x5f, 0x74, 0x79, 0x70, 0x65, 0x5f, 0x73, 0x69,
        0x7a, 0x65, 0x61, 0x69, 0x72, 0x2e, 0x61, 0x72, 0x67, 0x5f, 0x74, 0x79, 0x70, 0x65, 0x5f, 0x61,
        0x6c, 0x69, 0x67, 0x6e, 0x5f, 0x73, 0x69, 0x7a, 0x65, 0x61, 0x69, 0x72, 0x2e, 0x61, 0x72, 0x67,
        0x5f, 0x74, 0x79, 0x70, 0x65, 0x5f, 0x6e, 0x61, 0x6d, 0x65, 0x75, 0x69, 0x6e, 0x74, 0x61, 0x69,
        0x72, 0x2e, 0x61, 0x72, 0x67, 0x5f, 0x6e, 0x61, 0x6d, 0x65, 0x6f, 0x75, 0x74, 0x61, 0x69, 0x72,
        0x2e, 0x74, 0x68, 0x72, 0x65, 0x61, 0x64, 0x5f, 0x70, 0x6f, 0x73, 0x69, 0x74, 0x69, 0x6f, 0x6e,
        0x5f, 0x69, 0x6e, 0x5f, 0x67, 0x72, 0x69, 0x64, 0x69, 0x4d, 0x65, 0x74, 0x61, 0x6c, 0x00, 0x00,
        0xe6, 0x3d, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x30, 0x82, 0x30, 0x04, 0x23, 0x08, 0x86, 0x30,
        0x82, 0x30, 0x0c, 0x23, 0x08, 0x03, 0x31, 0x82, 0x30, 0x14, 0x23, 0x08, 0x83, 0x31, 0x82, 0x30,
        0x1c, 0x23, 0x08, 0x03, 0x32, 0x82, 0x30, 0x24, 0x23, 0x08, 0x00, 0x30, 0x82, 0x30, 0x28, 0x33,
        0x0c, 0x57, 0x80, 0xcd, 0x30, 0x64, 0x82, 0x36, 0xc3, 0xb0, 0x0d, 0xd7, 0x0c, 0xc3, 0x46, 0x70,
        0x33, 0x0c, 0x5b, 0xc1, 0xcd, 0x30, 0x6c, 0x06, 0x37, 0xc3, 0xb0, 0x1d, 0xdd, 0x0c, 0xc3, 0x86,
        0x78, 0x33, 0x0c, 0x5b, 0xf2, 0xcd, 0x00, 0xcc, 0x00, 0x85, 0x81, 0xb2, 0x84, 0x41, 0xc6, 0x34,
        0x99, 0xa3, 0x3d, 0x1a, 0x14, 0x49, 0xd3, 0x0c, 0x46, 0x46, 0x41, 0x91, 0x54, 0xcd, 0x20, 0xb0,
        0x41, 0x1b, 0xcc, 0x30, 0x80, 0xc1, 0x1a, 0xb8, 0xc1, 0x0c, 0xc3, 0xe5, 0x85, 0xc1, 0x0c, 0x84,
        0xa5, 0x85, 0x41, 0x18, 0xdc, 0x06, 0x70, 0x1c, 0xc7, 0x71, 0x1c, 0xc7, 0x71, 0x1c, 0x27, 0x06,
        0x62, 0x20, 0x06, 0x62, 0x20, 0x06, 0x62, 0x20, 0x06, 0x62, 0x20, 0x06, 0x10, 0x3f, 0xd0, 0x01,
        0x1a, 0xd0, 0x01, 0x1a, 0xc8, 0x48, 0x60, 0x82, 0x32, 0x62, 0x63, 0xb3, 0x6b, 0x73, 0x69, 0x7b,
        0x23, 0xab, 0x63, 0x2b, 0x73, 0x31, 0x63, 0x0b, 0x3b, 0x9b, 0x1b, 0x25, 0x09, 0x03, 0x31, 0x18,
        0x03, 0x32, 0x28, 0x03, 0x33, 0x38, 0x03, 0x34, 0x48, 0x83, 0x54, 0xc2, 0xd2, 0xe4, 0x5c, 0xd6,
        0xca, 0xe4, 0xdc, 0xca, 0xd8, 0x46, 0x09, 0xdc, 0x20, 0x97, 0xb0, 0x34, 0x39, 0x17, 0xbb, 0x32,
        0xb9, 0xb9, 0xb4, 0x37, 0xb7, 0x51, 0x82, 0x37, 0x48, 0x2a, 0x2c, 0x4d, 0xce, 0x85, 0x2d, 0xcc,
        0xed, 0xac, 0x2e, 0xec, 0xac, 0xec, 0xcb, 0xae, 0x4c, 0x6e, 0x2e, 0xed, 0xcd, 0x6d, 0x94, 0x00,
        0x0e, 0x00, 0x00, 0x00, 0xa9, 0x18, 0x00, 0x00, 0x2d, 0x00, 0x00, 0x00, 0x0b, 0x0a, 0x72, 0x28,
        0x87, 0x77, 0x80, 0x07, 0x7a, 0x58, 0x70, 0x98, 0x43, 0x3d, 0xb8, 0xc3, 0x38, 0xb0, 0x43, 0x39,
        0xd0, 0xc3, 0x82, 0xe6, 0x1c, 0xc6, 0xa1, 0x0d, 0xe8, 0x41, 0x1e, 0xc2, 0xc1, 0x1d, 0xe6, 0x21,
        0x1d, 0xe8, 0x21, 0x1d, 0xde, 0xc1, 0x1d, 0x16, 0x34, 0xe3, 0x60, 0x0e, 0xe7, 0x50, 0x0f, 0xe1,
        0x20, 0x0f, 0xe4, 0x40, 0x0f, 0xe1, 0x20, 0x0f, 0xe7, 0x50, 0x0e, 0xf4, 0xb0, 0x80, 0x81, 0x07,
        0x79, 0x28, 0x87, 0x70, 0x60, 0x07, 0x76, 0x78, 0x87, 0x71, 0x08, 0x07, 0x7a, 0x28, 0x07, 0x72,
        0x58, 0x70, 0x9c, 0xc3, 0x38, 0xb4, 0x01, 0x3b, 0xa4, 0x83, 0x3d, 0x94, 0xc3, 0x02, 0x6b, 0x1c,
        0xd8, 0x21, 0x1c, 0xdc, 0xe1, 0x1c, 0xdc, 0x20, 0x1c, 0xe4, 0x61, 0x1c, 0xdc, 0x20, 0x1c, 0xe8,
        0x81, 0x1e, 0xc2, 0x61, 0x1c, 0xd0, 0xa1, 0x1c, 0xc8, 0x61, 0x1c, 0xc2, 0x81, 0x1d, 0xd8, 0x61,
        0xc1, 0x01, 0x0f, 0xf4, 0x20, 0x0f, 0xe1, 0x50, 0x0f, 0xf4, 0x80, 0x0e, 0x0b, 0x88, 0x75, 0x18,
        0x07, 0x73, 0x48, 0x87, 0x05, 0xcf, 0x38, 0xbc, 0x83, 0x3b, 0xd8, 0x43, 0x39, 0xc8, 0xc3, 0x39,
        0x94, 0x83, 0x3b, 0x8c, 0x43, 0x39, 0x8c, 0x03, 0x3d, 0xc8, 0x03, 0x3b, 0x00, 0x00, 0x00, 0x00,
        0xd1, 0x10, 0x00, 0x00, 0x06, 0x00, 0x00, 0x00, 0x07, 0xcc, 0x3c, 0xa4, 0x83, 0x3b, 0x9c, 0x03,
        0x3b, 0x94, 0x03, 0x3d, 0xa0, 0x83, 0x3c, 0x94, 0x43, 0x38, 0x90, 0xc3, 0x01, 0x00, 0x00, 0x00,
        0x61, 0x20, 0x00, 0x00, 0x08, 0x00, 0x00, 0x00, 0x13, 0x04, 0x41, 0x2c, 0x10, 0x00, 0x00, 0x00,
        0x01, 0x00, 0x00, 0x00, 0x34, 0x85, 0x8e, 0x04, 0x29, 0x5c, 0xf8, 0x46, 0x20, 0x82, 0x23, 0x06,
        0x18, 0x36, 0x20, 0x84, 0x60, 0x00, 0x16, 0x00, 0x71, 0x20, 0x00, 0x00, 0x03, 0x00, 0x00, 0x00,
        0x32, 0x0e, 0x10, 0x22, 0x84, 0x00, 0xf3, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x65, 0x0c, 0x00, 0x00, 0x1f, 0x00, 0x00, 0x00, 0x12, 0x03, 0x94, 0xf0, 0x00, 0x00, 0x00, 0x00,
        0x03, 0x00, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00, 0x06, 0x00, 0x00, 0x00, 0x4c, 0x00, 0x00, 0x00,
        0x01, 0x00, 0x00, 0x00, 0x58, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x58, 0x00, 0x00, 0x00,
        0x01, 0x00, 0x00, 0x00, 0x70, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0f, 0x00, 0x00, 0x00,
        0x1c, 0x00, 0x00, 0x00, 0x2b, 0x00, 0x00, 0x00, 0x07, 0x00, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x70, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00, 0xff, 0xff, 0xff, 0xff, 0x00, 0x24, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x5d, 0x0c, 0x00, 0x00, 0x10, 0x00, 0x00, 0x00, 0x12, 0x03, 0x94, 0x72,
        0x00, 0x00, 0x00, 0x00, 0x77, 0x72, 0x69, 0x74, 0x65, 0x5f, 0x74, 0x61, 0x67, 0x31, 0x39, 0x2e,
        0x31, 0x2e, 0x31, 0x61, 0x69, 0x72, 0x36, 0x34, 0x5f, 0x76, 0x32, 0x38, 0x2d, 0x61, 0x70, 0x70,
        0x6c, 0x65, 0x2d, 0x6d, 0x61, 0x63, 0x6f, 0x73, 0x78, 0x32, 0x36, 0x2e, 0x30, 0x2e, 0x30, 0x3c,
        0x73, 0x74, 0x64, 0x69, 0x6e, 0x3e, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    ];

    fn make_cmd_packet(cmd_id: u32, payload: &[u8]) -> Vec<u8> {
        let mut out = Vec::with_capacity(8 + payload.len());
        out.extend_from_slice(&cmd_id.to_le_bytes());
        out.extend_from_slice(&((8 + payload.len()) as u32).to_le_bytes());
        out.extend_from_slice(payload);
        out
    }

    #[test]
    fn decode_compute_pipeline_captured_shapes_and_errors() {
        let mut functions = HashMap::new();
        functions.insert(10, make_hosted_stub_function("vs_main", 0));
        functions.insert(19, make_hosted_stub_function("sb_compute", 2));
        functions.insert(170, make_hosted_stub_function("compute_average_luma", 2));

        // 1. Exact captured SpringBoard seq=52 CompactPropertyList (computeFunction=19)
        let seq52_cpl = [0x01u8, 0x00, 0x04, 0x13, 0x00, 0x00, 0x00];
        let (desc52, label52) =
            decode_compute_pipeline_descriptor(&seq52_cpl, &functions).expect("seq=52 CPL");
        assert!(label52.is_empty());
        assert_eq!(desc52.max_total_threads_per_threadgroup, None);
        assert!(!desc52.threadgroup_size_is_multiple_of_execution_width);
        assert!(!desc52.support_indirect_command_buffers);

        // 2. Exact captured backboardd seq=3245 header shape (label="compute_average_luma", computeFunction=170)
        let mut seq3245_cpl = TestCplBuilder::default();
        seq3245_cpl.push_object(2, b"compute_average_luma\0".to_vec());
        seq3245_cpl.push(0, &170u32.to_le_bytes());
        let raw3245 = seq3245_cpl.build();
        assert_eq!(&raw3245[..13], &[
            0x02, 0x02, 0x04, 0x0d, 0x00, 0x00, 0x00, 0x00, 0x04, 0xaa, 0x00, 0x00, 0x00
        ]);
        let (desc3245, label3245) =
            decode_compute_pipeline_descriptor(&raw3245, &functions).expect("seq=3245 CPL");
        assert_eq!(label3245, "compute_average_luma");
        assert!(matches!(desc3245.kernel, StageSource::Function(_)));

        // 3. Full scalar/buffer options (maxTotalThreads=256 vs 0)
        let cb0 = {
            let mut b = TestCplBuilder::default();
            b.push(0, &0u32.to_le_bytes());
            b.push(1, &Mutability::Immutable.as_raw().to_le_bytes());
            b.build()
        };
        let mut full = TestCplBuilder::default();
        full.push(0, &170u32.to_le_bytes());
        full.push(1, &[1]);
        full.push_object(2, b"full_compute\0".to_vec());
        full.push_object(6, build_test_object_list(&[Some(&cb0)]));
        full.push(7, &[1]);
        full.push(8, &256u64.to_le_bytes());
        full.push(10, &1u64.to_le_bytes());
        full.push(12, &[1]);
        let (dfull, lfull) =
            decode_compute_pipeline_descriptor(&full.build(), &functions).expect("full compute CPL");
        assert_eq!(lfull, "full_compute");
        assert!(dfull.threadgroup_size_is_multiple_of_execution_width);
        assert_eq!(dfull.buffers.get(&0), Some(&Mutability::Immutable));
        assert!(dfull.support_indirect_command_buffers);
        assert_eq!(dfull.max_total_threads_per_threadgroup, Some(256));
        assert!(dfull.needs_custom_border_color_samplers);

        // maxTotalThreadsPerThreadgroup = 0 means unset (None)
        let mut zero_max = TestCplBuilder::default();
        zero_max.push(0, &19u32.to_le_bytes());
        zero_max.push(8, &0u64.to_le_bytes());
        let (dz, _) = decode_compute_pipeline_descriptor(&zero_max.build(), &functions)
            .expect("zero maxTotalThreads");
        assert_eq!(dz.max_total_threads_per_threadgroup, None);

        // 4. Error paths: missing tag 0, null ref 0, wrong stage, stageInputDescriptor non-null
        assert!(decode_compute_pipeline_descriptor(&[0], &functions).is_err());
        assert!(decode_compute_pipeline_descriptor(&[1, 0, 4, 0, 0, 0, 0], &functions).is_err());
        assert!(decode_compute_pipeline_descriptor(&[1, 0, 4, 10, 0, 0, 0], &functions).is_err());
        let mut with_stage_in = TestCplBuilder::default();
        with_stage_in.push(0, &19u32.to_le_bytes());
        with_stage_in.push_object(3, vec![0]);
        assert!(decode_compute_pipeline_descriptor(&with_stage_in.build(), &functions).is_err());
    }

    #[test]
    fn live_lavapipe_compute_pipeline_and_dispatch() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let (fn_ref, fn_name, fn_stage) = host
            .new_function(pref, TEST_COMPUTE_WRITE_TAG_AIR)
            .expect("new_function(TEST_COMPUTE_WRITE_TAG_AIR)");
        assert_eq!(fn_name, "write_tag");
        assert_eq!(fn_stage, FunctionStage::Kernel);

        let mut cpl = TestCplBuilder::default();
        cpl.push_object(2, b"write_tag_pipe\0".to_vec());
        cpl.push(0, &fn_ref.to_le_bytes());
        cpl.push(8, &128u64.to_le_bytes());
        let (cp_ref, label, reply24) = host
            .new_compute_pipeline(pref, &cpl.build())
            .expect("new_compute_pipeline");
        assert_ne!(cp_ref, 0);
        assert_eq!(label, "write_tag_pipe");
        assert_eq!(read_u32_le(&reply24, 0), cp_ref);
        assert_eq!(read_u32_le(&reply24, 4), 0);
        let max_threads = read_u16_le(&reply24, 8);
        let exec_width = read_u32_le(&reply24, 10);
        let pad = read_u16_le(&reply24, 22);
        assert_eq!(max_threads, 128);
        assert!(exec_width > 0);
        assert_eq!(pad, 0);

        let queue_ref = host.new_command_queue(pref, 64).expect("queue");
        let memfd = create_memfd_with_bytes("compute-out-shmem", &vec![0u8; 64], 4096);
        let (out_buf_ref, mode) = host
            .new_buffer(pref, 64, 0, 4096, Some(memfd), &[])
            .expect("memfd out buffer");
        assert_eq!(mode, "fd");

        // Segment 0 (keep_open=1): useHeaps(empty), useResources(out_buf WRITE), setPipelineState,
        // setBuffers(out_buf @0), setSamplers(none), setTextures(none)
        let mut use_res_pay = Vec::new();
        use_res_pay.extend_from_slice(&1u32.to_le_bytes());
        use_res_pay.extend_from_slice(&2u32.to_le_bytes()); // WRITE
        use_res_pay.extend_from_slice(&out_buf_ref.to_le_bytes());
        let mut set_buf_pay = Vec::new();
        set_buf_pay.extend_from_slice(&0u32.to_le_bytes());
        set_buf_pay.extend_from_slice(&1u32.to_le_bytes());
        set_buf_pay.extend_from_slice(&out_buf_ref.to_le_bytes());
        set_buf_pay.extend_from_slice(&0u64.to_le_bytes());
        let seg0_cmds = [
            make_cmd_packet(134, &0u32.to_le_bytes()),
            make_cmd_packet(135, &use_res_pay),
            make_cmd_packet(208, &cp_ref.to_le_bytes()),
            make_cmd_packet(203, &set_buf_pay),
            make_cmd_packet(204, &[0u8; 8]),
            make_cmd_packet(206, &[0u8; 8]),
        ]
        .concat();
        let seg0 = build_test_segment_block(1, 0, 1, &seg0_cmds);

        // Segment 1 (is_continuation=1, keep_open=0): dispatchThreadgroups([2,1,1], [4,1,1]) + barrierScope
        let mut disp_pay = Vec::new();
        for v in [2u64, 1, 1, 4, 1, 1] {
            disp_pay.extend_from_slice(&v.to_le_bytes());
        }
        let seg1_cmds = [
            make_cmd_packet(200, &disp_pay),
            make_cmd_packet(215, &1u32.to_le_bytes()),
        ]
        .concat();
        let seg1 = build_test_segment_block(1, 1, 0, &seg1_cmds);

        let res = host
            .submit_command_buffer(pref, queue_ref, 1, 2, &pack_test_segments(&[seg0, seg1]))
            .expect("compute submit with continuation");
        assert_eq!(res.status, 4);
        assert_eq!(res.error, 0);
        assert_eq!(res.passes, 1);
        assert_eq!(res.dispatches, 1);
        assert!(res.gpu_written_buffers.contains(&out_buf_ref));

        let out_bytes = host
            .sync_buffer_out(pref, out_buf_ref, 64)
            .expect("sync_buffer_out");
        let shmem_slice = &host.processes[&pref].buffers[&out_buf_ref]
            .guest_shmem
            .as_ref()
            .expect("guest_shmem present")
            .as_slice()[..64];
        assert_eq!(shmem_slice, out_bytes.as_slice());
        for i in 0..8usize {
            assert_eq!(read_u32_le(&out_bytes, i * 4), 4660 + i as u32, "slot {i}");
        }
        assert!(out_bytes[32..64].iter().all(|&b| b == 0));

        // Second submission: setPipelineState + setBuffers + setBufferOffset(32) + dispatchThreads([4,1,1], [4,1,1])
        let mut set_off_pay = Vec::new();
        set_off_pay.extend_from_slice(&0u32.to_le_bytes());
        set_off_pay.extend_from_slice(&32u64.to_le_bytes());
        let mut disp_threads_pay = Vec::new();
        for v in [4u64, 1, 1, 4, 1, 1] {
            disp_threads_pay.extend_from_slice(&v.to_le_bytes());
        }
        let seg_dt = build_test_segment_block(
            1,
            0,
            0,
            &[
                make_cmd_packet(208, &cp_ref.to_le_bytes()),
                make_cmd_packet(203, &set_buf_pay),
                make_cmd_packet(207, &set_off_pay),
                make_cmd_packet(202, &disp_threads_pay),
            ]
            .concat(),
        );
        let res2 = host
            .submit_command_buffer(pref, queue_ref, 2, 1, &pack_test_segments(&[seg_dt]))
            .expect("dispatchThreads compute submit");
        assert_eq!(res2.status, 4);
        assert_eq!(res2.dispatches, 1);
        let out_bytes2 = host
            .sync_buffer_out(pref, out_buf_ref, 64)
            .expect("sync_buffer_out 2");
        for i in 0..4usize {
            assert_eq!(
                read_u32_le(&out_bytes2, 32 + i * 4),
                4660 + i as u32,
                "offset slot {i}"
            );
        }

        // Error paths: unknown fence 212, unknown compute pipeline 208
        let bad_fence = pack_test_segments(&[build_test_segment_block(
            1,
            0,
            0,
            &make_cmd_packet(212, &999_999u32.to_le_bytes()),
        )]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 3, 1, &bad_fence)
            .is_err());
        let bad_pipe = pack_test_segments(&[build_test_segment_block(
            1,
            0,
            0,
            &make_cmd_packet(208, &999_999u32.to_le_bytes()),
        )]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 4, 1, &bad_pipe)
            .is_err());

        // Delete compute pipeline via op=1006
        assert_eq!(host.delete_object(pref, 1006, u64::from(cp_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1006, u64::from(cp_ref)), Ok(false));

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_texture_view_ex_and_errors() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());

        // Decode roundtrip and payload length validation
        let mut raw_req = [0u8; 32];
        for (i, val) in [11u32, 81, 2, 0, 1, 2, 0, 1].iter().enumerate() {
            raw_req[i * 4..(i + 1) * 4].copy_from_slice(&val.to_le_bytes());
        }
        let decoded = decode_texture_view_ex_req(&raw_req).expect("decode 32B req");
        assert_eq!(
            decoded,
            TextureViewExReq {
                base_ref: 11,
                pixel_format: 81,
                texture_type: 2,
                reserved: 0,
                level_start: 1,
                level_len: 2,
                slice_start: 0,
                slice_len: 1,
            }
        );
        assert!(decode_texture_view_ex_req(&[]).is_err());
        assert!(decode_texture_view_ex_req(&[0u8; 31]).is_err());
        assert!(decode_texture_view_ex_req(&[0u8; 33]).is_err());

        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        // 1. Live capture shape: 594x594 mip=4 -> levels={0,2}, plus non-zero level_start views
        let tex594_raw = make_raw_texture_desc_ex(2, 0x17, 80, 594, 594, 1, 4, 1, 0);
        let (tex594_ref, _, tex594_idx) = host
            .new_texture(pref, &tex594_raw, false)
            .expect("594x594 mip=4 BGRA8Unorm");
        assert_eq!(tex594_idx, Some(1));

        let (v594_ref, v594_idx, v594_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: tex594_ref,
                    pixel_format: 81, // BGRA8Unorm_sRGB
                    texture_type: 2,  // Type2D
                    reserved: 0,
                    level_start: 0,
                    level_len: 2,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("594x594 levels={0,2} view");
        assert_eq!(v594_idx, Some(2));
        assert_eq!(v594_desc.pixel_format, PixelFormat::BGRA8UnormSRGB);
        assert_eq!(v594_desc.texture_type, TextureType::Type2D);
        assert_eq!((v594_desc.width, v594_desc.height, v594_desc.depth), (594, 594, 1));
        assert_eq!(v594_desc.mipmap_level_count, 2);
        assert_eq!(v594_desc.array_length, 1);

        let (v297_ref, v297_idx, v297_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: tex594_ref,
                    pixel_format: 80,
                    texture_type: 2,
                    reserved: 0,
                    level_start: 1,
                    level_len: 2,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("594x594 levels={1,2} view");
        assert_eq!(v297_idx, Some(3));
        assert_eq!((v297_desc.width, v297_desc.height, v297_desc.depth), (297, 297, 1));
        assert_eq!(v297_desc.mipmap_level_count, 2);

        // Chained view over v297_ref: level 1 of 297x297 -> 148x148 mip=1
        let (v148_ref, _, v148_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: v297_ref,
                    pixel_format: 80,
                    texture_type: 2,
                    reserved: 0,
                    level_start: 1,
                    level_len: 1,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("chained level_start=1 view");
        assert_eq!((v148_desc.width, v148_desc.height, v148_desc.depth), (148, 148, 1));
        assert_eq!(v148_desc.mipmap_level_count, 1);

        // 2. Live capture shape: 64x64 mip=1 -> levels={0,1}
        let tex64_raw = make_raw_texture_desc_ex(2, 0x07, 80, 64, 64, 1, 1, 1, 0);
        let (tex64_ref, _, _) = host
            .new_texture(pref, &tex64_raw, false)
            .expect("64x64 mip=1 BGRA8Unorm");
        let (v64_ref, _, v64_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: tex64_ref,
                    pixel_format: 81,
                    texture_type: 2,
                    reserved: 0,
                    level_start: 0,
                    level_len: 1,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("64x64 levels={0,1} sRGB view");
        assert_eq!((v64_desc.width, v64_desc.height, v64_desc.depth), (64, 64, 1));
        assert_eq!(v64_desc.mipmap_level_count, 1);
        assert_eq!(v64_desc.pixel_format, PixelFormat::BGRA8UnormSRGB);

        // 3. Non-zero level_start pixel data verification: 64x64 mip=4 -> view levels={2,2} (16x16)
        let mip64_raw = make_raw_texture_desc_ex(2, 0x17, 80, 64, 64, 1, 4, 1, 0);
        let (mip64_ref, _, _) = host
            .new_texture(pref, &mip64_raw, false)
            .expect("64x64 mip=4");
        let (mip16_ref, _, mip16_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: mip64_ref,
                    pixel_format: 80,
                    texture_type: 2,
                    reserved: 0,
                    level_start: 2,
                    level_len: 2,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("64x64 levels={2,2} view");
        assert_eq!((mip16_desc.width, mip16_desc.height, mip16_desc.depth), (16, 16, 1));
        assert_eq!(mip16_desc.mipmap_level_count, 2);

        let pattern: Vec<u8> = (0..(16 * 16 * 4))
            .map(|i| ((i * 13 + 7) & 0xff) as u8)
            .collect();
        let rep_cmd = build_texture_region_cmd(
            2,
            mip16_ref,
            [0, 0, 0],
            [16, 16, 1],
            0,
            0,
            16 * 4,
            0,
            &pattern,
        );
        host.replace_region(pref, &rep_cmd)
            .expect("replace_region on level_start=2 view level 0");
        let get_base_mip2 =
            build_texture_region_cmd(5, mip64_ref, [0, 0, 0], [16, 16, 1], 2, 0, 16 * 4, 0, &[]);
        let (_, read_back) = host
            .get_bytes(pref, &get_base_mip2, 16 * 16 * 4)
            .expect("get_bytes on base mip=2");
        assert_eq!(read_back, pattern);

        // 4. Cube (6 slices) & Type2DArray (4 slices) & Type3D (16x8x4 mip=3) views
        let cube_raw = make_raw_texture_desc_ex(5, 0x17, 80, 32, 32, 1, 2, 1, 0);
        let (cube_ref, _, _) = host
            .new_texture(pref, &cube_raw, false)
            .expect("32x32 Cube mip=2");
        let (cube_view_ref, _, cube_view_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: cube_ref,
                    pixel_format: 80,
                    texture_type: 5, // Cube
                    reserved: 0,
                    level_start: 0,
                    level_len: 2,
                    slice_start: 0,
                    slice_len: 6,
                },
            )
            .expect("Cube full 6-slice view");
        assert_eq!(cube_view_desc.texture_type, TextureType::Cube);
        assert_eq!(cube_view_desc.array_length, 1);

        let (cube_face_ref, _, cube_face_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: cube_ref,
                    pixel_format: 80,
                    texture_type: 2, // Type2D face view
                    reserved: 0,
                    level_start: 1,
                    level_len: 1,
                    slice_start: 3,
                    slice_len: 1,
                },
            )
            .expect("Cube face 3 level 1 as Type2D");
        assert_eq!(cube_face_desc.texture_type, TextureType::Type2D);
        assert_eq!((cube_face_desc.width, cube_face_desc.height), (16, 16));
        assert_eq!(cube_face_desc.array_length, 1);

        let arr_raw = make_raw_texture_desc_ex(3, 0x17, 80, 16, 16, 1, 2, 4, 0);
        let (arr_ref, _, _) = host
            .new_texture(pref, &arr_raw, false)
            .expect("16x16 Type2DArray len=4");
        let (arr_sub_ref, _, arr_sub_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: arr_ref,
                    pixel_format: 80,
                    texture_type: 3, // Type2DArray
                    reserved: 0,
                    level_start: 1,
                    level_len: 1,
                    slice_start: 1,
                    slice_len: 2,
                },
            )
            .expect("Type2DArray slice subrange");
        assert_eq!(arr_sub_desc.texture_type, TextureType::Type2DArray);
        assert_eq!((arr_sub_desc.width, arr_sub_desc.height), (8, 8));
        assert_eq!(arr_sub_desc.array_length, 2);

        let tex3d_raw = make_raw_texture_desc_ex(7, 0x17, 80, 16, 8, 4, 3, 1, 0);
        let (tex3d_ref, _, _) = host
            .new_texture(pref, &tex3d_raw, false)
            .expect("16x8x4 Type3D mip=3");
        let (v3d_ref, _, v3d_desc) = host
            .new_texture_view_ex(
                pref,
                &TextureViewExReq {
                    base_ref: tex3d_ref,
                    pixel_format: 80,
                    texture_type: 7, // Type3D
                    reserved: 0,
                    level_start: 1,
                    level_len: 2,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .expect("Type3D level_start=1 view");
        assert_eq!(v3d_desc.texture_type, TextureType::Type3D);
        assert_eq!((v3d_desc.width, v3d_desc.height, v3d_desc.depth), (8, 4, 2));
        assert_eq!(v3d_desc.mipmap_level_count, 2);
        assert_eq!(v3d_desc.array_length, 1);

        // 5. Truthful error paths (must not leak texture indices)
        let bad_cases = [
            // level_len == 0
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: 0,
                level_len: 0,
                slice_start: 0,
                slice_len: 1,
            },
            // slice_len == 0
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 0,
            },
            // out-of-range levels
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: 3,
                level_len: 2,
                slice_start: 0,
                slice_len: 1,
            },
            // level overflow
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: u32::MAX,
                level_len: 1,
                slice_start: 0,
                slice_len: 1,
            },
            // out-of-range slices on 2D
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 2,
            },
            // out-of-range slices on Cube (6 slices)
            TextureViewExReq {
                base_ref: cube_ref,
                pixel_format: 80,
                texture_type: 5,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 7,
            },
            // invalid slice count for Cube (5 != 6)
            TextureViewExReq {
                base_ref: cube_ref,
                pixel_format: 80,
                texture_type: 5,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 5,
            },
            // out-of-range slices on 3D
            TextureViewExReq {
                base_ref: tex3d_ref,
                pixel_format: 80,
                texture_type: 7,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 1,
                slice_len: 1,
            },
            // invalid texture_type
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 80,
                texture_type: 99,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 1,
            },
            // invalid pixel_format
            TextureViewExReq {
                base_ref: tex594_ref,
                pixel_format: 0xdead,
                texture_type: 2,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 1,
            },
            // unknown base_ref
            TextureViewExReq {
                base_ref: 999_999,
                pixel_format: 80,
                texture_type: 2,
                reserved: 0,
                level_start: 0,
                level_len: 1,
                slice_start: 0,
                slice_len: 1,
            },
        ];
        for (idx, bad) in bad_cases.iter().enumerate() {
            assert!(
                host.new_texture_view_ex(pref, bad).is_err(),
                "bad case {idx} should fail"
            );
        }
        assert!(host
            .new_texture_view_ex(
                999_999,
                &TextureViewExReq {
                    base_ref: tex594_ref,
                    pixel_format: 80,
                    texture_type: 2,
                    reserved: 0,
                    level_start: 0,
                    level_len: 1,
                    slice_start: 0,
                    slice_len: 1,
                },
            )
            .is_err());

        // Verify no index was leaked during all the bad cases: next valid allocation gets sequential idx
        let free_before = host.texture_indices.free.len();
        assert_eq!(host.delete_object(pref, 1001, u64::from(v594_ref)), Ok(true));
        assert_eq!(host.texture_indices.free.len(), free_before + 1);

        for r in [
            v297_ref,
            v148_ref,
            v64_ref,
            mip16_ref,
            cube_view_ref,
            cube_face_ref,
            arr_sub_ref,
            v3d_ref,
            tex594_ref,
            tex64_ref,
            mip64_ref,
            cube_ref,
            arr_ref,
            tex3d_ref,
        ] {
            assert_eq!(host.delete_object(pref, 1001, u64::from(r)), Ok(true));
        }

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }

    #[test]
    fn live_lavapipe_fence_lifecycle_and_errors() {
        let _guard = LIVE_VULKAN_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let mut host = VulkanHost::open(None).expect("VulkanHost::open");
        let pref = host.new_process();

        let queue_ref = host.new_command_queue(pref, 64).expect("queue");
        let fence_ref = host.new_fence(pref).expect("new_fence");
        let tex_raw = make_raw_texture_desc(2, 0x07, 80, 4, 4, 1, 0);
        let (tex_ref, _, _) = host.new_texture(pref, &tex_raw, false).expect("4x4 BGRA8Unorm");

        let mut render_fence_pay = [0u8; 8];
        render_fence_pay[0..4].copy_from_slice(&fence_ref.to_le_bytes());
        render_fence_pay[4..8].copy_from_slice(&3u32.to_le_bytes());

        let seg_blit_upd = build_test_segment_block(
            2,
            0,
            0,
            &make_cmd_packet(316, &fence_ref.to_le_bytes()),
        );
        let mut seg_render_body = build_test_render_pass_clear_cmd(tex_ref, 4, 4, [0.0, 0.0, 0.0, 1.0]);
        seg_render_body.extend_from_slice(&make_cmd_packet(25, &render_fence_pay));
        seg_render_body.extend_from_slice(&make_cmd_packet(24, &render_fence_pay));
        let seg_render = build_test_segment_block(0, 0, 0, &seg_render_body);
        let seg_compute = build_test_segment_block(
            1,
            0,
            0,
            &[
                make_cmd_packet(213, &fence_ref.to_le_bytes()),
                make_cmd_packet(212, &fence_ref.to_le_bytes()),
            ]
            .concat(),
        );
        let seg_blit_wait = build_test_segment_block(
            2,
            0,
            0,
            &make_cmd_packet(317, &fence_ref.to_le_bytes()),
        );

        let payload = pack_test_segments(&[seg_blit_upd, seg_render, seg_compute, seg_blit_wait]);
        let res = host
            .submit_command_buffer(pref, queue_ref, 1, 4, &payload)
            .expect("fence across blit/render/compute encoders succeeds");
        assert_eq!(res.status, 4);
        assert_eq!(res.error, 0);
        assert_eq!(res.passes, 4);

        let mut bad_render_pay = [0u8; 8];
        bad_render_pay[0..4].copy_from_slice(&999_999u32.to_le_bytes());
        bad_render_pay[4..8].copy_from_slice(&1u32.to_le_bytes());
        let mut bad_render_body = build_test_render_pass_clear_cmd(tex_ref, 4, 4, [0.0, 0.0, 0.0, 1.0]);
        bad_render_body.extend_from_slice(&make_cmd_packet(24, &bad_render_pay));
        let bad_render = pack_test_segments(&[build_test_segment_block(0, 0, 0, &bad_render_body)]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 2, 1, &bad_render)
            .unwrap_err()
            .contains("unknown fence ref 999999"));

        let bad_blit = pack_test_segments(&[build_test_segment_block(
            2,
            0,
            0,
            &make_cmd_packet(317, &999_999u32.to_le_bytes()),
        )]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 3, 1, &bad_blit)
            .unwrap_err()
            .contains("unknown fence ref 999999"));

        assert_eq!(host.delete_object(pref, 1009, u64::from(fence_ref)), Ok(true));
        assert_eq!(host.delete_object(pref, 1009, u64::from(fence_ref)), Ok(false));

        let mut deleted_render_body = build_test_render_pass_clear_cmd(tex_ref, 4, 4, [0.0, 0.0, 0.0, 1.0]);
        deleted_render_body.extend_from_slice(&make_cmd_packet(24, &render_fence_pay));
        let deleted_render = pack_test_segments(&[build_test_segment_block(0, 0, 0, &deleted_render_body)]);
        assert!(host
            .submit_command_buffer(pref, queue_ref, 4, 1, &deleted_render)
            .is_err());

        assert!(host.release_process(pref));
        assert!(host.shutdown());
    }
}
