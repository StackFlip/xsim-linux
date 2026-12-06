use std::io::{self, Read, Write};
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd, RawFd};
use std::os::unix::net::UnixStream;

pub const MVH_MAGIC: u32 = 0x31564d58;

pub const OP_PING: u32 = 0;
pub const OP_NEW_PROCESS: u32 = 1;
pub const OP_RELEASE_PROCESS: u32 = 2;
pub const OP_NEW_BUFFER: u32 = 3;
pub const OP_NEW_COMMAND_QUEUE: u32 = 4;
pub const OP_DELETE_OBJECT: u32 = 5;
pub const OP_COMPUTE_INFO: u32 = 6;
pub const OP_NEW_TEXTURE: u32 = 7;
pub const OP_NEW_SAMPLER: u32 = 8;
pub const OP_NEW_DEPTH_STENCIL: u32 = 9;
pub const OP_NEW_FUNCTION: u32 = 10;
pub const OP_REPLACE_REGION: u32 = 11;
pub const OP_GET_BYTES: u32 = 12;
pub const OP_NEW_RENDER_PIPELINE: u32 = 13;
pub const OP_NEW_TEXTURE_VIEW: u32 = 14;
pub const OP_SYNC_BUFFER: u32 = 15;
pub const OP_SUBMIT_COMMAND_BUFFER: u32 = 16;
pub const OP_TEXTURE_ALIGNMENT: u32 = 17;
pub const OP_NEW_COMPUTE_PIPELINE: u32 = 18;
pub const OP_NEW_TEXTURE_VIEW_EX: u32 = 19;
pub const OP_NEW_FENCE: u32 = 20;

pub const FLAG_HAS_SHMEM_FD: u32 = 1;
pub const FLAG_INLINE_BYTES: u32 = 2;

pub const MAX_INLINE_BYTES: u32 = 64 * 1024 * 1024;
pub const MAX_RESP_PAYLOAD: usize = MAX_INLINE_BYTES as usize;
pub const MAX_ERR_MSG_BYTES: usize = 4096;

pub const REQ_SIZE: usize = 48;
pub const RESP_SIZE: usize = 32;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MvhReq {
    pub magic: u32,
    pub op: u32,
    pub process_ref: u64,
    pub arg0: u64,
    pub arg1: u64,
    pub arg2: u64,
    pub flags: u32,
    pub payload_len: u32,
}

impl MvhReq {
    #[allow(dead_code)]
    pub fn encode(&self) -> [u8; REQ_SIZE] {
        let mut buf = [0u8; REQ_SIZE];
        buf[0..4].copy_from_slice(&self.magic.to_le_bytes());
        buf[4..8].copy_from_slice(&self.op.to_le_bytes());
        buf[8..16].copy_from_slice(&self.process_ref.to_le_bytes());
        buf[16..24].copy_from_slice(&self.arg0.to_le_bytes());
        buf[24..32].copy_from_slice(&self.arg1.to_le_bytes());
        buf[32..40].copy_from_slice(&self.arg2.to_le_bytes());
        buf[40..44].copy_from_slice(&self.flags.to_le_bytes());
        buf[44..48].copy_from_slice(&self.payload_len.to_le_bytes());
        buf
    }

