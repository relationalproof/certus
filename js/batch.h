// The cache owner runs the compiler on a miss. It never evaluates the source.
// Only this same build's output travels back through private worker channels.
static int compile_batch_source(JSContext *ctx) {
    static char source[256 * 1024 + 1];
    size_t n = fread(source, 1, sizeof(source), stdin);
    if (n == 0 || n == sizeof(source) || ferror(stdin)) return 2;
    start_turn();
    JSValue fn = JS_Eval(ctx, source, n, "certus.js", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
    if (JS_IsException(fn)) return 1;
    size_t size;
    uint8_t *bytes = JS_WriteObject(ctx, &size, fn, JS_WRITE_OBJ_BYTECODE);
    JS_FreeValue(ctx, fn);
    if (!bytes || !size || size > LIMIT) return 1;
    int ok = fwrite(bytes, 1, size, stdout) == size && !fflush(stdout);
    js_free(ctx, bytes);
    return ok ? 0 : 1;
}

#ifdef __linux__
#include "batch_fd.h"
#endif

#ifdef CERTUS_BATCH_TRACE
static long long batch_ns(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock, &t)) exit(2);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
#endif

static JSValue batch_eval(JSContext *ctx, int *kind, const char *code, size_t n) {
#ifdef CERTUS_PREPARE
    // The worker frees the compiled function after acknowledging the frame.
    if (*kind == 'S')
        return JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
#endif
    if (*kind == 'B' || *kind == 'S' || *kind == 'L')
        return JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL);
#ifdef CERTUS_BATCH_TRACE
    long long received = batch_ns(CLOCK_MONOTONIC);
#endif
    const uint8_t *bytes = (const uint8_t *)code;
#ifdef __linux__
    if (*kind == 'M') {
        if (n != 5) exit(2);
        *kind = code[0];
        uint32_t length;
        memcpy(&length, code + 1, 4);
        n = ntohl(length);
        bytes = map_object(n);
    }
#endif
    if (*kind != 'b' && *kind != 's' && *kind != 'l') exit(2);
    *kind = *kind == 'b' ? 'B' : *kind == 's' ? 'S' : 'L';
    // Do not enable JS_READ_OBJ_ROM_DATA. QuickJS must own the decoded code.
#ifdef CERTUS_BATCH_TRACE
    long long ready = bytes == (const uint8_t *)code ? received : batch_ns(CLOCK_MONOTONIC);
    long long cpu = batch_ns(CLOCK_THREAD_CPUTIME_ID);
#endif
    JSValue fn = JS_ReadObject(ctx, bytes, n, JS_READ_OBJ_BYTECODE);
#ifdef CERTUS_BATCH_TRACE
    cpu = batch_ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
    long long decoded = batch_ns(CLOCK_MONOTONIC);
#endif
#ifdef __linux__
    if (bytes != (const uint8_t *)code && munmap((void *)bytes, n)) exit(2);
#endif
#ifdef CERTUS_BATCH_TRACE
    long long released = bytes == (const uint8_t *)code ? decoded : batch_ns(CLOCK_MONOTONIC);
    fprintf(stderr, "%zu %lld %lld %lld %lld %lld\n", n, received, ready - received,
            decoded - ready, cpu, released - decoded);
#endif
#ifdef CERTUS_PREPARE
    if (*kind == 'S') return fn;
#endif
    if (JS_IsException(fn)) return fn;
    return JS_EvalFunction(ctx, fn);
}
