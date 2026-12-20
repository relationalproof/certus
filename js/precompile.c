// Build-time only. Emit data for the same QuickJS build as the benchmark.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "quickjs.h"

static void array(const char *name, int index, const uint8_t *data, size_t size) {
    printf("static const unsigned char %s%d[] =\n", name, index);
    for (size_t i = 0; i < size; i++) {
        if (i % 32 == 0) putchar('"');
        printf("\\x%02x", data[i]);
        if (i % 32 == 31 || i + 1 == size) puts("\"");
    }
    puts(";");
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    JSRuntime *rt = JS_NewRuntime();
    if (!rt) return 1;
    JSContext *ctx = JS_NewContext(rt);
    if (!ctx) return 1;
    for (int i = 1; i < argc; i++) {
        FILE *file = fopen(argv[i], "rb");
        if (!file) return 1;
        static char src[256 * 1024 + 1];
        size_t n = fread(src, 1, sizeof(src), file);
        if (!n || ferror(file) || fclose(file)) return 1;
        // Match the two global bundle evaluations in frameworks/run.cjs.
        const char *suffix = i == 1 ? "" : "\n;void 0;";
        if (n + strlen(suffix) >= sizeof(src)) return 1;
        strcpy(src + n, suffix);
        n += strlen(suffix);
        JSValue obj = JS_Eval(ctx, src, n, "certus.js", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
        if (JS_IsException(obj)) return 1;
        size_t size;
        uint8_t *buf = JS_WriteObject(ctx, &size, obj, JS_WRITE_OBJ_BYTECODE);
        if (!buf || !size) return 1;
        array("source", i, (const uint8_t *)src, n);
        array("object", i, buf, size);
        js_free(ctx, buf);
        JS_FreeValue(ctx, obj);
    }
    JS_FreeContext(ctx);
    JS_FreeRuntime(rt);
    return fflush(stdout) != 0;
}