    pub fn decode(buf: &[u8; REQ_SIZE]) -> Self {
        Self {
            magic: u32::from_le_bytes([buf[0], buf[1], buf[2], buf[3]]),
            op: u32::from_le_bytes([buf[4], buf[5], buf[6], buf[7]]),
            process_ref: u64::from_le_bytes([
                buf[8], buf[9], buf[10], buf[11], buf[12], buf[13], buf[14], buf[15],
            ]),
            arg0: u64::from_le_bytes([
                buf[16], buf[17], buf[18], buf[19], buf[20], buf[21], buf[22], buf[23],
            ]),
            arg1: u64::from_le_bytes([
                buf[24], buf[25], buf[26], buf[27], buf[28], buf[29], buf[30], buf[31],
            ]),
            arg2: u64::from_le_bytes([
                buf[32], buf[33], buf[34], buf[35], buf[36], buf[37], buf[38], buf[39],
            ]),
            flags: u32::from_le_bytes([buf[40], buf[41], buf[42], buf[43]]),
            payload_len: u32::from_le_bytes([buf[44], buf[45], buf[46], buf[47]]),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MvhResp {
    pub magic: u32,
    pub status: u32,
    pub value0: u64,
    pub value1: u64,
    pub flags: u32,
    pub payload_len: u32,
}

impl MvhResp {
    pub fn ok(value0: u64, value1: u64) -> Self {
        Self {
            magic: MVH_MAGIC,
            status: 0,
            value0,
            value1,
            flags: 0,
            payload_len: 0,
        }
    }

    pub fn ok_payload(value0: u64, value1: u64, payload_len: u32) -> Self {
        Self {
            magic: MVH_MAGIC,
            status: 0,
            value0,
            value1,
            flags: 0,
            payload_len,
        }
    }

    pub fn err(status: u32, msg: &str) -> (Self, Vec<u8>) {
        let payload = truncate_utf8(msg, MAX_ERR_MSG_BYTES).to_vec();
        let resp = Self {
            magic: MVH_MAGIC,
            status: if status == 0 { 1 } else { status },
            value0: 0,
            value1: 0,
            flags: 0,
            payload_len: payload.len() as u32,
        };
        (resp, payload)
    }

    pub fn encode(&self) -> [u8; RESP_SIZE] {
        let mut buf = [0u8; RESP_SIZE];
        buf[0..4].copy_from_slice(&self.magic.to_le_bytes());
        buf[4..8].copy_from_slice(&self.status.to_le_bytes());
        buf[8..16].copy_from_slice(&self.value0.to_le_bytes());
        buf[16..24].copy_from_slice(&self.value1.to_le_bytes());
        buf[24..28].copy_from_slice(&self.flags.to_le_bytes());
        buf[28..32].copy_from_slice(&self.payload_len.to_le_bytes());
        buf
    }

    #[cfg(test)]
    pub fn decode(buf: &[u8; RESP_SIZE]) -> Self {
        Self {
            magic: u32::from_le_bytes([buf[0], buf[1], buf[2], buf[3]]),
            status: u32::from_le_bytes([buf[4], buf[5], buf[6], buf[7]]),
            value0: u64::from_le_bytes([
                buf[8], buf[9], buf[10], buf[11], buf[12], buf[13], buf[14], buf[15],
            ]),
            value1: u64::from_le_bytes([
                buf[16], buf[17], buf[18], buf[19], buf[20], buf[21], buf[22], buf[23],
            ]),
            flags: u32::from_le_bytes([buf[24], buf[25], buf[26], buf[27]]),
            payload_len: u32::from_le_bytes([buf[28], buf[29], buf[30], buf[31]]),
        }
    }
}

fn truncate_utf8(s: &str, max_bytes: usize) -> &[u8] {
    if s.len() <= max_bytes {
        return s.as_bytes();
    }
    let mut end = max_bytes;
    while end > 0 && !s.is_char_boundary(end) {
        end -= 1;
    }
    &s.as_bytes()[..end]
}

#[repr(C)]
struct AlignedCmsgBuf<const N: usize> {
    _align: [libc::cmsghdr; 0],
    bytes: [u8; N],
}

impl<const N: usize> AlignedCmsgBuf<N> {
    fn zeroed() -> Self {
        Self {
            _align: [],
            bytes: [0u8; N],
        }
    }
}

/// Receive one request header, optional `SCM_RIGHTS` fd, and optional inline payload.
/// Returns `Ok(None)` on clean EOF before any byte of the header is read.
pub fn recv_req(
    stream: &mut UnixStream,
) -> io::Result<Option<(MvhReq, Option<OwnedFd>, Vec<u8>)>> {
    let mut hdr_buf = [0u8; REQ_SIZE];
    let mut cmsg_buf = AlignedCmsgBuf::<256>::zeroed();
    let mut iov = libc::iovec {
        iov_base: hdr_buf.as_mut_ptr().cast::<libc::c_void>(),
        iov_len: hdr_buf.len(),
    };

    let (first_n, msg_flags, received_fds) = loop {
        cmsg_buf.bytes.fill(0);
        // SAFETY: `libc::msghdr` is a plain C struct; zero-initialization sets all fields
        // and any internal padding safely before we assign pointers/lengths.
        let mut msg: libc::msghdr = unsafe { std::mem::zeroed() };
        msg.msg_iov = &mut iov;
        msg.msg_iovlen = 1;
        msg.msg_control = cmsg_buf.bytes.as_mut_ptr().cast::<libc::c_void>();
        msg.msg_controllen = cmsg_buf.bytes.len() as _;

        // SAFETY: `stream` holds an open socket fd and `msg` points to stack buffers
        // that remain valid and exclusively borrowed for the duration of `recvmsg`.
        let n = unsafe { libc::recvmsg(stream.as_raw_fd(), &mut msg, libc::MSG_CMSG_CLOEXEC) };
        if n < 0 {
            let err = io::Error::last_os_error();
            if err.kind() == io::ErrorKind::Interrupted {
                continue;
            }
            return Err(err);
        }

        let mut fds = Vec::new();
        // SAFETY: `msg` and `cmsg_buf` were populated by `recvmsg` above.
        unsafe {
            let mut cmsg = libc::CMSG_FIRSTHDR(&msg);
            while !cmsg.is_null() {
                if (*cmsg).cmsg_level == libc::SOL_SOCKET
                    && (*cmsg).cmsg_type == libc::SCM_RIGHTS
                {
                    let hdr_len = libc::CMSG_LEN(0) as usize;
                    let cmsg_len = (*cmsg).cmsg_len as usize;
                    if cmsg_len >= hdr_len {
                        let data_bytes = cmsg_len - hdr_len;
                        let fd_count = data_bytes / std::mem::size_of::<RawFd>();
                        let data_ptr = libc::CMSG_DATA(cmsg);
                        for idx in 0..fd_count {
                            let mut raw_fd: RawFd = -1;
                            std::ptr::copy_nonoverlapping(
                                data_ptr.add(idx * std::mem::size_of::<RawFd>()),
                                (&mut raw_fd as *mut RawFd).cast::<u8>(),
                                std::mem::size_of::<RawFd>(),
                            );
                            if raw_fd >= 0 {
                                // Wrap immediately in OwnedFd so any error path closes all fds.
                                fds.push(OwnedFd::from_raw_fd(raw_fd));
                            }
                        }
                    }
                }
                cmsg = libc::CMSG_NXTHDR(&msg, cmsg);
            }
        }
        break (n as usize, msg.msg_flags, fds);
    };

    let mut owned_fds = received_fds;
    let mut first_fd = if owned_fds.is_empty() {
        None
    } else {
        Some(owned_fds.remove(0))
    };
    drop(owned_fds);

    if first_n == 0 {
        drop(first_fd);
        return Ok(None);
    }

    if (msg_flags & libc::MSG_CTRUNC) != 0 {
        drop(first_fd);
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "SCM_RIGHTS ancillary data truncated",
        ));
    }

    if first_n < hdr_buf.len() {
        read_exact_mid_frame(stream, &mut hdr_buf[first_n..])?;
    }

    let req = MvhReq::decode(&hdr_buf);
    if req.magic != MVH_MAGIC {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!("invalid MVH magic: 0x{:08x}", req.magic),
        ));
    }
    if req.payload_len > MAX_INLINE_BYTES {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!(
                "payload_len {} exceeds MAX_INLINE_BYTES ({})",
                req.payload_len, MAX_INLINE_BYTES
            ),
        ));
    }
    if (req.flags & FLAG_HAS_SHMEM_FD) != 0 && first_fd.is_none() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "FLAG_HAS_SHMEM_FD set without received file descriptor",
        ));
    }
    if (req.flags & FLAG_HAS_SHMEM_FD) == 0 {
        drop(first_fd.take());
    }

    let mut payload = vec![0u8; req.payload_len as usize];
    if !payload.is_empty() {
        read_exact_mid_frame(stream, &mut payload)?;
    }

    Ok(Some((req, first_fd, payload)))
}

