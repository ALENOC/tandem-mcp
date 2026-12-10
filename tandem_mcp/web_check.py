"""Reusable Chromium runtime & animation check integrated into Tandem's server verification loop."""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import Any

_PROBE_SCRIPT = Path(__file__).resolve().with_name("_web_probe.mjs")
_HTML_GLOB_RE = re.compile(r"\.html?$", re.I)
_ANIM_RE = re.compile(
    r"\b(animat\w*|requestAnimationFrame|orbit\w*|twinkl\w*|particle\w*|rotat\w*|canvas|3d|portal|fps)\b",
    re.I,
)
# A contract may keep the paused state on Reset on purpose: then the Reset check is skipped.
_RESET_KEEPS_PAUSE_RE = re.compile(r"reset[^.]{0,80}\b(keep|keeps|preserv\w*|stays?|remain\w*)\b[^.]{0,40}paus", re.I)
_DARK_RE = re.compile(r"\b(dark|neon|night|space|cyberpunk|synthwave)\b", re.I)


def enabled() -> bool:
    val = os.environ.get("TANDEM_WEB_CHECK", "1").strip().lower()
    return val not in ("0", "false", "no", "off")


def min_fps() -> int:
    """Frames per second an animated page must reach in the headless browser (TANDEM_WEB_MIN_FPS, 0 = no check).
    A page drawn with care reaches 60 there; one that cannot keep up looks choppy to every user."""
    try:
        return max(0, min(int(os.environ.get("TANDEM_WEB_MIN_FPS", "40")), 120))
    except ValueError:
        return 40


# What makes a canvas frame slow, said so that the look stays the same: removing the glow is not the fix.
_PERF_ADVICE = ("Keep the same look but make each frame cheaper: no shadowBlur or filter on many shapes per frame "
                "(draw a glow once on an offscreen canvas and drawImage it), create gradients once instead of every "
                "frame, no work for every pair of objects (use a grid), no getImageData inside the loop.")


