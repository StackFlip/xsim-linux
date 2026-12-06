use metal2vulkan_runtime::{
    BindingAccess, BlitCommandEncoder, BlitOption, Buffer, BufferLayout, ClearColor, CommandBuffer,
    ComputeCommandEncoder, CullMode, DepthClipMode, DispatchType, Fence, IndexBuffer, IndexType,
    LoadAction, MultisampleDepthResolveFilter, MultisampleStencilResolveFilter, PrimitiveType,
    Region, RenderCommandEncoder, RenderPassDescriptor, Resource, ResourceUsage, SamplerState,
    ScissorRect, StoreAction, Texture, TexturePlace, TriangleFillMode, Viewport,
    VisibilityResultMode, Winding, MAX_COLOR_ATTACHMENTS,
};

use crate::backend::{
    read_f32_le, read_f64_le, read_i16_le, read_i64_le, read_u16_le, read_u32_le, read_u64_le,
    u64_to_u32, ProcessState,
};

pub(crate) struct ExecutionReport {
    pub passes: usize,
    pub draws: usize,
    pub blits: usize,
    pub dispatches: usize,
    pub gpu_written_buffers: Vec<u32>,
    pub gpu_written_textures: Vec<u32>,
}

struct ActiveComputeEncoder {
    enc: ComputeCommandEncoder,
    pipeline_ref: Option<u32>,
    bound_buffers: [Option<u32>; 31],
    bound_textures: [Option<u32>; 128],
}

enum ActiveEncoder {
    Render(RenderCommandEncoder),
    Compute(ActiveComputeEncoder),
    Blit(BlitCommandEncoder),
}

#[derive(Clone, Copy)]
enum ShaderStage {
    Vertex,
    Fragment,
}

/// Unpack and record `segment_count` MetalSerializer segments into `cb`.
pub(crate) fn execute_segments(
    cb: &CommandBuffer,
    proc: &ProcessState,
    segment_count: usize,
    payload: &[u8],
) -> Result<ExecutionReport, String> {
    let min_bytes = segment_count
        .checked_mul(4)
        .ok_or_else(|| "submit_command_buffer: segment_count overflows".to_string())?;
    if min_bytes > payload.len() {
        return Err(format!(
            "submit_command_buffer: payload len {} too small for {segment_count} segment headers",
            payload.len()
        ));
    }

    let mut report = ExecutionReport {
        passes: 0,
        draws: 0,
        blits: 0,
        dispatches: 0,
        gpu_written_buffers: Vec::new(),
        gpu_written_textures: Vec::new(),
    };
    let mut active: Option<ActiveEncoder> = None;
    let mut pay_off = 0usize;

    for seg_idx in 0..segment_count {
        if pay_off + 4 > payload.len() {
            return Err(format!(
                "submit_command_buffer: truncated segment {seg_idx} length header at {pay_off}"
            ));
        }
        let seg_len = read_u32_le(payload, pay_off) as usize;
        pay_off += 4;
        let seg_end = pay_off
            .checked_add(seg_len)
            .ok_or_else(|| format!("submit_command_buffer: segment {seg_idx} length overflow"))?;
        if seg_end > payload.len() {
            return Err(format!(
                "submit_command_buffer: segment {seg_idx} len {seg_len} exceeds payload len {}",
                payload.len()
            ));
        }
        let seg = &payload[pay_off..seg_end];
        pay_off = seg_end;

        execute_segment_blocks(cb, proc, seg_idx, seg, &mut active, &mut report)?;
    }

    if pay_off != payload.len() {
        return Err(format!(
            "submit_command_buffer: {} trailing bytes after {segment_count} segments",
            payload.len() - pay_off
        ));
    }

    close_active_encoder(&mut active);
    Ok(report)
}

fn close_active_encoder(active: &mut Option<ActiveEncoder>) {
    match active.take() {
        Some(ActiveEncoder::Render(enc)) => enc.end_encoding(),
        Some(ActiveEncoder::Compute(state)) => state.enc.end_encoding(),
        Some(ActiveEncoder::Blit(enc)) => enc.end_encoding(),
        None => {}
    }
}

fn execute_segment_blocks(
    cb: &CommandBuffer,
    proc: &ProcessState,
    seg_idx: usize,
    seg: &[u8],
    active: &mut Option<ActiveEncoder>,
    report: &mut ExecutionReport,
) -> Result<(), String> {
    if seg.len() < 8 {
        return Err(format!(
            "segment {seg_idx}: len {} shorter than 8-byte segment header",
            seg.len()
        ));
    }
    // Apple `_MTLDeserializer decodeSegments:lengths:count:into:` reads `header.h0` (`used_bytes`)
    // and truncates each segment unconditionally (`[iterator truncateTo:header.h0]`), ignoring
    // stale non-zero bytes left past `used_bytes` when `MTLSimCommandStoragePool` reuses slabs.
    let used_bytes = read_u32_le(seg, 0) as usize;
    let encoder_type = seg[4];
    let is_continuation = seg[5];
    let keep_open = seg[6];
    if used_bytes < 8 {
        return Err(format!(
            "segment {seg_idx} block at 0: invalid used_bytes {used_bytes}"
        ));
    }
    if used_bytes > seg.len() {
        return Err(format!(
            "segment {seg_idx} block at 0: used_bytes {used_bytes} exceeds segment len {}",
            seg.len()
        ));
    }
    let block = &seg[8..used_bytes];

    match encoder_type {
        0 => execute_render_block(
            cb,
            proc,
            seg_idx,
            block,
            is_continuation != 0,
            keep_open != 0,
            active,
            report,
        )?,
        1 => execute_compute_block(
            cb,
            proc,
            seg_idx,
            block,
            is_continuation != 0,
            keep_open != 0,
            active,
            report,
        )?,
        2 => execute_blit_block(
            cb,
            proc,
            seg_idx,
            block,
            is_continuation != 0,
            keep_open != 0,
            active,
            report,
        )?,
        3 => {
            return Err(format!("unsupported encoder_type {encoder_type}"));
        }
        other => {
            return Err(format!("unsupported encoder_type {other}"));
        }
    }
    Ok(())
}

fn next_command<'a>(
    block: &'a [u8],
    off: &mut usize,
    ctx: &str,
) -> Result<Option<(u32, &'a [u8])>, String> {
    if *off == block.len() {
        return Ok(None);
    }
    if *off + 8 > block.len() {
        return Err(format!(
            "{ctx}: truncated command header at {off} (block len {})",
            block.len()
        ));
    }
    let cmd_id = read_u32_le(block, *off);
    let total_size = read_u32_le(block, *off + 4) as usize;
    if total_size < 8 {
        return Err(format!(
            "{ctx}: command {cmd_id} at {off} has invalid totalSize {total_size}"
        ));
    }
    let end = off
        .checked_add(total_size)
        .ok_or_else(|| format!("{ctx}: command {cmd_id} totalSize overflow"))?;
    if end > block.len() {
        return Err(format!(
            "{ctx}: command {cmd_id} totalSize {total_size} at {off} exceeds block len {}",
            block.len()
        ));
    }
    let pay = &block[*off + 8..end];
    *off = end;
    Ok(Some((cmd_id, pay)))
}

fn require_len(pay: &[u8], min_len: usize, cmd_id: u32) -> Result<(), String> {
    if pay.len() < min_len {
        return Err(format!(
            "cmd {cmd_id}: expected >= {min_len} payload bytes, got {}",
            pay.len()
        ));
    }
    Ok(())
}

fn lookup_buffer<'a>(proc: &'a ProcessState, buf_ref: u32, field: &str) -> Result<&'a Buffer, String> {
    proc.buffers
        .get(&buf_ref)
        .map(|h| &h.buffer)
        .ok_or_else(|| format!("{field}: unknown buffer ref {buf_ref}"))
}

fn lookup_texture<'a>(proc: &'a ProcessState, tex_ref: u32, field: &str) -> Result<&'a Texture, String> {
    proc.textures
        .get(&tex_ref)
        .map(|h| &h.texture)
        .ok_or_else(|| format!("{field}: unknown texture ref {tex_ref}"))
}

fn opt_buffer<'a>(proc: &'a ProcessState, buf_ref: u32, field: &str) -> Result<Option<&'a Buffer>, String> {
    if buf_ref == 0 {
        Ok(None)
    } else {
        Ok(Some(lookup_buffer(proc, buf_ref, field)?))
    }
}

fn opt_texture<'a>(proc: &'a ProcessState, tex_ref: u32, field: &str) -> Result<Option<&'a Texture>, String> {
    if tex_ref == 0 {
        Ok(None)
    } else {
        Ok(Some(lookup_texture(proc, tex_ref, field)?))
    }
}

