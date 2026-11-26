/* blobhost: a freestanding libc for sm_run in Unicorn (tools/cpumarket/sm_run_blob.py). Files, formatting, getenv,
   exit and the clock are hypercalls (int 0x80: eax = the call, edx = its argument block) served by the Python host;
   memory is a bump allocator over [BH_HEAP, BH_HEAP_END) (free is a no-op: sm_run frees little). */
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { HC_EXIT = 1, HC_FOPEN, HC_FCLOSE, HC_FREAD, HC_FWRITE, HC_FSEEK, HC_FTELL, HC_FGETS, HC_VFPRINTF,
       HC_VSNPRINTF, HC_VSSCANF, HC_GETENV, HC_CLOCK };

static int hc(int n, const void *a)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "d"(a) : "memory");
    return r;
}

FILE *fopen(const char *name, const char *mode) { const void *a[2] = { name, mode }; return (FILE *)hc(HC_FOPEN, a); }
int fclose(FILE *f) { return hc(HC_FCLOSE, &f); }
size_t fread(void *p, size_t sz, size_t n, FILE *f) { const void *a[4] = { p, (void *)sz, (void *)n, f }; return (size_t)hc(HC_FREAD, a); }
size_t fwrite(const void *p, size_t sz, size_t n, FILE *f) { const void *a[4] = { p, (void *)sz, (void *)n, f }; return (size_t)hc(HC_FWRITE, a); }
int fseek(FILE *f, long off, int whence) { const void *a[3] = { f, (void *)off, (void *)whence }; return hc(HC_FSEEK, a); }
long ftell(FILE *f) { return hc(HC_FTELL, &f); }
char *fgets(char *b, int n, FILE *f) { const void *a[3] = { b, (void *)n, f }; return (char *)hc(HC_FGETS, a); }
int fprintf(FILE *f, const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt);
    const void *a[3] = { f, fmt, (void *)ap };
    int r = hc(HC_VFPRINTF, a);
    va_end(ap);
    return r;
}
int printf(const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt);
    const void *a[3] = { stdout, fmt, (void *)ap };
    int r = hc(HC_VFPRINTF, a);
    va_end(ap);
    return r;
}
int snprintf(char *b, size_t n, const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt);
    const void *a[4] = { b, (void *)n, fmt, (void *)ap };
    int r = hc(HC_VSNPRINTF, a);
    va_end(ap);
    return r;
}
int sscanf(const char *s, const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt);
    const void *a[3] = { s, fmt, (void *)ap };
    int r = hc(HC_VSSCANF, a);
    va_end(ap);
    return r;
}
int fputs(const char *s, FILE *f) { return fprintf(f, "%s", s); }
int puts(const char *s) { return printf("%s\n", s); }
void exit(int code) { hc(HC_EXIT, &code); for (;;) ; }
void abort(void) { exit(134); }
char *getenv(const char *name) { return (char *)hc(HC_GETENV, name); }
clock_t clock(void) { return hc(HC_CLOCK, 0); }

static uint8_t *heap = (uint8_t *)BH_HEAP;
void *malloc(size_t n)
{
    uint32_t *p = (uint32_t *)(((uintptr_t)heap + 15) & ~(uintptr_t)15);
    if ((uintptr_t)(p + 4) + n > BH_HEAP_END) return 0;
    p[0] = n;
    heap = (uint8_t *)(p + 4) + n;
    return p + 4;
}
void *calloc(size_t n, size_t sz) { uint8_t *p = malloc(n * sz); if (p) memset(p, 0, n * sz); return p; }
void *realloc(void *o, size_t n)
{
    uint8_t *p = malloc(n);
    if (p && o) { size_t k = ((uint32_t *)o)[-4]; memcpy(p, o, k < n ? k : n); }
    return p;
}
void free(void *p) { (void)p; }

