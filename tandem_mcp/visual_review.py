"""Visual reference handling, local VLM screenshot review, and MCP screenshot attachment.

Separates visual quality verification from cloud code generation:
1. Optional reference_image passed up front in the contract is copied into the job folder.
2. web_check captures a 1280x800 JPEG screenshot of the live rendered page inside the job folder.
3. When a local vision-capable model (VLM) is available (via TANDEM_MODEL_VISION or server metadata),
   Tandem runs a single-shot stateless visual critique locally (0 cloud tokens, no KV cache disruption
   to the main coding conversation). The critique covers defects and the finish a careful
   developer would ship, and feeds concrete fixes back into the local repair loop.
4. When TANDEM_RECEIPT_SCREENSHOT=1 (default), MCP tool responses attach the captured screenshot as
   ImageContent so the cloud orchestrator can verify the final look and, if needed, send one short
   job_continue(hint) without writing code itself.
"""
from __future__ import annotations

import base64
import os
import re
import shutil
from pathlib import Path
from typing import Any

from . import engine, store

ALLOWED_EXTS = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MiB

REVIEW_SCHEMA = {
    'type': 'object',
    'required': ['passed', 'summary', 'issues', 'fixes'],
    'properties': {
        'passed': {'type': 'boolean'},
        'summary': {'type': 'string'},
        'issues': {'type': 'array', 'items': {'type': 'string'}},
        'fixes': {'type': 'array', 'items': {'type': 'string'}},
    },
    'additionalProperties': False,
}

_VISION_UNSUPPORTED_RE = re.compile(
    r'image_url|image input|(?:image|vision).{0,40}not supported|not supported.{0,40}(?:image|vision)|does not support image|unsupported.*image|mmproj|no vision|multimodal'
    r'|unknown.*content.*type|does not support vision',
    re.I,
)


def review_mode() -> str:
    """'auto' (default), 'on', or 'off' from TANDEM_VISUAL_REVIEW."""
    raw = os.environ.get('TANDEM_VISUAL_REVIEW', 'auto').strip().lower()
    if raw in ('0', 'false', 'no', 'off'):
        return 'off'
    if raw in ('1', 'true', 'yes', 'on', 'force'):
        return 'on'
    return 'auto'


def enabled() -> bool:
    return review_mode() != 'off'


def max_repairs() -> int:
    """Maximum local visual-review repair rounds per job (TANDEM_MAX_VISUAL_REPAIRS, default 3)."""
    try:
        return max(0, min(int(os.environ.get('TANDEM_MAX_VISUAL_REPAIRS', '3')), 5))
    except ValueError:
        return 3


def receipt_screenshot_enabled() -> bool:
    """Attach captured web screenshot as MCP ImageContent on receipts (TANDEM_RECEIPT_SCREENSHOT, default 1)."""
    raw = os.environ.get('TANDEM_RECEIPT_SCREENSHOT', '1').strip().lower()
    return raw not in ('0', 'false', 'no', 'off')


def prepare_reference(path_str: str, dest_dir: Path) -> str:
    """Validate an optional reference image path and copy it into the job folder. Returns stored path or ''."""
    raw = str(path_str or '').strip()
    if not raw:
        return ''
    src = Path(raw).expanduser().resolve()
    if not src.is_file():
        raise ValueError(f'reference_image not found: {raw!r}')
    ext = src.suffix.lower()
    if ext not in ALLOWED_EXTS:
        allowed = ', '.join(sorted(ALLOWED_EXTS))
        raise ValueError(f'reference_image must be an image file ({allowed}), got {ext or "no extension"}')
    size = src.stat().st_size
    if size <= 0:
        raise ValueError(f'reference_image is empty: {raw!r}')
    if size > MAX_IMAGE_BYTES:
        raise ValueError(f'reference_image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MiB limit ({size} bytes)')
    dest_dir.mkdir(parents=True, exist_ok=True)
    dst = (dest_dir / f'reference{ext}').resolve()
    if src != dst:
        shutil.copy2(src, dst)
    return str(dst)


def image_b64(path: str | Path) -> tuple[str, str]:
    """Return (base64_string, mime_type) for an image file."""
    p = Path(path)
    mime = ALLOWED_EXTS.get(p.suffix.lower(), 'image/jpeg')
    data = p.read_bytes()
    return base64.b64encode(data).decode('ascii'), mime


def image_data_url(path: str | Path) -> str:
    b64, mime = image_b64(path)
    return f'data:{mime};base64,{b64}'


