"""Require specific proof failures in private copies of the original crates."""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = {
    "policy": [
        ("authorize", "secure || port != 80", "port != 80", "goal returns"),
        ("authorize", "hops > 5", "hops > 6", "goal returns"),
        ("ordinary_v4", "a == 127 || ", "", "goal returns"),
        ("ordinary_v6", "top < 0x20000000 || ", "", "goal returns"),
        ("all_allowed", "if !address(ip)", "if address(ip)", "goal "),
    ],
    "engine": [
        ("outside", "parent < first || parent > last", "parent <= first || parent > last", "goal returns"),
        ("allocate", "Some(last + 1)", "Some(last)", "goal returns"),
        ("click", "nodes[slot] != generation || ", "", "goal returns"),
        ("click", "snapshot != epoch || ", "", "goal returns"),
        ("click", "*budget -= 1;", "*budget -= 0;", "goal returns"),
        ("dispatch", "issue(frozen, requested", "issue(nodes, requested", "goal returns"),
        ("replace", "nodes[slot] = next;", "nodes[slot] = next - 1;", "goal returns"),
    ],
    "query": [
        ("attribute", "Some((lo, hi, a, b, b + 1))", "Some((lo, hi, a, b, b))", "goal returns"),
        ("accepts", "b == 12 || ", "", "goal returns"),
        ("related", "parent || inherited", "parent", "goal returns"),
        ("collect", "if yes { out.push(i); }", "if !yes { out.push(i); }", "goal loop-yes"),
    ],
    "html": [
        ("append", "node.0 > nodes.len() || ", "", "goal "),
        ("append", " || node.3 > size", "", "goal "),
        ("transition", "if q == 1 && (b", "if q == 2 && (b", "goal returns"),
        ("tag_scan", "else if b == b'>'", "else if b == b'<'", "goal "),
        ("tag_scan", "if b == q { q = 0; }", "if b != q { q = 0; }", "goal "),
        ("next", "(TEXT, start, stop, stop)", "(TEXT, start, stop, start)", "goal "),
    ],
}


def check(crate, name, pattern, change, goal):
    with tempfile.TemporaryDirectory(dir=ROOT, prefix="mutant_") as directory:
        package = Path(directory)
        shutil.copytree(ROOT / crate, package, dirs_exist_ok=True)
        source = package / "src/lib.rt"
        text = source.read_text()
        assert text.count(pattern) == 1
        source.write_text(text.replace(pattern, change))
        run = subprocess.run([ROOT / "bazelw", "build", f"//{package.name}:{crate}"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if run.returncode == 0 or f"`{name}` has goals" not in run.stdout or goal not in run.stdout:
            raise SystemExit(f"Unexpected result for {pattern!r}\n{run.stdout}")
        print(f"Rejected {name} mutation {pattern!r} -> {change!r}", flush=True)


if __name__ == "__main__":
    for crate, mutations in MUTANTS.items():
        for mutation in mutations:
            check(crate, *mutation)
