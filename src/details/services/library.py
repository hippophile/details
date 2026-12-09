"""Library: list/search, rename, trash/restore, audio path guard, and file import."""
import asyncio, pathlib, re, shutil, uuid

from aiohttp import web
from psycopg.types.json import Jsonb

from . import audio, recordings

MAX_TITLE = 200
DUR_TOLERANCE_MS = 250   # container durations of lossy sources are only approximate
COLS = ("id, title, started_at, duration_ms, size_bytes, (SELECT count(*)::int FROM stt_run WHERE stt_run.recording_id = recording.id) AS runs_count, deleted_at, series, "
        "(SELECT jsonb_build_object('status', a.status, 'stt_run_id', a.stt_run_id) FROM analysis_run a "
        "JOIN stt_run s ON s.id = a.stt_run_id WHERE s.recording_id = recording.id AND a.kind = 'brief' "
        "ORDER BY a.created_at DESC, a.id LIMIT 1) AS brief, "
        "(SELECT jsonb_build_object('step', j.kind, 'state', j.status) FROM job j WHERE j.recording_id = recording.id "
        "AND j.kind IN ('stt', 'diarize', 'analyse') AND j.status IN ('queued', 'running', 'cancelling') "
        "ORDER BY j.created_at DESC, j.id LIMIT 1) AS activity")
CONTENT_TYPES = {"flac": "audio/flac", "wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg",
                 "m4a": "audio/mp4", "mp4": "audio/mp4"}