def _known_text_only(model):
    """True when the stored capabilities of the model say it takes no images."""
    try:
        return (store.model_caps(engine._caps_key(model)) or {}).get('vision') is False
    except Exception:
        return False


def select_vision_model(executor_model: str = '') -> str | None:
    """Pick a local vision-capable model for screenshot critique, or None if unavailable.

    Order:
    1. TANDEM_MODEL_VISION (explicit user override; works even when the coding executor is text-only).
    2. Active executor model if server metadata marks it as vision-capable (`type == 'vlm'` or `vision`).
    3. Another already-loaded vision-capable model on the same local server.
    4. When TANDEM_VISUAL_REVIEW=on, fall back to executor_model unless cached caps already proved vision=False.
    """
    mode = review_mode()
    if mode == 'off':
        return None
    forced = os.environ.get('TANDEM_MODEL_VISION', '').strip()
    if forced and not _known_text_only(forced):
        try:
            if any(m.get('id') == forced and m.get('vision') is False and m.get('type') != 'vlm' for m in engine.models()):
                return None
        except Exception:
            pass
        return forced
    if forced:
        return None
    rows = []
    try:
        rows = engine.models()
    except Exception:
        rows = []
    active = executor_model or ''
    if active:
        for m in rows:
            if m.get('id') == active and (m.get('vision') or m.get('type') == 'vlm'):
                return active
    for m in rows:
        if m.get('loaded') and (m.get('vision') or m.get('type') == 'vlm'):
            return m['id']
    if mode == 'on':
        candidate = active
        if not candidate:
            try:
                candidate = engine.default_model('delegate')
            except Exception:
                return None
        if _known_text_only(candidate):
            return None
        return candidate
    return None


def _vision_rejected(exc: Exception) -> bool:
    """True only for a server refusal of image input, judged on the error text without the model id."""
    text = str(exc)
    match = re.search(r'\(([^()]*)\):', text)
    if match:                                  # "call to the local model failed (server, model-id): reason"
        text = text.split(match.group(0), 1)[1]
    low = text.lower()
    if any(w in low for w in ('timed out', 'timeout', 'connection error', 'connection refused', 'connection reset',
                              'time limit reached')):
        return False
    return bool(_VISION_UNSUPPORTED_RE.search(text))


def review(
    screenshot_path: str | Path,
    goal: str,
    constraints: list[str] | None = None,
    reference_path: str | Path | None = None,
    model: str = '',
    timeout: float | None = None,
) -> dict[str, Any]:
    """Run a stateless local VLM visual check on the rendered screenshot (0 cloud tokens).

    Returns {'status': 'passed'|'failed'|'skipped', 'model': str, 'summary': str,
             'issues': list[str], 'fixes': list[str], 'tokens': int, ...}.
    """
    shot = Path(screenshot_path)
    if not shot.is_file():
        return {'status': 'skipped', 'reason': 'screenshot missing', 'model': model, 'summary': '', 'issues': [], 'fixes': [], 'tokens': 0}

    use_model = model or select_vision_model()
    if not use_model:
        return {'status': 'skipped', 'reason': 'no local vision model available', 'model': '', 'summary': '', 'issues': [], 'fixes': [], 'tokens': 0}

    ref = Path(reference_path) if reference_path else None
    has_ref = bool(ref and ref.is_file())

    c_lines = '\n'.join(f'- {c}' for c in (constraints or [])[:20])
    c_block = f'\nContract constraints:\n{c_lines}\n' if c_lines else ''
    fix_rules = (
        'Every fix must keep every contract constraint exactly (texts, ids, sizes, colors, counts, limits such as '
        'no large white areas) and must not lower the frame rate (no blur or shadow on many shapes per frame).\n'
        'Do not report a value that is correct for the state shown (a counter at 0 before any interaction, a time '
        'near 0 at start).\n'
    )
    if has_ref:
        prompt = (
            'You are a senior front-end designer doing the final visual review of a web page before it ships.\n'
            'Image 1 is the target visual reference. Image 2 is the live 1280x800 screenshot produced by the code.\n'
            f'Goal: {goal}\n{c_block}\n'
            'Review Image 2 in two parts.\n'
            '1. Defects: blank or cut-off canvas, broken or self-intersecting geometry, stray lines or artifacts, '
            'elements that overlap or overflow, unreadable text, requested controls or values missing, and clear '
            'departures from the composition, palette or style of Image 1.\n'
            '2. Finish: the concrete improvements a skilled front-end developer would still make to match Image 1 '
            'and the goal, for example labels, visual hierarchy, spacing and alignment, depth and glow.\n'
            + fix_rules +
            'Set passed=true when there is no defect and a careful developer would ship Image 2 as it is. Otherwise '
            'set passed=false; list each defect or missing finish in issues, tied to what is visible, and one '
            'concrete code-level change per issue in fixes. At most 4 issues, most important first.'
        )
    else:
        prompt = (
            'You are a senior front-end designer doing the final visual review of a web page before it ships.\n'
            'This image is a live 1280x800 screenshot of the rendered page.\n'
            f'Goal: {goal}\n{c_block}\n'
            'Review it in two parts.\n'
            '1. Defects: blank or cut-off canvas, broken or self-intersecting geometry, stray lines or artifacts '
            '(for example lines shooting to a corner or across the scene), elements that overlap or overflow, '
            'unreadable text, requested controls or values missing.\n'
            '2. Finish: compared with what a skilled front-end developer would ship for this goal, the concrete '
            'improvements still missing, for example a title or labels that make a panel readable at a glance, '
            'clear visual hierarchy, spacing and alignment, depth and glow consistent with the requested palette, '
            'a scene that looks empty or flat.\n'
            + fix_rules +
            'Set passed=true when there is no defect and a careful developer would ship the page as it is. '
            'Otherwise set passed=false; list each defect or missing finish in issues, tied to what is visible, '
            'and one concrete code-level change per issue in fixes. At most 4 issues, most important first.'
        )

    return _ask(prompt, ([ref] if has_ref else []) + [shot], use_model, timeout)


