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

static JSValue batch_eval(JSContext *ctx, int *kind, const char *code, size_t n) {
    if (*kind == 'b' || *kind == 's' || *kind == 'l') {
        *kind = *kind == 'b' ? 'B' : *kind == 's' ? 'S' : 'L';
        JSValue fn = JS_ReadObject(ctx, (const uint8_t *)code, n, JS_READ_OBJ_BYTECODE);
        if (JS_IsException(fn)) return fn;
        return JS_EvalFunction(ctx, fn);
    }
    if (*kind != 'B' && *kind != 'S' && *kind != 'L') exit(2);
    return JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL);
}
