// Offline benchmark only. Serialized objects come exclusively from the build.
// The host still sends source and pays for the full source comparison.
#include "js/startup_data.h"

struct script {
    int kind;
    const unsigned char *source, *object;
    size_t length, size;
};
#define SCRIPT(k, i) { k, source##i, object##i, sizeof(source##i)-1, sizeof(object##i)-1 }
static const struct script scripts[] = { SCRIPT('B', 1), SCRIPT('L', 2), SCRIPT('L', 3) };
#undef SCRIPT

struct stamp { long long wall, cpu; };
static struct stamp init_start, init_end;
// No selector enables all three hits. b/r restrict the cache to the
// bootstrap or React bundles. p/w profile source or all hits respectively.
static int selection, recorded;
static struct sample {
    size_t length, size;
    struct stamp begin, ready, end;
} samples[5];

static struct stamp now(void) {
    struct timespec wall, cpu;
    if (clock_gettime(CLOCK_MONOTONIC, &wall) || clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu)) exit(2);
    return (struct stamp){wall.tv_sec * 1000000000LL + wall.tv_nsec,
                          cpu.tv_sec * 1000000000LL + cpu.tv_nsec};
}

static JSValue startup_eval(JSContext *ctx, int kind, const char *code, size_t n) {
    struct sample *s = (selection == 'p' || selection == 'w') && recorded < 5 ? &samples[recorded++] : NULL;
    if (s) {
        s->length = n;
        s->begin = now();
    }
    const struct script *hit = NULL;
    if (selection != 'p' && !(selection == 'b' && kind != 'B') && !(selection == 'r' && kind != 'L')) {
        for (size_t i = 0; i < sizeof(scripts) / sizeof(*scripts); i++) {
            const struct script *item = &scripts[i];
            if (kind == item->kind && n == item->length && !memcmp(code, item->source, n)) {
                hit = item;
                break;
            }
        }
    }
    if (!hit && !s) return JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL);
    JSValue fn = hit ? JS_ReadObject(ctx, hit->object, hit->size, JS_READ_OBJ_BYTECODE)
                     : JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
    if (JS_IsException(fn)) return fn;
    if (s) {
        s->size = hit ? hit->size : 0;
        s->ready = now();
    }
    JSValue value = JS_EvalFunction(ctx, fn);
    if (s) s->end = now();
    return value;
}

// Retrieve the bounded profile through a host-only frame after the last check.
static void startup_report(void) {
    char buf[2048];
    int used = snprintf(buf, sizeof(buf), "[[%lld,%lld]", init_end.wall - init_start.wall,
                        init_end.cpu - init_start.cpu);
    for (int i = 0; i < recorded; i++) {
        const struct sample *s = &samples[i];
        if (used < 0 || (size_t)used >= sizeof(buf)) exit(2);
        int n = snprintf(buf + used, sizeof(buf) - used, ",[%zu,%zu,%lld,%lld,%lld,%lld]",
                         s->length, s->size, s->ready.wall - s->begin.wall, s->ready.cpu - s->begin.cpu,
                         s->end.wall - s->ready.wall, s->end.cpu - s->ready.cpu);
        if (n < 0) exit(2);
        used += n;
    }
    if (used < 0 || (size_t)used >= sizeof(buf)) exit(2);
    buf[used++] = ']';
    send_frame('D', buf, used);
}