fn lookup_fence<'a>(proc: &'a ProcessState, fence_ref: u32, field: &str) -> Result<&'a Fence, String> {
    proc.fences
        .get(&fence_ref)
        .ok_or_else(|| format!("{field}: unknown fence ref {fence_ref}"))
}

fn map_load_action(raw: u16) -> Result<LoadAction, String> {
    match raw {
        0 => Ok(LoadAction::DontCare),
        1 => Ok(LoadAction::Load),
        2 => Ok(LoadAction::Clear),
        other => Err(format!("invalid MTLLoadAction {other}")),
    }
}

fn map_store_action(raw: u64) -> Result<StoreAction, String> {
    match raw {
        0 => Ok(StoreAction::DontCare),
        1 => Ok(StoreAction::Store),
        2 => Ok(StoreAction::MultisampleResolve),
        3 => Ok(StoreAction::StoreAndMultisampleResolve),
        4 => Ok(StoreAction::Unknown),
        5 => Ok(StoreAction::CustomSampleDepthStore),
        other => Err(format!("invalid MTLStoreAction {other}")),
    }
}

fn map_depth_resolve_filter(raw: u16) -> Result<MultisampleDepthResolveFilter, String> {
    match raw {
        0 => Ok(MultisampleDepthResolveFilter::Sample0),
        1 => Ok(MultisampleDepthResolveFilter::Min),
        2 => Ok(MultisampleDepthResolveFilter::Max),
        other => Err(format!("invalid MTLMultisampleDepthResolveFilter {other}")),
    }
}

fn map_stencil_resolve_filter(raw: u16) -> Result<MultisampleStencilResolveFilter, String> {
    match raw {
        0 => Ok(MultisampleStencilResolveFilter::Sample0),
        1 => Ok(MultisampleStencilResolveFilter::DepthResolvedSample),
        other => Err(format!("invalid MTLMultisampleStencilResolveFilter {other}")),
    }
}

fn map_visibility_mode(raw: u64) -> Result<VisibilityResultMode, String> {
    match raw {
        0 => Ok(VisibilityResultMode::Disabled),
        1 => Ok(VisibilityResultMode::Boolean),
        2 => Ok(VisibilityResultMode::Counting),
        other => Err(format!("invalid MTLVisibilityResultMode {other}")),
    }
}

fn map_blit_option(raw: u32) -> Result<BlitOption, String> {
    match raw {
        0 => Ok(BlitOption::None),
        1 => Ok(BlitOption::DepthFromDepthStencil),
        2 => Ok(BlitOption::StencilFromDepthStencil),
        other => Err(format!("unsupported MTLBlitOption 0x{other:x}")),
    }
}

fn read_u64_triple_u32(pay: &[u8], off: usize, field: &str) -> Result<[u32; 3], String> {
    Ok([
        u64_to_u32(read_u64_le(pay, off), field)?,
        u64_to_u32(read_u64_le(pay, off + 8), field)?,
        u64_to_u32(read_u64_le(pay, off + 16), field)?,
    ])
}

fn decode_render_pass_descriptor(
    pay: &[u8],
    proc: &ProcessState,
    gpu_written_buffers: &mut Vec<u32>,
    gpu_written_textures: &mut Vec<u32>,
) -> Result<RenderPassDescriptor, String> {
    if pay.len() != 584 {
        return Err(format!(
            "render pass cmd 26: expected 584 payload bytes, got {}",
            pay.len()
        ));
    }

    let mut desc = RenderPassDescriptor::default();
    let mut has_attachment = false;

    let depth_tex_ref = read_u32_le(pay, 0x00);
    if depth_tex_ref != 0 {
        has_attachment = true;
        let tex = lookup_texture(proc, depth_tex_ref, "renderPass.depthAttachment.texture")?;
        let resolve_tex = opt_texture(
            proc,
            read_u32_le(pay, 0x04),
            "renderPass.depthAttachment.resolveTexture",
        )?;
        desc.depth_attachment.texture = Some(tex.clone());
        desc.depth_attachment.resolve_texture = resolve_tex.cloned();
        desc.depth_attachment.level = u32::from(read_u16_le(pay, 0x08));
        desc.depth_attachment.slice = u32::from(read_u16_le(pay, 0x0a));
        desc.depth_attachment.resolve_level = u32::from(read_u16_le(pay, 0x0e));
        desc.depth_attachment.resolve_slice = u32::from(read_u16_le(pay, 0x10));
        desc.depth_attachment.resolve_depth_plane = u32::from(read_u16_le(pay, 0x12));
        desc.depth_attachment.load_action = map_load_action(read_u16_le(pay, 0x14))?;
        desc.depth_attachment.store_action =
            map_store_action(u64::from(read_u16_le(pay, 0x16)))?;
        desc.depth_attachment.clear_depth = read_f64_le(pay, 0x1c);
        desc.depth_attachment.depth_resolve_filter =
            map_depth_resolve_filter(read_u16_le(pay, 0x24))?;
    }

    let stencil_tex_ref = read_u32_le(pay, 0x28);
    if stencil_tex_ref != 0 {
        has_attachment = true;
        let tex = lookup_texture(proc, stencil_tex_ref, "renderPass.stencilAttachment.texture")?;
        let resolve_tex = opt_texture(
            proc,
            read_u32_le(pay, 0x2c),
            "renderPass.stencilAttachment.resolveTexture",
        )?;
        desc.stencil_attachment.texture = Some(tex.clone());
        desc.stencil_attachment.resolve_texture = resolve_tex.cloned();
        desc.stencil_attachment.level = u32::from(read_u16_le(pay, 0x30));
        desc.stencil_attachment.slice = u32::from(read_u16_le(pay, 0x32));
        desc.stencil_attachment.resolve_level = u32::from(read_u16_le(pay, 0x36));
        desc.stencil_attachment.resolve_slice = u32::from(read_u16_le(pay, 0x38));
        desc.stencil_attachment.resolve_depth_plane = u32::from(read_u16_le(pay, 0x3a));
        desc.stencil_attachment.load_action = map_load_action(read_u16_le(pay, 0x3c))?;
        desc.stencil_attachment.store_action =
            map_store_action(u64::from(read_u16_le(pay, 0x3e)))?;
        desc.stencil_attachment.clear_stencil = read_u32_le(pay, 0x44);
        desc.stencil_attachment.stencil_resolve_filter =
            map_stencil_resolve_filter(read_u16_le(pay, 0x48))?;
    }

    for i in 0..MAX_COLOR_ATTACHMENTS {
        let base = 0x4c + i * 60;
        let tex_ref = read_u32_le(pay, base);
        if tex_ref == 0 {
            continue;
        }
        has_attachment = true;
        let tex = lookup_texture(proc, tex_ref, "renderPass.colorAttachment.texture")?;
        let resolve_tex_ref = read_u32_le(pay, base + 0x04);
        let resolve_tex = opt_texture(
            proc,
            resolve_tex_ref,
            "renderPass.colorAttachment.resolveTexture",
        )?;
        gpu_written_textures.push(tex_ref);
        if resolve_tex_ref != 0 {
            gpu_written_textures.push(resolve_tex_ref);
        }
        let ca = &mut desc.color_attachments[i];
        ca.texture = Some(tex.clone());
        ca.resolve_texture = resolve_tex.cloned();
        ca.level = u32::from(read_u16_le(pay, base + 0x08));
        ca.slice = u32::from(read_u16_le(pay, base + 0x0a));
        ca.depth_plane = u32::from(read_u16_le(pay, base + 0x0c));
        ca.resolve_level = u32::from(read_u16_le(pay, base + 0x0e));
        ca.resolve_slice = u32::from(read_u16_le(pay, base + 0x10));
        ca.resolve_depth_plane = u32::from(read_u16_le(pay, base + 0x12));
        ca.load_action = map_load_action(read_u16_le(pay, base + 0x14))?;
        ca.store_action = map_store_action(u64::from(read_u16_le(pay, base + 0x16)))?;
        ca.clear_color = ClearColor::new(
            read_f64_le(pay, base + 0x1c),
            read_f64_le(pay, base + 0x24),
            read_f64_le(pay, base + 0x2c),
            read_f64_le(pay, base + 0x34),
        );
    }

    let vis_ref = read_u32_le(pay, 0x22c);
    if vis_ref != 0 {
        let buf = lookup_buffer(proc, vis_ref, "renderPass.visibilityResultBuffer")?;
        desc.visibility_result_buffer = Some(buf.clone());
        gpu_written_buffers.push(vis_ref);
    }

    desc.render_target_array_length =
        u64_to_u32(read_u64_le(pay, 0x230), "renderTargetArrayLength")?;
    desc.render_target_width = u64_to_u32(read_u64_le(pay, 0x238), "renderTargetWidth")?;
    desc.render_target_height = u64_to_u32(read_u64_le(pay, 0x240), "renderTargetHeight")?;

    if !has_attachment && desc.render_target_width > 0 && desc.render_target_height > 0 {
        desc.default_raster_sample_count = 1;
    }

    Ok(desc)
}