/// Finish reading remaining bytes after the first chunk of a frame has already been consumed.
/// Converts `WouldBlock`/`TimedOut` to `Other` so callers never confuse mid-frame timeouts
/// with an idle socket timeout.
fn read_exact_mid_frame(stream: &mut UnixStream, buf: &mut [u8]) -> io::Result<()> {
    stream.read_exact(buf).map_err(|err| {
        if matches!(
            err.kind(),
            io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut
        ) {
            io::Error::new(
                io::ErrorKind::Other,
                format!("timed out reading remaining request bytes: {err}"),
            )
        } else {
            err
        }
    })
}

pub fn send_resp(stream: &mut UnixStream, resp: &MvhResp, payload: &[u8]) -> io::Result<()> {
    if payload.len() > MAX_RESP_PAYLOAD {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            format!(
                "response payload length {} exceeds MAX_RESP_PAYLOAD ({})",
                payload.len(),
                MAX_RESP_PAYLOAD
            ),
        ));
    }
    let mut header = *resp;
    header.payload_len = payload.len() as u32;
    stream.write_all(&header.encode())?;
    if !payload.is_empty() {
        stream.write_all(payload)?;
    }
    Ok(())
}

/// RAII wrapper around a shared `mmap` region backed by a guest shmem fd.
pub struct MmapShared {
    ptr: *mut libc::c_void,
    len: usize,
    map_len: usize,
}

