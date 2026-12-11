#!/usr/bin/env python3
"""Run counterbalanced direct vs Tandem pairs with Opus 5.5 as the orchestrator (Claude Code, `claude -p`).

Both arms run the same user request in a fresh workspace with the same isolated Claude Code setup:
no user or project settings, no slash commands, no user plugins or CLAUDE.md (`--setting-sources ""`),
permissions bypassed, and only the MCP servers given here (`--strict-mcp-config`).

- direct: no MCP server. Opus does the work itself.
- tandem: the Tandem MCP server in the autonomous profile, with a fresh TANDEM_HOME. The request gets the
  fixed suffix TANDEM_SUFFIX. `delegate` blocks while the local model works, so the wait costs no cloud tokens.
  On web tasks (Tandem 4.2.0+), `tandem:web_check` captures a live 1280x800 screenshot, runs optional local VLM
  visual review when a vision model is available, and attaches the screenshot as MCP ImageContent on the receipt
  (configurable via --vision-model, --visual-review, and --receipt-screenshot).

Everything else in the parent environment that could steer or leak into the child is removed (see child_env):
CLAUDE* (except the auth and config variables of the CLI), TANDEM_*, MCP_*, AI_AGENT and ANTHROPIC_* except the API key and auth token. Each workspace is created
under /tmp/tandem-bench/<run_id>/<tag>, outside the repository, so neither arm can walk up to the evaluators,
fixtures or earlier results; it is copied to runs/<run_id>/workspaces/<tag> after the evaluation.

Cloud cost is read from the `result` event of `claude -p --output-format json`: `total_cost_usd` (list
prices, every model used in the run) and the token split (input, cache writes, cache reads, output).

Defaults: executor qwen4-35b-a3b-gsq-rco-iq3_xxs on the Strata server at http://127.0.0.1:8080/v1. Before the first
attempt of a campaign with the tandem arm, GET <lm-url>/models must list the executor as loaded.

Usage: python run_pair.py --tasks py_discount,py_cron,web_boids,gen_orbital,gen_portal_spec --pairs 3 --tag strata_qwen4
       [--effort <level>] [--context <tokens>] [--arms direct,tandem]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from tasks import TASKS  # noqa: E402

MODEL = os.environ.get("BENCH_MODEL", "claude-opus-5-5")
EXECUTOR = os.environ.get("BENCH_EXECUTOR", "qwen4-35b-a3b-gsq-rco-iq3_xxs")
VISION_MODEL = os.environ.get("BENCH_VISION_MODEL", "")
VISUAL_REVIEW = os.environ.get("BENCH_VISUAL_REVIEW", "auto")
RECEIPT_SCREENSHOT = os.environ.get("BENCH_RECEIPT_SCREENSHOT", "1")
EFFORT = os.environ.get("BENCH_EFFORT", "")
CONTEXT = os.environ.get("BENCH_CONTEXT", "")
LM_URL = os.environ.get("BENCH_LM_URL", "http://127.0.0.1:8080/v1")
PYTHON = str(REPO / ".venv" / "bin" / "python")
TANDEM_SUFFIX = "\n\nUsa Tandem."
SCRATCH = Path("/tmp/tandem-bench")
KEEP_ANTHROPIC = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
KEEP_CLAUDE = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
INFRA_RE = re.compile(r"overloaded|rate.?limit|\b(429|500|502|503|504|529)\b|api error|authentication|unauthorized|"
                      r"invalid api key|credit balance|connection (error|refused|reset)|service unavailable|"
                      r"internal server error", re.I)
LOCAL_RESERVE_S = 300          # the local job ends this much before the attempt budget, to leave time to answer


def git_sha() -> str:
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "tandem_mcp"], cwd=REPO, capture_output=True, text=True).stdout
    return sha + ("+dirty" if dirty.strip() else "")


def tandem_version(code_dir: Path) -> str:
    init = code_dir / "tandem_mcp" / "__init__.py"
    if init.is_file():
        m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", init.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return "unknown"


def child_env() -> tuple[dict, list[str]]:
    """Environment for `claude -p`: the parent is itself a coding-agent session, so drop everything it exports."""
    env = dict(os.environ)
    removed = []
    for k in sorted(env):
        if ((k.startswith("CLAUDE") and k not in KEEP_CLAUDE)
                or k.startswith(("TANDEM_", "MCP_", "AI_AGENT"))
                or (k.startswith("ANTHROPIC_") and k not in KEEP_ANTHROPIC)):
            env.pop(k)
            removed.append(k)
    return env, removed


def run_group(cmd: list, cwd, env: dict, timeout: float, grace: float = 10.0) -> tuple[str, str, int | None, bool]:
    """Run cmd in its own session. On timeout kill the whole process group (SIGTERM, then SIGKILL after grace
    seconds), so MCP server children cannot keep writing into the workspace. Returns stdout, stderr, returncode, timed_out."""
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return stdout or "", stderr or "", proc.returncode, False
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        stdout, stderr = proc.communicate(timeout=grace)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        stdout, stderr = proc.communicate()
    return stdout or "", stderr or "", None, True


def preflight(lm_url: str, executor: str) -> dict:
    """Stop early when the local model server does not serve the executor. Returns what to record in meta."""
    url = lm_url.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"preflight failed: GET {url} -> {exc}") from exc
    rows = [m for m in (data.get("data") or []) if isinstance(m, dict)]
    row = next((m for m in rows if m.get("id") == executor), None)
    if row is None:
        raise SystemExit(f"preflight failed: executor {executor!r} not in {url} (served: {[m.get('id') for m in rows]})")
    state = (row.get("status") or {}).get("value") if isinstance(row.get("status"), dict) else None
    if state is not None and state != "loaded":
        raise SystemExit(f"preflight failed: executor {executor!r} status is {state!r}, not 'loaded'")
    health = None
    root = re.sub(r"/v1/?$", "", lm_url.rstrip("/"))
    try:
        with urllib.request.urlopen(root + "/health", timeout=10) as r:
            health = json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        health = None
    engine = None
    try:
        ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True, timeout=10).stdout
        engine = next((ln.strip() for ln in ps.splitlines() if "strata --serve" in ln), None)
    except Exception:  # noqa: BLE001
        engine = None
    return {"lm_url": lm_url, "lm_model_row": row, "lm_health": health, "strata_command": engine}


def copy_workspace(src: Path, dst: Path) -> None:
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("node_modules", ".git"), symlinks=True)


def snapshot_code(run_dir: Path) -> Path:
    """Freeze the Tandem code used by this run, so later edits to the repository do not change it."""
    dst = run_dir / "_tandem_code"
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(REPO / "tandem_mcp", dst / "tandem_mcp", ignore=shutil.ignore_patterns("__pycache__"))
    digest = hashlib.sha256()
    for p in sorted((dst / "tandem_mcp").rglob("*")):
        if p.is_file():
            digest.update(p.name.encode() + p.read_bytes())
    (dst / "SHA256").write_text(digest.hexdigest(), encoding="utf-8")
    return dst


def parse_stream(stdout: str) -> tuple[dict, list]:
    try:
        events = json.loads(stdout)
    except json.JSONDecodeError:
        events = []
        for line in stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    if isinstance(events, dict):
        events = [events]
    result = next((e for e in events if e.get("type") == "result"), {})
    return result, events


def tool_uses(events: list) -> list[str]:
    return [c.get("name") for e in events if e.get("type") == "assistant"
            for c in (e.get("message") or {}).get("content", []) if c.get("type") == "tool_use"]


def local_metrics(thome: Path, screenshot_dst: Path | None = None) -> dict:
    jobs = []
    saved_shot = ""
    for jf in sorted((thome / "jobs").glob("*/job.json")) if (thome / "jobs").exists() else []:
        d = json.loads(jf.read_text(encoding="utf-8"))
        shot_src = Path(str(d.get("screenshot") or "")) if d.get("screenshot") else None
        has_shot = bool(shot_src and shot_src.is_file())
        if has_shot and screenshot_dst is not None:
            screenshot_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(shot_src, screenshot_dst)
            saved_shot = str(screenshot_dst)
        vr = d.get("visual_review") or {}
        jobs.append({
            "id": d.get("id"), "state": d.get("state"), "tokens": d.get("tokens"), "repairs": d.get("repairs"),
            "steps": d.get("steps"), "seconds": d.get("seconds"), "accepted": d.get("accepted"),
            "hints": int(d.get("hints") or 0),
            "perf_strikes": int(d.get("perf_strikes") or 0),
            "visual_strikes": int(d.get("visual_strikes") or 0),
            "visual_review": {k: vr.get(k) for k in ("status", "model", "summary", "issues") if k in vr} if vr else None,
            "screenshot": has_shot,
            "reference_image": bool(d.get("reference_image")),
            "verify": [str(v)[:400] for v in d.get("verify") or []],
            "constraints": d.get("constraints"), "goal": d.get("goal"),
        })
    return {
        "jobs": jobs,
        "local_tokens": sum(int(j.get("tokens") or 0) for j in jobs),
        "screenshot": saved_shot or None,
    }


def run_arm(task_id: str, arm: str, pair: int, run_dir: Path, code_dir: Path,
            vision_model: str = "", visual_review_mode: str = "auto", receipt_screenshot: str = "1",
            effort: str = "", context: str = "") -> dict:
    task = TASKS[task_id]
    tag = f"{task_id}__p{pair}__{arm}"
    ws = SCRATCH / run_dir.name / tag
    final_ws = run_dir / "workspaces" / tag
    thome = run_dir / "tandem_homes" / tag
    shutil.rmtree(ws, ignore_errors=True)
    ws.mkdir(parents=True)
    if task.get("setup"):
        task["setup"](ws)
    budget = int(task["budget_s"])
    env = child_env()[0]
    prompt = task["prompt"]
    if arm == "tandem":
        thome.mkdir(parents=True, exist_ok=True)
        mcp_env = {
            "PYTHONPATH": str(code_dir),
            "TANDEM_HOME": str(thome),
            "TANDEM_PROFILE": "autonomous",
            "TANDEM_BASE_URL": LM_URL,
            "TANDEM_MODEL": EXECUTOR,
            "TANDEM_JOB_SECONDS": str(max(120, budget - LOCAL_RESERVE_S)),
            "TANDEM_VISUAL_REVIEW": visual_review_mode,
            "TANDEM_RECEIPT_SCREENSHOT": receipt_screenshot,
        }
        if vision_model:
            mcp_env["TANDEM_MODEL_VISION"] = vision_model
        if context:
            mcp_env["TANDEM_CONTEXT"] = context
        cfg = {"mcpServers": {"tandem": {
            "command": PYTHON, "args": ["-m", "tandem_mcp.server"], "timeout": (budget + 600) * 1000,
            "env": mcp_env,
        }}}
        env["MCP_TOOL_TIMEOUT"] = str((budget + 600) * 1000)
        prompt = prompt + TANDEM_SUFFIX
    else:
        cfg = {"mcpServers": {}}
    cfg_path = run_dir / f"mcp_{tag}.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--output-format", "json", "--strict-mcp-config",
           "--mcp-config", str(cfg_path), "--setting-sources", "", "--disable-slash-commands",
           "--dangerously-skip-permissions", "--max-budget-usd", "20"]
    if effort:
        cmd += ["--effort", effort]
    t0 = time.monotonic()
    stdout, stderr, returncode, timed_out = run_group(cmd, ws, env, max(3 * budget, budget + 3600))
    wall = round(time.monotonic() - t0, 2)
    (run_dir / "transcripts").mkdir(exist_ok=True)
    (run_dir / "transcripts" / f"{tag}.json").write_text(stdout, encoding="utf-8")
    if stderr.strip():
        (run_dir / "transcripts" / f"{tag}.stderr.txt").write_text(stderr[-20000:], encoding="utf-8")
    try:
        result, events = parse_stream(stdout)
        try:
            ev = task["evaluate"](ws)
        except Exception as exc:  # noqa: BLE001
            ev = {"passed": False, "failed": ["evaluator_crash"], "reason": str(exc)[:300]}
        copy_workspace(ws, final_ws)
    finally:
        shutil.rmtree(ws, ignore_errors=True)
    over_budget = timed_out or wall > budget
    err_text = f"{result.get('result') or ''} {result.get('subtype') or ''} {stderr[-2000:]}"
    infra_error = bool(not timed_out and (
        not result
        or (result.get("is_error") and INFRA_RE.search(err_text))))
    usage = result.get("usage") or {}
    rec = {
        "task": task_id, "arm": arm, "pair": pair, "workspace": str(final_ws), "scratch_workspace": str(ws),
        "returncode": returncode, "wall_seconds": wall,
        "budget_s": budget, "timed_out": timed_out or wall > budget, "is_error": result.get("is_error"),
        "num_turns": result.get("num_turns"), "total_cost_usd": result.get("total_cost_usd"),
        "usage": {k: usage.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                             "output_tokens")},
        "model_usage": result.get("modelUsage"), "tool_uses": tool_uses(events),
        "result_text": str(result.get("result") or "")[:1500],
        "evaluation": ev, "success": bool(ev.get("passed")) and not over_budget and not infra_error,
        # killed by the outer timeout: claude -p printed no result, so the cloud cost of this attempt is unknown
        "cost_missing": result.get("total_cost_usd") is None,
    }
    if infra_error:
        rec["infra_error"] = True
        print(f"  WARNING infrastructure error in {tag}: rc={returncode} result={bool(result)} "
              f"is_error={result.get('is_error')} text={err_text.strip()[:200]!r}", flush=True)
    if arm == "tandem":
        rec["local"] = local_metrics(thome, screenshot_dst=run_dir / "screenshots" / f"{tag}.jpg")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="py_discount,py_cron,web_boids,gen_orbital,gen_portal_spec")
    ap.add_argument("--pairs", type=int, default=3)
    ap.add_argument("--first-pair", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--arms", default="direct,tandem", help="arms to run, in the counterbalanced order of each pair")
    ap.add_argument("--vision-model", default=VISION_MODEL, help="optional local VLM id (TANDEM_MODEL_VISION)")
    ap.add_argument("--visual-review", default=VISUAL_REVIEW, choices=("auto", "on", "off"),
                    help="local VLM visual review mode (TANDEM_VISUAL_REVIEW, default: auto)")
    ap.add_argument("--receipt-screenshot", default=RECEIPT_SCREENSHOT, choices=("0", "1"),
                    help="attach captured 1280x800 web screenshot to MCP receipts (TANDEM_RECEIPT_SCREENSHOT, default: 1)")
    ap.add_argument("--effort", default=EFFORT,
                    help="orchestrator effort level passed to `claude --effort` (BENCH_EFFORT, default: CLI default)")
    ap.add_argument("--context", default=CONTEXT,
                    help="local context size passed as TANDEM_CONTEXT to the Tandem server (BENCH_CONTEXT, default: server)")
    args = ap.parse_args()
    arms_wanted = [a for a in args.arms.split(",") if a]
    preflight_info = preflight(LM_URL, EXECUTOR) if "tandem" in arms_wanted else {}
    _, removed_env = child_env()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"_{args.tag}" if args.tag else "")
    run_dir = ROOT / "runs" / run_id
    run_dir.mkdir(parents=True)
    code_dir = snapshot_code(run_dir)
    meta = {
        "run_id": run_id,
        "started": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "executor": EXECUTOR,
        "vision_model": args.vision_model or None,
        "visual_review": args.visual_review,
        "receipt_screenshot": args.receipt_screenshot == "1",
        "tandem_version": tandem_version(code_dir),
        "git": git_sha(),
        "tandem_code_sha256": (code_dir / "SHA256").read_text(),
        "claude_version": subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip(),
        "tandem_suffix": TANDEM_SUFFIX,
        "effort": args.effort or "default",
        "tandem_context": args.context or "server",
        "lm_url": LM_URL,
        "lm_model_row": preflight_info.get("lm_model_row"),
        "lm_health": preflight_info.get("lm_health"),
        "strata_command": preflight_info.get("strata_command"),
        "removed_env_keys": removed_env,
        "scratch_root": str(SCRATCH / run_id),
        "records": [],
    }
    out = run_dir / "results.json"
    for task_id in args.tasks.split(","):
        for pair in range(args.first_pair, args.first_pair + args.pairs):
            arms = ("direct", "tandem") if pair % 2 else ("tandem", "direct")
            for arm in [a for a in arms if a in arms_wanted]:
                print(f"[{run_id}] {task_id} pair {pair} {arm} ...", flush=True)
                rec = run_arm(task_id, arm, pair, run_dir, code_dir,
                              vision_model=args.vision_model,
                              visual_review_mode=args.visual_review,
                              receipt_screenshot=args.receipt_screenshot,
                              effort=args.effort, context=args.context)
                meta["records"].append(rec)
                out.write_text(json.dumps(meta, indent=2), encoding="utf-8")
                loc = rec.get("local", {})
                jobs = loc.get("jobs", [])
                vr_info = [f"{(j.get('visual_review') or {}).get('status')}/{j.get('visual_strikes', 0)}"
                           for j in jobs if j.get("visual_review") or j.get("visual_strikes")]
                hints = sum(int(j.get("hints") or 0) for j in jobs)
                print(f"  -> {arm} success={rec['success']} cost=${rec['total_cost_usd']} turns={rec['num_turns']} "
                      f"wall={rec['wall_seconds']}s out={rec['usage'].get('output_tokens')} "
                      f"local={loc.get('local_tokens', 0)} jobs={[j['state'] for j in jobs]} "
                      f"hints={hints} vr={vr_info} tools={rec['tool_uses'][:12]} "
                      f"failed={rec['evaluation'].get('failed')}", flush=True)
    shutil.rmtree(SCRATCH / run_id, ignore_errors=True)
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
