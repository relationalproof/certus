// Compiled only into certus_profile. Benchmarks reset these totals before a
// measured turn and collect them after the worker flushes its last DOM batch.
static int64_t bridge_wall, bridge_cpu, bridge_calls;

static int64_t nanos(clockid_t id) {
    struct timespec t;
    if (clock_gettime(id, &t)) exit(2);
    return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static JSValue profiled_call(JSContext *ctx, JSValueConst self, int argc, JSValueConst *argv) {
    int64_t start = nanos(CLOCK_MONOTONIC);
    int64_t cpu = nanos(CLOCK_THREAD_CPUTIME_ID);
    JSValue result = dom_call(ctx, self, argc, argv);
    bridge_cpu += nanos(CLOCK_THREAD_CPUTIME_ID) - cpu;
    bridge_wall += nanos(CLOCK_MONOTONIC) - start;
    bridge_calls++;
    return result;
}

static JSValue cpu_time(JSContext *ctx, JSValueConst self, int argc, JSValueConst *argv) {
    (void)self; (void)argc; (void)argv;
    return JS_NewInt64(ctx, nanos(CLOCK_THREAD_CPUTIME_ID));
}

static JSValue read_bridge(JSContext *ctx, JSValueConst self, int argc, JSValueConst *argv) {
    (void)self; (void)argc; (void)argv;
    JSValue result = JS_NewObject(ctx);
    JS_SetPropertyStr(ctx, result, "wall", JS_NewInt64(ctx, bridge_wall));
    JS_SetPropertyStr(ctx, result, "cpu", JS_NewInt64(ctx, bridge_cpu));
    JS_SetPropertyStr(ctx, result, "calls", JS_NewInt64(ctx, bridge_calls));
    bridge_calls = bridge_wall = bridge_cpu = 0;
    return result;
}
