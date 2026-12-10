"""Persistent state: token ledger, lessons learnt from the orchestrator, job folders, caches."""
import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

DATA = Path(os.environ.get('TANDEM_HOME', Path.home() / '.local/share/tandem-mcp'))
JOBS = DATA / 'jobs'
CACHE = DATA / 'cache'
LEDGER = DATA / 'ledger.jsonl'
LESSONS = DATA / 'lessons.jsonl'
MODELS = DATA / 'models.json'
CHARS_PER_TOKEN = 3.6          # rough size of a token of the orchestrator, for the savings estimate


def _env(name, default, cast):
    try:
        return cast(os.environ.get(name, default))
    except ValueError:
        return default


CACHE_KEEP = _env('TANDEM_CACHE_KEEP', 400, int)               # digest answers kept on disk
CACHE_TTL_DAYS = _env('TANDEM_CACHE_TTL_DAYS', 14, float)
JOBS_KEEP = _env('TANDEM_JOBS_KEEP', 200, int)
JOBS_TTL_DAYS = _env('TANDEM_JOBS_TTL_DAYS', 30, float)
JOBS_PENDING_TTL_DAYS = _env('TANDEM_JOBS_PENDING_TTL_DAYS', 120, float)   # jobs with changes and no verdict
LEDGER_KEEP_DAYS = _env('TANDEM_LEDGER_KEEP_DAYS', 180, float)
_lock = threading.Lock()
_last_cleanup = 0.0


def init():
    global _last_cleanup
    JOBS.mkdir(parents=True, exist_ok=True)
    now = time.time()
    if now - _last_cleanup > 3600:
        _last_cleanup = now
        try:
            os.chmod(DATA, 0o700)          # transcripts and file copies live here: not for other users
        except OSError:
            pass
        cleanup()


def scope_of(path):
    """A project scope: the git root above `path`, or the folder itself."""
    p = Path(path).resolve()
    p = p if p.is_dir() else p.parent
    for q in [p, *p.parents]:
        if (q / '.git').exists():
            return str(q)
    return str(p)


def new_job(kind):
    init()
    job = time.strftime('%Y%m%d-%H%M%S-') + hashlib.sha1(os.urandom(8)).hexdigest()[:6]
    folder = JOBS / job
    folder.mkdir()
    write_job(job, {'id': job, 'kind': kind, 'state': 'running', 'started': time.time()})
    return job, folder


@contextlib.contextmanager
def _file_lock(name):
    """Thread + inter-process exclusive flock on DATA/.<name>.lock (kernel releases on crash)."""
    DATA.mkdir(parents=True, exist_ok=True)
    with _lock:
        if not fcntl:
            yield
            return
        lock_path = DATA / f'.{name}.lock'
        fh = open(lock_path, 'a+')
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            fh.close()


def _write_text_atomic(path, text):
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:6]}.tmp')
    try:
        tmp.write_text(text)
        tmp.replace(path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_json(path, data):
    """Write through a process/thread-unique temporary file, so concurrent writes never collide."""
    _write_text_atomic(path, json.dumps(data, indent=1))


def acquire_job_lock(job):
    """Hold an exclusive non-blocking flock on a job while a worker owns it. Returns handle or None."""
    if not fcntl or not job or '/' in job or job.startswith('.'):
        return None
    lock_path = JOBS / job / '.lock'
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, 'a+')
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        raise
    return fh


def release_job_lock(handle):
    """Release a handle returned by acquire_job_lock."""
    if handle is None:
        return
    try:
        if fcntl:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        handle.close()
    except OSError:
        pass


class WorkspaceBusyError(RuntimeError):
    """Raised when another process or active job holds the canonical workspace lease."""