#[allow(clippy::too_many_arguments)]
fn execute_render_block(
    cb: &CommandBuffer,
    proc: &ProcessState,
    seg_idx: usize,
    block: &[u8],
    is_continuation: bool,
    keep_open: bool,
    active: &mut Option<ActiveEncoder>,
    report: &mut ExecutionReport,
) -> Result<(), String> {
    let ctx = format!("render seg {seg_idx}");
    let mut boff = 0usize;

    let mut enc = if is_continuation {
        match active.take() {
            Some(ActiveEncoder::Render(enc)) => enc,
            Some(ActiveEncoder::Compute(_)) => {
                return Err(format!(
                    "{ctx}: render continuation arrived while compute encoder is open"
                ));
            }
            Some(ActiveEncoder::Blit(_)) => {
                return Err(format!(
                    "{ctx}: render continuation arrived while blit encoder is open"
                ));
            }
            None => {
                return Err(format!(
                    "{ctx}: render continuation with no active render encoder"
                ));
            }
        }
    } else {
        if active.is_some() {
            return Err(format!(
                "{ctx}: new render encoder started while previous encoder is still open"
            ));
        }
        let Some((cmd_id, pay)) = next_command(block, &mut boff, &ctx)? else {
            return Err(format!(
                "{ctx}: non-continuation render block missing cmd 26 header"
            ));
        };
        if cmd_id != 26 {
            return Err(format!(
                "{ctx}: non-continuation render block must start with cmd 26, got {cmd_id}"
            ));
        }
        let rp_desc = decode_render_pass_descriptor(
            pay,
            proc,
            &mut report.gpu_written_buffers,
            &mut report.gpu_written_textures,
        )?;
        report.passes += 1;
        cb.render_command_encoder(&rp_desc)
            .map_err(|e| format!("{ctx}: render_command_encoder failed: {e}"))?
    };

    while let Some((cmd_id, pay)) = next_command(block, &mut boff, &ctx)? {
        execute_render_command(&mut enc, proc, cmd_id, pay, report)?;
    }

    if keep_open {
        *active = Some(ActiveEncoder::Render(enc));
    } else {
        enc.end_encoding();
    }
    Ok(())
}

fn map_enum<T>(raw: u32, name: &str) -> Result<T, String>
where
    T: TryFrom<u32>,
    T::Error: std::fmt::Display,
{
    T::try_from(raw).map_err(|e| format!("invalid {name} {raw}: {e}"))
}

fn read_viewport(pay: &[u8], off: usize) -> Viewport {
    Viewport {
        origin_x: read_f64_le(pay, off),
        origin_y: read_f64_le(pay, off + 8),
        width: read_f64_le(pay, off + 16),
        height: read_f64_le(pay, off + 24),
        znear: read_f64_le(pay, off + 32),
        zfar: read_f64_le(pay, off + 40),
    }
}

fn read_scissor_rect(pay: &[u8], off: usize) -> ScissorRect {
    ScissorRect {
        x: read_u64_le(pay, off),
        y: read_u64_le(pay, off + 8),
        width: read_u64_le(pay, off + 16),
        height: read_u64_le(pay, off + 24),
    }
}

fn lookup_opt_sampler<'a>(
    proc: &'a ProcessState,
    samp_ref: u32,
    cmd_id: u32,
) -> Result<Option<&'a SamplerState>, String> {
    if samp_ref == 0 {
        Ok(None)
    } else {
        Ok(Some(
            &proc
                .samplers
                .get(&samp_ref)
                .ok_or_else(|| format!("cmd {cmd_id}: unknown sampler ref {samp_ref}"))?
                .sampler,
        ))
    }
}

fn validate_u32_list(
    cmd_id: u32,
    pay: &[u8],
    header_bytes: usize,
    what: &str,
) -> Result<usize, String> {
    require_len(pay, header_bytes, cmd_id)?;
    let count = read_u32_le(pay, 0) as usize;
    let need = count
        .checked_mul(4)
        .and_then(|n| n.checked_add(header_bytes))
        .ok_or_else(|| format!("cmd {cmd_id}: {what} len overflow"))?;
    require_len(pay, need, cmd_id)?;
    Ok(count)
}

fn for_each_buffer_binding(
    cmd_id: u32,
    pay: &[u8],
    mut f: impl FnMut(u32, u32, u64) -> Result<(), String>,
) -> Result<(), String> {
    require_len(pay, 8, cmd_id)?;
    let loc = read_u32_le(pay, 0);
    let len = read_u32_le(pay, 4) as usize;
    let need = len
        .checked_mul(12)
        .and_then(|n| n.checked_add(8))
        .ok_or_else(|| format!("cmd {cmd_id}: buffer list len overflow"))?;
    require_len(pay, need, cmd_id)?;
    for i in 0..len {
        let entry = 8 + i * 12;
        let buf_ref = read_u32_le(pay, entry);
        let offset = read_u64_le(pay, entry + 4);
        let slot = loc
            .checked_add(i as u32)
            .ok_or_else(|| format!("cmd {cmd_id}: buffer slot overflow"))?;
        f(slot, buf_ref, offset)?;
    }
    Ok(())
}

fn for_each_sampler_binding(
    cmd_id: u32,
    pay: &[u8],
    mut f: impl FnMut(u32, u32) -> Result<(), String>,
) -> Result<(), String> {
    require_len(pay, 8, cmd_id)?;
    let loc = read_u32_le(pay, 0);
    let len = read_u32_le(pay, 4) as usize;
    let need = len
        .checked_mul(4)
        .and_then(|n| n.checked_add(8))
        .ok_or_else(|| format!("cmd {cmd_id}: sampler list len overflow"))?;
    require_len(pay, need, cmd_id)?;
    for i in 0..len {
        let samp_ref = read_u32_le(pay, 8 + i * 4);
        let slot = loc
            .checked_add(i as u32)
            .ok_or_else(|| format!("cmd {cmd_id}: sampler slot overflow"))?;
        f(slot, samp_ref)?;
    }
    Ok(())
}

fn for_each_sampler_lod_binding(
    cmd_id: u32,
    pay: &[u8],
    mut f: impl FnMut(u32, u32, f32, f32) -> Result<(), String>,
) -> Result<(), String> {
    require_len(pay, 8, cmd_id)?;
    let loc = read_u32_le(pay, 0);
    let len = read_u32_le(pay, 4) as usize;
    let need = len
        .checked_mul(12)
        .and_then(|n| n.checked_add(8))
        .ok_or_else(|| format!("cmd {cmd_id}: sampler LOD list len overflow"))?;
    require_len(pay, need, cmd_id)?;
    for i in 0..len {
        let entry = 8 + i * 12;
        let samp_ref = read_u32_le(pay, entry);
        let min_lod = read_f32_le(pay, entry + 4);
        let max_lod = read_f32_le(pay, entry + 8);
        let slot = loc
            .checked_add(i as u32)
            .ok_or_else(|| format!("cmd {cmd_id}: sampler slot overflow"))?;
        f(slot, samp_ref, min_lod, max_lod)?;
    }
    Ok(())
}

fn for_each_texture_binding(
    cmd_id: u32,
    pay: &[u8],
    mut f: impl FnMut(u32, u32) -> Result<(), String>,
) -> Result<(), String> {
    require_len(pay, 8, cmd_id)?;
    let loc = read_u32_le(pay, 0);
    let len = read_u32_le(pay, 4) as usize;
    let need = len
        .checked_mul(4)
        .and_then(|n| n.checked_add(8))
        .ok_or_else(|| format!("cmd {cmd_id}: texture list len overflow"))?;
    require_len(pay, need, cmd_id)?;
    for i in 0..len {
        let tex_ref = read_u32_le(pay, 8 + i * 4);
        let slot = loc
            .checked_add(i as u32)
            .ok_or_else(|| format!("cmd {cmd_id}: texture slot overflow"))?;
        f(slot, tex_ref)?;
    }
    Ok(())
}

fn bind_buffers(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    stage: ShaderStage,
    cmd_id: u32,
    pay: &[u8],
) -> Result<(), String> {
    for_each_buffer_binding(cmd_id, pay, |slot, buf_ref, offset| {
        let buf = opt_buffer(proc, buf_ref, "setBuffers")?;
        match stage {
            ShaderStage::Vertex => enc.set_vertex_buffer(buf, offset, slot),
            ShaderStage::Fragment => enc.set_fragment_buffer(buf, offset, slot),
        }
        .map_err(|e| format!("cmd {cmd_id} slot {slot}: {e}"))
    })
}

