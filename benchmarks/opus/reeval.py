#!/usr/bin/env python3
"""Re-evaluate every artifact of one or more runs REPEATS times and summarize cost per success.

An attempt succeeds only when every repetition passes and it ended inside its budget. The report records
the evaluator SHA-256 so the verdicts can be reproduced.

When an arm has attempts with a missing cost, its cost_usd_total and cost_usd_per_success are null and
cost_missing counts those attempts (no partial sum is reported).

Usage: python reeval.py <out.json> <run_dir> [<run_dir> ...]
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tasks import TASKS  # noqa: E402

REPEATS = 3
TOKEN_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def main() -> int:
    out = Path(sys.argv[1])
    attempts = []
    for run_dir in map(Path, sys.argv[2:]):
        payload = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
        for r in payload["records"]:
            if r.get("superseded"):
                print(f"skip superseded {r['task']} p{r['pair']} {r['arm']}: {r['superseded']}")
                continue
            ws = Path(r["workspace"])
            if r["task"] not in TASKS:
                print(f"WARNING skip unknown task {r['task']!r} p{r['pair']} {r['arm']} in {run_dir.name}")
                continue
            verdicts = []
            for _ in range(REPEATS):
                try:
                    verdicts.append(TASKS[r["task"]]["evaluate"](ws))
                except Exception as exc:  # noqa: BLE001
                    verdicts.append({"passed": False, "failed": ["evaluator_crash"], "reason": str(exc)[:300]})
            passed = all(v.get("passed") for v in verdicts)
            loc_jobs = (r.get("local") or {}).get("jobs", [])
            vr_statuses = [(j.get("visual_review") or {}).get("status") for j in loc_jobs if j.get("visual_review")]
            a = {
                "run": run_dir.name, "task": r["task"], "arm": r["arm"], "pair": r["pair"],
                "success": passed and not r.get("timed_out") and not r.get("infra_error"), "verdicts_agree": len({bool(v.get("passed")) for v in verdicts}) == 1,
                "failed_checks": sorted({f for v in verdicts for f in v.get("failed") or []}),
                "timed_out": bool(r.get("timed_out")), "wall_seconds": r["wall_seconds"],
                "cost_usd": r.get("total_cost_usd"),
                "cost_missing": bool(r.get("cost_missing")) or r.get("total_cost_usd") is None,
                "infra_error": bool(r.get("infra_error")), "usage": r.get("usage") or {}, "num_turns": r.get("num_turns"),
                "tool_uses": r.get("tool_uses"), "local_tokens": (r.get("local") or {}).get("local_tokens", 0),
                "local_jobs": [j.get("state") for j in loc_jobs],
                "hints": sum(int(j.get("hints") or 0) for j in loc_jobs),
                "visual_strikes": sum(int(j.get("visual_strikes") or 0) for j in loc_jobs),
                "visual_review": vr_statuses,
            }
            attempts.append(a)
            print(f"{a['task']:12} p{a['pair']} {a['arm']:7} success={a['success']} agree={a['verdicts_agree']} "
                  f"cost={a['cost_usd']}{' (MISSING)' if a['cost_missing'] else ''}{' INFRA' if a['infra_error'] else ''} wall={a['wall_seconds']} failed={a['failed_checks']}", flush=True)

    summary = {}
    for task in sorted({a["task"] for a in attempts}):
        row = {}
        for arm in ("direct", "tandem"):
            rows = [a for a in attempts if a["task"] == task and a["arm"] == arm]
            if not rows:
                continue
            ok = sum(a["success"] for a in rows)
            missing = sum(1 for a in rows if a["cost_missing"] or a["cost_usd"] is None)
            total = None if missing else round(sum(a["cost_usd"] for a in rows), 4)
            row[arm] = {
                "attempts": len(rows), "successes": ok, "cost_usd_total": total, "cost_missing": missing,
                "infra_errors": sum(1 for a in rows if a["infra_error"]),
                "cost_usd_per_success": round(total / ok, 4) if ok and total is not None else None,
                "tokens_total": {k: sum(int(a["usage"].get(k) or 0) for a in rows) for k in TOKEN_KEYS},
                "median_wall_seconds": round(statistics.median(a["wall_seconds"] for a in rows), 1),
                "local_tokens_total": sum(a["local_tokens"] for a in rows),
            }
        d, t = row.get("direct"), row.get("tandem")
        if d and t and d["cost_usd_per_success"] and t["cost_usd_per_success"]:
            row["tandem_vs_direct_per_success"] = round(t["cost_usd_per_success"] / d["cost_usd_per_success"] - 1, 4)
        summary[task] = row

    report = {
        "reevaluated_at": datetime.now(timezone.utc).isoformat(), "repeats": REPEATS,
        "rule": "success = every repetition passes and the attempt ended inside its budget",
        "evaluator_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.glob("check_*.mjs"))},
        "tasks_fixtures_sha256": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [ROOT / "tasks.py", *sorted((ROOT / "fixtures").glob("*.txt"))]},
        "summary": summary, "attempts": attempts,
    }
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
