// Use the same thread CPU clock as the benchmark-only QuickJS worker.
#include <node_api.h>
#include <stdint.h>
#include <time.h>

static napi_value now(napi_env env, napi_callback_info info) {
    (void)info;
    struct timespec t;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t)) {
        napi_throw_error(env, NULL, "thread CPU clock unavailable");
        return NULL;
    }
    napi_value result;
    if (napi_create_int64(env, (int64_t)t.tv_sec * 1000000000 + t.tv_nsec, &result) != napi_ok) {
        napi_throw_error(env, NULL, "invalid CPU sample");
        return NULL;
    }
    return result;
}

NAPI_MODULE_INIT() {
    napi_value fn;
    if (napi_create_function(env, "now", NAPI_AUTO_LENGTH, now, NULL, &fn) != napi_ok) return NULL;
    return fn;
}