fn bind_samplers(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    stage: ShaderStage,
    cmd_id: u32,
    pay: &[u8],
) -> Result<(), String> {
    for_each_sampler_binding(cmd_id, pay, |slot, samp_ref| {
        let samp = lookup_opt_sampler(proc, samp_ref, cmd_id)?;
        match stage {
            ShaderStage::Vertex => enc.set_vertex_sampler_state(samp, slot),
            ShaderStage::Fragment => enc.set_fragment_sampler_state(samp, slot),
        }
        .map_err(|e| format!("cmd {cmd_id} slot {slot}: {e}"))
    })
}

fn bind_samplers_lod(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    stage: ShaderStage,
    cmd_id: u32,
    pay: &[u8],
) -> Result<(), String> {
    for_each_sampler_lod_binding(cmd_id, pay, |slot, samp_ref, min_lod, max_lod| {
        let samp = lookup_opt_sampler(proc, samp_ref, cmd_id)?;
        match stage {
            ShaderStage::Vertex => {
                enc.set_vertex_sampler_state_with_lod_clamps(samp, min_lod, max_lod, slot)
            }
            ShaderStage::Fragment => {
                enc.set_fragment_sampler_state_with_lod_clamps(samp, min_lod, max_lod, slot)
            }
        }
        .map_err(|e| format!("cmd {cmd_id} slot {slot}: {e}"))
    })
}

fn bind_single_sampler_lod(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    stage: ShaderStage,
    cmd_id: u32,
    pay: &[u8],
) -> Result<(), String> {
    require_len(pay, 20, cmd_id)?;
    let samp_ref = read_u32_le(pay, 0);
    let min_lod = read_f32_le(pay, 4);
    let max_lod = read_f32_le(pay, 8);
    let _bias = read_f32_le(pay, 12);
    let index = read_u32_le(pay, 16);
    let samp = lookup_opt_sampler(proc, samp_ref, cmd_id)?;
    match stage {
        ShaderStage::Vertex => {
            enc.set_vertex_sampler_state_with_lod_clamps(samp, min_lod, max_lod, index)
        }
        ShaderStage::Fragment => {
            enc.set_fragment_sampler_state_with_lod_clamps(samp, min_lod, max_lod, index)
        }
    }
    .map_err(|e| format!("cmd {cmd_id} slot {index}: {e}"))
}

fn bind_textures(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    stage: ShaderStage,
    cmd_id: u32,
    pay: &[u8],
) -> Result<(), String> {
    for_each_texture_binding(cmd_id, pay, |slot, tex_ref| {
        let tex = opt_texture(proc, tex_ref, "setTextures")?;
        match stage {
            ShaderStage::Vertex => enc.set_vertex_texture(tex, slot),
            ShaderStage::Fragment => enc.set_fragment_texture(tex, slot),
        }
        .map_err(|e| format!("cmd {cmd_id} slot {slot}: {e}"))
    })
}

#[allow(clippy::too_many_arguments)]
fn exec_draw_indexed(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    cmd_id: u32,
    raw_prim: u32,
    raw_itype: u32,
    ibuf_ref: u32,
    icnt: u32,
    ioff: u64,
    inst: u32,
    base_vtx: i32,
    base_inst: u32,
    report: &mut ExecutionReport,
) -> Result<(), String> {
    let prim: PrimitiveType = map_enum(raw_prim, "MTLPrimitiveType")?;
    let index_type: IndexType = map_enum(raw_itype, "MTLIndexType")?;
    let ibuf = lookup_buffer(proc, ibuf_ref, "drawIndexed.indexBuffer")?;
    report.draws += 1;
    enc.draw_indexed_primitives(
        prim,
        icnt,
        IndexBuffer {
            buffer: ibuf,
            offset: ioff,
            index_type,
        },
        inst,
        base_vtx,
        base_inst,
    )
    .map_err(|e| format!("cmd {cmd_id} draw_indexed_primitives failed: {e}"))
}

