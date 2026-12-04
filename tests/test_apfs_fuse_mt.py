#!/usr/bin/env python3
"""Tests and benchmarks for multithreaded apfs-fuse, 128 MiB chunk LRU, and RO negative dentry cache."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from tools import build_apfs_fuse_mt as builder

UPSTREAM_APFS = Path("/mnt/DATA/xsim-linux-cache/apfs-fuse")
MT_APFS = Path("/mnt/DATA/xsim-linux-cache/apfs-fuse-mt")
PATCH_PATH = REPO_ROOT / "native/patches/apfs-fuse-mt-lru.patch"
KEEP_CACHE_PATCH = REPO_ROOT / "patches/apfs-fuse/keep-cache.patch"
HOST_DEPS = Path("/mnt/DATA/xsim-linux-cache/host-deps")


CPP_HARNESS_SOURCE = r"""
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <random>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include <bzlib.h>
#include <zlib.h>
extern "C" {
#include <lzfse.h>
}

#include "ApfsLib/ApfsContainer.h"
#include "ApfsLib/ApfsDir.h"
#include "ApfsLib/ApfsVolume.h"
#include "ApfsLib/BTree.h"
#include "ApfsLib/Crc32.h"
#include "ApfsLib/Device.h"
#include "ApfsLib/DeviceDMG.h"
#include "ApfsLib/DiskImageFile.h"
#include "ApfsLib/DiskStruct.h"
#include "ApfsLib/Endian.h"
#include "ApfsLib/NegativeDentryCache.h"
#include "ApfsLib/Util.h"
#include "Crypto/Aes.h"
#include "Crypto/AesXts.h"
#include "Crypto/Sha256.h"