// SAFETY: `MmapShared` exclusively owns the `mmap` range and `munmap` is safe from any thread.
unsafe impl Send for MmapShared {}

impl MmapShared {
    /// Map an `OwnedFd` read/write `MAP_SHARED`, deriving usable size from `fstat`
    /// (`st_size` if > 0) and `mapped_len_hint` (falling back to `mapped_len_hint.max(length)`
    /// for character/deleted `/dev/zero` fds whose `st_size` is 0).
    pub fn open(fd: OwnedFd, mapped_len_hint: u64, length: u64) -> Result<Self, String> {
        // SAFETY: `sysconf(_SC_PAGESIZE)` has no preconditions.
        let raw_page = unsafe { libc::sysconf(libc::_SC_PAGESIZE) };
        if raw_page <= 0 {
            return Err("failed to query system page size".to_string());
        }
        let page_size = raw_page as u64;

        // SAFETY: `st` is zero-initialized POD and `fd` is a valid open file descriptor.
        let mut st: libc::stat = unsafe { std::mem::zeroed() };
        if unsafe { libc::fstat(fd.as_raw_fd(), &mut st) } != 0 {
            return Err(format!(
                "fstat(shmem fd) failed: {}",
                io::Error::last_os_error()
            ));
        }

        let file_type = st.st_mode & libc::S_IFMT;
        let usable_u64 = if st.st_size > 0 {
            let backing = st.st_size as u64;
            if mapped_len_hint > 0 {
                if mapped_len_hint > backing {
                    return Err(format!(
                        "shmem mapped_len_hint ({mapped_len_hint}) exceeds backing st_size ({backing})"
                    ));
                }
                mapped_len_hint
            } else {
                backing
            }
        } else {
            if file_type == libc::S_IFREG {
                return Err("shmem regular file fd has zero st_size".to_string());
            }
            mapped_len_hint.max(length)
        };

        if usable_u64 == 0 {
            return Err("shmem usable size is 0".to_string());
        }
        if usable_u64 < length {
            return Err(format!(
                "shmem usable size ({usable_u64}) is smaller than buffer length ({length})"
            ));
        }

        let map_len_u64 = usable_u64
            .checked_next_multiple_of(page_size)
            .ok_or_else(|| format!("shmem size {usable_u64} overflows page alignment"))?;
        if map_len_u64 == 0 || map_len_u64 % page_size != 0 {
            return Err(format!("shmem map_len {map_len_u64} is not page-aligned"));
        }

        let usable_len = usize::try_from(usable_u64)
            .map_err(|_| format!("shmem usable size {usable_u64} exceeds usize"))?;
        let map_len = usize::try_from(map_len_u64)
            .map_err(|_| format!("shmem map size {map_len_u64} exceeds usize"))?;
        if map_len > isize::MAX as usize {
            return Err(format!("shmem map size {map_len} exceeds isize::MAX"));
        }

        // SAFETY: `fd` is a valid fd, `map_len` is positive and page-aligned, and offset is 0.
        let ptr = unsafe {
            libc::mmap(
                std::ptr::null_mut(),
                map_len,
                libc::PROT_READ | libc::PROT_WRITE,
                libc::MAP_SHARED,
                fd.as_raw_fd(),
                0,
            )
        };
        if ptr == libc::MAP_FAILED || ptr.is_null() {
            return Err(format!(
                "mmap(shmem len={map_len}) failed: {}",
                io::Error::last_os_error()
            ));
        }

        Ok(Self {
            ptr,
            len: usable_len,
            map_len,
        })
    }

    pub fn len(&self) -> usize {
        self.len
    }

    #[allow(dead_code)]
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    pub fn as_slice(&self) -> &[u8] {
        // SAFETY: `self.ptr` was returned by `mmap(..., self.map_len, ...)` and `self.len <= self.map_len`.
        unsafe { std::slice::from_raw_parts(self.ptr.cast::<u8>(), self.len) }
    }

