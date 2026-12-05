/*
 * Wait-free two-level monotone bitset index over libkqueue's sparse fd map.
 * Preserves exact struct map / map_* ABI from libkqueue/src/common/map.c
 * while reducing map_foreach() from scanning O(RLIMIT_NOFILE) (~524,288 slots)
 * to scanning only set bits in the L2/L1 summary bitsets (~1 KiB for L2).
 */

#ifdef XSIM_KQUEUE_MAP_HOST_TEST
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>

#define slowpath(x) __builtin_expect((x), 0)
#define dbg_perror(msg) ((void)(msg))
#define dbg_printf(fmt, ...) ((void)(fmt))

struct map;
struct map *map_new(size_t);
int map_insert(struct map *, int, void *);
int map_remove(struct map *, int, void *);
int map_replace(struct map *, int, void *, void *);
void *map_lookup(struct map *, int);
void *map_delete(struct map *, int);
void map_free(struct map *);
void map_foreach(struct map *, void (*cb)(int, void *, void *), void *);
#else
#include "private.h"
#endif

struct map {
    size_t len;
    size_t l1_words;
    size_t l2_words;
    void **data;
    uint64_t *l1;
    uint64_t *l2;
};

static inline void
map_mark_slot(struct map *m, size_t u)
{
    size_t l1_idx = u >> 6;
    uint64_t b1_mask = 1ULL << (u & 63u);
    if ((__atomic_load_n(&m->l1[l1_idx], __ATOMIC_ACQUIRE) & b1_mask) == 0u) {
        __atomic_fetch_or(&m->l1[l1_idx], b1_mask, __ATOMIC_SEQ_CST);
    }
    size_t l2_idx = u >> 12;
    uint64_t b2_mask = 1ULL << (l1_idx & 63u);
    if ((__atomic_load_n(&m->l2[l2_idx], __ATOMIC_ACQUIRE) & b2_mask) == 0u) {
        __atomic_fetch_or(&m->l2[l2_idx], b2_mask, __ATOMIC_SEQ_CST);
    }
}

struct map *
map_new(size_t len)
{
    struct map *dst = calloc(1, sizeof(struct map));
    if (dst == NULL)
        return NULL;

    if (len == 0) {
        return dst;
    }

    size_t l1_words = (len + 63u) >> 6;
    size_t l2_words = (l1_words + 63u) >> 6;

    void **data = mmap(NULL, len * sizeof(void *), PROT_READ | PROT_WRITE,
            MAP_PRIVATE | MAP_NORESERVE | MAP_ANON, -1, 0);
    if (data == MAP_FAILED) {
        dbg_perror("mmap(2)");
        free(dst);
        return NULL;
    }

    uint64_t *l1 = mmap(NULL, l1_words * sizeof(uint64_t), PROT_READ | PROT_WRITE,
            MAP_PRIVATE | MAP_NORESERVE | MAP_ANON, -1, 0);
    if (l1 == MAP_FAILED) {
        dbg_perror("mmap(2)");
        munmap(data, len * sizeof(void *));
        free(dst);
        return NULL;
    }

    uint64_t *l2 = calloc(l2_words, sizeof(uint64_t));
    if (l2 == NULL) {
        dbg_perror("calloc()");
        munmap(l1, l1_words * sizeof(uint64_t));
        munmap(data, len * sizeof(void *));
        free(dst);
        return NULL;
    }

    dst->len = len;
    dst->l1_words = l1_words;
    dst->l2_words = l2_words;
    dst->data = data;
    dst->l1 = l1;
    dst->l2 = l2;
    return dst;
}

int
map_insert(struct map *m, int idx, void *ptr)
{
    if (slowpath(m == NULL || idx < 0 || (size_t)idx >= m->len))
        return -1;

    if (ptr != NULL) {
        map_mark_slot(m, (size_t)idx);
    }

    void *expected = NULL;
    if (__atomic_compare_exchange_n(&m->data[idx], &expected, ptr, 0,
            __ATOMIC_SEQ_CST, __ATOMIC_RELAXED)) {
        dbg_printf("inserted %p in location %d", ptr, idx);
        return 0;
    }

    dbg_printf("tried to insert a value into a non-empty location %d (value=%p)",
            idx, expected);
    return -1;
}

int
map_remove(struct map *m, int idx, void *ptr)
{
    if (slowpath(m == NULL || idx < 0 || (size_t)idx >= m->len))
        return -1;

    void *expected = ptr;
    if (__atomic_compare_exchange_n(&m->data[idx], &expected, NULL, 0,
            __ATOMIC_SEQ_CST, __ATOMIC_RELAXED)) {
        dbg_printf("removed %p from location %d", ptr, idx);
        return 0;
    }

    dbg_printf("removal failed: location %d does not contain value %p", idx, expected);
    return -1;
}

int
map_replace(struct map *m, int idx, void *oldp, void *newp)
{
    if (slowpath(m == NULL || idx < 0 || (size_t)idx >= m->len))
        return -1;

    if (newp != NULL) {
        map_mark_slot(m, (size_t)idx);
    }

    void *expected = oldp;
    if (__atomic_compare_exchange_n(&m->data[idx], &expected, newp, 0,
            __ATOMIC_SEQ_CST, __ATOMIC_RELAXED)) {
        dbg_printf("replaced value %p in location %d with value %p",
                oldp, idx, newp);
        return 0;
    }

    dbg_printf("item in location %d does not match expected value %p",
            idx, oldp);
    return -1;
}

void *
map_lookup(struct map *m, int idx)
{
    if (slowpath(m == NULL || idx < 0 || (size_t)idx >= m->len))
        return NULL;

    return __atomic_load_n(&m->data[idx], __ATOMIC_ACQUIRE);
}

void
map_foreach(struct map *m, void (*cb)(int, void *, void *), void *private)
{
    if (slowpath(m == NULL || m->len == 0))
        return;

    for (size_t g = 0; g < m->l2_words; g++) {
        uint64_t w2 = __atomic_load_n(&m->l2[g], __ATOMIC_ACQUIRE);
        while (w2 != 0u) {
            unsigned b2 = (unsigned)__builtin_ctzll(w2);
            w2 &= w2 - 1u;
            size_t l1_idx = (g << 6) + b2;
            if (slowpath(l1_idx >= m->l1_words))
                break;
            uint64_t w1 = __atomic_load_n(&m->l1[l1_idx], __ATOMIC_ACQUIRE);
            while (w1 != 0u) {
                unsigned b1 = (unsigned)__builtin_ctzll(w1);
                w1 &= w1 - 1u;
                size_t i = (l1_idx << 6) + b1;
                if (slowpath(i >= m->len))
                    break;
                void *val = __atomic_load_n(&m->data[i], __ATOMIC_ACQUIRE);
                if (val != NULL)
                    cb((int)i, val, private);
            }
        }
    }
}

void *
map_delete(struct map *m, int idx)
{
    if (slowpath(m == NULL || idx < 0 || (size_t)idx >= m->len))
        return (void *)-1;

    void *oval = __atomic_exchange_n(&m->data[idx], NULL, __ATOMIC_SEQ_CST);
    dbg_printf("deleted %p from location %d", oval, idx);
    return oval;
}

void
map_free(struct map *m)
{
    if (m == NULL)
        return;
    if (m->data != NULL)
        munmap(m->data, m->len * sizeof(void *));
    if (m->l1 != NULL)
        munmap(m->l1, m->l1_words * sizeof(uint64_t));
    free(m->l2);
    free(m);
}
