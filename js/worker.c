// One QuickJS context per document. The host explicitly drives tasks and time.
// No quickjs-libc, module loader, file API, network API or background thread.
#if defined(CERTUS_BATCH_CACHE) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <arpa/inet.h>
#include <sys/resource.h>
#include "quickjs.h"

enum { LIMIT = 1024 * 1024 };
static int rejected;
static unsigned jobs;
static int networking;
static JSValue driver;
static clock_t started;
static struct rlimit inherited_cpu;

// RLIMIT_CPU counts the lifetime of the process. Move the soft backstop at each
// turn without raising an inherited limit. The interrupt handler is finer.
static void start_turn(void) {
    started = clock();
    jobs = 0;
    struct rlimit limit = inherited_cpu;
    rlim_t soft = (rlim_t)(started / CLOCKS_PER_SEC) + 2;
    if (soft < limit.rlim_cur) limit.rlim_cur = soft;
    if (setrlimit(RLIMIT_CPU, &limit)) exit(2);
}

static void cap(int resource, rlim_t max) {
    struct rlimit limit;
    if (getrlimit(resource, &limit)) exit(2);
    if (limit.rlim_cur > max) limit.rlim_cur = max;
    limit.rlim_max = limit.rlim_cur;
    if (setrlimit(resource, &limit)) exit(2);
}

static void send_frame(char type, const char *s, size_t n) {
    if (n > LIMIT) exit(2);
    uint32_t size = htonl((uint32_t)n);
    if (putchar(type) == EOF || fwrite(&size, 4, 1, stdout) != 1 ||
        fwrite(s, 1, n, stdout) != n || fflush(stdout)) exit(2);
}

static char *receive(int *kind, size_t *n) {
    *kind = getchar();
    uint32_t size;
    if (*kind == EOF || fread(&size, 4, 1, stdin) != 1) exit(2);
    *n = ntohl(size);
    if (*n > LIMIT) exit(2);
    char *s = malloc(*n + 1);
    if (!s || fread(s, 1, *n, stdin) != *n) exit(2);
    s[*n] = 0;
    return s;
}

static JSValue dom_call(JSContext *ctx, JSValueConst self, int argc, JSValueConst *argv) {
    (void)self;
    if (argc != 1 || !JS_IsString(argv[0])) return JS_ThrowTypeError(ctx, "invalid DOM request");
    size_t n;
    const char *s = JS_ToCStringLen(ctx, &n, argv[0]);
    if (!s) return JS_EXCEPTION;
    send_frame('Q', s, n);
    JS_FreeCString(ctx, s);
    int kind;
    char *reply = receive(&kind, &n);
    if (kind != 'R') exit(2);
    JSValue v = JS_NewStringLen(ctx, reply, n);
    free(reply);
    return v;
}

#ifdef CERTUS_PROFILE
#include "profile.h"
#endif

static int interrupt(JSRuntime *rt, void *opaque) {
    (void)rt;
    (void)opaque;
    return clock() - started > CLOCKS_PER_SEC / 4;
}

static void rejection(JSContext *ctx, JSValueConst promise, JSValueConst reason,
                      JS_BOOL handled, void *opaque) {
    (void)ctx; (void)promise; (void)reason; (void)opaque;
    if (!handled) rejected++;
    else if (rejected > 0) rejected--;
}

static void failure(const char *msg) {
    send_frame('E', msg, strlen(msg));
    exit(1);
}

static void exception(JSContext *ctx) {
    JSValue err = JS_GetException(ctx);
    const char *msg = JS_ToCString(ctx, err);
    if (interrupt(NULL, NULL)) failure("JavaScript CPU limit exceeded");
    if (!msg) failure("JavaScript exception");
    send_frame('E', msg, strnlen(msg, 512));
    exit(1);
}