    #[allow(dead_code)]
    pub fn as_mut_slice(&mut self) -> &mut [u8] {
        // SAFETY: `self.ptr` is mapped `PROT_READ | PROT_WRITE` and `self` is uniquely borrowed.
        unsafe { std::slice::from_raw_parts_mut(self.ptr.cast::<u8>(), self.len) }
    }
}

impl Drop for MmapShared {
    fn drop(&mut self) {
        if !self.ptr.is_null() && self.map_len > 0 {
            // SAFETY: `self.ptr` and `self.map_len` came directly from `libc::mmap` in `open`.
            unsafe {
                libc::munmap(self.ptr, self.map_len);
            }
        }
    }
}

#[cfg(test)]
pub(crate) fn create_memfd_with_bytes(name: &str, data: &[u8], backing_len: usize) -> OwnedFd {
    use std::ffi::CString;

    let cname = CString::new(name).expect("valid memfd name");
    // SAFETY: valid C string and flags.
    let raw = unsafe { libc::memfd_create(cname.as_ptr(), libc::MFD_CLOEXEC) };
    assert!(raw >= 0, "memfd_create failed: {}", io::Error::last_os_error());
    // SAFETY: `raw` is a newly created valid fd.
    let fd = unsafe { OwnedFd::from_raw_fd(raw) };
    assert!(backing_len >= data.len());
    // SAFETY: `fd` is valid and `backing_len` fits `off_t`.
    let rc = unsafe { libc::ftruncate(fd.as_raw_fd(), backing_len as libc::off_t) };
    assert_eq!(rc, 0, "ftruncate failed: {}", io::Error::last_os_error());

    let mut written = 0usize;
    while written < data.len() {
        // SAFETY: `data` slice bounds are valid.
        let n = unsafe {
            libc::pwrite(
                fd.as_raw_fd(),
                data[written..].as_ptr().cast::<libc::c_void>(),
                data.len() - written,
                written as libc::off_t,
            )
        };
        assert!(n > 0, "pwrite failed: {}", io::Error::last_os_error());
        written += n as usize;
    }
    fd
}

