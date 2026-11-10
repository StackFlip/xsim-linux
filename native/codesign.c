#include "codesign.h"

enum { XSIM_EINVAL = 22, XSIM_ENOTSUP = 45, XSIM_EAUTH = 80 };
enum { SUPERBLOB = 0xfade0cc0U, CODEDIRECTORY = 0xfade0c02U };

struct sha256 {
    uint32_t state[8];
    uint64_t bytes;
    unsigned used;
    uint8_t block[64];
};

static uint32_t be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | p[3];
}

static uint64_t be64(const uint8_t *p) {
    return ((uint64_t)be32(p) << 32) | be32(p + 4);
}

static uint32_t rotate(uint32_t x, unsigned n) {
    return (x >> n) | (x << (32 - n));
}

static void sha256_block(struct sha256 *s, const uint8_t *p) {
    static const uint32_t k[64] = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2,
    };
    uint32_t w[64];
    for (unsigned i = 0; i < 16; ++i) w[i] = be32(p + 4 * i);
    for (unsigned i = 16; i < 64; ++i) {
        uint32_t a = w[i - 15], b = w[i - 2];
        w[i] = w[i - 16] + (rotate(a, 7) ^ rotate(a, 18) ^ (a >> 3)) +
               w[i - 7] + (rotate(b, 17) ^ rotate(b, 19) ^ (b >> 10));
    }
    uint32_t a=s->state[0], b=s->state[1], c=s->state[2], d=s->state[3];
    uint32_t e=s->state[4], f=s->state[5], g=s->state[6], h=s->state[7];
    for (unsigned i = 0; i < 64; ++i) {
        uint32_t t1 = h + (rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)) +
                      ((e & f) ^ (~e & g)) + k[i] + w[i];
        uint32_t t2 = (rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)) +
                      ((a & b) ^ (a & c) ^ (b & c));
        h=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
    }
    s->state[0]+=a; s->state[1]+=b; s->state[2]+=c; s->state[3]+=d;
    s->state[4]+=e; s->state[5]+=f; s->state[6]+=g; s->state[7]+=h;
}

static void sha256_init(struct sha256 *s) {
    static const uint32_t initial[8] = {
        0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
        0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19,
    };
    for (unsigned i=0; i<8; ++i) s->state[i]=initial[i];
    s->bytes=0; s->used=0;
}

static void sha256_update(struct sha256 *s, const uint8_t *p, unsigned size) {
    s->bytes += size;
    while (size--) {
        s->block[s->used++] = *p++;
        if (s->used == 64) { sha256_block(s, s->block); s->used=0; }
    }
}

static void sha256_finish(struct sha256 *s, uint8_t hash[32]) {
    uint64_t bits = s->bytes * 8;
    s->block[s->used++] = 0x80;
    if (s->used > 56) {
        while (s->used < 64) s->block[s->used++] = 0;
        sha256_block(s, s->block); s->used = 0;
    }
    while (s->used < 56) s->block[s->used++] = 0;
    for (unsigned i=0; i<8; ++i) s->block[56+i] = bits >> (56-8*i);
    sha256_block(s, s->block);
    for (unsigned i=0; i<32; ++i) hash[i] = s->state[i/4] >> (24-8*(i%4));
}

static long read_exact(xsim_read_at read_at, void *context, void *buffer,
                       unsigned size, uint64_t offset) {
    uint8_t *p = buffer;
    if (offset > INT64_MAX || size > INT64_MAX - offset) return -XSIM_EINVAL;
    while (size) {
        long n = read_at(context, p, (int)size, (int64_t)offset);
        if (n < 0) return n;
        if (n == 0 || (unsigned long)n > size) return -XSIM_EINVAL;
        p += n; size -= (unsigned)n; offset += (unsigned long)n;
    }
    return 0;
}

struct read_cache {
    uint64_t offset;
    unsigned size;
};

/* Read ahead only inside a validated range. Consume bytes in the original
 * order: a bad early page must still beat a later truncated page/hash table.
 * A short or failed speculative read falls back to the original request,
 * retaining read_exact's short-read and errno handling at that boundary.
 */
static long read_cached(xsim_read_at read_at, void *context, void *buffer,
                        unsigned size, uint64_t offset, uint64_t end,
                        uint8_t *bytes, unsigned capacity, struct read_cache *cache) {
    if (offset < cache->offset || offset - cache->offset > cache->size ||
        size > cache->size - (unsigned)(offset - cache->offset)) {
        unsigned request = end - offset > capacity ? capacity : (unsigned)(end - offset);
        long n = read_at(context, bytes, (int)request, (int64_t)offset);
        cache->offset = offset;
        cache->size = n > 0 && (unsigned long)n <= request ? (unsigned)n : 0;
        if (cache->size < size) {
            cache->size = 0;
            return read_exact(read_at, context, buffer, size, offset);
        }
    }
    const uint8_t *source = bytes + (unsigned)(offset - cache->offset);
    for (unsigned i = 0; i < size; ++i) ((uint8_t *)buffer)[i] = source[i];
    return 0;
}