namespace {

#define CHECK(cond)                                                                      \
    do {                                                                                 \
        if (!(cond)) {                                                                   \
            std::cerr << "CHECK FAILED (" << __FILE__ << ":" << __LINE__ << "): "        \
                      << #cond << std::endl;                                             \
            std::abort();                                                                \
        }                                                                                \
    } while (0)

std::string Sha256Hex(const uint8_t *data, size_t len) {
    SHA256 h;
    h.Init();
    h.Update(data, len);
    uint8_t digest[32] = {};
    h.Final(digest);
    static const char hex[] = "0123456789abcdef";
    std::string out(64, '0');
    for (size_t i = 0; i < 32; ++i) {
        out[2 * i] = hex[(digest[i] >> 4) & 0xF];
        out[2 * i + 1] = hex[digest[i] & 0xF];
    }
    return out;
}

std::string Base64Encode(const uint8_t *data, size_t len) {
    static const char tbl[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve(((len + 2) / 3) * 4);
    for (size_t i = 0; i < len; i += 3) {
        uint32_t v = static_cast<uint32_t>(data[i]) << 16;
        if (i + 1 < len) v |= static_cast<uint32_t>(data[i + 1]) << 8;
        if (i + 2 < len) v |= static_cast<uint32_t>(data[i + 2]);
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out.push_back((i + 1 < len) ? tbl[(v >> 6) & 0x3F] : '=');
        out.push_back((i + 2 < len) ? tbl[v & 0x3F] : '=');
    }
    return out;
}

void WriteBE32(uint8_t *p, uint32_t v) {
    p[0] = static_cast<uint8_t>((v >> 24) & 0xFF);
    p[1] = static_cast<uint8_t>((v >> 16) & 0xFF);
    p[2] = static_cast<uint8_t>((v >> 8) & 0xFF);
    p[3] = static_cast<uint8_t>(v & 0xFF);
}

void WriteBE64(uint8_t *p, uint64_t v) {
    WriteBE32(p, static_cast<uint32_t>(v >> 32));
    WriteBE32(p + 4, static_cast<uint32_t>(v & 0xFFFFFFFFU));
}

struct ChunkSpec {
    uint32_t method;
    std::vector<uint8_t> compressed;
    uint64_t disk_offset;
    uint64_t disk_length;
    uint64_t dmg_offset;
    uint64_t dmg_length;
};

std::vector<uint8_t> CompressZlibBlock(const uint8_t *src, size_t len) {
    uLongf dst_len = compressBound(static_cast<uLong>(len));
    std::vector<uint8_t> out(dst_len);
    int rc = compress2(out.data(), &dst_len, src, static_cast<uLong>(len), 1);
    CHECK(rc == Z_OK);
    out.resize(dst_len);
    return out;
}

std::vector<uint8_t> CompressBz2Block(const uint8_t *src, size_t len) {
    unsigned int dst_len = static_cast<unsigned int>(len + len / 100 + 600);
    std::vector<uint8_t> out(dst_len);
    int rc = BZ2_bzBuffToBuffCompress(
        reinterpret_cast<char *>(out.data()), &dst_len,
        const_cast<char *>(reinterpret_cast<const char *>(src)),
        static_cast<unsigned int>(len), 1, 0, 30);
    CHECK(rc == BZ_OK);
    out.resize(dst_len);
    return out;
}

std::vector<uint8_t> CompressLzfseBlock(const uint8_t *src, size_t len) {
    std::vector<uint8_t> out(len + 65536);
    size_t got = lzfse_encode_buffer(out.data(), out.size(), src, len, nullptr);
    CHECK(got > 0);
    out.resize(got);
    return out;
}

void WriteSyntheticDmg(
    const std::string &path,
    const std::vector<uint8_t> &raw_disk,
    size_t chunk_size,
    const std::vector<uint32_t> &methods)
{
    CHECK(chunk_size % 0x200 == 0);
    CHECK(raw_disk.size() % chunk_size == 0);
    const size_t nchunks = raw_disk.size() / chunk_size;

    std::vector<uint8_t> file_bytes;
    std::vector<ChunkSpec> specs;
    specs.reserve(nchunks);

    for (size_t i = 0; i < nchunks; ++i) {
        const uint32_t method = methods[i % methods.size()];
        const uint8_t *src = raw_disk.data() + i * chunk_size;
        ChunkSpec cs{};
        cs.method = method;
        cs.disk_offset = i * chunk_size;
        cs.disk_length = chunk_size;
        cs.dmg_offset = file_bytes.size();

        if (method == 1) {
            cs.compressed.assign(src, src + chunk_size);
        } else if (method == 2) {
            // Zero-fill chunk: verify source disk slice is zeroed.
            for (size_t b = 0; b < chunk_size; ++b) {
                CHECK(src[b] == 0);
            }
        } else if (method == 0x80000005U) {
            cs.compressed = CompressZlibBlock(src, chunk_size);
        } else if (method == 0x80000006U) {
            cs.compressed = CompressBz2Block(src, chunk_size);
        } else if (method == 0x80000007U) {
            cs.compressed = CompressLzfseBlock(src, chunk_size);
        } else {
            CHECK(false && "unsupported test method");
        }
        cs.dmg_length = cs.compressed.size();
        file_bytes.insert(file_bytes.end(), cs.compressed.begin(), cs.compressed.end());
        specs.push_back(std::move(cs));
    }

    const uint64_t data_fork_len = file_bytes.size();

    // Build mish blob: 0xCC header + nchunks * 0x28 entries
    std::vector<uint8_t> mish(0xCC + nchunks * 0x28, 0);
    std::memcpy(mish.data(), "mish", 4);
    WriteBE32(mish.data() + 0x04, 1);
    WriteBE64(mish.data() + 0x08, 0);
    WriteBE64(mish.data() + 0x10, raw_disk.size() / 0x200);
    WriteBE64(mish.data() + 0x18, 0);
    WriteBE32(mish.data() + 0xC8, static_cast<uint32_t>(nchunks));
    for (size_t i = 0; i < nchunks; ++i) {
        uint8_t *e = mish.data() + 0xCC + i * 0x28;
        WriteBE32(e + 0x00, specs[i].method);
        WriteBE32(e + 0x04, 0);
        WriteBE64(e + 0x08, specs[i].disk_offset / 0x200);
        WriteBE64(e + 0x10, specs[i].disk_length / 0x200);
        WriteBE64(e + 0x18, specs[i].dmg_offset);
        WriteBE64(e + 0x20, specs[i].dmg_length);
    }

    std::string xml =
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<plist version=\"1.0\"><dict><key>resource-fork</key><dict>"
        "<key>blkx</key><array><dict><key>Data</key><data>" +
        Base64Encode(mish.data(), mish.size()) +
        "</data></dict></array></dict></dict></plist>\n";

    const uint64_t xml_off = file_bytes.size();
    file_bytes.insert(file_bytes.end(), xml.begin(), xml.end());

    std::vector<uint8_t> koly(0x200, 0);
    std::memcpy(koly.data(), "koly", 4);
    WriteBE32(koly.data() + 0x04, 4);
    WriteBE32(koly.data() + 0x08, 0x200);
    WriteBE64(koly.data() + 0x18, 0);
    WriteBE64(koly.data() + 0x20, data_fork_len);
    WriteBE64(koly.data() + 0xD8, xml_off);
    WriteBE64(koly.data() + 0xE0, xml.size());
    WriteBE32(koly.data() + 0x1E8, 1);
    WriteBE64(koly.data() + 0x1EC, raw_disk.size() / 0x200);
    file_bytes.insert(file_bytes.end(), koly.begin(), koly.end());

    std::ofstream ofs(path, std::ios::binary | std::ios::trunc);
    CHECK(ofs.is_open());
    ofs.write(reinterpret_cast<const char *>(file_bytes.data()),
              static_cast<std::streamsize>(file_bytes.size()));
    CHECK(ofs.good());
}

void StampFletcher64(uint8_t *blk, size_t size) {
    std::memset(blk, 0, 8);
    const uint32_t *words = reinterpret_cast<const uint32_t *>(blk);
    const size_t nwords = size / sizeof(uint32_t);
    uint64_t f = Fletcher64(words + 2, nwords - 2, 0);
    uint64_t sum1 = f & 0xFFFFFFFFULL;
    uint64_t sum2 = f >> 32;
    uint32_t ck0 = static_cast<uint32_t>(0xFFFFFFFFULL - ((sum1 + sum2) % 0xFFFFFFFFULL));
    uint32_t ck1 = static_cast<uint32_t>(0xFFFFFFFFULL - ((sum1 + ck0) % 0xFFFFFFFFULL));
    uint32_t *out = reinterpret_cast<uint32_t *>(blk);
    out[0] = ck0;
    out[1] = ck1;
    CHECK(VerifyBlock(blk, size));
}

struct KV {
    std::vector<uint8_t> key;
    std::vector<uint8_t> val;
};

void BuildVarBTreeNode(
    uint8_t *blk, size_t blksize,
    uint64_t oid, uint64_t xid,
    uint16_t flags, uint16_t level,
    const std::vector<KV> &items,
    const btree_info_t *info)
{
    std::memset(blk, 0, blksize);
    auto *hdr = reinterpret_cast<btree_node_phys_t *>(blk);
    hdr->btn_o.o_oid = oid;
    hdr->btn_o.o_xid = xid;
    hdr->btn_o.o_type = ((flags & BTNODE_ROOT) ? OBJECT_TYPE_BTREE : OBJECT_TYPE_BTREE_NODE) | OBJ_VIRTUAL;
    hdr->btn_o.o_subtype = OBJECT_TYPE_FSTREE;
    hdr->btn_flags = flags;
    hdr->btn_level = level;
    hdr->btn_nkeys = static_cast<uint32_t>(items.size());

    uint16_t table_bytes = static_cast<uint16_t>(items.size() * sizeof(kvloc_t));
    hdr->btn_table_space.off = 0;
    hdr->btn_table_space.len = table_bytes;

    const size_t keys_start = sizeof(btree_node_phys_t) + table_bytes;
    const size_t vals_end = (flags & BTNODE_ROOT) ? (blksize - sizeof(btree_info_t)) : blksize;

    auto *toc = reinterpret_cast<kvloc_t *>(blk + sizeof(btree_node_phys_t));
    size_t koff = 0;
    size_t voff = 0;
    for (size_t i = 0; i < items.size(); ++i) {
        const auto &kv = items[i];
        std::memcpy(blk + keys_start + koff, kv.key.data(), kv.key.size());
        voff += kv.val.size();
        std::memcpy(blk + vals_end - voff, kv.val.data(), kv.val.size());

        toc[i].k.off = static_cast<uint16_t>(koff);
        toc[i].k.len = static_cast<uint16_t>(kv.key.size());
        toc[i].v.off = static_cast<uint16_t>(voff);
        toc[i].v.len = static_cast<uint16_t>(kv.val.size());

        koff += kv.key.size();
        CHECK(keys_start + koff <= vals_end - voff);
    }

    if (flags & BTNODE_ROOT) {
        CHECK(info != nullptr);
        std::memcpy(blk + blksize - sizeof(btree_info_t), info, sizeof(btree_info_t));
    }
    StampFletcher64(blk, blksize);
}

void BuildFixOmapBTreeRoot(
    uint8_t *blk, size_t blksize,
    uint64_t oid, uint64_t xid,
    const std::vector<std::pair<omap_key_t, omap_val_t>> &items)
{
    std::memset(blk, 0, blksize);
    auto *hdr = reinterpret_cast<btree_node_phys_t *>(blk);
    hdr->btn_o.o_oid = oid;
    hdr->btn_o.o_xid = xid;
    hdr->btn_o.o_type = OBJECT_TYPE_BTREE | OBJ_PHYSICAL;
    hdr->btn_o.o_subtype = OBJECT_TYPE_OMAP;
    hdr->btn_flags = BTNODE_ROOT | BTNODE_LEAF | BTNODE_FIXED_KV_SIZE;
    hdr->btn_level = 0;
    hdr->btn_nkeys = static_cast<uint32_t>(items.size());
    hdr->btn_table_space.off = 0;
    hdr->btn_table_space.len = static_cast<uint16_t>(items.size() * sizeof(kvoff_t));

    const size_t keys_start = sizeof(btree_node_phys_t) + hdr->btn_table_space.len;
    const size_t vals_end = blksize - sizeof(btree_info_t);
    auto *toc = reinterpret_cast<kvoff_t *>(blk + sizeof(btree_node_phys_t));
    size_t koff = 0;
    size_t voff = 0;

    for (size_t i = 0; i < items.size(); ++i) {
        std::memcpy(blk + keys_start + koff, &items[i].first, sizeof(omap_key_t));
        voff += sizeof(omap_val_t);
        std::memcpy(blk + vals_end - voff, &items[i].second, sizeof(omap_val_t));
        toc[i].k = static_cast<uint16_t>(koff);
        toc[i].v = static_cast<uint16_t>(voff);
        koff += sizeof(omap_key_t);
    }

    btree_info_t info{};
    info.bt_fixed.bt_flags = BTREE_UINT64_KEYS | BTREE_PHYSICAL;
    info.bt_fixed.bt_node_size = static_cast<uint32_t>(blksize);
    info.bt_fixed.bt_key_size = sizeof(omap_key_t);
    info.bt_fixed.bt_val_size = sizeof(omap_val_t);
    info.bt_longest_key = sizeof(omap_key_t);
    info.bt_longest_val = sizeof(omap_val_t);
    info.bt_key_count = items.size();
    info.bt_node_count = 1;
    std::memcpy(blk + blksize - sizeof(btree_info_t), &info, sizeof(info));
    StampFletcher64(blk, blksize);
}

std::vector<uint8_t> MakeInodeKVKey(uint64_t ino) {
    j_inode_key_t k{};
    k.hdr.obj_id_and_type = APFS_TYPE_ID(APFS_TYPE_INODE, ino);
    std::vector<uint8_t> out(sizeof(k));
    std::memcpy(out.data(), &k, sizeof(k));
    return out;
}

std::vector<uint8_t> MakeInodeKVVal(uint64_t parent_id, uint64_t private_id, uint16_t mode, uint64_t size, bool has_dstream, int32_t nchildren) {
    size_t extra = 0;
    if (has_dstream) {
        extra = sizeof(xf_blob_t) + sizeof(x_field_t) + sizeof(j_dstream_t);
    }
    std::vector<uint8_t> out(sizeof(j_inode_val_t) + extra, 0);
    auto *v = reinterpret_cast<j_inode_val_t *>(out.data());
    v->parent_id = parent_id;
    v->private_id = private_id;
    v->nchildren = nchildren;
    v->mode = mode;
    if (has_dstream) {
        auto *xf = reinterpret_cast<xf_blob_t *>(v->xfields);
        xf->xf_num_exts = 1;
        xf->xf_used_data = sizeof(x_field_t) + sizeof(j_dstream_t);
        auto *f = reinterpret_cast<x_field_t *>(xf->xf_data);
        f[0].x_type = INO_EXT_TYPE_DSTREAM;
        f[0].x_flags = 0;
        f[0].x_size = sizeof(j_dstream_t);
        auto *ds = reinterpret_cast<j_dstream_t *>(v->xfields + sizeof(xf_blob_t) + sizeof(x_field_t));
        ds->size = size;
        ds->alloced_size = (size + 4095) & ~4095ULL;
    }
    return out;
}

std::vector<uint8_t> MakeDrecKey(uint64_t parent_id, const std::string &name) {
    const uint16_t nlen = static_cast<uint16_t>(name.size() + 1);
    std::vector<uint8_t> out(sizeof(j_drec_hashed_key_t) + nlen, 0);
    auto *k = reinterpret_cast<j_drec_hashed_key_t *>(out.data());
    k->hdr.obj_id_and_type = APFS_TYPE_ID(APFS_TYPE_DIR_REC, parent_id);
    k->name_len_and_hash = HashFilename(reinterpret_cast<const uint8_t *>(name.c_str()), nlen, true);
    std::memcpy(k->name, name.c_str(), nlen);
    return out;
}

std::vector<uint8_t> MakeDrecVal(uint64_t file_id, uint16_t dtype) {
    std::vector<uint8_t> out(sizeof(j_drec_val_t), 0);
    auto *v = reinterpret_cast<j_drec_val_t *>(out.data());
    v->file_id = file_id;
    v->flags = dtype;
    return out;
}

std::vector<uint8_t> MakeExtentKey(uint64_t priv_id, uint64_t logical_addr) {
    j_file_extent_key_t k{};
    k.hdr.obj_id_and_type = APFS_TYPE_ID(APFS_TYPE_FILE_EXTENT, priv_id);
    k.logical_addr = logical_addr;
    std::vector<uint8_t> out(sizeof(k));
    std::memcpy(out.data(), &k, sizeof(k));
    return out;
}

std::vector<uint8_t> MakeExtentVal(uint64_t len, uint64_t phys_blk) {
    j_file_extent_val_t v{};
    v.len_and_flags = len;
    v.phys_block_num = phys_blk;
    v.crypto_id = 0;
    std::vector<uint8_t> out(sizeof(v));
    std::memcpy(out.data(), &v, sizeof(v));
    return out;
}

uint64_t Rotl4Key(const std::vector<uint8_t> &k) {
    uint64_t v = 0;
    std::memcpy(&v, k.data(), sizeof(v));
    return (v << 4) | (v >> 60);
}

bool ApfsKeyLess(const KV &a, const KV &b) {
    uint64_t ka = Rotl4Key(a.key);
    uint64_t kb = Rotl4Key(b.key);
    if (ka != kb) return ka < kb;
    if ((ka & 0xF) == APFS_TYPE_DIR_REC) {
        const auto *da = reinterpret_cast<const j_drec_hashed_key_t *>(a.key.data());
        const auto *db = reinterpret_cast<const j_drec_hashed_key_t *>(b.key.data());
        uint32_t ha = da->name_len_and_hash & J_DREC_HASH_MASK;
        uint32_t hb = db->name_len_and_hash & J_DREC_HASH_MASK;
        if (ha != hb) return ha < hb;
        return apfs_strncmp(da->name, da->name_len_and_hash & J_DREC_LEN_MASK,
                            db->name, db->name_len_and_hash & J_DREC_LEN_MASK) < 0;
    }
    if ((ka & 0xF) == APFS_TYPE_FILE_EXTENT) {
        const auto *fa = reinterpret_cast<const j_file_extent_key_t *>(a.key.data());
        const auto *fb = reinterpret_cast<const j_file_extent_key_t *>(b.key.data());
        return fa->logical_addr < fb->logical_addr;
    }
    return false;
}

void TestCrcAndHashFilename() {
    const std::vector<std::string> names = {
        "System", "Library", ".GlobalPreferences.plist", "UIKitCore.framework",
        "SpringBoard", "Caf\xc3\xa9", "Info.plist", "libsystem_kernel.dylib",
        "Preferences", "MobileGestalt.plist", "nonexistent_probe_A", "nonexistent_probe_B",
        "dyld_sim_shared_cache_x86_64", "Foundation", "CoreFoundation"
    };

    Crc32 ref_crc(true, 0x1EDC6F41);
    std::vector<uint32_t> ref_hashes;
    std::vector<uint32_t> ref_crcs;
    for (const auto &n : names) {
        ref_hashes.push_back(HashFilename(reinterpret_cast<const uint8_t *>(n.c_str()),
                                          static_cast<uint16_t>(n.size() + 1), true));
        ref_crcs.push_back(ref_crc.GetDataCRC(reinterpret_cast<const uint8_t *>(n.data()),
                                              n.size(), 0xFFFFFFFFU, 0xFFFFFFFFU));
    }

    constexpr int kThreads = 16;
    constexpr int kIters = 1500;
    std::vector<std::thread> threads;
    for (int t = 0; t < kThreads; ++t) {
        threads.emplace_back([&, t]() {
            for (int i = 0; i < kIters; ++i) {
                const size_t idx = static_cast<size_t>((t * 131 + i) % names.size());
                const auto &n = names[idx];
                uint32_t h = HashFilename(reinterpret_cast<const uint8_t *>(n.c_str()),
                                          static_cast<uint16_t>(n.size() + 1), true);
                CHECK(h == ref_hashes[idx]);
                uint32_t c = ref_crc.GetDataCRC(reinterpret_cast<const uint8_t *>(n.data()),
                                                n.size(), 0xFFFFFFFFU, 0xFFFFFFFFU);
                CHECK(c == ref_crcs[idx]);
            }
        });
    }
    for (auto &th : threads) th.join();
    std::cout << "[PASS] TestCrcAndHashFilename (16 threads x " << kIters << " iters)" << std::endl;
}

void TestCryptoConstThreadSafety() {
    uint8_t key[32];
    for (size_t i = 0; i < sizeof(key); ++i) key[i] = static_cast<uint8_t>(i * 7 + 3);

    AES ref_aes;
    ref_aes.SetKey(key, AES::AES_128);
    AesXts ref_xts;
    ref_xts.SetKey(key, key + 16);

    constexpr size_t kNumUnits = 16;
    constexpr size_t kUnitBytes = 512;
    std::vector<std::vector<uint8_t>> cbc_inputs(kNumUnits, std::vector<uint8_t>(kUnitBytes));
    std::vector<std::vector<uint8_t>> cbc_ivs(kNumUnits, std::vector<uint8_t>(16));
    std::vector<std::vector<uint8_t>> cbc_expected(kNumUnits, std::vector<uint8_t>(kUnitBytes));
    std::vector<std::vector<uint8_t>> xts_expected(kNumUnits, std::vector<uint8_t>(kUnitBytes));

    for (size_t u = 0; u < kNumUnits; ++u) {
        for (size_t j = 0; j < kUnitBytes; ++j)
            cbc_inputs[u][j] = static_cast<uint8_t>((u * 37 + j * 13) & 0xFF);
        for (size_t j = 0; j < 16; ++j)
            cbc_ivs[u][j] = static_cast<uint8_t>(u * 19 + j);

        ref_aes.SetIV(cbc_ivs[u].data());
        ref_aes.DecryptCBC(cbc_inputs[u].data(), cbc_expected[u].data(), kUnitBytes);
        ref_xts.Decrypt(xts_expected[u].data(), cbc_inputs[u].data(), kUnitBytes, 1000 + u);
    }

    const AES &const_aes = ref_aes;
    const AesXts &const_xts = ref_xts;
    std::vector<std::thread> threads;
    for (int t = 0; t < 16; ++t) {
        threads.emplace_back([&, t]() {
            std::vector<uint8_t> out(kUnitBytes);
            for (int i = 0; i < 400; ++i) {
                size_t u = static_cast<size_t>((t + i) % kNumUnits);
                const_aes.DecryptCBC(cbc_inputs[u].data(), out.data(), kUnitBytes, cbc_ivs[u].data());
                CHECK(out == cbc_expected[u]);
                const_xts.Decrypt(out.data(), cbc_inputs[u].data(), kUnitBytes, 1000 + u);
                CHECK(out == xts_expected[u]);
            }
        });
    }
    for (auto &th : threads) th.join();
    std::cout << "[PASS] TestCryptoConstThreadSafety" << std::endl;
}

void TestDiskImageFilePread(const std::string &tmpdir) {
    const std::string raw_path = tmpdir + "/raw_img.bin";
    constexpr size_t kSize = 2 * 1024 * 1024;
    std::vector<uint8_t> ref(kSize);
    for (size_t i = 0; i < kSize; ++i)
        ref[i] = static_cast<uint8_t>((i * 29 + (i >> 8) * 17) & 0xFF);

    {
        std::ofstream ofs(raw_path, std::ios::binary | std::ios::trunc);
        ofs.write(reinterpret_cast<const char *>(ref.data()), static_cast<std::streamsize>(ref.size()));
        CHECK(ofs.good());
    }

    DiskImageFile img;
    CHECK(img.Open(raw_path.c_str()));
    CHECK(img.CheckSetupEncryption());
    CHECK(img.GetContentSize() == kSize);

    std::vector<std::thread> threads;
    for (int t = 0; t < 16; ++t) {
        threads.emplace_back([&, t]() {
            std::mt19937 rng(static_cast<uint32_t>(1000 + t));
            std::vector<uint8_t> buf;
            for (int i = 0; i < 300; ++i) {
                size_t off = rng() % (kSize - 1);
                size_t max_len = std::min<size_t>(16384, kSize - off);
                size_t len = (rng() % max_len) + 1;
                buf.assign(len, 0);
                CHECK(img.ReadExact(off, buf.data(), len));
                CHECK(std::memcmp(buf.data(), ref.data() + off, len) == 0);
            }
        });
    }
    for (auto &th : threads) th.join();
    img.Close();
    std::cout << "[PASS] TestDiskImageFilePread" << std::endl;
}

void TestNegativeDentryCache() {
    NegativeDentryCache cache(4, std::chrono::milliseconds(60));
    CHECK(!cache.Contains(2, ".GlobalPreferences.plist"));
    cache.Insert(2, ".GlobalPreferences.plist");
    CHECK(cache.Contains(2, ".GlobalPreferences.plist"));

    // Wait past TTL -> expires
    std::this_thread::sleep_for(std::chrono::milliseconds(90));
    CHECK(!cache.Contains(2, ".GlobalPreferences.plist"));
    CHECK(cache.GetStats().expirations >= 1);

    // FIFO capacity bound = 4 (Contains does not mutate order so reads share lock)
    cache.Configure(4, std::chrono::hours(24));
    cache.Insert(2, "a");
    cache.Insert(2, "b");
    cache.Insert(2, "c");
    cache.Insert(2, "d");
    CHECK(cache.Contains(2, "a")); // read hit does not reorder FIFO queue
    cache.Insert(2, "e");          // evicts 'a' (oldest insertion)
    CHECK(!cache.Contains(2, "a"));
    CHECK(cache.Contains(2, "b"));
    CHECK(cache.Contains(2, "c"));
    CHECK(cache.Contains(2, "d"));
    CHECK(cache.Contains(2, "e"));
    CHECK(cache.GetStats().entries == 4);
    CHECK(cache.GetStats().evictions >= 1);

    // Concurrent read-heavy stress with long (>SSO) names + concurrent writers (TSan safety)
    cache.Configure(2048, std::chrono::seconds(60));
    for (int i = 0; i < 512; ++i) {
        std::string name = "com.apple.UIKitCore.missing_resource_" + std::to_string(i);
        cache.Insert(10 + static_cast<uint64_t>(i % 4), name.c_str());
    }
    std::vector<std::thread> threads;
    for (int t = 0; t < 16; ++t) {
        threads.emplace_back([&, t]() {
            for (int i = 0; i < 1500; ++i) {
                int id = (t * 37 + i) % 768;
                uint64_t dino = 10 + static_cast<uint64_t>(id % 4);
                std::string name = "com.apple.UIKitCore.missing_resource_" + std::to_string(id);
                if (!cache.Contains(dino, name.c_str()) && (t < 2 || (i % 16) == 0)) {
                    cache.Insert(dino, name.c_str());
                }
            }
        });
    }
    for (auto &th : threads) th.join();
    CHECK(cache.GetStats().entries <= 2048);
    CHECK(cache.GetStats().hits > 0);

    // TTL=0 disables cache cleanly
    cache.Configure(256, std::chrono::milliseconds(0));
    cache.Insert(2, "never_cached");
    CHECK(!cache.Contains(2, "never_cached"));
    std::cout << "[PASS] TestNegativeDentryCache" << std::endl;
}

void TestDeviceDmgMultiThreadAndLru(const std::string &tmpdir) {
    constexpr size_t kChunkSize = 256 * 1024; // 256 KiB per DMG chunk
    constexpr size_t kNumChunks = 48;         // 12 MiB total virtual disk
    const size_t disk_bytes = kChunkSize * kNumChunks;

    std::vector<uint8_t> raw_disk(disk_bytes, 0);
    std::vector<uint32_t> methods(kNumChunks);
    for (size_t c = 0; c < kNumChunks; ++c) {
        if (c == 10 || c == 33) {
            methods[c] = 2; // zero-fill chunk
        } else if (c == 5 || c == 29) {
            methods[c] = 1; // raw chunk
        } else if (c % 3 == 0) {
            methods[c] = 0x80000007U; // LZFSE
        } else if (c % 3 == 1) {
            methods[c] = 0x80000005U; // zlib
        } else {
            methods[c] = 0x80000006U; // bzip2
        }
        if (methods[c] != 2) {
            uint8_t *p = raw_disk.data() + c * kChunkSize;
            for (size_t i = 0; i < kChunkSize; ++i) {
                // Mix compressible patterns + variation so codecs exercise real compression.
                p[i] = static_cast<uint8_t>(((i / 16) * 7 + c * 19 + (i & 3)) & 0xFF);
            }
        }
    }

    const std::string ref_sha = Sha256Hex(raw_disk.data(), raw_disk.size());
    const std::string dmg_path = tmpdir + "/multi_codec.dmg";
    WriteSyntheticDmg(dmg_path, raw_disk, kChunkSize, methods);

    // Check default budget == 128 MiB, and env var override.
    {
        DeviceDMG default_dmg;
        CHECK(default_dmg.GetCacheStats().budget_bytes == 128ULL * 1024ULL * 1024ULL);
        setenv("APFS_FUSE_DMG_CACHE_MB", "32", 1);
        DeviceDMG env_dmg;
        CHECK(env_dmg.GetCacheStats().budget_bytes == 32ULL * 1024ULL * 1024ULL);
        unsetenv("APFS_FUSE_DMG_CACHE_MB");
    }

    DeviceDMG dmg;
    CHECK(dmg.Open(dmg_path.c_str()));
    CHECK(dmg.GetSize() == disk_bytes);
    // Tight 2 MiB budget (8 x 256 KiB chunks out of 44 compressed chunks) forces heavy LRU eviction!
    constexpr size_t kBudgetBytes = 2 * 1024 * 1024;
    dmg.SetCacheBudgetBytes(kBudgetBytes);

    // Phase 1: Simultaneous cold miss coalescing on chunk 0 across 16 threads
    {
        std::atomic<int> ready{0};
        std::vector<std::thread> racers;
        for (int t = 0; t < 16; ++t) {
            racers.emplace_back([&, t]() {
                std::vector<uint8_t> slice(4096);
                ready.fetch_add(1);
                while (ready.load() < 16) {}
                CHECK(dmg.Read(slice.data(), static_cast<uint64_t>(t * 4096), 4096));
                CHECK(std::memcmp(slice.data(), raw_disk.data() + t * 4096, 4096) == 0);
            });
        }
        for (auto &th : racers) th.join();
    }

    // Phase 2: 16 concurrent threads reading full virtual disk + cross-chunk random slices
    std::vector<std::vector<uint8_t>> thread_full_reads(4, std::vector<uint8_t>(disk_bytes, 0));
    std::vector<std::thread> workers;
    for (int t = 0; t < 16; ++t) {
        workers.emplace_back([&, t]() {
            if (t < 4) {
                // Full disk scan in non-aligned 97 KiB stripes
                size_t pos = 0;
                const size_t step = 97 * 1024 + t * 512;
                while (pos < disk_bytes) {
                    size_t n = std::min(step, disk_bytes - pos);
                    CHECK(dmg.Read(thread_full_reads[t].data() + pos, pos, n));
                    pos += n;
                }
            } else {
                std::mt19937 rng(static_cast<uint32_t>(7000 + t));
                std::vector<uint8_t> buf;
                for (int i = 0; i < 200; ++i) {
                    // Cross-chunk read spans
                    size_t c = rng() % (kNumChunks - 1);
                    size_t off = c * kChunkSize + (kChunkSize - 4096) + (rng() % 4096);
                    size_t len = 16384;
                    buf.assign(len, 0);
                    CHECK(dmg.Read(buf.data(), off, len));
                    CHECK(std::memcmp(buf.data(), raw_disk.data() + off, len) == 0);
                }
            }
        });
    }
    for (auto &th : workers) th.join();

    for (int t = 0; t < 4; ++t) {
        CHECK(Sha256Hex(thread_full_reads[t].data(), thread_full_reads[t].size()) == ref_sha);
    }

    auto stats = dmg.GetCacheStats();
    CHECK(stats.cached_bytes <= kBudgetBytes);
    CHECK(stats.evictions > 0);
    CHECK(stats.hits > 0);
    CHECK(stats.misses > 0);
    dmg.Close();
    std::cout << "[PASS] TestDeviceDmgMultiThreadAndLru sha256=" << ref_sha
              << " hits=" << stats.hits << " misses=" << stats.misses
              << " coalesced=" << stats.coalesced << " evictions=" << stats.evictions
              << " cached_bytes=" << stats.cached_bytes << std::endl;
}

void TestFullApfsStackInCompressedDmg(const std::string &tmpdir) {
    constexpr size_t kBlkSize = 4096;
    constexpr size_t kTotalBlks = 64; // 256 KiB APFS container across 4 compressed DMG chunks
    std::vector<uint8_t> disk(kTotalBlks * kBlkSize, 0);

    auto blkPtr = [&](size_t idx) -> uint8_t * {
        CHECK(idx < kTotalBlks);
        return disk.data() + idx * kBlkSize;
    };

    // Block 0: NX superblock
    {
        auto *nx = reinterpret_cast<nx_superblock_t *>(blkPtr(0));
        nx->nx_o.o_oid = 1;
        nx->nx_o.o_xid = 1;
        nx->nx_o.o_type = OBJECT_TYPE_NX_SUPERBLOCK | OBJ_EPHEMERAL;
        nx->nx_magic = NX_MAGIC;
        nx->nx_block_size = kBlkSize;
        nx->nx_block_count = kTotalBlks;
        nx->nx_next_oid = 0x1000;
        nx->nx_next_xid = 2;
        nx->nx_xp_desc_blocks = 1;
        nx->nx_xp_desc_base = 1;
        nx->nx_xp_desc_index = 0;
        nx->nx_xp_desc_len = 2; // CheckPointMap::Init iterates blk_count = nx_xp_desc_len - 1 = 1
        nx->nx_spaceman_oid = 3;
        nx->nx_omap_oid = 4;
        nx->nx_max_file_systems = NX_MAX_FILE_SYSTEMS;
        nx->nx_fs_oid[0] = 0x400;
        StampFletcher64(blkPtr(0), kBlkSize);
    }

    // Block 1: Checkpoint map mapping spaceman oid 3 -> paddr 2
    {
        auto *cpm = reinterpret_cast<checkpoint_map_phys_t *>(blkPtr(1));
        cpm->cpm_o.o_oid = 1;
        cpm->cpm_o.o_xid = 1;
        cpm->cpm_o.o_type = OBJECT_TYPE_CHECKPOINT_MAP | OBJ_EPHEMERAL;
        cpm->cpm_flags = CHECKPOINT_MAP_LAST;
        cpm->cpm_count = 1;
        cpm->cpm_map[0].cpm_type = OBJECT_TYPE_SPACEMAN | OBJ_EPHEMERAL;
        cpm->cpm_map[0].cpm_size = kBlkSize;
        cpm->cpm_map[0].cpm_oid = 3;
        cpm->cpm_map[0].cpm_paddr = 2;
        StampFletcher64(blkPtr(1), kBlkSize);
    }

    // Block 2: Spaceman
    {
        auto *sm = reinterpret_cast<spaceman_phys_t *>(blkPtr(2));
        sm->sm_o.o_oid = 3;
        sm->sm_o.o_xid = 1;
        sm->sm_o.o_type = OBJECT_TYPE_SPACEMAN | OBJ_EPHEMERAL;
        sm->sm_block_size = kBlkSize;
        sm->sm_dev[SD_MAIN].sm_block_count = kTotalBlks;
        sm->sm_dev[SD_MAIN].sm_free_count = 16;
        StampFletcher64(blkPtr(2), kBlkSize);
    }

    // Block 4: Container omap_phys_t -> omap btree at block 5
    {
        auto *om = reinterpret_cast<omap_phys_t *>(blkPtr(4));
        om->om_o.o_oid = 4;
        om->om_o.o_xid = 1;
        om->om_o.o_type = OBJECT_TYPE_OMAP | OBJ_PHYSICAL;
        om->om_tree_type = OBJECT_TYPE_BTREE | OBJ_PHYSICAL;
        om->om_tree_oid = 5;
        StampFletcher64(blkPtr(4), kBlkSize);
    }

    // Block 5: Container omap btree root mapping vol oid 0x400 -> paddr 6
    {
        omap_key_t k{};
        k.ok_oid = 0x400;
        k.ok_xid = 1;
        omap_val_t v{};
        v.ov_flags = 0;
        v.ov_size = kBlkSize;
        v.ov_paddr = 6;
        BuildFixOmapBTreeRoot(blkPtr(5), kBlkSize, 5, 1, {{k, v}});
    }

    // Block 6: APFS Volume superblock
    {
        auto *sb = reinterpret_cast<apfs_superblock_t *>(blkPtr(6));
        sb->apfs_o.o_oid = 0x400;
        sb->apfs_o.o_xid = 1;
        sb->apfs_o.o_type = OBJECT_TYPE_FS | OBJ_VIRTUAL;
        sb->apfs_magic = APFS_MAGIC;
        sb->apfs_incompatible_features = APFS_INCOMPAT_CASE_INSENSITIVE | APFS_INCOMPAT_NORMALIZATION_INSENSITIVE;
        sb->apfs_fs_flags = APFS_FS_UNENCRYPTED;
        sb->apfs_omap_oid = 7;
        sb->apfs_root_tree_oid = 0x500;
        sb->apfs_next_obj_id = 100;
        std::memcpy(sb->apfs_volname, "TestVol", 8);
        StampFletcher64(blkPtr(6), kBlkSize);
    }

    // Block 7: Volume omap_phys_t -> omap btree at block 8
    {
        auto *om = reinterpret_cast<omap_phys_t *>(blkPtr(7));
        om->om_o.o_oid = 7;
        om->om_o.o_xid = 1;
        om->om_o.o_type = OBJECT_TYPE_OMAP | OBJ_PHYSICAL;
        om->om_tree_type = OBJECT_TYPE_BTREE | OBJ_PHYSICAL;
        om->om_tree_oid = 8;
        StampFletcher64(blkPtr(7), kBlkSize);
    }

    // Block 8: Volume omap btree root mapping FS tree nodes 0x500->9 (root index), 0x501->10 (leaf 0), 0x502->11 (leaf 1)
    {
        auto mk = [](uint64_t oid, uint64_t paddr) {
            omap_key_t k{};
            k.ok_oid = oid;
            k.ok_xid = 1;
            omap_val_t v{};
            v.ov_flags = 0;
            v.ov_size = kBlkSize;
            v.ov_paddr = paddr;
            return std::make_pair(k, v);
        };
        BuildFixOmapBTreeRoot(blkPtr(8), kBlkSize, 8, 1, {
            mk(0x500, 9),
            mk(0x501, 10),
            mk(0x502, 11),
        });
    }

    // Build FS_TREE entries: root dir (ino=2) + 8 regular files (ino=16..23), each 8 KiB payload at blocks 16 + 2*i
    constexpr int kNumFiles = 8;
    std::vector<std::string> filenames;
    std::vector<std::vector<uint8_t>> file_payloads;
    std::vector<KV> all_kvs;

    all_kvs.push_back({
        MakeInodeKVKey(ROOT_DIR_INO_NUM),
        MakeInodeKVVal(ROOT_DIR_PARENT, ROOT_DIR_INO_NUM, MODE_S_IFDIR | 0755, 0, false, kNumFiles)
    });

    for (int i = 0; i < kNumFiles; ++i) {
        const uint64_t ino = 16 + static_cast<uint64_t>(i);
        const uint64_t pblk = 16 + static_cast<uint64_t>(i) * 2;
        std::string fname = "file_" + std::to_string(i) + ".bin";
        filenames.push_back(fname);

        std::vector<uint8_t> payload(8192);
        for (size_t b = 0; b < payload.size(); ++b)
            payload[b] = static_cast<uint8_t>((b * 11 + i * 53) & 0xFF);
        std::memcpy(blkPtr(pblk), payload.data(), payload.size());
        file_payloads.push_back(std::move(payload));

        all_kvs.push_back({MakeDrecKey(ROOT_DIR_INO_NUM, fname), MakeDrecVal(ino, DT_REG)});
        all_kvs.push_back({MakeInodeKVKey(ino), MakeInodeKVVal(ROOT_DIR_INO_NUM, ino, MODE_S_IFREG | 0644, 8192, true, 1)});
        all_kvs.push_back({MakeExtentKey(ino, 0), MakeExtentVal(8192, pblk)});
    }

    std::sort(all_kvs.begin(), all_kvs.end(), ApfsKeyLess);
    const size_t split = all_kvs.size() / 2;
    std::vector<KV> leaf0(all_kvs.begin(), all_kvs.begin() + static_cast<ptrdiff_t>(split));
    std::vector<KV> leaf1(all_kvs.begin() + static_cast<ptrdiff_t>(split), all_kvs.end());

    // Block 10: FS leaf 0 (oid 0x501)
    BuildVarBTreeNode(blkPtr(10), kBlkSize, 0x501, 1, BTNODE_LEAF, 0, leaf0, nullptr);
    // Block 11: FS leaf 1 (oid 0x502)
    BuildVarBTreeNode(blkPtr(11), kBlkSize, 0x502, 1, BTNODE_LEAF, 0, leaf1, nullptr);

    // Block 9: FS root index (oid 0x500, level 1)
    auto make_oid_val = [](uint64_t oid) {
        std::vector<uint8_t> v(sizeof(oid_t));
        std::memcpy(v.data(), &oid, sizeof(oid_t));
        return v;
    };
    btree_info_t fs_info{};
    fs_info.bt_fixed.bt_flags = BTREE_KV_NONALIGNED;
    fs_info.bt_fixed.bt_node_size = kBlkSize;
    fs_info.bt_longest_key = 64;
    fs_info.bt_longest_val = 256;
    fs_info.bt_key_count = all_kvs.size();
    fs_info.bt_node_count = 3;
    BuildVarBTreeNode(blkPtr(9), kBlkSize, 0x500, 1, BTNODE_ROOT, 1, {
        {leaf0.front().key, make_oid_val(0x501)},
        {leaf1.front().key, make_oid_val(0x502)},
    }, &fs_info);

    const std::string apfs_dmg_path = tmpdir + "/apfs_stack.dmg";
    WriteSyntheticDmg(apfs_dmg_path, disk, 64 * 1024, {0x80000007U, 0x80000005U, 0x80000006U, 0x80000007U});

    DeviceDMG dmg;
    CHECK(dmg.Open(apfs_dmg_path.c_str()));
    ApfsContainer container(&dmg, 0, dmg.GetSize());
    CHECK(container.Init());
    std::unique_ptr<ApfsVolume> vol(container.GetVolume(0));
    CHECK(vol != nullptr);

    // Hammer ApfsDir across 16 concurrent threads!
    std::vector<std::thread> threads;
    for (int t = 0; t < 16; ++t) {
        threads.emplace_back([&, t]() {
            ApfsDir dir(*vol);
            for (int iter = 0; iter < 50; ++iter) {
                std::vector<ApfsDir::DirRec> listing;
                CHECK(dir.ListDirectory(listing, ROOT_DIR_INO_NUM));
                CHECK(listing.size() == static_cast<size_t>(kNumFiles));

                for (int i = 0; i < kNumFiles; ++i) {
                    const size_t idx = static_cast<size_t>((t + iter + i) % kNumFiles);
                    ApfsDir::DirRec rec;
                    CHECK(dir.LookupName(rec, ROOT_DIR_INO_NUM, filenames[idx].c_str()));
                    CHECK(rec.file_id == 16 + idx);

                    ApfsDir::Inode ino;
                    CHECK(dir.GetInode(ino, rec.file_id));
                    CHECK(ino.ds_size == 8192);

                    std::vector<uint8_t> data(8192, 0);
                    CHECK(dir.ReadFile(data.data(), ino.private_id, 0, data.size()));
                    CHECK(data == file_payloads[idx]);

                    // Negative probe
                    ApfsDir::DirRec miss;
                    CHECK(!dir.LookupName(miss, ROOT_DIR_INO_NUM, ".GlobalPreferences.plist"));
                }
            }
        });
    }
    for (auto &th : threads) th.join();
    std::cout << "[PASS] TestFullApfsStackInCompressedDmg (16 threads x 50 iters)" << std::endl;
}

void RunBenchmark(const std::string &tmpdir) {
    constexpr size_t kChunkSize = 512 * 1024; // 512 KiB chunks (similar to UDIF DMG)
    constexpr size_t kNumChunks = 128;        // 64 MiB virtual disk
    const size_t disk_bytes = kChunkSize * kNumChunks;

    std::vector<uint8_t> raw_disk(disk_bytes);
    for (size_t i = 0; i < disk_bytes; ++i) {
        raw_disk[i] = static_cast<uint8_t>(((i >> 5) * 13 + (i & 7) * 3) & 0xFF);
    }

    const std::string bench_dmg_path = tmpdir + "/bench.dmg";
    WriteSyntheticDmg(bench_dmg_path, raw_disk, kChunkSize,
                      {0x80000007U, 0x80000005U, 0x80000007U, 0x80000006U});

    struct WorkloadItem {
        uint64_t offset;
        size_t size;
    };
    // 4800 reads of 4 KiB concentrated 92% on a 16 MiB hot working set (32 chunks)
    constexpr size_t kThreads = 8;
    constexpr size_t kReadsPerThread = 600;
    std::vector<std::vector<WorkloadItem>> ops(kThreads, std::vector<WorkloadItem>(kReadsPerThread));
    for (size_t t = 0; t < kThreads; ++t) {
        std::mt19937 rng(static_cast<uint32_t>(4242 + t));
        for (size_t i = 0; i < kReadsPerThread; ++i) {
            size_t chunk = (rng() % 100 < 92) ? (rng() % 32) : (rng() % kNumChunks);
            size_t off_in_chunk = (rng() % (kChunkSize / 4096)) * 4096;
            ops[t][i] = {static_cast<uint64_t>(chunk * kChunkSize + off_in_chunk), 4096};
        }
    }

    auto run_mode = [&](size_t budget_bytes, size_t nthreads) {
        DeviceDMG dmg;
        CHECK(dmg.Open(bench_dmg_path.c_str()));
        dmg.SetCacheBudgetBytes(budget_bytes);

        auto t0 = std::chrono::steady_clock::now();
        std::vector<std::thread> ths;
        for (size_t t = 0; t < nthreads; ++t) {
            ths.emplace_back([&, t]() {
                std::vector<uint8_t> buf(4096);
                const size_t start_grp = (nthreads == 1) ? 0 : t;
                const size_t end_grp = (nthreads == 1) ? kThreads : (t + 1);
                for (size_t g = start_grp; g < end_grp; ++g) {
                    for (const auto &op : ops[g]) {
                        CHECK(dmg.Read(buf.data(), op.offset, op.size));
                    }
                }
            });
        }
        for (auto &th : ths) th.join();
        auto t1 = std::chrono::steady_clock::now();
        double sec = std::chrono::duration<double>(t1 - t0).count();
        auto st = dmg.GetCacheStats();
        dmg.Close();
        return std::make_pair(sec, st);
    };

    // Baseline: single-threaded uncached (budget = 0, analogous to thrashing 1-slot cache on mixed chunks)
    auto [st_uncached_sec, st_uncached_stats] = run_mode(0, 1);
    // Multithreaded with 128 MiB LRU cache across 8 threads
    auto [mt_cached_sec, mt_cached_stats] = run_mode(128ULL * 1024ULL * 1024ULL, kThreads);

    const double total_mib = static_cast<double>(kThreads * kReadsPerThread * 4096ULL) / (1024.0 * 1024.0);
    const double uncached_mib_s = total_mib / st_uncached_sec;
    const double cached_mib_s = total_mib / mt_cached_sec;
    const double hit_rate = (mt_cached_stats.hits + mt_cached_stats.misses) > 0
        ? static_cast<double>(mt_cached_stats.hits) / static_cast<double>(mt_cached_stats.hits + mt_cached_stats.misses)
        : 0.0;
    const double speedup = st_uncached_sec / mt_cached_sec;

    std::cout << "BENCHMARK_JSON="
              << "{\"total_reads\":" << (kThreads * kReadsPerThread)
              << ",\"total_mib\":" << std::fixed << std::setprecision(3) << total_mib
              << ",\"st_uncached_sec\":" << std::setprecision(6) << st_uncached_sec
              << ",\"st_uncached_mib_s\":" << std::setprecision(2) << uncached_mib_s
              << ",\"mt_cached_sec\":" << std::setprecision(6) << mt_cached_sec
              << ",\"mt_cached_mib_s\":" << std::setprecision(2) << cached_mib_s
              << ",\"hits\":" << mt_cached_stats.hits
              << ",\"misses\":" << mt_cached_stats.misses
              << ",\"coalesced\":" << mt_cached_stats.coalesced
              << ",\"evictions\":" << mt_cached_stats.evictions
              << ",\"cached_bytes\":" << mt_cached_stats.cached_bytes
              << ",\"hit_rate\":" << std::setprecision(4) << hit_rate
              << ",\"speedup\":" << std::setprecision(2) << speedup
              << "}" << std::endl;

    CHECK(hit_rate >= 0.85);
    CHECK(speedup >= 2.0);

    // Concurrent NegativeDentryCache reader throughput check
    NegativeDentryCache neg_cache(65536, std::chrono::hours(24));
    constexpr size_t kNegEntries = 2048;
    std::vector<std::string> neg_names;
    neg_names.reserve(kNegEntries);
    for (size_t i = 0; i < kNegEntries; ++i) {
        neg_names.push_back("System/Library/MissingFramework_" + std::to_string(i) + ".plist");
        neg_cache.Insert(2 + (i % 8), neg_names.back().c_str());
    }
    constexpr size_t kNegReaders = 8;
    constexpr size_t kLookupsPerReader = 200000;
    std::atomic<uint64_t> neg_hits{0};
    auto nt0 = std::chrono::steady_clock::now();
    std::vector<std::thread> rthreads;
    for (size_t t = 0; t < kNegReaders; ++t) {
        rthreads.emplace_back([&, t]() {
            uint64_t local_hits = 0;
            for (size_t i = 0; i < kLookupsPerReader; ++i) {
                const size_t idx = (t * 257 + i) % kNegEntries;
                if (neg_cache.Contains(2 + (idx % 8), neg_names[idx].c_str()))
                    ++local_hits;
            }
            neg_hits.fetch_add(local_hits, std::memory_order_relaxed);
        });
    }
    for (auto &th : rthreads) th.join();
    auto nt1 = std::chrono::steady_clock::now();
    const double neg_sec = std::chrono::duration<double>(nt1 - nt0).count();
    const uint64_t total_lookups = kNegReaders * kLookupsPerReader;
    const double mlookups_s = (static_cast<double>(total_lookups) / 1e6) / neg_sec;
    CHECK(neg_hits.load() == total_lookups);
    CHECK(neg_cache.GetStats().hits == total_lookups);
    std::cout << "NEG_CACHE_BENCH_JSON="
              << "{\"threads\":" << kNegReaders
              << ",\"lookups\":" << total_lookups
              << ",\"elapsed_sec\":" << std::setprecision(6) << neg_sec
              << ",\"mlookups_per_sec\":" << std::setprecision(2) << mlookups_s
              << "}" << std::endl;
}

class MemoryCountingDevice : public Device {
public:
    explicit MemoryCountingDevice(std::vector<uint8_t> disk, size_t blksize)
        : disk_(std::move(disk)), blksize_(blksize), reads_per_blk_(disk_.size() / blksize, 0) {}

    bool Open(const char *) override { return true; }
    void Close() override {}
    bool Read(void *data, uint64_t offs, uint64_t len) override {
        if (offs > disk_.size() || len > disk_.size() - offs)
            return false;
        std::memcpy(data, disk_.data() + offs, len);
        const size_t first = static_cast<size_t>(offs / blksize_);
        const size_t last = static_cast<size_t>((offs + len - 1) / blksize_);
        for (size_t b = first; b <= last; ++b)
            ++reads_per_blk_[b];
        return true;
    }
    uint64_t GetSize() const override { return disk_.size(); }

    void ResetCounts() { std::fill(reads_per_blk_.begin(), reads_per_blk_.end(), 0); }
    uint64_t ReadCount(size_t blk) const { return reads_per_blk_[blk]; }

private:
    std::vector<uint8_t> disk_;
    size_t blksize_;
    std::vector<uint64_t> reads_per_blk_;
};

void BuildFixU64BTreeNode(
    uint8_t *blk, size_t blksize,
    uint64_t oid, uint64_t xid,
    uint16_t flags, uint16_t level,
    const std::vector<std::pair<uint64_t, uint64_t>> &items,
    uint64_t total_keys, uint64_t total_nodes)
{
    std::memset(blk, 0, blksize);
    auto *hdr = reinterpret_cast<btree_node_phys_t *>(blk);
    hdr->btn_o.o_oid = oid;
    hdr->btn_o.o_xid = xid;
    hdr->btn_o.o_type = ((flags & BTNODE_ROOT) ? OBJECT_TYPE_BTREE : OBJECT_TYPE_BTREE_NODE) | OBJ_PHYSICAL;
    hdr->btn_o.o_subtype = OBJECT_TYPE_FSTREE;
    hdr->btn_flags = flags | BTNODE_FIXED_KV_SIZE;
    hdr->btn_level = level;
    hdr->btn_nkeys = static_cast<uint32_t>(items.size());
    hdr->btn_table_space.off = 0;
    hdr->btn_table_space.len = static_cast<uint16_t>(items.size() * sizeof(kvoff_t));

    const size_t keys_start = sizeof(btree_node_phys_t) + hdr->btn_table_space.len;
    const size_t vals_end = (flags & BTNODE_ROOT) ? (blksize - sizeof(btree_info_t)) : blksize;
    auto *toc = reinterpret_cast<kvoff_t *>(blk + sizeof(btree_node_phys_t));
    size_t koff = 0;
    size_t voff = 0;
    for (size_t i = 0; i < items.size(); ++i) {
        std::memcpy(blk + keys_start + koff, &items[i].first, sizeof(uint64_t));
        voff += sizeof(uint64_t);
        std::memcpy(blk + vals_end - voff, &items[i].second, sizeof(uint64_t));
        toc[i].k = static_cast<uint16_t>(koff);
        toc[i].v = static_cast<uint16_t>(voff);
        koff += sizeof(uint64_t);
        CHECK(keys_start + koff <= vals_end - voff);
    }
    if (flags & BTNODE_ROOT) {
        btree_info_t info{};
        info.bt_fixed.bt_flags = BTREE_UINT64_KEYS | BTREE_PHYSICAL;
        info.bt_fixed.bt_node_size = static_cast<uint32_t>(blksize);
        info.bt_fixed.bt_key_size = sizeof(uint64_t);
        info.bt_fixed.bt_val_size = sizeof(uint64_t);
        info.bt_longest_key = sizeof(uint64_t);
        info.bt_longest_val = sizeof(uint64_t);
        info.bt_key_count = total_keys;
        info.bt_node_count = total_nodes;
        std::memcpy(blk + blksize - sizeof(btree_info_t), &info, sizeof(info));
    }
    StampFletcher64(blk, blksize);
}

void InitMinimalContainerBlocks(std::vector<uint8_t> &disk, size_t blksize, size_t total_blks) {
    auto blkPtr = [&](size_t idx) -> uint8_t * { return disk.data() + idx * blksize; };
    {
        auto *nx = reinterpret_cast<nx_superblock_t *>(blkPtr(0));
        nx->nx_o.o_oid = 1;
        nx->nx_o.o_xid = 1;
        nx->nx_o.o_type = OBJECT_TYPE_NX_SUPERBLOCK | OBJ_EPHEMERAL;
        nx->nx_magic = NX_MAGIC;
        nx->nx_block_size = static_cast<uint32_t>(blksize);
        nx->nx_block_count = total_blks;
        nx->nx_next_oid = 0x1000;
        nx->nx_next_xid = 2;
        nx->nx_xp_desc_blocks = 1;
        nx->nx_xp_desc_base = 1;
        nx->nx_xp_desc_index = 0;
        nx->nx_xp_desc_len = 2;
        nx->nx_spaceman_oid = 3;
        nx->nx_omap_oid = 4;
        nx->nx_max_file_systems = NX_MAX_FILE_SYSTEMS;
        StampFletcher64(blkPtr(0), blksize);
    }
    {
        auto *cpm = reinterpret_cast<checkpoint_map_phys_t *>(blkPtr(1));
        cpm->cpm_o.o_oid = 1;
        cpm->cpm_o.o_xid = 1;
        cpm->cpm_o.o_type = OBJECT_TYPE_CHECKPOINT_MAP | OBJ_EPHEMERAL;
        cpm->cpm_flags = CHECKPOINT_MAP_LAST;
        cpm->cpm_count = 1;
        cpm->cpm_map[0].cpm_type = OBJECT_TYPE_SPACEMAN | OBJ_EPHEMERAL;
        cpm->cpm_map[0].cpm_size = static_cast<uint32_t>(blksize);
        cpm->cpm_map[0].cpm_oid = 3;
        cpm->cpm_map[0].cpm_paddr = 2;
        StampFletcher64(blkPtr(1), blksize);
    }
    {
        auto *sm = reinterpret_cast<spaceman_phys_t *>(blkPtr(2));
        sm->sm_o.o_oid = 3;
        sm->sm_o.o_xid = 1;
        sm->sm_o.o_type = OBJECT_TYPE_SPACEMAN | OBJ_EPHEMERAL;
        sm->sm_block_size = static_cast<uint32_t>(blksize);
        sm->sm_dev[SD_MAIN].sm_block_count = total_blks;
        StampFletcher64(blkPtr(2), blksize);
    }
    {
        auto *om = reinterpret_cast<omap_phys_t *>(blkPtr(4));
        om->om_o.o_oid = 4;
        om->om_o.o_xid = 1;
        om->om_o.o_type = OBJECT_TYPE_OMAP | OBJ_PHYSICAL;
        om->om_tree_type = OBJECT_TYPE_BTREE | OBJ_PHYSICAL;
        om->om_tree_oid = 5;
        StampFletcher64(blkPtr(4), blksize);
    }
    BuildFixOmapBTreeRoot(blkPtr(5), blksize, 5, 1, {});
}

void TestBTreeNonLeafPinningAndBoundedFallback() {
    CHECK(BTREE_MAP_MAX_NODES == 8);
    constexpr size_t kBlkSize = 4096;
    constexpr size_t kTotalBlks = 64;

    // Part 1: 3-level tree with 3 non-leaf nodes (root=10, internal=11,12) + 20 leaves (20..39).
    // With BTREE_MAP_MAX_NODES=8, all 3 non-leaf nodes must stay pinned while leaves evict.
    {
        std::vector<uint8_t> disk(kTotalBlks * kBlkSize, 0);
        InitMinimalContainerBlocks(disk, kBlkSize, kTotalBlks);
        auto blkPtr = [&](size_t idx) -> uint8_t * { return disk.data() + idx * kBlkSize; };

        for (uint64_t i = 0; i < 20; ++i) {
            uint64_t k = 100 + i;
            uint64_t v = 1000 + i;
            BuildFixU64BTreeNode(blkPtr(20 + i), kBlkSize, 20 + i, 1, BTNODE_LEAF, 0, {{k, v}}, 20, 23);
        }
        std::vector<std::pair<uint64_t, uint64_t>> int0_items, int1_items;
        for (uint64_t i = 0; i < 10; ++i) int0_items.push_back({100 + i, 20 + i});
        for (uint64_t i = 10; i < 20; ++i) int1_items.push_back({100 + i, 20 + i});
        BuildFixU64BTreeNode(blkPtr(11), kBlkSize, 11, 1, 0, 1, int0_items, 20, 23);
        BuildFixU64BTreeNode(blkPtr(12), kBlkSize, 12, 1, 0, 1, int1_items, 20, 23);
        BuildFixU64BTreeNode(blkPtr(10), kBlkSize, 10, 1, BTNODE_ROOT, 2, {{100, 11}, {110, 12}}, 20, 23);

        MemoryCountingDevice dev(std::move(disk), kBlkSize);
        ApfsContainer container(&dev, 0, dev.GetSize());
        CHECK(container.Init());
        BTree tree(container);
        CHECK(tree.Init(10, 1, nullptr));

        auto verify_sweep = [&](int rounds) {
            for (int r = 0; r < rounds; ++r) {
                for (uint64_t i = 0; i < 20; ++i) {
                    uint64_t k = 100 + i;
                    BTreeEntry e;
                    CHECK(tree.Lookup(e, &k, sizeof(k), CompareStdKey, nullptr, true));
                    CHECK(e.val_len == sizeof(uint64_t));
                    uint64_t got = *reinterpret_cast<const uint64_t *>(e.val);
                    CHECK(got == 1000 + i);
                }
            }
        };

        verify_sweep(1);
        dev.ResetCounts();
        verify_sweep(4);

        CHECK(dev.ReadCount(10) == 0);
        CHECK(dev.ReadCount(11) == 0);
        CHECK(dev.ReadCount(12) == 0);
        uint64_t leaf_rereads = 0;
        for (size_t b = 20; b < 40; ++b)
            leaf_rereads += dev.ReadCount(b);
        CHECK(leaf_rereads > 0);
    }

    // Part 2: 11 non-leaf nodes (root=10 + internal=40..49) > BTREE_MAP_MAX_NODES=8.
    // Bounded fallback must evict excess non-leaf nodes rather than growing m_nodes unbounded.
    {
        std::vector<uint8_t> disk(kTotalBlks * kBlkSize, 0);
        InitMinimalContainerBlocks(disk, kBlkSize, kTotalBlks);
        auto blkPtr = [&](size_t idx) -> uint8_t * { return disk.data() + idx * kBlkSize; };

        std::vector<std::pair<uint64_t, uint64_t>> root_items;
        for (uint64_t i = 0; i < 10; ++i) {
            uint64_t k = 200 + i;
            uint64_t v = 2000 + i;
            BuildFixU64BTreeNode(blkPtr(50 + i), kBlkSize, 50 + i, 1, BTNODE_LEAF, 0, {{k, v}}, 10, 21);
            BuildFixU64BTreeNode(blkPtr(40 + i), kBlkSize, 40 + i, 1, 0, 1, {{k, 50 + i}}, 10, 21);
            root_items.push_back({k, 40 + i});
        }
        BuildFixU64BTreeNode(blkPtr(10), kBlkSize, 10, 1, BTNODE_ROOT, 2, root_items, 10, 21);

        MemoryCountingDevice dev(std::move(disk), kBlkSize);
        ApfsContainer container(&dev, 0, dev.GetSize());
        CHECK(container.Init());
        BTree tree(container);
        CHECK(tree.Init(10, 1, nullptr));

        auto sweep = [&]() {
            for (uint64_t i = 0; i < 10; ++i) {
                uint64_t k = 200 + i;
                BTreeEntry e;
                CHECK(tree.Lookup(e, &k, sizeof(k), CompareStdKey, nullptr, true));
                CHECK(*reinterpret_cast<const uint64_t *>(e.val) == 2000 + i);
            }
        };

        sweep();
        dev.ResetCounts();
        sweep();

        uint64_t internal_rereads = 0;
        for (size_t b = 40; b < 50; ++b)
            internal_rereads += dev.ReadCount(b);
        CHECK(internal_rereads >= 3);
    }

    std::cout << "[PASS] TestBTreeNonLeafPinningAndBoundedFallback" << std::endl;
}

} // namespace

int main(int argc, char **argv) {
    if (argc < 3) {
        std::cerr << "usage: " << argv[0] << " <test|bench|btree_evict> <tmpdir>" << std::endl;
        return 2;
    }
    const std::string mode = argv[1];
    const std::string tmpdir = argv[2];
    if (mode == "test") {
#ifndef TEST_BTREE_EVICT
        static_assert(BTREE_MAP_MAX_NODES == 32768, "BTREE_MAP_MAX_NODES must default to 32768");
#endif
        TestCrcAndHashFilename();
        TestCryptoConstThreadSafety();
        TestDiskImageFilePread(tmpdir);
        TestNegativeDentryCache();
        TestDeviceDmgMultiThreadAndLru(tmpdir);
        TestFullApfsStackInCompressedDmg(tmpdir);
        return 0;
    }
    if (mode == "bench") {
        RunBenchmark(tmpdir);
        return 0;
    }
    if (mode == "btree_evict") {
        TestBTreeNonLeafPinningAndBoundedFallback();
        return 0;
    }
    return 2;
}
"""


def _apfs_lib_sources(apfs_root: Path) -> tuple[list[str], list[str]]:
    cxx_sources = [
        "ApfsLib/ApfsContainer.cpp",
        "ApfsLib/ApfsDir.cpp",
        "ApfsLib/ApfsNodeMapper.cpp",
        "ApfsLib/ApfsNodeMapperBTree.cpp",
        "ApfsLib/ApfsVolume.cpp",
        "ApfsLib/BlockDumper.cpp",
        "ApfsLib/BTree.cpp",
        "ApfsLib/CheckPointMap.cpp",
        "ApfsLib/Crc32.cpp",
        "ApfsLib/Decmpfs.cpp",
        "ApfsLib/Device.cpp",
        "ApfsLib/DeviceDMG.cpp",
        "ApfsLib/DeviceLinux.cpp",
        "ApfsLib/DeviceSparseImage.cpp",
        "ApfsLib/DiskImageFile.cpp",
        "ApfsLib/GptPartitionMap.cpp",
        "ApfsLib/KeyMgmt.cpp",
        "ApfsLib/PList.cpp",
        "ApfsLib/Unicode.cpp",
        "ApfsLib/Util.cpp",
        "Crypto/Aes.cpp",
        "Crypto/AesXts.cpp",
        "Crypto/Asn1Der.cpp",
        "Crypto/Crypto.cpp",
        "Crypto/Des.cpp",
        "Crypto/Sha1.cpp",
        "Crypto/Sha256.cpp",
        "Crypto/TripleDes.cpp",
    ]
    c_sources = [
        "3rdparty/lzfse/src/lzfse_decode.c",
        "3rdparty/lzfse/src/lzfse_decode_base.c",
        "3rdparty/lzfse/src/lzfse_encode.c",
        "3rdparty/lzfse/src/lzfse_encode_base.c",
        "3rdparty/lzfse/src/lzfse_fse.c",
        "3rdparty/lzfse/src/lzvn_decode_base.c",
        "3rdparty/lzfse/src/lzvn_encode_base.c",
    ]
    return (
        [str(apfs_root / p) for p in cxx_sources],
        [str(apfs_root / p) for p in c_sources],
    )


def _compile_cpp_harness(
    apfs_root: Path,
    work_dir: Path,
    name: str,
    cxx_flags: list[str],
    c_flags: list[str],
    ld_flags: list[str],
    extra_defs: list[str] | None = None,
) -> tuple[Path, list[str]]:
    harness_cpp = work_dir / "harness.cpp"
    harness_cpp.write_text(CPP_HARNESS_SOURCE)

    clang_cxx = Path("/usr/lib/llvm-19/bin/clang++")
    clang_cc = Path("/usr/lib/llvm-19/bin/clang")
    use_clang = clang_cxx.is_file() and clang_cc.is_file()
    cxx = str(clang_cxx if use_clang else "g++")
    cc = str(clang_cc if use_clang else "gcc")

    cxx_srcs, c_srcs = _apfs_lib_sources(apfs_root)
    obj_dir = work_dir / f"objs_{name}"
    obj_dir.mkdir(parents=True, exist_ok=True)
    objs: list[str] = []

    includes = [
        f"-I{apfs_root}",
        f"-I{apfs_root / '3rdparty/lzfse/src'}",
    ]
    defs = ["-D_FILE_OFFSET_BITS=64", "-D_DARWIN_USE_64_BIT_INODE", *(extra_defs or [])]

    for src in c_srcs:
        obj = obj_dir / (Path(src).stem + ".o")
        subprocess.run(
            [cc, "-std=c99", *c_flags, *defs, *includes, "-c", src, "-o", str(obj)],
            check=True,
        )
        objs.append(str(obj))

    for src in [*cxx_srcs, str(harness_cpp)]:
        obj = obj_dir / (Path(src).stem + ".o")
        subprocess.run(
            [cxx, "-std=c++17", *cxx_flags, *defs, *includes, "-c", src, "-o", str(obj)],
            check=True,
        )
        objs.append(str(obj))

    exe = work_dir / f"harness_{name}"
    subprocess.run(
        [cxx, *ld_flags, *objs, "-lz", "-lbz2", "-pthread", "-o", str(exe)],
        check=True,
    )

    wrapper: list[str] = []
    if not use_clang and "-fsanitize=thread" in ld_flags:
        wrapper = ["setarch", "x86_64", "-R"]
    return exe, wrapper


class TestApfsFuseMt(unittest.TestCase):
    @unittest.skipUnless(UPSTREAM_APFS.is_dir(), "upstream apfs-fuse repo absent")
    def test_patch_applies_cleanly_to_upstream_apfs_fuse(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"missing patch: {PATCH_PATH}")
        status = subprocess.check_output(
            ["git", "-C", str(UPSTREAM_APFS), "status", "--porcelain", "--ignore-submodules=none"],
            text=True,
        )
        self.assertEqual(status, "", f"upstream {UPSTREAM_APFS} must stay unmodified")
        head = subprocess.check_output(
            ["git", "-C", str(UPSTREAM_APFS), "rev-parse", "HEAD"], text=True
        ).strip()
        self.assertEqual(head, "66b86bd525e8cb90f9012543be89b1f092b75cf3")

        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            clone_dir = Path(td) / "apfs-fuse-copy"
            builder.clone_and_patch(UPSTREAM_APFS, clone_dir, PATCH_PATH)
            self.assertTrue((clone_dir / "ApfsLib/NegativeDentryCache.h").is_file())
            self._assert_patched_sources(clone_dir)

    def _assert_patched_sources(self, apfs_root: Path) -> None:
        patch_text = PATCH_PATH.read_text()
        self.assertIn("fi->keep_cache = 1;", patch_text)
        self.assertIn("FUSE_CAP_CACHE_SYMLINKS", patch_text)
        self.assertIn("ops.init = apfs_init;", patch_text)
        self.assertIn("#define BTREE_MAP_MAX_NODES 32768", patch_text)
        self.assertIn("std::shared_mutex", patch_text)

        apfs_fuse_src = (apfs_root / "apfsfuse/ApfsFuse.cpp").read_text()
        open_fn = apfs_fuse_src.split("static void apfs_open(", 1)[1].split("static void apfs_opendir(", 1)[0]
        self.assertIn("fi->keep_cache = 1;", open_fn)
        self.assertLess(open_fn.index("fi->keep_cache = 1;"), open_fn.index("fuse_reply_open(req, fi);"))

        opendir_fn = apfs_fuse_src.split("static void apfs_opendir(", 1)[1].split("static void apfs_read(", 1)[0]
        self.assertIn("fi->cache_readdir = 1;", opendir_fn)

        init_fn = apfs_fuse_src.split("static void apfs_init(", 1)[1].split("static void apfs_getattr(", 1)[0]
        self.assertIn("FUSE_CAP_CACHE_SYMLINKS", init_fn)
        self.assertIn("conn->max_readahead = std::max(conn->max_readahead, 1024u * 1024u);", init_fn)
        self.assertIn("ops.init = apfs_init;", apfs_fuse_src)

        btree_h = (apfs_root / "ApfsLib/BTree.h").read_text()
        self.assertIn("#define BTREE_MAP_MAX_NODES 32768", btree_h)

        neg_h = (apfs_root / "ApfsLib/NegativeDentryCache.h").read_text()
        self.assertIn("std::shared_lock<std::shared_mutex>", neg_h)
        self.assertIn("std::unique_lock<std::shared_mutex>", neg_h)

    def test_patch_and_mt_source_regressions(self) -> None:
        self._assert_patched_sources(MT_APFS)

    def test_builder_cli_and_receipt(self) -> None:
        env = dict(os.environ, TMPDIR="/tmp")
        help_res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools/build_apfs_fuse_mt.py"), "--help"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("--build-dir", help_res.stdout)

        if not UPSTREAM_APFS.is_dir():
            self.skipTest("upstream apfs-fuse repo absent for clone-from builder test")

        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            tmp = Path(td)
            src_copy = tmp / "apfs-src"
            bld_dir = tmp / "apfs-bld"
            receipt_path = tmp / "receipt.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools/build_apfs_fuse_mt.py"),
                    "--clone-from",
                    str(UPSTREAM_APFS),
                    "--source",
                    str(src_copy),
                    "--build-dir",
                    str(bld_dir),
                    "--patch",
                    str(PATCH_PATH),
                    "--host-deps",
                    str(HOST_DEPS),
                    "--receipt",
                    str(receipt_path),
                    "--skip-disk-floor",
                    "--json",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(res.stdout)
            self.assertEqual(data["status"], "ok")
            self.assertTrue(receipt_path.is_file())
            self.assertEqual(data["patch_sha256"], builder.sha256_file(PATCH_PATH))
            self.assertTrue(Path(data["binary"]["path"]).is_file())
            self.assertTrue(
                any("fuse_session_loop_mt" in s for s in data["binary"]["fuse_mt_symbols"])
            )

            usage_proc = subprocess.run(
                [data["binary"]["path"]],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(usage_proc.returncode, 1)
            self.assertIn("cache_mb=N", usage_proc.stdout)
            self.assertIn("neg_ttl=N", usage_proc.stdout)
            self.assertIn("single_thread", usage_proc.stdout)

    def test_built_apfs_fuse_mt_artifacts_and_elf(self) -> None:
        binary = MT_APFS / "build/apfs-fuse"
        receipt_path = MT_APFS / "build/build-receipt.json"
        self.assertTrue(binary.is_file(), f"missing built binary: {binary}")
        self.assertTrue(receipt_path.is_file(), f"missing receipt: {receipt_path}")
        receipt = json.loads(receipt_path.read_text())
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(receipt["binary"]["sha256"], builder.sha256_file(binary))
        self.assertEqual(receipt["patch_sha256"], builder.sha256_file(PATCH_PATH))
        info = builder.inspect_binary(binary)
        self.assertIn("FUSE_3.2", info["symbol_versions"])
        self.assertTrue(any("fuse_session_loop_mt" in s for s in info["fuse_mt_symbols"]))

    def test_btree_non_leaf_pinning_and_bounded_fallback(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            tmp = Path(td)
            exe, wrapper = _compile_cpp_harness(
                MT_APFS,
                tmp,
                "btree_evict",
                cxx_flags=["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize=alignment", "-fno-omit-frame-pointer"],
                c_flags=["-O1", "-g", "-fsanitize=address", "-fno-omit-frame-pointer"],
                ld_flags=["-fsanitize=address,undefined"],
                extra_defs=["-DBTREE_MAP_MAX_NODES=8", "-DTEST_BTREE_EVICT"],
            )
            res = subprocess.run(
                [*wrapper, str(exe), "btree_evict", str(tmp)],
                env=dict(os.environ, TMPDIR="/tmp", ASAN_OPTIONS="detect_leaks=1"),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertNotIn("runtime error:", res.stderr)
            self.assertNotIn("ERROR: AddressSanitizer", res.stderr)
            self.assertNotIn("ERROR: LeakSanitizer", res.stderr)
            self.assertIn("[PASS] TestBTreeNonLeafPinningAndBoundedFallback", res.stdout)

    def test_cpp_concurrency_tsan(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            tmp = Path(td)
            exe, wrapper = _compile_cpp_harness(
                MT_APFS,
                tmp,
                "tsan",
                cxx_flags=["-O1", "-g", "-fsanitize=thread"],
                c_flags=["-O1", "-g", "-fsanitize=thread"],
                ld_flags=["-fsanitize=thread"],
            )
            res = subprocess.run(
                [*wrapper, str(exe), "test", str(tmp)],
                env=dict(os.environ, TMPDIR="/tmp"),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("[PASS] TestDeviceDmgMultiThreadAndLru", res.stdout)
            self.assertIn("[PASS] TestFullApfsStackInCompressedDmg", res.stdout)

    def test_cpp_concurrency_asan_ubsan(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            tmp = Path(td)
            exe, wrapper = _compile_cpp_harness(
                MT_APFS,
                tmp,
                "asan",
                cxx_flags=["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize=alignment", "-fno-omit-frame-pointer"],
                c_flags=["-O1", "-g", "-fsanitize=address", "-fno-omit-frame-pointer"],
                ld_flags=["-fsanitize=address,undefined"],
            )
            res = subprocess.run(
                [*wrapper, str(exe), "test", str(tmp)],
                env=dict(os.environ, TMPDIR="/tmp", ASAN_OPTIONS="detect_leaks=1"),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertNotIn("runtime error:", res.stderr)
            self.assertNotIn("ERROR: AddressSanitizer", res.stderr)
            self.assertNotIn("ERROR: LeakSanitizer", res.stderr)
            self.assertIn("[PASS] TestCrcAndHashFilename", res.stdout)
            self.assertIn("[PASS] TestNegativeDentryCache", res.stdout)
            self.assertIn("[PASS] TestFullApfsStackInCompressedDmg", res.stdout)

    def test_cpp_lru_benchmark(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            tmp = Path(td)
            exe, wrapper = _compile_cpp_harness(
                MT_APFS,
                tmp,
                "bench",
                cxx_flags=["-O3", "-DNDEBUG"],
                c_flags=["-O3", "-DNDEBUG"],
                ld_flags=[],
            )
            res = subprocess.run(
                [*wrapper, str(exe), "bench", str(tmp)],
                env=dict(os.environ, TMPDIR="/tmp"),
                capture_output=True,
                text=True,
                check=True,
            )
            line = [ln for ln in res.stdout.splitlines() if ln.startswith("BENCHMARK_JSON=")]
            self.assertEqual(len(line), 1, f"missing benchmark output:\n{res.stdout}")
            metrics = json.loads(line[0].split("=", 1)[1])
            print(f"\n[apfs-fuse-mt benchmark] {json.dumps(metrics)}")
            self.assertGreaterEqual(metrics["hit_rate"], 0.85)
            self.assertGreater(metrics["speedup"], 2.0)
            neg_line = [ln for ln in res.stdout.splitlines() if ln.startswith("NEG_CACHE_BENCH_JSON=")]
            self.assertEqual(len(neg_line), 1, f"missing neg cache benchmark output:\n{res.stdout}")
            neg_metrics = json.loads(neg_line[0].split("=", 1)[1])
            print(f"[neg-dentry-cache benchmark] {json.dumps(neg_metrics)}")
            self.assertGreater(neg_metrics["mlookups_per_sec"], 1.0)


if __name__ == "__main__":
    unittest.main()
