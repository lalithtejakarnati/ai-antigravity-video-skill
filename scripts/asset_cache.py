"""Content-addressed SHA-256 reusable asset cache for Faceless Shorts pipelines.

Supports deterministic keys, atomic storage, hit/miss/bytes_saved accounting in
``cache_stats.json``, and cost/ops visibility via ``get_cache_summary()`` across:
  - ``tts_segments`` (voice, rate, pitch, text, emotion)
  - ``word_alignments`` (narration SHA-256)
  - ``audio_mixes`` (narration hash, cues hash, mix profile)
  - ``remotion_bundles``
  - ``thumbnails``
  - ``reusable_stems``
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Optional, Union

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

PathLike = Union[str, Path]

CATEGORY_TTS_SEGMENTS = "tts_segments"
CATEGORY_WORD_ALIGNMENTS = "word_alignments"
CATEGORY_AUDIO_MIXES = "audio_mixes"
CATEGORY_REMOTION_BUNDLES = "remotion_bundles"
CATEGORY_THUMBNAILS = "thumbnails"
CATEGORY_REUSABLE_STEMS = "reusable_stems"

CACHE_CATEGORIES: tuple[str, ...] = (
    CATEGORY_TTS_SEGMENTS,
    CATEGORY_WORD_ALIGNMENTS,
    CATEGORY_AUDIO_MIXES,
    CATEGORY_REMOTION_BUNDLES,
    CATEGORY_THUMBNAILS,
    CATEGORY_REUSABLE_STEMS,
)

DEFAULT_EXT_BY_CATEGORY: dict[str, str] = {
    CATEGORY_TTS_SEGMENTS: ".wav",
    CATEGORY_WORD_ALIGNMENTS: ".json",
    CATEGORY_AUDIO_MIXES: ".wav",
    CATEGORY_REMOTION_BUNDLES: ".bundle",
    CATEGORY_THUMBNAILS: ".jpg",
    CATEGORY_REUSABLE_STEMS: ".wav",
}

STATS_FILENAME = "cache_stats.json"
DEFAULT_CLOUD_TTS_USD_PER_1M_CHARS = 16.0
_SAFE_CATEGORY_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_SAFE_KEY_RE = re.compile(r"^[a-f0-9]{16,128}$")


def is_cache_enabled() -> bool:
    """Return True unless cache is explicitly disabled via environment variable."""
    disabled = os.environ.get("FACELESS_DISABLE_CACHE", "").strip().lower()
    if disabled in ("1", "true", "yes", "on"):
        return False
    enabled = os.environ.get("FACELESS_CACHE_ENABLED", "1").strip().lower()
    return enabled not in ("0", "false", "no", "off")


def get_cache_root(cache_dir: Optional[PathLike] = None) -> Path:
    """Resolve the root cache directory from explicit path, FACELESS_CACHE_DIR, or default."""
    if cache_dir is not None:
        return Path(cache_dir).expanduser()
    env_dir = os.environ.get("FACELESS_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / ".faceless-shorts" / "cache"


def canonical_json_hash(payload: Any) -> str:
    """Return a deterministic SHA-256 hex digest of any JSON-serializable payload."""
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def hash_bytes(data: bytes) -> str:
    """Return SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def hash_file(path: PathLike, chunk_size: int = 65536) -> str:
    """Stream-hash a file without loading large media blobs into memory."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _clean_extra(extra: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in extra.items() if v is not None}


def tts_segment_key(
    voice: str,
    rate: str,
    pitch: str,
    text: str,
    emotion: str = "neutral",
    **extra: Any,
) -> str:
    """Deterministic SHA-256 key for synthesized TTS segments."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_TTS_SEGMENTS,
        "voice": str(voice),
        "rate": str(rate),
        "pitch": str(pitch),
        "text": str(text),
        "emotion": str(emotion or "neutral").strip().lower() or "neutral",
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def word_alignment_key(narration_hash: str, **extra: Any) -> str:
    """Deterministic SHA-256 key for word alignments keyed by narration SHA-256."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_WORD_ALIGNMENTS,
        "narration_sha256": str(narration_hash),
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def audio_mix_key(
    narration_hash: str,
    cues_hash: str,
    mix_profile: Any = "viral",
    **extra: Any,
) -> str:
    """Deterministic SHA-256 key for mixed audio masters."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_AUDIO_MIXES,
        "narration_sha256": str(narration_hash),
        "cues_sha256": str(cues_hash),
        "mix_profile": mix_profile,
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def remotion_bundle_key(bundle_spec: Any = None, **extra: Any) -> str:
    """Deterministic SHA-256 key for reusable Remotion/renderer bundles."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_REMOTION_BUNDLES,
        "spec": bundle_spec,
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def thumbnail_key(source_hash: str, template: Any = "default", **extra: Any) -> str:
    """Deterministic SHA-256 key for generated thumbnails."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_THUMBNAILS,
        "source_sha256": str(source_hash),
        "template": template,
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def reusable_stem_key(stem_id: str, params: Any = None, **extra: Any) -> str:
    """Deterministic SHA-256 key for reusable audio stems (BGM/SFX/beds)."""
    payload: dict[str, Any] = {
        "kind": CATEGORY_REUSABLE_STEMS,
        "stem_id": str(stem_id),
        "params": params,
    }
    cleaned = _clean_extra(extra)
    if cleaned:
        payload["extra"] = cleaned
    return canonical_json_hash(payload)


