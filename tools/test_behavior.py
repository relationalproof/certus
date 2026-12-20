"""Exercise Certus without a bootstrapped Rattle compiler. No proofs run here."""
import argparse
import ast
import hashlib
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def rust_source(path):
    # As in bench/run.py, executable statements use the shared Rust syntax.
    annotations = ('#![targets(', '#![total]', '#[unconfined]', 'prove! ', 'requires ', 'ensures ')
    lines = (line for line in path.read_text().splitlines()
             if not line.lstrip().startswith(annotations))
    source = "\n".join(lines) + "\n"
    if path.name == "main.rt":
        source = source.replace("fn main() -> u8", "fn run() -> u8")
        source += "fn main() { std::process::exit(run() as i32); }\n"
    return source


def build_rust(work):
    # Keep the crate boundaries so rustc checks the real imports.
    crates = [
        ("engine", None, ()),
        ("html", None, ()),
        ("policy", None, ()),
        ("query", None, ("html",)),
        ("cli", "certus", ("engine",)),
        ("gate", "certus_policy", ("policy",)),
        ("parse", "certus_html", ("html", "query", "engine")),
    ]
    for name, binary, deps in crates:
        src = work / name
        src.mkdir()
        for path in (ROOT / name / "src").glob("*.rt"):
            (src / path.with_suffix(".rs").name).write_text(rust_source(path))
        args = ["rustc", "--edition=2021", "-O", "-L", work, "--crate-name", name]
        for dep in deps:
            args.extend(["--extern", f"{dep}={work}/lib{dep}.rlib"])
        if binary:
            target = work / "bazel-bin" / name / binary
            target.parent.mkdir(parents=True)
            args.extend([src / "main.rs", "-o", target])
        else:
            args.extend(["--crate-type=lib", src / "lib.rs", "--out-dir", work])
        subprocess.run(args, check=True)


def rule(path, kind, name):
    # Read literal arguments from the existing Bazel rules without executing them.
    for statement in ast.parse((ROOT / path).read_text()).body:
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            call = statement.value
            if isinstance(call.func, ast.Name) and call.func.id == kind:
                fields = {item.arg: item.value for item in call.keywords}
                if ast.literal_eval(fields["name"]) == name:
                    return fields
    raise ValueError(f"Missing {kind} {name} in {path}")


def build_quickjs(work, frameworks=False):
    archive = rule("MODULE.bazel", "http_archive", "quickjs")
    engine = rule("js/quickjs.BUILD", "cc_library", "engine")
    url, = ast.literal_eval(archive["urls"])
    source = work / "quickjs.tar.xz"
    subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "60",
                    url, "-o", source], check=True)
    if hashlib.sha256(source.read_bytes()).hexdigest() != ast.literal_eval(archive["sha256"]):
        raise SystemExit("QuickJS source checksum mismatch")
    subprocess.run(["tar", "-xJf", source, "-C", work], check=True)
    folder = work / ast.literal_eval(archive["strip_prefix"])
    target = work / "bazel-bin/js/certus_js"
    target.parent.mkdir()
    # Bazel tokenizes copts, including escaped quotes around CONFIG_VERSION.
    flags = [arg for opt in ast.literal_eval(engine["copts"]) for arg in shlex.split(opt)]
    sources = ast.literal_eval(engine["srcs"])
    subprocess.run(["gcc", *flags, "-I.", "-c", *sources], cwd=folder, check=True)
    objects = [Path(src).with_suffix(".o") for src in sources]

    def link(output, src, *opts):
        subprocess.run(["gcc", *flags, *opts, "-I.", ROOT / "js" / src,
                        *objects, *ast.literal_eval(engine["linkopts"]), "-o", output],
                       cwd=folder, check=True)

    link(target, "worker.c")
    link(target.with_name("certus_batch"), "worker.c", "-DCERTUS_BATCH_CACHE")
    (target.parent / "prepare").mkdir()
    link(target.parent / "prepare/certus_batch", "worker.c", "-DCERTUS_BATCH_CACHE", "-DCERTUS_PREPARE")
    link(target.with_name("script_cost"), "script_cost.c")
    link(target.with_name("certus_profile"), "worker.c", "-DCERTUS_PROFILE")
    if frameworks:
        link(target.with_name("certus_batch_trace"), "worker.c", "-DCERTUS_BATCH_CACHE", "-DCERTUS_BATCH_TRACE")
        precompile = work / "precompile"
        link(precompile, "precompile.c")
        (folder / "js").mkdir()
        modules = work / "bench/frameworks/node_modules"
        with (folder / "js/startup_data.h").open("wb") as header:
            subprocess.run([precompile, ROOT / "js/dom.js", modules / "react/umd/react.production.min.js",
                            modules / "react-dom/umd/react-dom.production.min.js"], stdout=header, check=True)
        link(target.with_name("certus_startup"), "worker.c", "-DCERTUS_STARTUP")


def prepare_frameworks(work):
    folder = work / "bench/frameworks"
    shutil.copy2(ROOT / "bench/append-results.json", work / "bench")
    shutil.copytree(ROOT / "bench/frameworks", folder,
                    ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
    subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                   cwd=folder, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frameworks", action="store_true",
                        help="Install pinned npm packages and replay offline framework tests")
    args = parser.parse_args()
    # Never write into a checkout's bazel-bin or pick up its verified binaries.
    with tempfile.TemporaryDirectory(prefix="certus-behavior-") as temp:
        work = Path(temp).resolve()
        print("Building Rust test binaries without proof checking", flush=True)
        build_rust(work)
        (work / "bench").mkdir()
        if args.frameworks:
            prepare_frameworks(work)
        print("Building the pinned QuickJS worker", flush=True)
        build_quickjs(work, args.frameworks)
        for folder in ("transport", "tests", "demo", "js"):
            shutil.copytree(ROOT / folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("sites.json", "holdout.json", "holdout-results.json",
                     "holdout-replay.json", "compatibility-optimized.json",
                     "compatibility-post-holdout.json", "dynamic-results.json", "dynamic-replay.json",
                     "capture.py", "compatibility_report.py", "script_capture.py", "script_cost.py",
                     "site_cache.py", "site_worker.py", "site_cli.py", "site_report.py",
                     "site-cache.json", "site-cache-results.md",
                     "script_reuse.py", "script-reuse.json", "script-reuse-results.md"):
            shutil.copy2(ROOT / "bench" / name, work / "bench")
        shutil.copy2(ROOT / "certus", work)
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                       cwd=work, check=True)
        if args.frameworks:
            subprocess.run(["node", "--test"], cwd=work / "bench/frameworks", check=True)


if __name__ == "__main__":
    main()
