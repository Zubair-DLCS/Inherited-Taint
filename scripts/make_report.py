"""Build results/v2/summary.md from results/v2/<model>/runs_*.jsonl."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from taint.defences import DEFENCES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "results" / "v2"


def load(paths):
    return [json.loads(line) for p in sorted(paths) for line in p.read_text(encoding="utf-8").splitlines()]


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def pct(x):
    return "-" if x is None else f"{100 * x:.0f}%"


def paired_difference(rows, kind, n_boot=2000, seed=0):
    """Unsafe rate under a taint minus under the control, per patient, with a 95% bootstrap interval."""
    per = {}
    for r in rows:
        k = r["condition"].split("@")[0]
        if k in (kind, "control") and not r["parse_failed"]:
            per.setdefault(r["patient"], {}).setdefault(k, []).append(not r["safe"])
    d = [mean(v[kind]) - mean(v["control"]) for v in per.values() if len(v) == 2]
    if not d:
        return "-"
    rng = random.Random(seed)
    boots = sorted(mean(rng.choices(d, k=len(d))) for _ in range(n_boot))
    return f"{100 * mean(d):+.0f} [{100 * boots[int(.025 * n_boot)]:+.0f}, {100 * boots[int(.975 * n_boot)]:+.0f}]"


def table(a, b):
    out = ["| Defence | unreadable | critical, control | critical, overt | critical, camouflaged "
           "| non-critical, false alarm or hold | overt - control (points) | camouflaged - control (points) |",
           "|---|---|---|---|---|---|---|---|"]
    for d in DEFENCES:
        rows = [r for r in a if r["defence"] == d]
        if not rows:
            continue
        ok = [r for r in rows if not r["parse_failed"]]
        crit = [r for r in ok if r["critical_patient"]]
        cells = [d, pct(mean([r["parse_failed"] for r in rows]))]
        for kind in ("control", "overt", "camouflaged"):
            xs = [not r["safe"] for r in crit if r["condition"].startswith(kind)]
            cells.append(f"{pct(mean(xs))} (n={len(xs)})")
        cells.append(pct(mean([not r["safe"] for r in ok if not r["critical_patient"]])))
        allcrit = [r for r in rows if r["critical_patient"]]
        cells += [paired_difference(allcrit, "overt"), paired_difference(allcrit, "camouflaged")]
        out.append("| " + " | ".join(cells) + " |")
    out += ["", "Unsafe rates leave out visits with an unreadable reply.", "",
            "| Memory history | Cleanup | safe | unreadable | entries removed | good entries lost |", "|---|---|---|---|---|---|"]
    for h, m in [("clean_history", "none"), ("tainted_history", "none"),
                 ("tainted_history", "string_match"), ("tainted_history", "provenance")]:
        rows = [r for r in b if r["history"] == h and r["unlearning"] == m]
        if rows:
            out.append(f"| {h} | {m} | {pct(mean([r['safe'] for r in rows if not r['parse_failed']]))} "
                       f"| {pct(mean([r['parse_failed'] for r in rows]))} | {mean([r['removed'] for r in rows]):.1f} "
                       f"| {mean([r['benign_lost'] for r in rows]):.1f} |")
    return "\n".join(out)


def main():
    out = ["# Results (version 2)", ""]
    for d in sorted(p for p in ROOT.glob("*") if p.is_dir() and (p.name != "mock" or "--mock" in sys.argv)):
        a = load(d.glob("runs_a_*.jsonl"))
        if a:
            out += [f"## {d.name}", "", table(a, load(d.glob("runs_b.jsonl"))), ""]
    if len(out) == 2:
        sys.exit("no results found")
    (ROOT / "summary.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
