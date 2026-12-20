// The dispatcher runs the compiler on a miss. It never evaluates the source.
// Only this same build's output travels back through private worker pipes.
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

static JSValue batch_eval(JSContext *ctx, int *kind, const char *code, size_t n) {
    if (*kind == 'B' || *kind == 'S' || *kind == 'L')
        return JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL);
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
    JSValue fn = JS_ReadObject(ctx, bytes, n, JS_READ_OBJ_BYTECODE);
#ifdef __linux__
    if (bytes != (const uint8_t *)code && munmap((void *)bytes, n)) exit(2);
#endif
    if (JS_IsException(fn)) return fn;
    return JS_EvalFunction(ctx, fn);
}