static long verify_directory(xsim_read_at read_at, void *context,
                             const struct xsim_file_signature *sig,
                             uint64_t blob, uint32_t offset, uint32_t blob_length,
                             uint64_t *covered) {
    uint8_t header[64];
    if (offset > blob_length || blob_length - offset < sizeof(header)) return -XSIM_EINVAL;
    long result = read_exact(read_at, context, header, sizeof(header), blob + offset);
    if (result) return result;
    uint32_t length=be32(header+4), version=be32(header+8), hash_offset=be32(header+16);
    uint32_t special_slots=be32(header+24), slots=be32(header+28);
    uint64_t limit=be32(header+32);
    unsigned hash_size=header[36], hash_type=header[37], page_exponent=header[39];
    if (be32(header)!=CODEDIRECTORY || length<64 || length>blob_length-offset) return -XSIM_EINVAL;
    if (hash_type!=2 || hash_size!=32 || page_exponent==0 || page_exponent>20) return -XSIM_ENOTSUP;
    if (version>=0x20100 && be32(header+44)!=0) return -XSIM_ENOTSUP;
    if (version>=0x20300 && be64(header+56)!=0) limit=be64(header+56);
    uint64_t page_size=(uint64_t)1 << page_exponent;
    if (limit==0 || limit>sig->blob_start || limit>INT64_MAX-(uint64_t)sig->file_start ||
        slots!=(limit+page_size-1)/page_size || hash_offset<64 || hash_offset>length ||
        (uint64_t)slots*32>length-hash_offset || (uint64_t)special_slots*32>hash_offset)
        return -XSIM_EINVAL;
    /* 17 KiB of bounded read-ahead, independent of file size/page exponent.
     * Keep the original consumption sizes for failure ordering and fallback.
     */
    uint8_t data_bytes[16 * 1024], hash_bytes[1024];
    struct read_cache data_cache = {0, 0}, hash_cache = {0, 0};
    uint64_t hash_start = blob + offset + hash_offset;
    uint64_t hash_end = hash_start + (uint64_t)slots * 32;
    uint8_t buffer[256], expected[32], actual[32];
    for (uint32_t i=0; i<slots; ++i) {
        struct sha256 s;
        sha256_init(&s);
        uint64_t start=(uint64_t)i*page_size, end=start+page_size;
        if (end>limit) end=limit;
        for (uint64_t cursor=start; cursor<end;) {
            unsigned size=(end-cursor)>sizeof(buffer) ? sizeof(buffer) : (unsigned)(end-cursor);
            result=read_cached(read_at, context, buffer, size, (uint64_t)sig->file_start+cursor,
                               (uint64_t)sig->file_start+limit,
                               data_bytes, sizeof(data_bytes), &data_cache);
            if (result) return result;
            sha256_update(&s, buffer, size); cursor+=size;
        }
        sha256_finish(&s, actual);
        result=read_cached(read_at, context, expected, 32, hash_start+(uint64_t)i*32,
                           hash_end, hash_bytes, sizeof(hash_bytes), &hash_cache);
        if (result) return result;
        unsigned different=0;
        for (unsigned j=0; j<32; ++j) different |= actual[j]^expected[j];
        if (different) return -XSIM_EAUTH;
    }
    *covered=limit;
    return 0;
}

long xsim_register_file_signature(xsim_read_at read_at, void *context,
                                  struct xsim_file_signature *sig) {
    if (!read_at || !sig || sig->file_start<0 || sig->blob_size<12 ||
        sig->blob_size>(64U<<20) || sig->blob_start>INT64_MAX-(uint64_t)sig->file_start ||
        sig->blob_size>INT64_MAX-((uint64_t)sig->file_start+sig->blob_start)) return -XSIM_EINVAL;
    uint64_t blob=(uint64_t)sig->file_start+sig->blob_start;
    uint8_t header[12], index[8];
    long result=read_exact(read_at, context, header, sizeof(header), blob);
    if (result) return result;
    uint32_t length=be32(header+4), count=be32(header+8);
    if (be32(header)!=SUPERBLOB || length<12 || length>sig->blob_size ||
        count>(length-12)/8 || count>4096) return -XSIM_EINVAL;
    /* Prefer the primary CodeDirectory. Alternate hash algorithms are not silently accepted. */
    for (uint32_t i=0; i<count; ++i) {
        result=read_exact(read_at, context, index, 8, blob+12+(uint64_t)i*8);
        if (result) return result;
        if (be32(index)==0) {
            uint32_t offset=be32(index+4);
            if (offset<12+count*8) return -XSIM_EINVAL;
            uint64_t covered=0;
            result=verify_directory(read_at, context, sig, blob, offset, length, &covered);
            if (result) return result;
            sig->file_start=(int64_t)covered;
            return 0;
        }
    }
    return -XSIM_ENOTSUP;
}
