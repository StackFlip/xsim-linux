#pragma once
/* Whole-owner registry. Linux errors are returned to the RPC boundary, which
 * translates them to Darwin. Only the measured FUSE device/anchor domain is
 * supported. Non-FUSE objects refuse rather than sharing guessed identities.
 * XNU reference: vfs_subr.c:1980-2010, vfs_vnops.c:1568-1573. */
#include <cerrno>
#include <cstdint>
#include <limits>
#include <mutex>
#include <new>
#include <vector>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

namespace Xsim {
class FilesystemIdentity {
    struct Descriptor {
        int fd;
        explicit Descriptor(int value):fd(value) {}
        ~Descriptor() { if (fd >= 0) close(fd); }
        Descriptor(const Descriptor&) = delete;
        Descriptor& operator=(const Descriptor&) = delete;
    };
    struct Entry { dev_t device; long type; uint32_t low; int anchor; };
    std::mutex lock;
    std::vector<Entry> entries;
    uint64_t epoch_ = 0, next_ = 1;
    size_t ceiling_;
    uint32_t last_;
    bool closed_ = false;
public:
    explicit FilesystemIdentity(size_t ceiling=4096, uint32_t last=UINT32_MAX):
        ceiling_(ceiling), last_(last) {
        if (getrandom(&epoch_, sizeof(epoch_), 0) != sizeof(epoch_) || !epoch_)
            epoch_ = 0; // fail closed, no clock/PID/process-local allocator
    }
    FilesystemIdentity(const FilesystemIdentity&) = delete;
    ~FilesystemIdentity() { shutdown(); }
    void shutdown() {
        std::lock_guard guard(lock);
        closed_ = true;
        for (auto& entry: entries) { close(entry.anchor); entry.anchor = -1; }
        // IDs remain tombstoned. Shutdown is irreversible.
    }
    uint64_t epoch() const { return epoch_; }
    /* Consumes fd on every path, including malformed admission and epoch.
     * caller admission is performed from SCM_CREDENTIALS before this method.
     * expected=0 is only the client's first identity request, before any ID
     * can have entered its caches. Surviving clients must retain the epoch. */
    int lookup(int fd, bool admitted, uint64_t expected,
               uint64_t& epoch, uint32_t& low, uint32_t& high) {
        Descriptor received(fd);
        epoch=0; low=0; high=0;
        std::lock_guard guard(lock);
        if (!admitted) return EPERM;
        if (closed_ || !epoch_) return EIO;
        if (expected && expected != epoch_) return ESTALE;
        struct stat st{}; struct statfs fs{};
        if (fstat(fd, &st) || fstatfs(fd, &fs)) return errno;
        if (fs.f_type != 0x65735546) return EOPNOTSUPP;
        for (const auto& entry: entries) {
            if (entry.device == st.st_dev && entry.type == fs.f_type) {
                // A dead FUSE daemon fails fstatfs above before publishing ID.
                epoch=epoch_; low=entry.low; high=uint32_t(epoch_ >> 32);
                return 0;
            }
        }
        if (entries.size() >= ceiling_) return ENFILE;
        if (next_ > last_) return EOVERFLOW;
        uint32_t candidate = uint32_t(next_);
        // Check the consumed low-word namespace, not only the full pair.
        for (;;) {
            bool collision = !candidate;
            for (const auto& entry: entries) collision |= entry.low == candidate;
            if (!collision) break;
            if (++next_ > last_) return EOVERFLOW;
            candidate = uint32_t(next_);
        }
        try { entries.push_back({st.st_dev, fs.f_type, candidate, fd}); }
        catch (const std::bad_alloc&) { return ENOMEM; }
        received.fd = -1;
        ++next_; // uint64_t prevents 32-bit wrap, including UINT32_MAX
        epoch=epoch_; low=candidate; high=uint32_t(epoch_ >> 32);
        return 0;
    }
    size_t size() { std::lock_guard guard(lock); return entries.size(); }
};
}
