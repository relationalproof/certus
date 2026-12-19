load("@rules_cc//cc:cc_library.bzl", "cc_library")

cc_library(
    name = "engine",
    srcs = ["quickjs.c", "dtoa.c", "libregexp.c", "libunicode.c", "cutils.c"],
    hdrs = glob(["*.h"]),
    includes = ["."],
    copts = ["-O2", "-fwrapv", "-D_GNU_SOURCE", '-DCONFIG_VERSION=\\"2026-06-04\\"'],
    linkopts = ["-lm"],
    visibility = ["//visibility:public"],
)