def acquire_workspace_lease(workspace_root, owner_id='', wait_seconds=None):
    """Acquire an inter-process exclusive flock lease on the canonical workspace root.

    Returns the open file handle (or None if fcntl is unavailable). Raises WorkspaceBusyError
    when another process holds the lease beyond wait_seconds. Kernel releases flock on crash.
    """
    if not fcntl:
        return None
    if wait_seconds is None:
        try:
            wait_seconds = max(0.0, float(os.environ.get('TANDEM_LEASE_WAIT_SECONDS', 0.2)))
        except ValueError:
            wait_seconds = 0.2
    canonical = str(Path(workspace_root).resolve())
    lease_dir = DATA / 'leases'
    lease_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lease_dir / (hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:24] + '.lock')
    fh = open(lock_path, 'a+')
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps({'pid': os.getpid(), 'owner': owner_id, 'workspace': canonical, 'ts': time.time()}))
            fh.flush()
            return fh
        except BlockingIOError:
            if time.monotonic() >= deadline:
                holder = {}
                try:
                    fh.seek(0)
                    holder = json.loads(fh.read() or '{}')
                except (OSError, ValueError):
                    pass
                fh.close()
                who = holder.get('owner') or 'another process'
                pid = holder.get('pid', '?')
                raise WorkspaceBusyError(
                    f'workspace {canonical} is busy (held by {who}, pid {pid}); wait or use a separate workspace'
                )
            time.sleep(0.05)


def release_workspace_lease(handle):
    release_job_lock(handle)


def is_job_locked(job):
    """True if another thread/process currently holds the exclusive lock for this job."""
    if not fcntl or not job or '/' in job or job.startswith('.'):
        return False
    lock_path = JOBS / job / '.lock'
    if not lock_path.exists():
        return False
    try:
        with open(lock_path, 'a+') as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                return False
            except OSError:
                return True
    except OSError:
        return False


def reconcile_stale_jobs():
    """Mark jobs left in 'running' state without an active lock as 'error' on startup."""
    if not JOBS.exists():
        return 0
    fixed = 0
    for folder in JOBS.iterdir():
        if not folder.is_dir():
            continue
        job = folder.name
        data = read_job(job)
        if not data or data.get('state') != 'running':
            continue
        if time.time() - (data.get('started') or 0) < 120:
            continue
        if is_job_locked(job):
            continue
        data['state'] = 'error'
        if not data.get('summary'):
            data['summary'] = 'interrupted: server exited before job finished'
        write_job(job, data)
        fixed += 1
    return fixed


