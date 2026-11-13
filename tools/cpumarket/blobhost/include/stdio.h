/* blobhost: the stdio sm_run needs, served by the Python host (int 0x80 hypercalls; sm_run_blob.py) */
#ifndef BH_STDIO_H
#define BH_STDIO_H
#include <stddef.h>
#include <stdarg.h>
typedef struct bh_file FILE;
#define stdout ((FILE *)1)
#define stderr ((FILE *)2)
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define EOF (-1)
FILE *fopen(const char *name, const char *mode);
int fclose(FILE *f);
size_t fread(void *p, size_t sz, size_t n, FILE *f);
size_t fwrite(const void *p, size_t sz, size_t n, FILE *f);
int fseek(FILE *f, long off, int whence);
long ftell(FILE *f);
char *fgets(char *b, int n, FILE *f);
int fprintf(FILE *f, const char *fmt, ...);
int printf(const char *fmt, ...);
int snprintf(char *b, size_t n, const char *fmt, ...);
int sscanf(const char *s, const char *fmt, ...);
int fputs(const char *s, FILE *f);
int puts(const char *s);
#endif
