/* Residency and address-normalization component probe; no Apple modifications. */
typedef unsigned long size_t;
extern void *malloc(size_t);
extern void free(void *);
extern int posix_memalign(void **, size_t, size_t);
extern int getpagesize(void);
extern int mincore(const void *, size_t, char *);
extern int * __error(void);
extern int printf(const char *, ...);
extern void *mmap(void *, size_t, int, int, int, long);
extern int munmap(void *, size_t);
static void query(const char *name, void *p, size_t n) {
    unsigned char v[4] = {0xa5,0xa5,0xa5,0xa5};
    *__error() = 0;
    int r = mincore(p, n, (char *)v), e = *__error();
    printf("case=%s addr=%p len=%lu rc=%d errno=%d vec=%02x,%02x,%02x,%02x\n",name,p,n,r,e,v[0],v[1],v[2],v[3]);
}
int main(void) {
    size_t page = (size_t)getpagesize();
    unsigned char *heap = malloc(page*2); void *aligned = 0;
    if (!heap || posix_memalign(&aligned,page,page*2)) return 2;
    heap[1]=1; ((unsigned char*)aligned)[0]=2;
    char stack[16]={1};
    void *hole=mmap(0,page,3,0x1002,-1,0);
    if (hole==(void*)-1 || munmap(hole,page)) return 3;
    query("heap_unaligned",heap+1,8);
    query("heap_aligned",aligned,8);
    query("dylib_text",(void*)getpagesize,8);
    query("stack",stack+1,8);
    query("unmapped",hole,8);
    query("cross_page",(char*)aligned+page-4,8);
    query("overflow",(void*)-4,8);
    free(heap);free(aligned); return 0;
}