def read_json(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_job(job, data):
    with _lock:
        write_json(JOBS / job / 'job.json', data)


def read_job(job):
    if not job or '/' in job or job.startswith('.'):
        return None
    return read_json(JOBS / job / 'job.json')


def log(tool, **fields):
    """One ledger line per executor call or tool result."""
    init()
    with _file_lock('ledger'), LEDGER.open('a') as f:
        f.write(json.dumps({'ts': time.time(), 'tool': tool, **fields}) + '\n')


def ledger(days=30.0):
    if not LEDGER.exists():
        return []
    since = time.time() - days * 86400
    rows = []
    for line in LEDGER.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('ts', 0) >= since:
            rows.append(row)
    return rows


# lessons ---------------------------------------------------------------------------------------
def add_lesson(scope, text, source='orchestrator'):
    init()
    text = ' '.join(text.split())
    with _file_lock('lessons'):
        if any(r['text'].lower() == text.lower() for r in lessons(scope, 1000)):
            return False                                     # the same rule is not stored twice
        with LESSONS.open('a') as f:
            f.write(json.dumps({'ts': time.time(), 'scope': scope, 'text': text, 'source': source}) + '\n')
    return True


def lessons(scope, limit=12):
    """Lessons of this scope and the global ones, newest last."""
    if not LESSONS.exists():
        return []
    rows = []
    for line in LESSONS.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('scope') in ('*', scope):
            rows.append(row)
    return rows[-limit:]


def drop_lesson(scope, fragment):
    with _file_lock('lessons'):
        if not LESSONS.exists():
            return 0
        kept, dropped = [], 0
        for line in LESSONS.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row['scope'] == scope and fragment.lower() in row['text'].lower():
                dropped += 1
            else:
                kept.append(json.dumps(row))
        _write_text_atomic(LESSONS, '\n'.join(kept) + ('\n' if kept else ''))
        return dropped


# what is known about each model ----------------------------------------------------------------
def model_caps(key):
    return (read_json(MODELS, {}) or {}).get(key)


def save_model_caps(key, caps):
    init()
    with _file_lock('models'):
        data = read_json(MODELS, {}) or {}
        data[key] = caps
        write_json(MODELS, data)


# answers already given -------------------------------------------------------------------------
def cache_key(*parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(str(part).encode('utf-8', 'replace'))
        h.update(b'\x00')
    return h.hexdigest()[:32]


def cache_get(key):
    p = CACHE / f'{key}.json'
    if not p.exists():
        return None
    if CACHE_TTL_DAYS > 0:
        try:
            if time.time() - p.stat().st_mtime > CACHE_TTL_DAYS * 86400:
                p.unlink(missing_ok=True)
                return None
        except OSError:
            return None
    return read_json(p)


def cache_put(key, data):
    CACHE.mkdir(parents=True, exist_ok=True)
    write_json(CACHE / f'{key}.json', data)
    _trim_cache(CACHE_TTL_DAYS, CACHE_KEEP)


def _trim_cache(ttl_days, keep):
    if not CACHE.exists():
        return 0
    removed = 0
    now = time.time()
    kept = []
    for p in CACHE.glob('*.json'):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if ttl_days > 0 and now - mtime > ttl_days * 86400:
            p.unlink(missing_ok=True)
            removed += 1
        else:
            kept.append((mtime, p))
    if keep >= 0 and len(kept) > keep:
        kept.sort(key=lambda item: item[0])
        for _, old in kept[:-keep] if keep > 0 else kept:
            old.unlink(missing_ok=True)
            removed += 1
    return removed


def _trim_jobs(ttl_days, keep, preserve_pending=True):
    if not JOBS.exists():
        return 0
    removed = 0
    now = time.time()
    kept = []
    for folder in JOBS.iterdir():
        if not folder.is_dir():
            continue
        try:
            mtime = folder.stat().st_mtime
        except OSError:
            continue
        data = read_json(folder / 'job.json', {}) or {}
        # Never delete a job that is actively running recently.
        if data.get('state') == 'running' and now - mtime < 86400:
            continue
        # Preserve jobs that still have un-rolled-back, un-accepted changes.
        pending = data.get('state') != 'rolled_back' and data.get('accepted') is None and (data.get('changes') or data.get('touched'))
        if preserve_pending and pending and (JOBS_PENDING_TTL_DAYS <= 0 or now - mtime < JOBS_PENDING_TTL_DAYS * 86400):
            continue
        if ttl_days > 0 and now - mtime > ttl_days * 86400:
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
        else:
            kept.append((mtime, folder))
    if keep >= 0 and len(kept) > keep:
        kept.sort(key=lambda item: item[0])
        for _, old in kept[:-keep] if keep > 0 else kept:
            shutil.rmtree(old, ignore_errors=True)
            removed += 1
    return removed


def _trim_ledger(keep_days):
    """Drop the ledger lines older than keep_days (0: keep all)."""
    if keep_days <= 0 or not LEDGER.exists():
        return 0
    since = time.time() - keep_days * 86400
    with _file_lock('ledger'):
        if not LEDGER.exists():
            return 0
        lines = LEDGER.read_text().splitlines()
        kept = []
        for line in lines:
            try:
                if json.loads(line).get('ts', 0) >= since:
                    kept.append(line)
            except (ValueError, AttributeError):
                continue
        if len(kept) == len(lines):
            return 0
        _write_text_atomic(LEDGER, '\n'.join(kept) + ('\n' if kept else ''))
    return len(lines) - len(kept)


def cleanup(cache_ttl_days=None, cache_keep=None, jobs_ttl_days=None, jobs_keep=None, preserve_pending=True):
    """Apply retention policies to cached digest answers and persisted job folders."""
    c_ttl = CACHE_TTL_DAYS if cache_ttl_days is None else cache_ttl_days
    c_keep = CACHE_KEEP if cache_keep is None else cache_keep
    j_ttl = JOBS_TTL_DAYS if jobs_ttl_days is None else jobs_ttl_days
    j_keep = JOBS_KEEP if jobs_keep is None else jobs_keep
    return {'cache_removed': _trim_cache(c_ttl, c_keep), 'jobs_removed': _trim_jobs(j_ttl, j_keep, preserve_pending=preserve_pending),
            'ledger_removed': _trim_ledger(LEDGER_KEEP_DAYS)}