class ImportError_(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def as_uuid(s):
    try:
        return str(uuid.UUID(str(s)))
    except ValueError:
        return None


def item(row):
    return {**row, "id": str(row["id"]),
            "started_at": row["started_at"].isoformat(),
            "deleted_at": row["deleted_at"].isoformat() if row["deleted_at"] else None}


def _like(q):
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


# library-search-rows: the earliest segment of the newest done, non-live-preview run whose folded text contains the query
HIT = ("(SELECT jsonb_build_object('text', t.text, 'start_ms', t.start_ms, 'stt_run_id', t.stt_run_id) "
       "FROM transcript_segment t WHERE t.stt_run_id = (SELECT s.id FROM stt_run s WHERE s.recording_id = recording.id "
       "AND s.status = 'done' AND NOT COALESCE((s.settings->>'live_preview')::boolean, false) "
       "ORDER BY s.created_at DESC, s.id DESC LIMIT 1) "
       "AND fold(t.text) LIKE fold(%s) ESCAPE '\\' ORDER BY t.start_ms, t.idx LIMIT 1)")
# ui-v2-time-spine: talk shares of the newest FINISHED speaker run, [{speaker, name (custom or null), share_pct}], [] when none
SPEAKERS = ("(SELECT COALESCE(jsonb_agg(jsonb_build_object('speaker', (s.v->>'speaker')::int, 'name', n.name, "
            "'share_pct', s.v->'share_pct') ORDER BY (s.v->>'speaker')::int), '[]'::jsonb) "
            "FROM diarization_run d CROSS JOIN LATERAL jsonb_array_elements(COALESCE(d.speakers, '[]'::jsonb)) AS s(v) "
            "LEFT JOIN speaker_name n ON n.diarization_run_id = d.id AND n.speaker = (s.v->>'speaker')::int "
            "WHERE d.id = (SELECT r.id FROM diarization_run r WHERE r.recording_id = recording.id AND r.status = 'done' "
            "ORDER BY r.created_at DESC, r.id DESC LIMIT 1))")
HIT_MIN = 2   # shorter queries match titles only


async def list_items(pool, q="", trash=False, series=""):
    """q: substring of the folded title or (2+ characters) of the newest done transcript; `hit` is that line or None."""
    where = ["deleted_at IS NOT NULL" if trash else "deleted_at IS NULL"]
    args, hit, hit_args = [], "NULL::jsonb", []
    if q:
        if len(q) >= HIT_MIN:
            hit, hit_args = HIT, [_like(q)]
            where.append("(fold(title) LIKE fold(%s) ESCAPE '\\' OR h.hit IS NOT NULL)")
        else:
            where.append("fold(title) LIKE fold(%s) ESCAPE '\\'")
        args.append(_like(q))
    if series:
        where.append("lower(series) = lower(%s)")
        args.append(series)
    async with pool.connection() as c:
        cur = await c.execute(f"SELECT {COLS}, {SPEAKERS} AS speakers, h.hit FROM recording CROSS JOIN LATERAL (SELECT {hit} AS hit) h "
                              f"WHERE {' AND '.join(where)} ORDER BY started_at DESC, created_at DESC", hit_args + args)
        return [item(r) for r in await cur.fetchall()]


async def get_item(pool, rid):
    rid = as_uuid(rid)
    if not rid:
        return None
    async with pool.connection() as c:
        cur = await c.execute(f"SELECT {COLS} FROM recording WHERE id=%s", (rid,))
        row = await cur.fetchone()
    return item(row) if row else None


def clean_title(value):
    """-> trimmed title, or None if invalid (not a string, empty, > 200 chars)."""
    if not isinstance(value, str):
        return None
    t = value.strip()
    return t if 1 <= len(t) <= MAX_TITLE else None


async def _update(pool, rid, sql, args):
    rid = as_uuid(rid)
    if not rid:
        return None
    async with pool.connection() as c:
        cur = await c.execute(sql + f" RETURNING {COLS}", (*args, rid))
        row = await cur.fetchone()
    return item(row) if row else None


async def edit(pool, rid, **fields):
    """fields: any of title, series (already cleaned; series None clears)."""
    sets = ", ".join(f"{k}=%s" for k in fields)
    return await _update(pool, rid, f"UPDATE recording SET {sets} WHERE id=%s", tuple(fields.values()))


async def trash(pool, rid):
    return await _update(pool, rid, "UPDATE recording SET deleted_at=COALESCE(deleted_at, now()) WHERE id=%s", ())


async def restore(pool, rid):
    return await _update(pool, rid, "UPDATE recording SET deleted_at=NULL WHERE id=%s", ())


async def audio_file(pool, settings, rid):
    """-> (path, content_type) for a non-trashed recording; None if unknown/trashed;
    PermissionError if audio_path escapes <data_dir>/recordings/ or the file is missing."""
    rid = as_uuid(rid)
    if not rid:
        return None
    async with pool.connection() as c:
        cur = await c.execute("SELECT audio_path, container FROM recording WHERE id=%s AND deleted_at IS NULL", (rid,))
        row = await cur.fetchone()
    if not row:
        return None
    root = recordings.recordings_dir(settings).resolve()
    p = (settings.paths.data_dir / row["audio_path"]).resolve()
    if not p.is_relative_to(root):
        raise PermissionError("audio path outside the recordings folder")
    if not p.is_file():
        return None
    return p, CONTENT_TYPES.get(row["container"], "application/octet-stream")


# ---- import ---------------------------------------------------------------------------------------------

def _safe_name(filename):
    """-> (stem, ext) from an untrusted upload name: basename only, ext lowercase alphanumeric <= 8 chars."""
    base = pathlib.PurePosixPath((filename or "").replace("\\", "/")).name
    p = pathlib.PurePosixPath(base)
    ext = re.sub(r"[^a-z0-9]", "", p.suffix.lower())[:8]
    stem = p.stem.strip()[:MAX_TITLE].strip()
    return (stem or "Import"), (f".{ext}" if ext else ".bin")


def _preflight(settings, size):
    ff, fp = recordings.tools(settings)
    if not ff:
        raise ImportError_(503, "ffmpeg not found: install it (brew install ffmpeg) or set record.ffmpeg")
    if not fp:
        raise ImportError_(503, "ffprobe not found: install ffmpeg or set record.ffprobe")
    cap = settings.import_.max_mb * 1024 * 1024
    if size is not None and size > cap:
        raise ImportError_(413, f"file too large: limit is {settings.import_.max_mb} MB")
    d = settings.paths.data_dir
    d.mkdir(parents=True, exist_ok=True)
    need = 2 * (size if size is not None else cap)
    free = shutil.disk_usage(d).free
    if free < need:
        raise ImportError_(507, f"not enough disk space: {free / 1e9:.1f} GB free, {need / 1e9:.1f} GB required")
    return ff, fp, cap


def _convert(settings, ff, fp, src, dst):
    try:
        want = audio.probe(fp, src)["duration_s"] * 1000
        audio.normalise(ff, src, dst, settings.record.sample_rate)
        got = audio.probe(fp, dst)["duration_s"] * 1000
    except audio.AudioError as e:
        raise ImportError_(422, f"not a usable audio or video file: {e}") from None
    if abs(got - want) > DUR_TOLERANCE_MS:
        raise ImportError_(422, f"conversion check failed: duration {got:.0f} ms vs source {want:.0f} ms")
    return round(got), audio.sha256_file(dst), dst.stat().st_size


async def import_upload(pool, settings, reader, size):
    """reader: aiohttp MultipartReader. size: Content-Length of the request or None. Returns the list item.
    Any failure removes the new folder. ImportError_ carries the HTTP status."""
    ff, fp, cap = _preflight(settings, size)
    part = await reader.next()
    while part is not None and part.name != "file":
        part = await reader.next()
    if part is None:
        raise ImportError_(422, "no file in the upload (expected form field 'file')")
    stem, ext = _safe_name(part.filename)
    rid = str(uuid.uuid4())
    d = recordings.recordings_dir(settings) / rid
    try:
        d.mkdir(parents=True)
        src = d / f"original{ext}"
        total = 0
        with open(src, "wb") as f:
            while True:
                chunk = await part.read_chunk(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > cap:
                    raise ImportError_(413, f"file too large: limit is {settings.import_.max_mb} MB")
                f.write(chunk)
        if total == 0:
            raise ImportError_(422, "the uploaded file is empty")
        dur_ms, sha, fsize = await asyncio.to_thread(_convert, settings, ff, fp, src, d / "master.flac")
        async with pool.connection() as c:
            await c.execute(recordings.INSERT, (rid, stem, recordings_now(), dur_ms, f"recordings/{rid}/master.flac",
                                                sha, "flac", "flac", settings.record.sample_rate, 1, None,
                                                Jsonb({"import": "file", "original": src.name}), None, fsize))
        return await get_item(pool, rid)
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def recordings_now():
    import datetime
    return datetime.datetime.now().astimezone().isoformat()