def make_key(category: str, payload: Any) -> str:
    """Generic deterministic SHA-256 key builder for any cache category."""
    return canonical_json_hash({"kind": str(category), "payload": payload})


def _validate_category(category: str) -> str:
    cat = str(category).strip()
    if not _SAFE_CATEGORY_RE.fullmatch(cat):
        raise ValueError(f"Invalid cache category: {category!r}")
    return cat


def _validate_key(key: str) -> str:
    k = str(key).strip().lower()
    if not _SAFE_KEY_RE.fullmatch(k):
        raise ValueError(f"Invalid SHA-256 cache key: {key!r}")
    return k


def _entry_size(path: Path) -> int:
    if path.is_file():
        return int(path.stat().st_size)
    if path.is_dir():
        return sum(int(p.stat().st_size) for p in path.rglob("*") if p.is_file())
    return 0


def _empty_stats() -> dict[str, Any]:
    return {
        "hits": 0,
        "misses": 0,
        "bytes_saved": 0,
        "puts": 0,
        "bytes_written": 0,
        "tts_chars_saved": 0,
        "by_category": {},
        "updated_at": None,
    }


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _atomic_write_json(dest: Path, payload: Any) -> None:
    data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
    _atomic_write_bytes(dest, data)


class AssetCache:
    """Content-addressed SHA-256 asset cache backed by the local filesystem."""

    def __init__(self, cache_dir: Optional[PathLike] = None, enabled: Optional[bool] = None) -> None:
        self.root = get_cache_root(cache_dir)
        self.enabled = is_cache_enabled() if enabled is None else bool(enabled)
        self.stats_path = self.root / STATS_FILENAME
        self._lock_path = self.root / ".stats.lock"

    @contextmanager
    def _stats_lock(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        if fcntl is None:
            yield
            return
        with self._lock_path.open("a+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    def _read_stats_unlocked(self) -> dict[str, Any]:
        stats = _empty_stats()
        if not self.stats_path.is_file():
            return stats
        try:
            loaded = json.loads(self.stats_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return stats
        if not isinstance(loaded, dict):
            return stats
        for key in ("hits", "misses", "bytes_saved", "puts", "bytes_written", "tts_chars_saved"):
            val = loaded.get(key, 0)
            stats[key] = int(val) if isinstance(val, (int, float)) else 0
        by_cat = loaded.get("by_category")
        if isinstance(by_cat, dict):
            stats["by_category"] = dict(by_cat)
        stats["updated_at"] = loaded.get("updated_at")
        return stats

    def _record_event(
        self,
        category: str,
        event: str,
        size_bytes: int = 0,
        tts_chars: int = 0,
    ) -> None:
        with self._stats_lock():
            stats = self._read_stats_unlocked()
            by_cat = stats.setdefault("by_category", {})
            cat_stats = by_cat.get(category)
            if not isinstance(cat_stats, dict):
                cat_stats = {"hits": 0, "misses": 0, "bytes_saved": 0, "puts": 0, "bytes_written": 0}
                by_cat[category] = cat_stats

            if event == "hit":
                stats["hits"] += 1
                stats["bytes_saved"] += max(0, int(size_bytes))
                cat_stats["hits"] = int(cat_stats.get("hits", 0)) + 1
                cat_stats["bytes_saved"] = int(cat_stats.get("bytes_saved", 0)) + max(0, int(size_bytes))
                if tts_chars > 0:
                    stats["tts_chars_saved"] += int(tts_chars)
                    cat_stats["tts_chars_saved"] = int(cat_stats.get("tts_chars_saved", 0)) + int(tts_chars)
            elif event == "miss":
                stats["misses"] += 1
                cat_stats["misses"] = int(cat_stats.get("misses", 0)) + 1
            elif event == "put":
                stats["puts"] += 1
                stats["bytes_written"] += max(0, int(size_bytes))
                cat_stats["puts"] = int(cat_stats.get("puts", 0)) + 1
                cat_stats["bytes_written"] = int(cat_stats.get("bytes_written", 0)) + max(0, int(size_bytes))

            stats["updated_at"] = datetime.now(timezone.utc).isoformat()
            _atomic_write_json(self.stats_path, stats)

    def _shard_dir(self, category: str, key: str) -> Path:
        cat = _validate_category(category)
        k = _validate_key(key)
        return self.root / cat / k[:2]

    def _meta_path(self, category: str, key: str) -> Path:
        return self._shard_dir(category, key) / f"{_validate_key(key)}.meta.json"

    def _find_entry_path(self, category: str, key: str) -> Optional[Path]:
        shard = self._shard_dir(category, key)
        if not shard.is_dir():
            return None
        k = _validate_key(key)
        meta = self._meta_path(category, k)
        if meta.is_file():
            try:
                meta_obj = json.loads(meta.read_text(encoding="utf-8"))
                entry_name = meta_obj.get("filename")
                if isinstance(entry_name, str) and entry_name:
                    candidate = shard / entry_name
                    if candidate.exists() and _entry_size(candidate) > 0:
                        return candidate
            except (OSError, ValueError):
                pass
        for candidate in sorted(shard.glob(f"{k}.*")):
            if candidate.name.endswith(".meta.json"):
                continue
            if candidate.exists() and _entry_size(candidate) > 0:
                return candidate
        dir_candidate = shard / k
        if dir_candidate.is_dir() and _entry_size(dir_candidate) > 0:
            return dir_candidate
        return None

    def _read_meta(self, category: str, key: str) -> dict[str, Any]:
        meta = self._meta_path(category, key)
        if not meta.is_file():
            return {}
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_meta(
        self,
        category: str,
        key: str,
        filename: str,
        size_bytes: int,
        metadata: Optional[Mapping[str, Any]] = None,
    ) -> None:
        meta_obj: dict[str, Any] = {
            "category": category,
            "key": key,
            "filename": filename,
            "size_bytes": int(size_bytes),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if metadata:
            meta_obj["metadata"] = dict(metadata)
        _atomic_write_json(self._meta_path(category, key), meta_obj)

    def has(self, category: str, key: str) -> bool:
        """Return True if a non-empty entry exists without mutating stats."""
        if not self.enabled:
            return False
        return self._find_entry_path(category, key) is not None

    def get_path(self, category: str, key: str, *, record_stats: bool = True) -> Optional[Path]:
        """Look up cached asset path by category and SHA-256 key."""
        if not self.enabled:
            return None
        cat = _validate_category(category)
        k = _validate_key(key)
        found = self._find_entry_path(cat, k)
        if found is None:
            if record_stats:
                self._record_event(cat, "miss")
            return None
        size = _entry_size(found)
        if size <= 0:
            if record_stats:
                self._record_event(cat, "miss")
            return None
        if record_stats:
            meta = self._read_meta(cat, k)
            extra_meta = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
            tts_chars = int(extra_meta.get("chars", 0)) if isinstance(extra_meta.get("chars"), (int, float)) else 0
            self._record_event(cat, "hit", size_bytes=size, tts_chars=tts_chars)
        return found

    def get(
        self,
        category: str,
        key: str,
        *,
        dst_path: Optional[PathLike] = None,
        as_bytes: bool = False,
        as_json: bool = False,
    ) -> Optional[Any]:
        """Fetch a cached asset as Path, copied destination Path, bytes, or parsed JSON."""
        found = self.get_path(category, key, record_stats=True)
        if found is None:
            return None
        if dst_path is not None:
            dst = Path(dst_path)
            if found.is_dir():
                if dst.exists():
                    shutil.rmtree(dst)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(found, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", dir=str(dst.parent))
                os.close(fd)
                tmp_path = Path(tmp_name)
                try:
                    shutil.copyfile(found, tmp_path)
                    os.replace(tmp_path, dst)
                except Exception:
                    tmp_path.unlink(missing_ok=True)
                    raise
            return dst
        if as_json:
            return json.loads(found.read_text(encoding="utf-8"))
        if as_bytes:
            return found.read_bytes()
        return found

    def get_bytes(self, category: str, key: str) -> Optional[bytes]:
        return self.get(category, key, as_bytes=True)

    def get_json(self, category: str, key: str) -> Optional[Any]:
        return self.get(category, key, as_json=True)

    def copy_to(self, category: str, key: str, dst_path: PathLike) -> bool:
        return self.get(category, key, dst_path=dst_path) is not None

    def put_bytes(
        self,
        category: str,
        key: str,
        data: bytes,
        *,
        ext: Optional[str] = None,
        metadata: Optional[Mapping[str, Any]] = None,
        overwrite: bool = True,
    ) -> Path:
        """Atomically store raw bytes under (category, key)."""
        cat = _validate_category(category)
        k = _validate_key(key)
        suffix = ext if ext is not None else DEFAULT_EXT_BY_CATEGORY.get(cat, ".bin")
        if suffix and not suffix.startswith("."):
            suffix = f".{suffix}"
        dest = self._shard_dir(cat, k) / f"{k}{suffix}"
        if not overwrite and dest.exists() and dest.stat().st_size > 0:
            return dest
        raw = bytes(data)
        _atomic_write_bytes(dest, raw)
        self._write_meta(cat, k, dest.name, len(raw), metadata=metadata)
        self._record_event(cat, "put", size_bytes=len(raw))
        return dest

    def put_json(
        self,
        category: str,
        key: str,
        obj: Any,
        *,
        metadata: Optional[Mapping[str, Any]] = None,
        overwrite: bool = True,
    ) -> Path:
        """Atomically store JSON data under (category, key)."""
        encoded = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return self.put_bytes(category, key, encoded, ext=".json", metadata=metadata, overwrite=overwrite)

    def put_file(
        self,
        category: str,
        key: str,
        src_path: PathLike,
        *,
        ext: Optional[str] = None,
        metadata: Optional[Mapping[str, Any]] = None,
        overwrite: bool = True,
    ) -> Path:
        """Atomically copy an existing file into the cache."""
        src = Path(src_path)
        if not src.is_file():
            raise FileNotFoundError(f"Cannot cache missing file: {src}")
        cat = _validate_category(category)
        k = _validate_key(key)
        suffix = ext if ext is not None else (src.suffix or DEFAULT_EXT_BY_CATEGORY.get(cat, ".bin"))
        if suffix and not suffix.startswith("."):
            suffix = f".{suffix}"
        dest = self._shard_dir(cat, k) / f"{k}{suffix}"
        if not overwrite and dest.exists() and dest.stat().st_size > 0:
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", dir=str(dest.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            shutil.copyfile(src, tmp_path)
            os.replace(tmp_path, dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        size = int(dest.stat().st_size)
        self._write_meta(cat, k, dest.name, size, metadata=metadata)
        self._record_event(cat, "put", size_bytes=size)
        return dest

    def put_dir(
        self,
        category: str,
        key: str,
        src_dir: PathLike,
        *,
        metadata: Optional[Mapping[str, Any]] = None,
        overwrite: bool = True,
    ) -> Path:
        """Atomically copy a directory bundle (e.g. remotion_bundles) into cache."""
        src = Path(src_dir)
        if not src.is_dir():
            raise NotADirectoryError(f"Cannot cache missing directory: {src}")
        cat = _validate_category(category)
        k = _validate_key(key)
        dest = self._shard_dir(cat, k) / k
        if not overwrite and dest.is_dir() and _entry_size(dest) > 0:
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir = Path(tempfile.mkdtemp(prefix=f".{k}.", dir=str(dest.parent)))
        try:
            shutil.copytree(src, tmp_dir, dirs_exist_ok=True)
            if dest.exists():
                shutil.rmtree(dest)
            os.replace(tmp_dir, dest)
        except Exception:
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        size = _entry_size(dest)
        self._write_meta(cat, k, dest.name, size, metadata=metadata)
        self._record_event(cat, "put", size_bytes=size)
        return dest

    def put(
        self,
        category: str,
        key: str,
        value: Any,
        *,
        ext: Optional[str] = None,
        metadata: Optional[Mapping[str, Any]] = None,
        overwrite: bool = True,
    ) -> Path:
        """Store bytes, JSON-serializable objects, files, or directories under (category, key)."""
        if isinstance(value, (bytes, bytearray, memoryview)):
            return self.put_bytes(category, key, bytes(value), ext=ext, metadata=metadata, overwrite=overwrite)
        if isinstance(value, Path):
            if value.is_dir():
                return self.put_dir(category, key, value, metadata=metadata, overwrite=overwrite)
            return self.put_file(category, key, value, ext=ext, metadata=metadata, overwrite=overwrite)
        if isinstance(value, (dict, list)):
            return self.put_json(category, key, value, metadata=metadata, overwrite=overwrite)
        if isinstance(value, str):
            return self.put_bytes(
                category,
                key,
                value.encode("utf-8"),
                ext=ext or ".txt",
                metadata=metadata,
                overwrite=overwrite,
            )
        raise TypeError(f"Unsupported cache value type: {type(value).__name__}")

    def stats(self) -> dict[str, Any]:
        """Return current persisted cache statistics."""
        if not self.stats_path.is_file():
            return _empty_stats()
        with self._stats_lock():
            return self._read_stats_unlocked()

    def summary(self) -> dict[str, Any]:
        """Return ops/cost visibility summary combining stats and on-disk storage."""
        return get_cache_summary(cache_dir=self.root)


def get_cache_summary(cache_dir: Optional[PathLike] = None) -> dict[str, Any]:
    """Return cost/ops visibility summary of cache hits, misses, byte savings, and disk usage."""
    root = get_cache_root(cache_dir)
    stats_file = root / STATS_FILENAME
    stats = _empty_stats()
    if stats_file.is_file():
        try:
            loaded = json.loads(stats_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                stats.update({k: loaded.get(k, stats[k]) for k in stats})
        except (OSError, ValueError):
            pass

    hits = int(stats.get("hits", 0) or 0)
    misses = int(stats.get("misses", 0) or 0)
    bytes_saved = int(stats.get("bytes_saved", 0) or 0)
    puts = int(stats.get("puts", 0) or 0)
    tts_chars_saved = int(stats.get("tts_chars_saved", 0) or 0)
    total_lookups = hits + misses
    hit_rate = round(hits / total_lookups, 4) if total_lookups > 0 else 0.0

    disk_by_category: dict[str, dict[str, Any]] = {}
    total_files = 0
    total_bytes = 0
    if root.is_dir():
        for cat_dir in sorted(root.iterdir()):
            if not cat_dir.is_dir():
                continue
            cat = cat_dir.name
            cat_files = 0
            cat_bytes = 0
            for p in cat_dir.rglob("*"):
                if p.is_file() and not p.name.endswith(".meta.json"):
                    cat_files += 1
                    cat_bytes += int(p.stat().st_size)
            total_files += cat_files
            total_bytes += cat_bytes
            cat_stat = dict((stats.get("by_category") or {}).get(cat, {}))
            cat_stat.update({"files": cat_files, "bytes_on_disk": cat_bytes})
            disk_by_category[cat] = cat_stat

    # Merge categories present only in stats
    for cat, cat_stat in (stats.get("by_category") or {}).items():
        if cat not in disk_by_category and isinstance(cat_stat, dict):
            merged = dict(cat_stat)
            merged.setdefault("files", 0)
            merged.setdefault("bytes_on_disk", 0)
            disk_by_category[cat] = merged

    cost_per_1m = float(os.environ.get("FACELESS_TTS_COST_PER_1M_CHARS", "0") or 0.0)
    cloud_eq_saved = (tts_chars_saved / 1_000_000.0) * DEFAULT_CLOUD_TTS_USD_PER_1M_CHARS
    actual_saved = (tts_chars_saved / 1_000_000.0) * cost_per_1m

    return {
        "cache_dir": str(root),
        "hits": hits,
        "misses": misses,
        "hit_rate": hit_rate,
        "puts": puts,
        "bytes_saved": bytes_saved,
        "mb_saved": round(bytes_saved / (1024 * 1024), 4),
        "total_files": total_files,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 4),
        "tts_chars_saved": tts_chars_saved,
        "estimated_tts_usd_saved": round(actual_saved, 6),
        "estimated_cloud_tts_usd_saved": round(cloud_eq_saved, 6),
        "by_category": disk_by_category,
        "updated_at": stats.get("updated_at"),
    }