def _ask(prompt: str, images: list[Path], use_model: str, timeout: float | None) -> dict[str, Any]:
    """One stateless review call with the images in order; never raises."""
    parts: list[dict[str, Any]] = [{'type': 'text', 'text': prompt}]
    for img in images:
        parts.append({'type': 'image_url', 'image_url': {'url': image_data_url(img)}})

    messages = [
        {'role': 'system', 'content': 'Visual QA reviewer. Reply with concise, concrete JSON only.'},
        {'role': 'user', 'content': parts},
    ]

    try:
        data, used = engine.chat_json(
            messages,
            REVIEW_SCHEMA,
            tool='visual_review',
            model=use_model,
            max_tokens=4096,
            temperature=0.1,
            timeout=timeout,
        )
    except engine.ExecutorError as exc:
        if _vision_rejected(exc):
            try:
                engine.remember(use_model, vision=False)
            except Exception:
                pass
            return {
                'status': 'skipped',
                'reason': f'model {use_model} does not support image inputs',
                'model': use_model,
                'summary': '',
                'issues': [],
                'fixes': [],
                'tokens': 0,
            }
        return {
            'status': 'skipped',
            'reason': f'visual review error: {str(exc)[:180]}',
            'model': use_model,
            'summary': '',
            'issues': [],
            'fixes': [],
            'tokens': 0,
        }

    tokens = int(used.get('prompt', 0) + used.get('completion', 0))
    passed = bool(data.get('passed'))
    summary = str(data.get('summary') or '').strip()[:300]
    issues = [str(i).strip()[:400] for i in (data.get('issues') or []) if str(i).strip()][:6]
    fixes = [str(f).strip()[:400] for f in (data.get('fixes') or []) if str(f).strip()][:6]
    # If the model set passed=false without naming any issue, do not loop blindly
    if not passed and not issues and not fixes:
        passed = True
    return {
        'status': 'passed' if passed else 'failed',
        'model': use_model,
        'summary': summary,
        'issues': issues,
        'fixes': fixes,
        'tokens': tokens,
    }


def format_repair(result: dict[str, Any], has_reference: bool = False, web: bool = True) -> str:
    """Format a concise repair prompt for the local coding executor from a failed visual review."""
    head = (
        ('All functional checks pass. A visual review of the live 1280x800 screenshot against the ' if web
         else 'All functional checks pass. A visual review of the rendered preview images against the ')
        + ('reference image and contract ' if has_reference else 'contract ')
        + 'suggests these fixes and finishing touches:'
    )
    lines = [head]
    if result.get('summary'):
        lines.append(f'Summary: {result["summary"]}')
    for item in result.get('issues') or []:
        lines.append(f'- Issue: {item}')
    for fix in result.get('fixes') or []:
        lines.append(f'- Fix: {fix}')
    lines.append(
        'Check each item against the code and the contract first. Fix the real defects and apply the finishing '
        'touches that keep every constraint exactly (texts, ids, sizes, colors, counts, limits)'
        + (' and the 40 FPS frame rate' if web else '') +
        '; skip any item that is wrong or conflicts with the contract. Then call finish again.'
    )
    return '\n'.join(lines)