void *memcpy(void *d, const void *s, size_t n) { uint8_t *a = d; const uint8_t *b = s; while (n--) *a++ = *b++; return d; }
void *memmove(void *d, const void *s, size_t n)
{
    uint8_t *a = d; const uint8_t *b = s;
    if (a < b) while (n--) *a++ = *b++;
    else while (n--) a[n] = b[n];
    return d;
}
void *memset(void *d, int c, size_t n) { uint8_t *a = d; while (n--) *a++ = (uint8_t)c; return d; }
int memcmp(const void *x, const void *y, size_t n)
{
    const uint8_t *a = x, *b = y;
    for (; n--; a++, b++) if (*a != *b) return *a - *b;
    return 0;
}
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
int strcmp(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return (uint8_t)*a - (uint8_t)*b; }
int strncmp(const char *a, const char *b, size_t n)
{
    for (; n; n--, a++, b++) { if (*a != *b) return (uint8_t)*a - (uint8_t)*b; if (!*a) return 0; }
    return 0;
}
char *strchr(const char *s, int c) { for (;; s++) { if (*s == (char)c) return (char *)s; if (!*s) return 0; } }
long strtol(const char *s, char **end, int base)
{
    long v = 0; int neg = 0;
    while (*s == ' ' || *s == '\t' || *s == '\n') s++;
    if (*s == '-' || *s == '+') neg = *s++ == '-';
    if (!base) base = 10;
    for (;; s++) {
        int d = *s >= '0' && *s <= '9' ? *s - '0' : *s >= 'a' && *s <= 'z' ? *s - 'a' + 10 : *s >= 'A' && *s <= 'Z' ? *s - 'A' + 10 : 99;
        if (d >= base) break;
        v = v * base + d;
    }
    if (end) *end = (char *)s;
    return neg ? -v : v;
}
unsigned long strtoul(const char *s, char **end, int base) { return (unsigned long)strtol(s, end, base); }
unsigned long long strtoull(const char *s, char **end, int base)
{
    unsigned long long v = 0;
    while (*s == ' ' || *s == '\t' || *s == '\n') s++;
    if (*s == '+') s++;
    if (!base) base = 10;
    for (;; s++) {
        int d = *s >= '0' && *s <= '9' ? *s - '0' : *s >= 'a' && *s <= 'z' ? *s - 'a' + 10 : *s >= 'A' && *s <= 'Z' ? *s - 'A' + 10 : 99;
        if (d >= base) break;
        v = v * (unsigned)base + (unsigned)d;
    }
    if (end) *end = (char *)s;
    return v;
}
char *strcpy(char *d, const char *s) { char *r = d; while ((*d++ = *s++)) {} return r; }
int atoi(const char *s) { return (int)strtol(s, 0, 10); }

/* 64-bit division (sm_run's own arithmetic; the blob has none: market-check's nm assert) */
uint64_t __udivmoddi4(uint64_t n, uint64_t d, uint64_t *r)
{
    uint64_t q = 0; int i;
    if (!d) for (;;) ;
    for (i = 63; i >= 0; i--) {
        if ((n >> i) >= d) { n -= d << i; q |= (uint64_t)1 << i; }
    }
    if (r) *r = n;
    return q;
}
uint64_t __udivdi3(uint64_t n, uint64_t d) { return __udivmoddi4(n, d, 0); }
uint64_t __umoddi3(uint64_t n, uint64_t d) { uint64_t r; __udivmoddi4(n, d, &r); return r; }
int64_t __divdi3(int64_t n, int64_t d)
{
    int neg = (n < 0) ^ (d < 0);
    uint64_t q = __udivmoddi4(n < 0 ? -(uint64_t)n : (uint64_t)n, d < 0 ? -(uint64_t)d : (uint64_t)d, 0);
    return neg ? -(int64_t)q : (int64_t)q;
}
int64_t __moddi3(int64_t n, int64_t d)
{
    uint64_t r;
    __udivmoddi4(n < 0 ? -(uint64_t)n : (uint64_t)n, d < 0 ? -(uint64_t)d : (uint64_t)d, &r);
    return n < 0 ? -(int64_t)r : (int64_t)r;
}

/* qsort (ABI 11: sm_run's loan invariants sort their keys / the live counts): a heap sort - no recursion, no extra
   memory; the order of equal elements is not kept (no caller needs it) */
static void bh_swap(unsigned char *a, unsigned char *b, size_t sz)
{
    while (sz--) {
        unsigned char t = *a;
        *a++ = *b, *b++ = t;
    }
}

static void bh_sift(unsigned char *v, size_t i, size_t n, size_t sz, int (*cmp)(const void *, const void *))
{
    for (;;) {
        size_t c = 2 * i + 1, m = i;
        if (c < n && cmp(v + c * sz, v + m * sz) > 0) m = c;
        if (c + 1 < n && cmp(v + (c + 1) * sz, v + m * sz) > 0) m = c + 1;
        if (m == i) return;
        bh_swap(v + i * sz, v + m * sz, sz);
        i = m;
    }
}

void qsort(void *base, size_t n, size_t sz, int (*cmp)(const void *, const void *))
{
    unsigned char *v = base;
    size_t i;
    if (n < 2) return;
    for (i = n / 2; i-- > 0;) bh_sift(v, i, n, sz, cmp);
    for (i = n - 1; i > 0; i--) {
        bh_swap(v, v + i * sz, sz);
        bh_sift(v, 0, i, sz, cmp);
    }
}