fn execute_render_command(
    enc: &mut RenderCommandEncoder,
    proc: &ProcessState,
    cmd_id: u32,
    pay: &[u8],
    report: &mut ExecutionReport,
) -> Result<(), String> {
    match cmd_id {
        0 => {
            require_len(pay, 20, cmd_id)?;
            let prim: PrimitiveType = map_enum(read_u32_le(pay, 0), "MTLPrimitiveType")?;
            let vstart = u64_to_u32(read_u64_le(pay, 4), "draw0.vertexStart")?;
            let vcnt = u64_to_u32(read_u64_le(pay, 12), "draw0.vertexCount")?;
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, 1, 0)
                .map_err(|e| format!("cmd 0 draw_primitives failed: {e}"))?;
        }
        1 => {
            require_len(pay, 8, cmd_id)?;
            let prim: PrimitiveType = map_enum(read_u32_le(pay, 0), "MTLPrimitiveType")?;
            let vstart = u32::from(read_u16_le(pay, 4));
            let vcnt = u32::from(read_u16_le(pay, 6));
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, 1, 0)
                .map_err(|e| format!("cmd 1 draw_primitives failed: {e}"))?;
        }
        2 => {
            require_len(pay, 28, cmd_id)?;
            let vstart = u64_to_u32(read_u64_le(pay, 0), "draw2.vertexStart")?;
            let vcnt = u64_to_u32(read_u64_le(pay, 8), "draw2.vertexCount")?;
            let inst = u64_to_u32(read_u64_le(pay, 16), "draw2.instanceCount")?;
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 24)), "MTLPrimitiveType")?;
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, inst, 0)
                .map_err(|e| format!("cmd 2 draw_primitives failed: {e}"))?;
        }
        3 => {
            require_len(pay, 8, cmd_id)?;
            let vstart = u32::from(read_u16_le(pay, 0));
            let vcnt = u32::from(read_u16_le(pay, 2));
            let inst = u32::from(read_u16_le(pay, 4));
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 6)), "MTLPrimitiveType")?;
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, inst, 0)
                .map_err(|e| format!("cmd 3 draw_primitives failed: {e}"))?;
        }
        4 => {
            require_len(pay, 36, cmd_id)?;
            let vstart = u64_to_u32(read_u64_le(pay, 0), "draw4.vertexStart")?;
            let vcnt = u64_to_u32(read_u64_le(pay, 8), "draw4.vertexCount")?;
            let inst = u64_to_u32(read_u64_le(pay, 16), "draw4.instanceCount")?;
            let base_inst = u64_to_u32(read_u64_le(pay, 24), "draw4.baseInstance")?;
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 32)), "MTLPrimitiveType")?;
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, inst, base_inst)
                .map_err(|e| format!("cmd 4 draw_primitives failed: {e}"))?;
        }
        5 => {
            require_len(pay, 12, cmd_id)?;
            let vstart = u32::from(read_u16_le(pay, 0));
            let vcnt = u32::from(read_u16_le(pay, 2));
            let inst = u32::from(read_u16_le(pay, 4));
            let base_inst = u32::from(read_u16_le(pay, 6));
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 8)), "MTLPrimitiveType")?;
            report.draws += 1;
            enc.draw_primitives(prim, vstart, vcnt, inst, base_inst)
                .map_err(|e| format!("cmd 5 draw_primitives failed: {e}"))?;
        }
        6 => {
            require_len(pay, 24, cmd_id)?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u64_to_u32(read_u64_le(pay, 8), "draw6.indexCount")?,
                read_u64_le(pay, 16),
                1,
                0,
                0,
                report,
            )?;
        }
        7 => {
            require_len(pay, 12, cmd_id)?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u32::from(read_u16_le(pay, 8)),
                u64::from(read_u16_le(pay, 10)),
                1,
                0,
                0,
                report,
            )?;
        }
        8 => {
            require_len(pay, 32, cmd_id)?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u64_to_u32(read_u64_le(pay, 8), "draw8.indexCount")?,
                read_u64_le(pay, 16),
                u64_to_u32(read_u64_le(pay, 24), "draw8.instanceCount")?,
                0,
                0,
                report,
            )?;
        }
        9 => {
            require_len(pay, 16, cmd_id)?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u32::from(read_u16_le(pay, 8)),
                u64::from(read_u16_le(pay, 10)),
                u32::from(read_u16_le(pay, 12)),
                0,
                0,
                report,
            )?;
        }
        10 | 28 => {
            require_len(pay, 48, cmd_id)?;
            let base_vtx = i32::try_from(read_i64_le(pay, 32))
                .map_err(|_| format!("cmd {cmd_id}: baseVertex exceeds i32 range"))?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u64_to_u32(read_u64_le(pay, 16), "draw10.indexCount")?,
                read_u64_le(pay, 8),
                u64_to_u32(read_u64_le(pay, 24), "draw10.instanceCount")?,
                base_vtx,
                u64_to_u32(read_u64_le(pay, 40), "draw10.baseInstance")?,
                report,
            )?;
        }
        11 | 29 => {
            require_len(pay, 20, cmd_id)?;
            exec_draw_indexed(
                enc,
                proc,
                cmd_id,
                u32::from(read_u16_le(pay, 0)),
                u32::from(read_u16_le(pay, 2)),
                read_u32_le(pay, 4),
                u32::from(read_u16_le(pay, 10)),
                u64::from(read_u16_le(pay, 8)),
                u32::from(read_u16_le(pay, 12)),
                i32::from(read_i16_le(pay, 14)),
                u32::from(read_u16_le(pay, 16)),
                report,
            )?;
        }
        16 => {
            require_len(pay, 16, cmd_id)?;
            let ind_off = read_u64_le(pay, 0);
            let ind_ref = read_u32_le(pay, 8);
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 12)), "MTLPrimitiveType")?;
            let ind_buf = lookup_buffer(proc, ind_ref, "draw16.indirectBuffer")?;
            report.draws += 1;
            enc.draw_primitives_indirect(prim, ind_buf, ind_off)
                .map_err(|e| format!("cmd 16 draw_primitives_indirect failed: {e}"))?;
        }
        17 => {
            require_len(pay, 28, cmd_id)?;
            let prim: PrimitiveType = map_enum(u32::from(read_u16_le(pay, 0)), "MTLPrimitiveType")?;
            let index_type: IndexType = map_enum(u32::from(read_u16_le(pay, 2)), "MTLIndexType")?;
            let ibuf = lookup_buffer(proc, read_u32_le(pay, 4), "draw17.indexBuffer")?;
            let ind_buf = lookup_buffer(proc, read_u32_le(pay, 8), "draw17.indirectBuffer")?;
            let ioff = read_u64_le(pay, 12);
            let ind_off = read_u64_le(pay, 20);
            report.draws += 1;
            enc.draw_indexed_primitives_indirect(
                prim,
                IndexBuffer {
                    buffer: ibuf,
                    offset: ioff,
                    index_type,
                },
                ind_buf,
                ind_off,
            )
            .map_err(|e| format!("cmd 17 draw_indexed_primitives_indirect failed: {e}"))?;
        }
        22 | 148 | 149 => {}
        23 => require_len(pay, 4, cmd_id)?,
        24 => {
            require_len(pay, 8, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "cmd 24.fence")?;
            let _after_stages = read_u32_le(pay, 4);
            enc.update_fence(fence)
                .map_err(|e| format!("cmd 24 update_fence failed: {e}"))?;
        }
        25 => {
            require_len(pay, 8, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "cmd 25.fence")?;
            let _before_stages = read_u32_le(pay, 4);
            enc.wait_for_fence(fence)
                .map_err(|e| format!("cmd 25 wait_for_fence failed: {e}"))?;
        }
        101 => {
            require_len(pay, 16, cmd_id)?;
            enc.set_blend_color(
                read_f32_le(pay, 0),
                read_f32_le(pay, 4),
                read_f32_le(pay, 8),
                read_f32_le(pay, 12),
            );
        }
        102 => {
            require_len(pay, 8, cmd_id)?;
            let action = map_store_action(u64::from(read_u32_le(pay, 0)))?;
            let idx = read_u32_le(pay, 4) as usize;
            enc.set_color_store_action(action, idx)
                .map_err(|e| format!("cmd 102 set_color_store_action failed: {e}"))?;
        }
        103 => require_len(pay, 12, cmd_id)?,
        104 => {
            require_len(pay, 4, cmd_id)?;
            let ds_ref = read_u32_le(pay, 0);
            let ds = if ds_ref == 0 {
                None
            } else {
                Some(
                    proc.depth_stencils
                        .get(&ds_ref)
                        .ok_or_else(|| format!("cmd 104: unknown depthStencil ref {ds_ref}"))?,
                )
            };
            enc.set_depth_stencil_state(ds)
                .map_err(|e| format!("cmd 104 set_depth_stencil_state failed: {e}"))?;
        }
        105 | 106 => {
            require_len(pay, 8, cmd_id)?;
            let action = map_store_action(read_u64_le(pay, 0))?;
            enc.set_depth_store_action(action)
                .map_err(|e| format!("cmd {cmd_id} set_depth_store_action failed: {e}"))?;
        }
        107 => {
            require_len(pay, 8, cmd_id)?;
            let mode: CullMode = map_enum(
                u64_to_u32(read_u64_le(pay, 0), "cullMode")?,
                "MTLCullMode",
            )?;
            enc.set_cull_mode(mode);
        }
        108 => {
            require_len(pay, 12, cmd_id)?;
            enc.set_depth_bias(
                read_f32_le(pay, 0),
                read_f32_le(pay, 4),
                read_f32_le(pay, 8),
            );
        }
        109 => {
            require_len(pay, 8, cmd_id)?;
            let mode: DepthClipMode = map_enum(
                u64_to_u32(read_u64_le(pay, 0), "depthClipMode")?,
                "MTLDepthClipMode",
            )?;
            enc.set_depth_clip_mode(mode)
                .map_err(|e| format!("cmd 109 set_depth_clip_mode failed: {e}"))?;
        }
        110 => bind_buffers(enc, proc, ShaderStage::Fragment, cmd_id, pay)?,
        111 => {
            require_len(pay, 12, cmd_id)?;
            let index = read_u32_le(pay, 0);
            let offset = read_u64_le(pay, 4);
            enc.set_fragment_buffer_offset(offset, index)
                .map_err(|e| format!("cmd 111 set_fragment_buffer_offset failed: {e}"))?;
        }
        112 => bind_samplers(enc, proc, ShaderStage::Fragment, cmd_id, pay)?,
        113 => bind_samplers_lod(enc, proc, ShaderStage::Fragment, cmd_id, pay)?,
        114 => bind_textures(enc, proc, ShaderStage::Fragment, cmd_id, pay)?,
        115 => {
            require_len(pay, 8, cmd_id)?;
            let winding: Winding = map_enum(
                u64_to_u32(read_u64_le(pay, 0), "frontFacingWinding")?,
                "MTLWinding",
            )?;
            enc.set_front_facing_winding(winding);
        }
        116 => {
            require_len(pay, 4, cmd_id)?;
            let pipe_ref = read_u32_le(pay, 0);
            let rp = proc
                .render_pipelines
                .get(&pipe_ref)
                .ok_or_else(|| format!("cmd 116: unknown renderPipeline ref {pipe_ref}"))?;
            enc.set_render_pipeline_state(&rp.state)
                .map_err(|e| format!("cmd 116 set_render_pipeline_state failed: {e}"))?;
        }
        117 => {
            require_len(pay, 32, cmd_id)?;
            enc.set_scissor_rect(read_scissor_rect(pay, 0));
        }
        118 => {
            require_len(pay, 8, cmd_id)?;
            let count = usize::try_from(read_u64_le(pay, 0))
                .map_err(|_| "cmd 118: scissor rect count overflows usize".to_string())?;
            let need = count
                .checked_mul(32)
                .and_then(|n| n.checked_add(8))
                .ok_or_else(|| "cmd 118: scissor rect byte length overflow".to_string())?;
            require_len(pay, need, cmd_id)?;
            let mut rects = Vec::with_capacity(count);
            for i in 0..count {
                rects.push(read_scissor_rect(pay, 8 + i * 32));
            }
            enc.set_scissor_rects(&rects)
                .map_err(|e| format!("cmd 118 set_scissor_rects failed: {e}"))?;
        }
        119 => {
            require_len(pay, 8, cmd_id)?;
            enc.set_stencil_front_back_reference_value(read_u32_le(pay, 0), read_u32_le(pay, 4));
        }
        120 => {
            require_len(pay, 8, cmd_id)?;
            let action = map_store_action(read_u64_le(pay, 0))?;
            enc.set_stencil_store_action(action)
                .map_err(|e| format!("cmd 120 set_stencil_store_action failed: {e}"))?;
        }
        121 => require_len(pay, 8, cmd_id)?,
        122 => {
            require_len(pay, 20, cmd_id)?;
            let buf_ref = read_u32_le(pay, 0);
            let offset = read_u64_le(pay, 4);
            let stride = read_u64_le(pay, 12);
            let buf = opt_buffer(proc, buf_ref, "cmd 122.tessellationFactorBuffer")?;
            enc.set_tessellation_factor_buffer(buf, offset, stride)
                .map_err(|e| format!("cmd 122 set_tessellation_factor_buffer failed: {e}"))?;
        }
        124 => {
            require_len(pay, 8, cmd_id)?;
            let mode: TriangleFillMode = map_enum(
                u64_to_u32(read_u64_le(pay, 0), "triangleFillMode")?,
                "MTLTriangleFillMode",
            )?;
            enc.set_triangle_fill_mode(mode)
                .map_err(|e| format!("cmd 124 set_triangle_fill_mode failed: {e}"))?;
        }
        125 => bind_buffers(enc, proc, ShaderStage::Vertex, cmd_id, pay)?,
        126 => {
            require_len(pay, 12, cmd_id)?;
            let index = read_u32_le(pay, 0);
            let offset = read_u64_le(pay, 4);
            enc.set_vertex_buffer_offset(offset, index)
                .map_err(|e| format!("cmd 126 set_vertex_buffer_offset failed: {e}"))?;
        }
        127 => bind_samplers(enc, proc, ShaderStage::Vertex, cmd_id, pay)?,
        128 => bind_samplers_lod(enc, proc, ShaderStage::Vertex, cmd_id, pay)?,
        129 => bind_textures(enc, proc, ShaderStage::Vertex, cmd_id, pay)?,
        130 => {
            require_len(pay, 48, cmd_id)?;
            enc.set_viewport(read_viewport(pay, 0))
                .map_err(|e| format!("cmd 130 set_viewport failed: {e}"))?;
        }
        131 => {
            require_len(pay, 4, cmd_id)?;
            let count = read_u32_le(pay, 0) as usize;
            let need = count
                .checked_mul(48)
                .and_then(|n| n.checked_add(4))
                .ok_or_else(|| "cmd 131: viewports byte length overflow".to_string())?;
            require_len(pay, need, cmd_id)?;
            let mut viewports = Vec::with_capacity(count);
            for i in 0..count {
                viewports.push(read_viewport(pay, 4 + i * 48));
            }
            enc.set_viewports(&viewports)
                .map_err(|e| format!("cmd 131 set_viewports failed: {e}"))?;
        }
        132 => {
            require_len(pay, 16, cmd_id)?;
            let offset = read_u64_le(pay, 0);
            let mode = map_visibility_mode(read_u64_le(pay, 8))?;
            enc.set_visibility_result_mode(mode, offset)
                .map_err(|e| format!("cmd 132 set_visibility_result_mode failed: {e}"))?;
        }
        133 => {
            enc.memory_barrier()
                .map_err(|e| format!("cmd 133 memory_barrier failed: {e}"))?;
        }
        134 => {
            validate_u32_list(cmd_id, pay, 4, "heap list")?;
        }
        135 | 137 => {
            validate_u32_list(cmd_id, pay, 8, "resource list")?;
        }
        136 => {
            require_len(pay, 4, cmd_id)?;
            enc.set_line_width(read_f32_le(pay, 0));
        }
        138 => {
            require_len(pay, 4, cmd_id)?;
            enc.set_alpha_test_reference_value(read_f32_le(pay, 0));
        }
        141 => bind_single_sampler_lod(enc, proc, ShaderStage::Vertex, cmd_id, pay)?,
        142 => bind_single_sampler_lod(enc, proc, ShaderStage::Fragment, cmd_id, pay)?,
        other => {
            return Err(format!("unsupported render command {other}"));
        }
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn execute_compute_block(
    cb: &CommandBuffer,
    proc: &ProcessState,
    seg_idx: usize,
    block: &[u8],
    is_continuation: bool,
    keep_open: bool,
    active: &mut Option<ActiveEncoder>,
    report: &mut ExecutionReport,
) -> Result<(), String> {
    let ctx = format!("compute seg {seg_idx}");
    let mut boff = 0usize;

    let mut state = if is_continuation {
        match active.take() {
            Some(ActiveEncoder::Compute(state)) => state,
            Some(ActiveEncoder::Render(_)) => {
                return Err(format!(
                    "{ctx}: compute continuation arrived while render encoder is open"
                ));
            }
            Some(ActiveEncoder::Blit(_)) => {
                return Err(format!(
                    "{ctx}: compute continuation arrived while blit encoder is open"
                ));
            }
            None => {
                return Err(format!(
                    "{ctx}: compute continuation with no active compute encoder"
                ));
            }
        }
    } else {
        if active.is_some() {
            return Err(format!(
                "{ctx}: new compute encoder started while previous encoder is still open"
            ));
        }
        report.passes += 1;
        let enc = cb
            .compute_command_encoder(DispatchType::Serial)
            .map_err(|e| format!("{ctx}: compute_command_encoder failed: {e}"))?;
        ActiveComputeEncoder {
            enc,
            pipeline_ref: None,
            bound_buffers: [None; 31],
            bound_textures: [None; 128],
        }
    };

    while let Some((cmd_id, pay)) = next_command(block, &mut boff, &ctx)? {
        execute_compute_command(&mut state, proc, cmd_id, pay, report)?;
    }

    if keep_open {
        *active = Some(ActiveEncoder::Compute(state));
    } else {
        state.enc.end_encoding();
    }
    Ok(())
}

