# Contributing to Certus

Use US English for public documentation and examples. Keep multilingual test fixtures when they exercise Unicode handling. In a pull request, describe the behavior that changed, include a regression test where practical, and list the checks you ran.

## Behavior tests

Run the same suite as [GitHub Actions](.github/workflows/behavior.yml) from the repository root on Linux x86-64. You need Python 3.10 or later, a current stable Rust compiler, GCC, curl, GNU tar, xz, Node.js 22 or later with Node-API development headers, and npm.

```sh
python3 tools/test_behavior.py --frameworks
```

The [test driver](tools/test_behavior.py) builds everything in a temporary directory. It removes the Rattle annotations and contracts from the shared Rust syntax, adapts the executable entry points, and compiles the resulting crates with rustc. It downloads the QuickJS archive pinned in [MODULE.bazel](MODULE.bazel), checks its SHA-256 digest, and builds the standard, offline batch and profiling workers along with the compile-only script cost probe. With `--frameworks`, the driver also installs locked npm packages with lifecycle scripts disabled and builds the startup benchmark worker from the pinned scripts. It runs the Preact, Vue, and React scenarios against recorded Chromium observations. The tests use offline fixtures and require no browser installation. Omit `--frameworks` to run the Python suite alone without Node.js or npm. The driver removes the temporary directory on exit and leaves local Bazel outputs untouched.

The **Behavior tests** badge reports this suite on `main`. It covers the CLI, MCP, HTML queries, sessions, network policy behavior, JavaScript, and resource loading. It cannot detect a broken AnTT proof or a difference between the Rattle and Rust compilers.

## Rattle and AnTT checks

Follow the [build instructions](README.md#quick-start) to prepare Rattle. Run the full checks when changing Rattle code, proof contracts, specifications, or build rules.

```sh
./check.sh --js
```

This command builds the Rattle executables and QuickJS workers, compares each Rattle binary with its verdict, and runs the integration suite against those binaries. It then runs [mutation tests](tests/mutations.py) that require specific proof failures. If a refactor changes a mutation's source pattern, update the pattern and confirm that the verifier rejects the intended change.

For a faster rerun after a Python-only edit, use the existing binaries.

```sh
python3 -m unittest discover -s tests -v
```

JavaScript integration tests are skipped when the worker is missing. Build it with `./build.sh --js` before relying on those results.

## Benchmarks

Install the pinned bundles before building the startup benchmark worker. For the full local framework test suite, run the following commands from the repository root.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
./bazelw build //js:certus_profile //js:certus_startup //js:script_cost //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

Rebuild `certus_startup` after changing the DOM bootstrap or the pinned bundles. The [execution profile](bench/EXECUTION.md) uses a separate benchmark executable with a thread CPU clock. The [bytecode transport benchmark](bench/IPC.md) uses `certus_batch_trace` for Linux clock samples. The standard worker omits the profiling globals. The pure JavaScript tests compile a temporary Node-API clock helper using `cc`.

Use the Rattle build for performance reports. Include the commit, toolchain versions, hardware, workload, and number of samples. Distinguish initial load time from repeated operations and offline measurements from live requests. See the [component guides](README.md#components-and-benchmarks) for the commands and measurement boundaries.