// Promise jobs always drain before the next network completion. A fetch is
// host-mediated and serialized, including requests scheduled by a callback.
static void checkpoint(JSContext *ctx, JSRuntime *rt) {
    for (;;) {
        while (JS_IsJobPending(rt)) {
            if (++jobs > 1024) failure("JavaScript microtask limit exceeded");
            JSContext *job_ctx;
            if (JS_ExecutePendingJob(rt, &job_ctx) < 0) exception(job_ctx);
            if (interrupt(NULL, NULL)) failure("JavaScript CPU limit exceeded");
        }
        if (rejected) failure("unhandled Promise rejection");
        if (!networking) return;
        JSValue kind = JS_NewString(ctx, "F");
        if (JS_IsException(kind)) exception(ctx);
        JSValue v = JS_Call(ctx, driver, JS_UNDEFINED, 1, &kind);
        JS_FreeValue(ctx, kind);
        if (JS_IsException(v)) exception(ctx);
        int ran = JS_ToBool(ctx, v);
        JS_FreeValue(ctx, v);
        if (!ran) return;
    }
}

// Serialization can invoke getters that create nodes. Publish all queued
// construction before the host can commit, including pending Promise turns.
static void flush_dom(JSContext *ctx) {
    JSValue kind = JS_NewString(ctx, "B");
    if (JS_IsException(kind)) exception(ctx);
    JSValue v = JS_Call(ctx, driver, JS_UNDEFINED, 1, &kind);
    JS_FreeValue(ctx, kind);
    if (JS_IsException(v)) exception(ctx);
    JS_FreeValue(ctx, v);
}

static void result(JSContext *ctx, JSRuntime *rt, JSValue value) {
    switch (JS_PromiseState(ctx, value)) {
    case JS_PROMISE_PENDING:
        JS_FreeValue(ctx, value);
        flush_dom(ctx);
        send_frame('P', "", 0);
        return;
    case JS_PROMISE_REJECTED:
        failure("rejected Promise result");
        return;
    case JS_PROMISE_FULFILLED: {
        JSValue resolved = JS_PromiseResult(ctx, value);
        JS_FreeValue(ctx, value);
        value = resolved;
        break;
    }
    default:
        break;
    }
    JSValue json = JS_JSONStringify(ctx, value, JS_UNDEFINED, JS_UNDEFINED);
    JS_FreeValue(ctx, value);
    if (JS_IsException(json)) exception(ctx);
    checkpoint(ctx, rt);
    flush_dom(ctx);
    if (JS_IsUndefined(json)) send_frame('D', "null", 4);
    else {
        size_t n;
        const char *s = JS_ToCStringLen(ctx, &n, json);
        if (!s) exception(ctx);
        if (n > 65536) failure("JavaScript result exceeds 64 KiB");
        send_frame('D', s, n);
        JS_FreeCString(ctx, s);
    }
    JS_FreeValue(ctx, json);
}

// Each timer is a separate task with its own microtask checkpoint.
static JSValue event(JSContext *ctx, JSRuntime *rt, int kind, uint32_t arg) {
    int count = 0;
    for (;;) {
        char task = (char)kind;
        JSValue args[] = { JS_NewStringLen(ctx, &task, 1), JS_NewUint32(ctx, arg) };
        if (JS_IsException(args[0])) exception(ctx);
        JSValue value = JS_Call(ctx, driver, JS_UNDEFINED, 2, args);
        JS_FreeValue(ctx, args[0]);
        JS_FreeValue(ctx, args[1]);
        if (JS_IsException(value)) exception(ctx);
        checkpoint(ctx, rt);
        if (kind == 'C') return value;
        int ran = JS_ToBool(ctx, value);
        JS_FreeValue(ctx, value);
        if (!ran) return JS_NewInt32(ctx, count);
        if (++count > 128) failure("JavaScript timer limit exceeded");
        kind = 't';
        arg = 128 - count;
    }
}

#ifdef CERTUS_STARTUP
#include "startup.h"
#endif

