"""Require the audited Darling allocation/wrapper ABI before adding its padding field."""
import hashlib
from pathlib import Path

# Official packaged host provider audited in spawnattr source evidence. Its
# initializer allocates 0xb8, options are at0x80, four padding bytes are at0x84,
# extension pointers begin at0x88, and public posix_spawn describes 0xb8 bytes.
PINNED_KERNEL_SHA256 = "7c4fb3bdf9093cca7e7e6d6533bf8f3595133b30480740fd29d47f199224f5c6"


def verify(path):
    actual = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if actual != PINNED_KERNEL_SHA256:
        raise ValueError("spawnattr padding requires the audited Darling kernel SHA-256; "
                         "review allocation, helper writes and spawn descriptor before updating the pin")
    return actual