fn record_compute_written_resources(
    state: &ActiveComputeEncoder,
    proc: &ProcessState,
    report: &mut ExecutionReport,
) {
    let Some(pipe_ref) = state.pipeline_ref else {
        return;
    };
    let Some(cp) = proc.compute_pipelines.get(&pipe_ref) else {
        return;
    };
    for (slot, access) in cp.state.buffer_accesses() {
        if matches!(access, BindingAccess::WriteOnly | BindingAccess::ReadWrite) {
            if let Some(buf_ref) = state.bound_buffers.get(slot as usize).copied().flatten() {
                report.gpu_written_buffers.push(buf_ref);
            }
        }
    }
    for (slot, access) in cp.state.texture_accesses() {
        if matches!(access, BindingAccess::WriteOnly | BindingAccess::ReadWrite) {
            if let Some(tex_ref) = state.bound_textures.get(slot as usize).copied().flatten() {
                report.gpu_written_textures.push(tex_ref);
            }
        }
    }
}

fn parse_compute_resource_usage(raw: u32) -> Option<ResourceUsage> {
    let mut usage: Option<ResourceUsage> = None;
    let mut push = |flag: ResourceUsage| {
        usage = Some(usage.map_or(flag, |u| u | flag));
    };
    if (raw & 1) != 0 {
        push(ResourceUsage::READ);
    }
    if (raw & 2) != 0 {
        push(ResourceUsage::WRITE);
    }
    if (raw & 4) != 0 {
        push(ResourceUsage::SAMPLE);
    }
    usage
}

