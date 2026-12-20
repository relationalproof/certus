// One bounded source per process. Never call a compiled function or read
// bytecode from outside this process. Each clock excludes context creation.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/resource.h>
#include "quickjs.h"

static long long cpu(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts)) exit(2);
    return ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void limit(int id, rlim_t n) {
    struct rlimit r;
    if (getrlimit(id, &r)) exit(2);
    if (n < r.rlim_cur) r.rlim_cur = n;
    r.rlim_max = r.rlim_cur;
    if (setrlimit(id, &r)) exit(2);
}

static JSContext *fresh(void) {
    JSRuntime *rt = JS_NewRuntime();
    if (!rt) exit(2);
    JS_SetMemoryLimit(rt, 16 * 1024 * 1024);
    JS_SetMaxStackSize(rt, 512 * 1024);
    JS_SetCanBlock(rt, 0);
    JSContext *ctx = JS_NewContext(rt);
    if (!ctx) exit(2);
    return ctx;
}

static void release(JSContext *ctx, JSValue obj) {
    JSRuntime *rt = JS_GetRuntime(ctx);
    JS_FreeValue(ctx, obj);
    JS_FreeContext(ctx);
    JS_FreeRuntime(rt);
}

static JSValue compile(JSContext *ctx, const char *source, size_t n) {
    return JS_Eval(ctx, source, n, "certus.js", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
}

static long long load(const uint8_t *buf, size_t size) {
    JSContext *ctx = fresh();
    long long start = cpu();
    JSValue obj = JS_ReadObject(ctx, buf, size, JS_READ_OBJ_BYTECODE);
    long long ns = cpu() - start;
    if (JS_IsException(obj)) exit(5);
    release(ctx, obj);
    return ns;
}

int main(void) {
    limit(RLIMIT_AS, 512 * 1024 * 1024);
    limit(RLIMIT_FSIZE, 0);
    limit(RLIMIT_CORE, 0);
    limit(RLIMIT_CPU, 2);
    static char source[256 * 1024 + 1];
    size_t n = fread(source, 1, sizeof(source), stdin);
    if (!n || n == sizeof(source) || ferror(stdin)) return 2;
    JSContext *seed = fresh();
    JSValue fn = compile(seed, source, n);
    if (JS_IsException(fn)) return 3;
    size_t size;
    uint8_t *buf = JS_WriteObject(seed, &size, fn, JS_WRITE_OBJ_BYTECODE);
    if (!buf || !size) return 4;
    load(buf, size);
    // Warm once, then alternate operation order. Keep all raw nanoseconds.
    for (int i = 0; i < 10; i++) {
        long long read_ns = i % 2 ? load(buf, size) : 0;
        JSContext *ctx = fresh();
        long long start = cpu();
        JSValue obj = compile(ctx, source, n);
        long long compiled = cpu();
        if (JS_IsException(obj)) return 3;
        size_t written;
        uint8_t *copy = JS_WriteObject(ctx, &written, obj, JS_WRITE_OBJ_BYTECODE);
        long long saved = cpu();
        if (!copy || written != size) return 4;
        js_free(ctx, copy);
        release(ctx, obj);
        if (!(i % 2)) read_ns = load(buf, size);
        printf("%zu %lld %lld %lld\n", size, compiled - start, saved - compiled, read_ns);
    }
    js_free(seed, buf);
    release(seed, fn);
    return 0;
}