#[cfg(test)]
pub(crate) fn send_req_with_fds(
    stream: &UnixStream,
    req: &MvhReq,
    fds: &[RawFd],
    payload: &[u8],
) -> io::Result<()> {
    let hdr = req.encode();
    let mut iov = libc::iovec {
        iov_base: hdr.as_ptr().cast::<libc::c_void>().cast_mut(),
        iov_len: hdr.len(),
    };
    let mut cmsg_buf = AlignedCmsgBuf::<128>::zeroed();
    // SAFETY: zero-initialized `msghdr`.
    let mut msg: libc::msghdr = unsafe { std::mem::zeroed() };
    msg.msg_iov = &mut iov;
    msg.msg_iovlen = 1;
    if !fds.is_empty() {
        let data_bytes = std::mem::size_of_val(fds);
        // SAFETY: `cmsg_buf` is large enough (`128 >= CMSG_SPACE(2 * 4)`).
        unsafe {
            msg.msg_control = cmsg_buf.bytes.as_mut_ptr().cast::<libc::c_void>();
            msg.msg_controllen = libc::CMSG_SPACE(data_bytes as u32) as _;
            let cmsg = libc::CMSG_FIRSTHDR(&msg);
            (*cmsg).cmsg_level = libc::SOL_SOCKET;
            (*cmsg).cmsg_type = libc::SCM_RIGHTS;
            (*cmsg).cmsg_len = libc::CMSG_LEN(data_bytes as u32) as _;
            std::ptr::copy_nonoverlapping(
                fds.as_ptr().cast::<u8>(),
                libc::CMSG_DATA(cmsg),
                data_bytes,
            );
        }
    }
    // SAFETY: valid socket fd and properly formed `msghdr`.
    let n = unsafe { libc::sendmsg(stream.as_raw_fd(), &msg, 0) };
    if n < 0 {
        return Err(io::Error::last_os_error());
    }
    assert_eq!(n as usize, REQ_SIZE);
    if !payload.is_empty() {
        let mut s = stream;
        s.write_all(payload)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mvh_req_resp_codec_roundtrip() {
        let req = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_BUFFER,
            process_ref: 0x0102_0304_0506_0708,
            arg0: 4096,
            arg1: 0x20,
            arg2: 8192,
            flags: FLAG_HAS_SHMEM_FD | FLAG_INLINE_BYTES,
            payload_len: 1032,
        };
        let encoded = req.encode();
        assert_eq!(encoded.len(), 48);
        assert_eq!(&encoded[0..4], &MVH_MAGIC.to_le_bytes());
        assert_eq!(&encoded[4..8], &OP_NEW_BUFFER.to_le_bytes());
        assert_eq!(MvhReq::decode(&encoded), req);

        let resp = MvhResp {
            magic: MVH_MAGIC,
            status: 0,
            value0: 0x1122_3344_5566_7788,
            value1: 0x99aa_bbcc_ddee_ff00,
            flags: 3,
            payload_len: 32,
        };
        let resp_bytes = resp.encode();
        assert_eq!(resp_bytes.len(), 32);
        assert_eq!(MvhResp::decode(&resp_bytes), resp);

        let (err_resp, err_payload) = MvhResp::err(7, &"é".repeat(3000));
        assert_eq!(err_resp.status, 7);
        assert_eq!(err_payload.len(), MAX_ERR_MSG_BYTES);
        assert!(std::str::from_utf8(&err_payload).is_ok());

        // Check odd byte boundary truncation: 1 ASCII + 2500 two-byte chars -> 4095 bytes.
        let mut msg = String::from("a");
        msg.push_str(&"é".repeat(2500));
        let (err_resp, err_payload) = MvhResp::err(0, &msg);
        assert_eq!(err_resp.status, 1);
        assert_eq!(err_payload.len(), MAX_ERR_MSG_BYTES - 1);
        assert!(std::str::from_utf8(&err_payload).is_ok());
    }

    #[test]
    fn unix_stream_large_resp_payload_up_to_64_mib() {
        let (mut tx, mut rx) = UnixStream::pair().expect("pair");
        let payload = vec![0xab_u8; MAX_RESP_PAYLOAD];
        let writer = std::thread::spawn(move || {
            let resp = MvhResp::ok_payload(7, 9, payload.len() as u32);
            send_resp(&mut rx, &resp, &payload).expect("send 64 MiB response");
        });

        let mut hdr = [0u8; RESP_SIZE];
        tx.read_exact(&mut hdr).expect("read large resp header");
        let resp = MvhResp::decode(&hdr);
        assert_eq!(resp.magic, MVH_MAGIC);
        assert_eq!(resp.status, 0);
        assert_eq!(resp.value0, 7);
        assert_eq!(resp.value1, 9);
        assert_eq!(resp.payload_len as usize, MAX_RESP_PAYLOAD);

        let mut got = vec![0u8; MAX_RESP_PAYLOAD];
        tx.read_exact(&mut got).expect("read 64 MiB resp payload");
        assert!(got.iter().all(|&b| b == 0xab));
        writer.join().expect("writer join");

        let (_tx2, mut rx2) = UnixStream::pair().expect("pair");
        let oversized = vec![0u8; MAX_RESP_PAYLOAD + 1];
        let resp = MvhResp::ok_payload(1, 0, 0);
        let err = send_resp(&mut rx2, &resp, &oversized).unwrap_err();
        assert_eq!(err.kind(), io::ErrorKind::InvalidInput);
    }

    #[test]
    fn unix_stream_scm_rights_memfd_roundtrip() {
        let (tx, mut rx) = UnixStream::pair().expect("unix stream pair");
        let pattern: Vec<u8> = (0..1032u32).map(|i| ((i * 37 + 11) & 0xff) as u8).collect();
        let memfd = create_memfd_with_bytes("xsim-test-shmem", &pattern, 4096);

        let req = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_BUFFER,
            process_ref: 1,
            arg0: pattern.len() as u64,
            arg1: 0,
            arg2: 4096,
            flags: FLAG_HAS_SHMEM_FD,
            payload_len: 0,
        };
        send_req_with_fds(&tx, &req, &[memfd.as_raw_fd()], &[]).expect("send req with fd");
        drop(memfd);

        let (got_req, got_fd, got_payload) = recv_req(&mut rx)
            .expect("recv_req")
            .expect("expected request");
        assert_eq!(got_req, req);
        assert!(got_payload.is_empty());
        let fd = got_fd.expect("expected received shmem fd");

        let mut mmap = MmapShared::open(fd, got_req.arg2, got_req.arg0).expect("mmap shared");
        assert_eq!(mmap.len(), 4096);
        assert_eq!(&mmap.as_slice()[..pattern.len()], pattern.as_slice());

        mmap.as_mut_slice()[0] ^= 0xff;
        assert_eq!(mmap.as_slice()[0], pattern[0] ^ 0xff);

        // Response send/recv roundtrip
        let resp = MvhResp::ok(42, 0x100000001);
        send_resp(&mut rx, &resp, &[]).expect("send_resp");
        let mut resp_buf = [0u8; RESP_SIZE];
        let mut tx_ref = &tx;
        tx_ref.read_exact(&mut resp_buf).expect("read resp");
        assert_eq!(MvhResp::decode(&resp_buf), resp);

        drop(tx);
        assert!(recv_req(&mut rx).expect("clean EOF").is_none());
    }

    #[test]
    fn unix_stream_recv_req_validation_and_extra_fd_cleanup() {
        // 1. Missing fd when FLAG_HAS_SHMEM_FD is set -> InvalidData
        let (tx, mut rx) = UnixStream::pair().expect("pair");
        let bad_fd_req = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_BUFFER,
            process_ref: 1,
            arg0: 64,
            arg1: 0,
            arg2: 0,
            flags: FLAG_HAS_SHMEM_FD,
            payload_len: 0,
        };
        send_req_with_fds(&tx, &bad_fd_req, &[], &[]).expect("send");
        let err = recv_req(&mut rx).unwrap_err();
        assert_eq!(err.kind(), io::ErrorKind::InvalidData);

        // 2. Extra fds received -> keeps first, closes extras cleanly
        let (tx, mut rx) = UnixStream::pair().expect("pair");
        let fd1 = create_memfd_with_bytes("fd1", b"FIRST", 4096);
        let fd2 = create_memfd_with_bytes("fd2", b"SECOND", 4096);
        let fd2_raw = fd2.as_raw_fd();
        let req = MvhReq {
            magic: MVH_MAGIC,
            op: OP_NEW_BUFFER,
            process_ref: 1,
            arg0: 5,
            arg1: 0,
            arg2: 4096,
            flags: FLAG_HAS_SHMEM_FD,
            payload_len: 0,
        };
        send_req_with_fds(&tx, &req, &[fd1.as_raw_fd(), fd2_raw], &[]).expect("send");
        drop(fd1);
        drop(fd2);
        let (_, kept_fd, _) = recv_req(&mut rx).expect("recv").expect("req");
        let kept_fd = kept_fd.expect("first fd");
        let mmap = MmapShared::open(kept_fd, 4096, 5).expect("mmap");
        assert_eq!(&mmap.as_slice()[..5], b"FIRST");

        // 3. Bad magic -> InvalidData
        let (tx, mut rx) = UnixStream::pair().expect("pair");
        let bad_magic = MvhReq {
            magic: 0xdeadbeef,
            op: OP_PING,
            process_ref: 0,
            arg0: 0,
            arg1: 0,
            arg2: 0,
            flags: 0,
            payload_len: 0,
        };
        send_req_with_fds(&tx, &bad_magic, &[], &[]).expect("send");
        assert_eq!(recv_req(&mut rx).unwrap_err().kind(), io::ErrorKind::InvalidData);

        // 4. Partial header EOF -> UnexpectedEof
        let (mut tx, mut rx) = UnixStream::pair().expect("pair");
        tx.write_all(&[1, 2, 3, 4]).expect("write partial");
        drop(tx);
        assert_eq!(
            recv_req(&mut rx).unwrap_err().kind(),
            io::ErrorKind::UnexpectedEof
        );
    }

    #[test]
    fn mmap_shared_rejects_empty_regular_file() {
        let empty = create_memfd_with_bytes("empty", &[], 0);
        let err = MmapShared::open(empty, 4096, 64).err().expect("must reject empty memfd");
        assert!(err.contains("zero st_size"), "unexpected error: {err}");
    }

    #[test]
    fn mmap_shared_dev_zero_char_fallback() {
        let f = std::fs::OpenOptions::new()
            .read(true)
            .write(true)
            .open("/dev/zero")
            .expect("open /dev/zero");
        let fd: OwnedFd = f.into();
        let mmap = MmapShared::open(fd, 4096, 1032).expect("mmap /dev/zero fallback");
        assert_eq!(mmap.len(), 4096);
        assert!(mmap.as_slice()[..1032].iter().all(|&b| b == 0));
    }
}