fn execute_compute_command(
    state: &mut ActiveComputeEncoder,
    proc: &ProcessState,
    cmd_id: u32,
    pay: &[u8],
    report: &mut ExecutionReport,
) -> Result<(), String> {
    match cmd_id {
        134 => {
            validate_u32_list(cmd_id, pay, 4, "heap list")?;
        }
        135 => {
            let count = validate_u32_list(cmd_id, pay, 8, "resource list")?;
            let raw_usage = read_u32_le(pay, 4);
            let usage = parse_compute_resource_usage(raw_usage);
            let writes = (raw_usage & 2) != 0;
            for i in 0..count {
                let res_ref = read_u32_le(pay, 8 + i * 4);
                if res_ref == 0 {
                    continue;
                }
                if let Some(hosted) = proc.buffers.get(&res_ref) {
                    if let Some(u) = usage {
                        state
                            .enc
                            .use_resource(Resource::Buffer(&hosted.buffer), u)
                            .map_err(|e| format!("cmd 135 use_resource(buffer {res_ref}): {e}"))?;
                    }
                    if writes {
                        report.gpu_written_buffers.push(res_ref);
                    }
                } else if let Some(hosted) = proc.textures.get(&res_ref) {
                    if let Some(u) = usage {
                        state
                            .enc
                            .use_resource(Resource::Texture(&hosted.texture), u)
                            .map_err(|e| format!("cmd 135 use_resource(texture {res_ref}): {e}"))?;
                    }
                    if writes {
                        report.gpu_written_textures.push(res_ref);
                    }
                } else {
                    return Err(format!("cmd 135: unknown resource ref {res_ref}"));
                }
            }
        }
        200 => {
            require_len(pay, 48, cmd_id)?;
            let tg = read_u64_triple_u32(pay, 0, "cmd 200.threadgroupsPerGrid")?;
            let tptg = read_u64_triple_u32(pay, 24, "cmd 200.threadsPerThreadgroup")?;
            state
                .enc
                .dispatch_threadgroups(tg, tptg)
                .map_err(|e| format!("cmd 200 dispatch_threadgroups failed: {e}"))?;
            record_compute_written_resources(state, proc, report);
            report.dispatches += 1;
        }
        201 => {
            require_len(pay, 36, cmd_id)?;
            let tptg = read_u64_triple_u32(pay, 0, "cmd 201.threadsPerThreadgroup")?;
            let ind_off = read_u64_le(pay, 24);
            let ind_ref = read_u32_le(pay, 32);
            let ind_buf = lookup_buffer(proc, ind_ref, "cmd 201.indirectBuffer")?;
            state
                .enc
                .dispatch_threadgroups_with_indirect_buffer(ind_buf, ind_off, tptg)
                .map_err(|e| {
                    format!("cmd 201 dispatch_threadgroups_with_indirect_buffer failed: {e}")
                })?;
            record_compute_written_resources(state, proc, report);
            report.dispatches += 1;
        }
        202 => {
            require_len(pay, 48, cmd_id)?;
            let tpg = read_u64_triple_u32(pay, 0, "cmd 202.threadsPerGrid")?;
            let tptg = read_u64_triple_u32(pay, 24, "cmd 202.threadsPerThreadgroup")?;
            state
                .enc
                .dispatch_threads(tpg, tptg)
                .map_err(|e| format!("cmd 202 dispatch_threads failed: {e}"))?;
            record_compute_written_resources(state, proc, report);
            report.dispatches += 1;
        }
        203 => {
            for_each_buffer_binding(cmd_id, pay, |slot, buf_ref, offset| {
                let buf = opt_buffer(proc, buf_ref, "compute.setBuffers")?;
                state
                    .enc
                    .set_buffer(buf, offset, slot)
                    .map_err(|e| format!("cmd 203 slot {slot}: {e}"))?;
                if let Some(entry) = state.bound_buffers.get_mut(slot as usize) {
                    *entry = (buf_ref != 0).then_some(buf_ref);
                }
                Ok(())
            })?;
        }
        204 => {
            for_each_sampler_binding(cmd_id, pay, |slot, samp_ref| {
                let samp = lookup_opt_sampler(proc, samp_ref, cmd_id)?;
                state
                    .enc
                    .set_sampler_state(samp, slot)
                    .map_err(|e| format!("cmd 204 slot {slot}: {e}"))
            })?;
        }
        205 => {
            for_each_sampler_lod_binding(cmd_id, pay, |slot, samp_ref, min_lod, max_lod| {
                let samp = lookup_opt_sampler(proc, samp_ref, cmd_id)?;
                state
                    .enc
                    .set_sampler_state_with_lod_clamps(samp, min_lod, max_lod, slot)
                    .map_err(|e| format!("cmd 205 slot {slot}: {e}"))
            })?;
        }
        206 => {
            for_each_texture_binding(cmd_id, pay, |slot, tex_ref| {
                let tex = opt_texture(proc, tex_ref, "compute.setTextures")?;
                state
                    .enc
                    .set_texture(tex, slot)
                    .map_err(|e| format!("cmd 206 slot {slot}: {e}"))?;
                if let Some(entry) = state.bound_textures.get_mut(slot as usize) {
                    *entry = (tex_ref != 0).then_some(tex_ref);
                }
                Ok(())
            })?;
        }
        207 => {
            require_len(pay, 12, cmd_id)?;
            let index = read_u32_le(pay, 0);
            let offset = read_u64_le(pay, 4);
            state
                .enc
                .set_buffer_offset(offset, index)
                .map_err(|e| format!("cmd 207 set_buffer_offset failed: {e}"))?;
        }
        208 => {
            require_len(pay, 4, cmd_id)?;
            let pipe_ref = read_u32_le(pay, 0);
            let cp = proc
                .compute_pipelines
                .get(&pipe_ref)
                .ok_or_else(|| format!("cmd 208: unknown computePipeline ref {pipe_ref}"))?;
            state
                .enc
                .set_compute_pipeline_state(&cp.state)
                .map_err(|e| format!("cmd 208 set_compute_pipeline_state failed: {e}"))?;
            state.pipeline_ref = Some(pipe_ref);
        }
        209 => {
            require_len(pay, 48, cmd_id)?;
            let region = Region {
                origin: read_u64_triple_u32(pay, 0, "cmd 209.origin")?,
                size: read_u64_triple_u32(pay, 24, "cmd 209.size")?,
            };
            state.enc.set_stage_in_region(region);
        }
        210 => {
            require_len(pay, 12, cmd_id)?;
            let buf_ref = read_u32_le(pay, 0);
            let offset = read_u64_le(pay, 4);
            let buf = lookup_buffer(proc, buf_ref, "cmd 210.indirectBuffer")?;
            state
                .enc
                .set_stage_in_region_with_indirect_buffer(buf, offset)
                .map_err(|e| {
                    format!("cmd 210 set_stage_in_region_with_indirect_buffer failed: {e}")
                })?;
        }
        211 => {
            require_len(pay, 12, cmd_id)?;
            let len = u64_to_u32(read_u64_le(pay, 0), "cmd 211.threadgroupMemoryLength")?;
            let index = read_u32_le(pay, 8);
            state
                .enc
                .set_threadgroup_memory_length(len, index)
                .map_err(|e| format!("cmd 211 set_threadgroup_memory_length failed: {e}"))?;
        }
        212 => {
            require_len(pay, 4, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "cmd 212.fence")?;
            state
                .enc
                .update_fence(fence)
                .map_err(|e| format!("cmd 212 update_fence failed: {e}"))?;
        }
        213 => {
            require_len(pay, 4, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "cmd 213.fence")?;
            state
                .enc
                .wait_for_fence(fence)
                .map_err(|e| format!("cmd 213 wait_for_fence failed: {e}"))?;
        }
        214 => {
            validate_u32_list(cmd_id, pay, 4, "barrier resource list")?;
            state.enc.memory_barrier();
        }
        215 => {
            require_len(pay, 4, cmd_id)?;
            state.enc.memory_barrier();
        }
        other => {
            return Err(format!("unsupported compute command {other}"));
        }
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn execute_blit_block(
    cb: &CommandBuffer,
    proc: &ProcessState,
    seg_idx: usize,
    block: &[u8],
    is_continuation: bool,
    keep_open: bool,
    active: &mut Option<ActiveEncoder>,
    report: &mut ExecutionReport,
) -> Result<(), String> {
    let ctx = format!("blit seg {seg_idx}");
    let mut boff = 0usize;

    let mut enc = if is_continuation {
        match active.take() {
            Some(ActiveEncoder::Blit(enc)) => enc,
            Some(ActiveEncoder::Render(_)) => {
                return Err(format!(
                    "{ctx}: blit continuation arrived while render encoder is open"
                ));
            }
            Some(ActiveEncoder::Compute(_)) => {
                return Err(format!(
                    "{ctx}: blit continuation arrived while compute encoder is open"
                ));
            }
            None => {
                return Err(format!(
                    "{ctx}: blit continuation with no active blit encoder"
                ));
            }
        }
    } else {
        if active.is_some() {
            return Err(format!(
                "{ctx}: new blit encoder started while previous encoder is still open"
            ));
        }
        report.passes += 1;
        cb.blit_command_encoder()
            .map_err(|e| format!("{ctx}: blit_command_encoder failed: {e}"))?
    };

    while let Some((cmd_id, pay)) = next_command(block, &mut boff, &ctx)? {
        execute_blit_command(&mut enc, proc, cmd_id, pay, report)?;
    }

    if keep_open {
        *active = Some(ActiveEncoder::Blit(enc));
    } else {
        enc.end_encoding();
    }
    Ok(())
}

fn execute_blit_command(
    enc: &mut BlitCommandEncoder,
    proc: &ProcessState,
    cmd_id: u32,
    pay: &[u8],
    report: &mut ExecutionReport,
) -> Result<(), String> {
    report.blits += 1;
    match cmd_id {
        300 => {
            require_len(pay, 88, cmd_id)?;
            let src_buf = lookup_buffer(proc, read_u32_le(pay, 0), "blit300.sourceBuffer")?;
            let dst_tex_ref = read_u32_le(pay, 4);
            let dst_tex = lookup_texture(proc, dst_tex_ref, "blit300.destinationTexture")?;
            let layout = BufferLayout {
                offset: read_u64_le(pay, 8),
                bytes_per_row: read_u64_le(pay, 16),
                bytes_per_image: read_u64_le(pay, 24),
            };
            let size = read_u64_triple_u32(pay, 32, "blit300.sourceSize")?;
            let to = TexturePlace {
                origin: read_u64_triple_u32(pay, 56, "blit300.destinationOrigin")?,
                slice: u32::from(read_u16_le(pay, 80)),
                level: u32::from(read_u16_le(pay, 82)),
            };
            let opt = map_blit_option(read_u32_le(pay, 84))?;
            enc.copy_from_buffer_with_options(src_buf, layout, size, dst_tex, to, opt)
                .map_err(|e| format!("cmd 300 copy_from_buffer_with_options failed: {e}"))?;
            report.gpu_written_textures.push(dst_tex_ref);
        }
        301 => {
            require_len(pay, 32, cmd_id)?;
            let src_buf = lookup_buffer(proc, read_u32_le(pay, 0), "blit301.sourceBuffer")?;
            let dst_ref = read_u32_le(pay, 4);
            let dst_buf = lookup_buffer(proc, dst_ref, "blit301.destinationBuffer")?;
            let src_off = read_u64_le(pay, 8);
            let dst_off = read_u64_le(pay, 16);
            let size = read_u64_le(pay, 24);
            enc.copy_from_buffer_to_buffer(src_buf, src_off, dst_buf, dst_off, size)
                .map_err(|e| format!("cmd 301 copy_from_buffer_to_buffer failed: {e}"))?;
            report.gpu_written_buffers.push(dst_ref);
        }
        302 => {
            require_len(pay, 88, cmd_id)?;
            let src_tex = lookup_texture(proc, read_u32_le(pay, 0), "blit302.sourceTexture")?;
            let dst_ref = read_u32_le(pay, 4);
            let dst_buf = lookup_buffer(proc, dst_ref, "blit302.destinationBuffer")?;
            let from = TexturePlace {
                origin: read_u64_triple_u32(pay, 8, "blit302.sourceOrigin")?,
                slice: u32::from(read_u16_le(pay, 80)),
                level: u32::from(read_u16_le(pay, 82)),
            };
            let size = read_u64_triple_u32(pay, 32, "blit302.sourceSize")?;
            let layout = BufferLayout {
                offset: read_u64_le(pay, 56),
                bytes_per_row: read_u64_le(pay, 64),
                bytes_per_image: read_u64_le(pay, 72),
            };
            let opt = map_blit_option(u32::from(read_u16_le(pay, 84)))?;
            enc.copy_from_texture_to_buffer_with_options(src_tex, from, size, dst_buf, layout, opt)
                .map_err(|e| format!("cmd 302 copy_from_texture_to_buffer failed: {e}"))?;
            report.gpu_written_buffers.push(dst_ref);
        }
        303 | 304 => {
            let min_len = if cmd_id == 304 { 92 } else { 88 };
            require_len(pay, min_len, cmd_id)?;
            if cmd_id == 304 {
                let opts = read_u32_le(pay, 88);
                if opts != 0 {
                    return Err(format!("cmd 304: unsupported texture copy options 0x{opts:x}"));
                }
            }
            let src_tex = lookup_texture(proc, read_u32_le(pay, 0), "blit303.sourceTexture")?;
            let dst_tex_ref = read_u32_le(pay, 4);
            let dst_tex = lookup_texture(proc, dst_tex_ref, "blit303.destinationTexture")?;
            let from = TexturePlace {
                origin: read_u64_triple_u32(pay, 8, "blit303.sourceOrigin")?,
                slice: u32::from(read_u16_le(pay, 80)),
                level: u32::from(read_u16_le(pay, 82)),
            };
            let size = read_u64_triple_u32(pay, 32, "blit303.sourceSize")?;
            let to = TexturePlace {
                origin: read_u64_triple_u32(pay, 56, "blit303.destinationOrigin")?,
                slice: u32::from(read_u16_le(pay, 84)),
                level: u32::from(read_u16_le(pay, 86)),
            };
            enc.copy_from_texture(src_tex, from, size, dst_tex, to)
                .map_err(|e| format!("cmd {cmd_id} copy_from_texture failed: {e}"))?;
            report.gpu_written_textures.push(dst_tex_ref);
        }
        306 => {
            require_len(pay, 24, cmd_id)?;
            let buf_ref = read_u32_le(pay, 0);
            let buf = lookup_buffer(proc, buf_ref, "blit306.buffer")?;
            let loc = read_u64_le(pay, 4);
            let len = read_u64_le(pay, 12);
            let value = pay[20];
            let end = loc
                .checked_add(len)
                .ok_or_else(|| "cmd 306: fillBuffer range overflow".to_string())?;
            enc.fill_buffer(buf, loc..end, value)
                .map_err(|e| format!("cmd 306 fill_buffer failed: {e}"))?;
            report.gpu_written_buffers.push(buf_ref);
        }
        307 => {
            require_len(pay, 4, cmd_id)?;
            let tex_ref = read_u32_le(pay, 0);
            let tex = lookup_texture(proc, tex_ref, "blit307.texture")?;
            enc.generate_mipmaps(tex)
                .map_err(|e| format!("cmd 307 generate_mipmaps failed: {e}"))?;
            report.gpu_written_textures.push(tex_ref);
        }
        308 | 309 => {
            require_len(pay, 4, cmd_id)?;
            let _ = lookup_texture(proc, read_u32_le(pay, 0), "blitOptimize.texture")?;
        }
        314 => {
            require_len(pay, 4, cmd_id)?;
            let res_ref = read_u32_le(pay, 0);
            if let Some(buf) = proc.buffers.get(&res_ref) {
                enc.synchronize_resource(Resource::Buffer(&buf.buffer))
                    .map_err(|e| format!("cmd 314 synchronize_resource(buffer) failed: {e}"))?;
                report.gpu_written_buffers.push(res_ref);
            } else if let Some(tex) = proc.textures.get(&res_ref) {
                enc.synchronize_resource(Resource::Texture(&tex.texture))
                    .map_err(|e| format!("cmd 314 synchronize_resource(texture) failed: {e}"))?;
            } else {
                return Err(format!("cmd 314: unknown resource ref {res_ref}"));
            }
        }
        315 => {
            require_len(pay, 8, cmd_id)?;
            let tex = lookup_texture(proc, read_u32_le(pay, 0), "blit315.texture")?;
            enc.synchronize_resource(Resource::Texture(tex))
                .map_err(|e| format!("cmd 315 synchronize_resource(texture) failed: {e}"))?;
        }
        316 => {
            require_len(pay, 4, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "blit316.fence")?;
            enc.update_fence(fence)
                .map_err(|e| format!("cmd 316 update_fence failed: {e}"))?;
        }
        317 => {
            require_len(pay, 4, cmd_id)?;
            let fence = lookup_fence(proc, read_u32_le(pay, 0), "blit317.fence")?;
            enc.wait_for_fence(fence)
                .map_err(|e| format!("cmd 317 wait_for_fence failed: {e}"))?;
        }
        318 => {
            require_len(pay, 20, cmd_id)?;
            let src_tex_ref = read_u32_le(pay, 0);
            let dst_tex_ref = read_u32_le(pay, 4);
            let src_tex = lookup_texture(proc, src_tex_ref, "blit318.sourceTexture")?;
            let dst_tex = lookup_texture(proc, dst_tex_ref, "blit318.destinationTexture")?;
            let src_slice = u32::from(read_u16_le(pay, 8));
            let src_level = u32::from(read_u16_le(pay, 10));
            let dst_slice = u32::from(read_u16_le(pay, 12));
            let dst_level = u32::from(read_u16_le(pay, 14));
            let slice_count = u32::from(read_u16_le(pay, 16));
            let level_count = u32::from(read_u16_le(pay, 18));
            let src_desc = src_tex.descriptor();
            for l in 0..level_count {
                let cur_src_level = src_level
                    .checked_add(l)
                    .ok_or_else(|| "cmd 318: sourceLevel overflow".to_string())?;
                let cur_dst_level = dst_level
                    .checked_add(l)
                    .ok_or_else(|| "cmd 318: destinationLevel overflow".to_string())?;
                let size = [
                    src_desc.width.checked_shr(cur_src_level).unwrap_or(0).max(1),
                    src_desc.height.checked_shr(cur_src_level).unwrap_or(0).max(1),
                    src_desc.depth.checked_shr(cur_src_level).unwrap_or(0).max(1),
                ];
                for s in 0..slice_count {
                    let cur_src_slice = src_slice
                        .checked_add(s)
                        .ok_or_else(|| "cmd 318: sourceSlice overflow".to_string())?;
                    let cur_dst_slice = dst_slice
                        .checked_add(s)
                        .ok_or_else(|| "cmd 318: destinationSlice overflow".to_string())?;
                    enc.copy_from_texture(
                        src_tex,
                        TexturePlace {
                            slice: cur_src_slice,
                            level: cur_src_level,
                            origin: [0, 0, 0],
                        },
                        size,
                        dst_tex,
                        TexturePlace {
                            slice: cur_dst_slice,
                            level: cur_dst_level,
                            origin: [0, 0, 0],
                        },
                    )
                    .map_err(|e| format!("cmd 318 copy_from_texture failed: {e}"))?;
                }
            }
            report.gpu_written_textures.push(dst_tex_ref);
        }
        other => {
            return Err(format!("unsupported blit command {other}"));
        }
    }
    Ok(())
}