MAX_PREVIEWS = 3


def clean_preview_paths(paths: Any) -> list[str]:
    """Validate the workspace-relative image paths a contract asks Tandem to judge (at most 3)."""
    if not paths:
        return []
    if isinstance(paths, str):
        paths = [paths]
    out: list[str] = []
    for raw in paths:
        rel = str(raw or '').strip()
        if not rel:
            continue
        ext = Path(rel).suffix.lower()
        if Path(rel).is_absolute() or '..' in Path(rel).parts:
            raise ValueError(f'preview_images entries are paths inside the workspace, got {rel!r}')
        if ext not in ALLOWED_EXTS:
            raise ValueError(f'preview_images must be images ({", ".join(sorted(ALLOWED_EXTS))}), got {rel!r}')
        if rel not in out:
            out.append(rel)
    if len(out) > MAX_PREVIEWS:
        raise ValueError(f'preview_images takes at most {MAX_PREVIEWS} images, got {len(out)}')
    return out


def collect_previews(root: str | Path, rels: list[str], folder: Path, since: float) -> tuple[list[str], str]:
    """Copy the preview images the checks rendered in this round into the job folder.

    An image missing, empty, too large or older than the round is left out and named in the note, so a
    render left over from an earlier round is never judged as the current output."""
    root = Path(root).resolve()
    kept: list[str] = []
    missing: list[str] = []
    for old in folder.glob('preview_*'):
        old.unlink(missing_ok=True)
    for i, rel in enumerate(rels):
        src = (root / rel)
        try:
            ok = (src.resolve().is_relative_to(root) and src.is_file() and not src.is_symlink()
                  and 0 < src.stat().st_size <= MAX_IMAGE_BYTES and src.stat().st_mtime >= since)
        except OSError:
            ok = False
        if not ok:
            missing.append(rel)
            continue
        dst = folder / f'preview_{i + 1}{src.suffix.lower()}'
        shutil.copy2(src, dst)
        kept.append(str(dst))
    note = f'not rendered in the last check round: {", ".join(missing)}' if missing else ''
    return kept, note


def review_previews(
    images: list[str | Path],
    goal: str,
    constraints: list[str] | None = None,
    reference_path: str | Path | None = None,
    model: str = '',
    timeout: float | None = None,
) -> dict[str, Any]:
    """Stateless local review of rendered preview images of any graphic output (3D model, image, interface)."""
    shots = [Path(p) for p in images if Path(p).is_file()]
    empty = {'model': model, 'summary': '', 'issues': [], 'fixes': [], 'tokens': 0}
    if not shots:
        return {'status': 'skipped', 'reason': 'no preview image', **empty}
    use_model = model or select_vision_model()
    if not use_model:
        return {'status': 'skipped', 'reason': 'no local vision model available', **empty, 'model': ''}
    ref = Path(reference_path) if reference_path else None
    has_ref = bool(ref and ref.is_file())
    c_lines = '\n'.join(f'- {c}' for c in (constraints or [])[:20])
    c_block = f'\nContract constraints:\n{c_lines}\n' if c_lines else ''
    first = 2 if has_ref else 1
    names = ', '.join(f'Image {first + i}' for i in range(len(shots)))
    prompt = (
        'You are a senior designer doing the final visual review of a graphic result before it ships '
        '(for example a 3D model, a generated image, a chart or a user interface).\n'
        + ('Image 1 is the target visual reference. ' if has_ref else '')
        + f'{names}: renders of the result produced by the code.\n'
        f'Goal: {goal}\n{c_block}\n'
        'Review the renders in two parts.\n'
        '1. Defects: missing or broken parts, wrong proportions or geometry, parts that overlap or float, '
        'artifacts, cut-off or blank areas, unreadable text, requested elements missing'
        + (', clear departures from the reference' if has_ref else '') + '.\n'
        '2. Finish: the concrete improvements a skilled designer would still make for this goal, for example '
        'proportions, alignment, spacing, hierarchy, readable labels, color and contrast.\n'
        'Every fix must keep every contract constraint exactly (names, sizes, colors, counts, limits).\n'
        'Set passed=true when there is no defect and a careful designer would ship it as it is. Otherwise set '
        'passed=false; list each defect or missing finish in issues, tied to what is visible, and one concrete '
        'code-level change per issue in fixes. At most 4 issues, most important first.'
    )
    return _ask(prompt, ([ref] if has_ref else []) + shots, use_model, timeout)