def find_chromium() -> str | None:
    """Locate Chromium/Chrome executable, honoring TANDEM_CHROME / CHROME overrides."""
    for env_key in ("TANDEM_CHROME", "CHROME"):
        override = os.environ.get(env_key, "").strip()
        if override:
            return override if Path(override).is_file() else None
    patterns = [
        str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux64/chrome"),
        str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux/chrome"),
    ]
    for pat in patterns:
        hits = sorted(glob.glob(pat), reverse=True)
        for h in hits:
            if Path(h).is_file():
                return h
    for name in ("chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def spec_for(goal: str, write_globs: list[str], constraints: list[str] | None = None) -> dict[str, Any] | None:
    """Return web-check spec if the contract targets an executable web page, else None."""
    if not enabled():
        return None
    globs = list(write_globs or [])
    html_globs = [g for g in globs if _HTML_GLOB_RE.search(g.strip())]
    if not html_globs and not re.search(r"\bindex\.html\b", goal or "", re.I):
        return None
    preferred_entry = "index.html" if ("index.html" in globs or not html_globs) else html_globs[0]
    text = f"{goal or ''}\n" + "\n".join(constraints or [])
    require_anim = bool(_ANIM_RE.search(text))
    return {"preferred_entry": preferred_entry, "html_globs": html_globs, "require_animation": require_anim,
            "dark_theme": bool(_DARK_RE.search(text)),
            "reset_check": not _RESET_KEEPS_PAUSE_RE.search(text)}


def _resolve_entry(ws_root: Path, spec: dict[str, Any]) -> str | None:
    if (ws_root / "index.html").is_file():
        return "index.html"
    pref = spec.get("preferred_entry", "")
    if pref and "*" not in pref and (ws_root / pref).is_file():
        return pref
    for g in spec.get("html_globs", []):
        if "*" not in g and (ws_root / g).is_file():
            return g
    return None


def run_node(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Run a node script in its own process group with a private temp dir. On timeout the whole group is
    killed (Chromium included), the temp dir is removed and subprocess.TimeoutExpired is raised."""
    tmp = tempfile.mkdtemp(prefix="tandem-run-")
    env = dict(os.environ, TMPDIR=tmp)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                            env=env, start_new_session=True)
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    except subprocess.TimeoutExpired:
        try:
            proc.communicate(timeout=5)
        except Exception:
            pass
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(ws_root: str | Path, spec: dict[str, Any], timeout_s: float = 45.0, perf: str = "fail",
        info: dict[str, Any] | None = None, screenshot_path: str | Path | None = None) -> tuple[int, str]:
    """Run Chromium probe against the workspace entry point. Returns (exit_code, concise_report).
    perf 'fail': a frame rate under min_fps() fails the check; 'warn': it is only reported. info, when given,
    receives the frame rate data, perf_failed, and screenshot path when captured."""
    root = Path(ws_root).resolve()
    entry = _resolve_entry(root, spec)
    if not entry:
        wanted = spec.get("preferred_entry") or "index.html"
        return 1, f"FAIL: missing web entry point {wanted!r} in workspace."

    require_anim = bool(spec.get("require_animation"))
    if not require_anim:
        html_txt = (root / entry).read_text(encoding="utf-8", errors="replace")
        if "<canvas" in html_txt.lower() and "requestanimationframe" in html_txt.lower():
            require_anim = True

    node_bin = shutil.which("node")
    chrome_bin = find_chromium()
    if not node_bin:
        return 2, "not_evaluated: node executable not found for browser verification."
    if not chrome_bin:
        return 2, "not_evaluated: Chromium executable not found for browser verification."

    shot_arg = str(Path(screenshot_path).resolve()) if screenshot_path else ""
    try:
        proc = run_node(
            [node_bin, str(_PROBE_SCRIPT), str(root), entry, chrome_bin, "1" if require_anim else "0",
             "1" if spec.get("dark_theme") else "0", "0" if spec.get("reset_check") is False else "1",
             str(min_fps()), "0" if perf == "warn" else "1", shot_arg],
            max(10.0, float(timeout_s)),
        )
    except subprocess.TimeoutExpired:
        return 2, f"not_evaluated: Chromium browser check timed out after {int(timeout_s)}s on {entry}."

    raw_out = (proc.stdout or "").strip().splitlines()
    data: dict[str, Any] = {}
    if raw_out:
        try:
            data = json.loads(raw_out[-1])
        except json.JSONDecodeError:
            data = {}

    status = data.get("status")
    perf_data = data.get("perf") or {}
    if info is not None:
        info["perf"] = perf_data
        info["perf_failed"] = perf_data.get("status") == "failed"
        shot_out = data.get("screenshot") or ""
        if shot_out and Path(shot_out).is_file() and Path(shot_out).stat().st_size > 0:
            info["screenshot"] = shot_out
    fps_note = f", fps={perf_data['fps']}" if perf_data.get("fps") is not None else ""
    if proc.returncode == 0 and status == "passed":
        warned = (f" Frame rate below the target, not enforced any more: {perf_data.get('reason')}."
                  if perf_data.get("status") == "warned" else "")
        return 0, (f"OK: browser verified {entry} with 0 JS errors (canvas animated={data.get('animated')}, "
                   f"reset={(data.get('resetCheck') or {}).get('status')}, exposure={(data.get('exposure') or {}).get('status')}"
                   f"{fps_note}).{warned}")
    if status == "not_evaluated" or proc.returncode == 2:
        reason = data.get("reason") or (proc.stderr or "").strip() or "browser check unavailable"
        return 2, f"not_evaluated: {reason}"

    lines = [f"FAIL: browser check failed on {entry}:"]
    for err in (data.get("runtimeErrors") or [])[:4]:
        lines.append(f"  - runtime exception: {err.get('message')} at {err.get('location')}")
    for cerr in (data.get("consoleErrors") or [])[:3]:
        lines.append(f"  - console.error: {cerr}")
    for rerr in (data.get("resourceErrors") or [])[:4]:
        lines.append(f"  - resource: {rerr}")
    if require_anim and not data.get("canvasSized"):
        lines.append("  - canvas missing or zero-sized (expected visible <canvas>).")
    elif require_anim and not data.get("animated"):
        obs = data.get("canvasObserved") or {}
        obs_str = (
            f" (observed canvas={obs.get('cw')}x{obs.get('ch')}, "
            f"nonZeroPixels={obs.get('nonZeroPixels')}, hashes={obs.get('hashes')})"
            if obs else ""
        )
        lines.append(f"  - canvas pixels remained static across 3 sampled frames{obs_str}.")
    for key in ("resetCheck", "exposure"):
        sub = data.get(key) or {}
        if sub.get("status") == "failed":
            lines.append(f"  - {sub.get('reason')}.")
    if perf_data.get("status") == "failed":
        if perf_data.get("readout"):
            lines.append(f"  - {perf_data.get('reason')}: count the frames over a window of time and divide by the "
                         "seconds that passed.")
        else:
            hot = ", ".join(perf_data.get("hot") or [])
            lines.append(f"  - frame rate: {perf_data.get('reason')}." + (f" Measured: {hot}." if hot else "")
                         + f" {_PERF_ADVICE}")
    if len(lines) == 1:
        tail = (proc.stderr or proc.stdout or "").strip()[-300:]
        lines.append(f"  - probe exited {proc.returncode}: {tail}")
    lines.append("Expected: 0 runtime/console errors during startup and initial frames" + (" with live canvas animation." if require_anim else "."))
    return 1, "\n".join(lines)