#ifdef CERTUS_BATCH_CACHE
#include "batch.h"
int main(int argc, char **argv) {
#else
int main(void) {
#endif
#ifdef CERTUS_STARTUP
    init_start = now();
#endif
    cap(RLIMIT_CORE, 0);
    cap(RLIMIT_FSIZE, 0);
    cap(RLIMIT_AS, 512 * 1024 * 1024);
    if (getrlimit(RLIMIT_CPU, &inherited_cpu)) return 2;
    JSRuntime *rt = JS_NewRuntime();
    if (!rt) return 1;
    JS_SetMemoryLimit(rt, 16 * 1024 * 1024);
    JS_SetMaxStackSize(rt, 512 * 1024);
    JS_SetCanBlock(rt, 0);
    JS_SetInterruptHandler(rt, interrupt, NULL);
    JS_SetHostPromiseRejectionTracker(rt, rejection, NULL);
    JSContext *ctx = JS_NewContext(rt);
    if (!ctx) return 1;
#ifdef CERTUS_BATCH_CACHE
    if (argc == 2 && !strcmp(argv[1], "--compile")) return compile_batch_source(ctx);
    if (argc < 2 || strcmp(argv[1], "--worker")) return 2;
#ifdef __linux__
    if (argc == 3) {
        char *end;
        long fd = strtol(argv[2], &end, 10);
        if (*end || fd < 3 || fd > INT32_MAX) return 2;
        object_socket = (int)fd;
    } else
#endif
    if (argc != 2) return 2;
#endif
    JSValue global = JS_GetGlobalObject(ctx);
#ifdef CERTUS_PROFILE
    JS_SetPropertyStr(ctx, global, "__certus", JS_NewCFunction(ctx, profiled_call, "__certus", 1));
    JS_SetPropertyStr(ctx, global, "__cpuNs", JS_NewCFunction(ctx, cpu_time, "__cpuNs", 0));
    JS_SetPropertyStr(ctx, global, "__readBridge", JS_NewCFunction(ctx, read_bridge, "__readBridge", 0));
#else
    JS_SetPropertyStr(ctx, global, "__certus", JS_NewCFunction(ctx, dom_call, "__certus", 1));
#endif
    JS_FreeValue(ctx, global);
    driver = JS_UNDEFINED;
#ifdef CERTUS_STARTUP
    init_end = now();
#endif
    int first = 1;
    for (;;) {
        int kind;
        size_t n;
        char *code = receive(&kind, &n);
        if (kind == 'X') { free(code); break; }
#ifdef CERTUS_STARTUP
        if (!n && (kind == 'p' || kind == 'w' || kind == 'b' || kind == 'r') &&
            !selection && JS_IsUndefined(driver)) {
            selection = kind;
            free(code);
            continue;
        }
        if (!n && kind == 'i' && (selection == 'p' || selection == 'w')) {
            free(code);
            startup_report();
            continue;
        }
#endif
        if (first) start_turn();
        first = 0;
        if (kind == 'T' || kind == 'C') {
            uint32_t arg;
            if (n != sizeof(arg) || JS_IsUndefined(driver)) return 2;
            memcpy(&arg, code, sizeof(arg));
            free(code);
            result(ctx, rt, event(ctx, rt, kind, ntohl(arg)));
            first = 1;
            continue;
        }
#ifdef CERTUS_BATCH_CACHE
        JSValue value = batch_eval(ctx, &kind, code, n);
#else
        if (kind != 'B' && kind != 'A' && kind != 'S' && kind != 'L') return 2;
#ifdef CERTUS_STARTUP
        JSValue value = startup_eval(ctx, kind, code, n);
#else
        JSValue value = JS_Eval(ctx, code, n, "certus.js", JS_EVAL_TYPE_GLOBAL);
#endif
#endif
        free(code);
        if (JS_IsException(value)) exception(ctx);
        checkpoint(ctx, rt);
        if (kind == 'B' || kind == 'A') {
            if (!JS_IsUndefined(driver) || !JS_IsFunction(ctx, value)) return 2;
            driver = value;
            networking = kind == 'A';
            send_frame('N', "", 0);
        } else if (kind == 'S') {
            JS_FreeValue(ctx, value);
            send_frame('N', "", 0);
        } else {
            result(ctx, rt, value);
            first = 1;
        }
    }
    JS_FreeValue(ctx, driver);
    JS_FreeContext(ctx);
    JS_FreeRuntime(rt);
    return 0;
}
