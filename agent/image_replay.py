"""Restore retained native user images onto the request copy of a resumed conversation."""

from __future__ import annotations

import base64
import binascii
from copy import deepcopy
import hashlib
import json
import logging
import os
import re
import sqlite3
import stat
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from hermes_constants import get_hermes_home

logger = logging.getLogger(__name__)
RECEIPT = "native_image_replay"
_IMAGE_TYPES = {"image", "image_url", "input_image"}
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_DATA = re.compile(r"data:(image/(?:png|jpeg|gif|webp|bmp));base64,", re.IGNORECASE)
_MAX_BYTES = 25 * 1024 * 1024
_MAX_LAYOUT = 1024 * 1024
_MAX_AGE = 24 * 3600


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _entry_path(root, scope, kind, digest):
    # One digest keeps paths short on Windows while binding the content to its owning session.
    return root / f"replay-{kind}-{_digest((scope + digest).encode('ascii'))}"


def _root(agent) -> Path:
    db_path = getattr(getattr(agent, "_session_db", None), "db_path", None)
    home = Path(db_path).parent if isinstance(db_path, (str, Path)) and Path(db_path).is_absolute() else get_hermes_home()
    home = home.resolve()
    root = home / "cache" / "native-images"
    if root.resolve() != root:
        raise OSError("Retained image cache resolves outside its profile cache path")
    return root


def _expire(root: Path, max_age: float) -> int:
    cutoff = time.time() - max_age
    removed = 0
    for path in root.glob("replay-*"):
        try:
            if path.lstat().st_mtime < cutoff and not path.is_dir():
                path.unlink()
                removed += 1
        except OSError:
            logger.debug("Could not expire retained image entry", exc_info=True)
    return removed


@lru_cache(maxsize=64)
def _sweep(root: Path, hour: int) -> None:
    _expire(root, _MAX_AGE)


def cleanup_retained_images(max_age_hours=24) -> int:
    return _expire(_root(None), max_age_hours * 3600)


def _store(root: Path, scope: str, kind: str, data: bytes) -> str:
    digest = _digest(data)
    target = _entry_path(root, scope, kind, digest)
    # Publish completed bytes atomically. Uploads may overlap in the same profile.
    with tempfile.NamedTemporaryFile(dir=root, prefix="replay-tmp-", delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return digest


def _load(root: Path, scope: str, kind: str, digest: str, limit: int) -> bytes | None:
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        return None
    path = _entry_path(root, scope, kind, digest)
    try:
        entry = path.lstat()
        if not stat.S_ISREG(entry.st_mode) or entry.st_mtime < time.time() - _MAX_AGE or entry.st_size > limit:
            return None
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
                               | getattr(os, "O_NONBLOCK", 0)), "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return None
            data = source.read(limit + 1)
        return data if len(data) <= limit and _digest(data) == digest else None
    except OSError:
        return None


def replay_limit(cfg) -> int:
    vision = (cfg or {}).get("vision") or {}
    value = vision.get("replay_recent_images", 3) if isinstance(vision, dict) else 3
    return value if type(value) is int and value >= 0 else 0


def _capture_part(part, root, scope):
    field = part.get("image_url")
    value = field.get("url") if isinstance(field, dict) else field
    source = part.get("source")
    native_block = part.get("type") == "image" and isinstance(source, dict) and source.get("type") == "base64"
    if native_block and isinstance(source.get("data"), str):
        value = f"data:{source.get('media_type')};base64," + source["data"]
    match = _DATA.match(value) if isinstance(value, str) else None
    if not match or len(value) - match.end() > ((_MAX_BYTES + 2) // 3) * 4:
        return None
    try:
        data = base64.b64decode(value[match.end():], validate=True)
    except (ValueError, binascii.Error):
        return None
    if not data or len(data) > _MAX_BYTES:
        return None
    from gateway.platforms.base import _looks_like_image
    if not _looks_like_image(data):
        return None
    # Preserve the live part's shape and detail, including Responses-style string URLs.
    template = dict(part)
    if native_block:
        template["source"] = {**source, "data": ""}
    else:
        template["image_url"] = {**field, "url": ""} if isinstance(field, dict) else ""
    return {"image": _store(root, scope, "image", data), "prefix": match[0], "template": template}


def retained_metadata(agent, wire_content, projected, metadata):
    """Only actual inline image bytes mint a receipt. Textual paths never authorize a file read."""
    clean = dict(metadata) if isinstance(metadata, dict) else {}
    clean.pop(RECEIPT, None)
    if not isinstance(projected, str) or not isinstance(wire_content, list) or not any(
        isinstance(p, dict) and p.get("type") in _IMAGE_TYPES for p in wire_content
    ):
        return clean or None
    from hermes_cli.config import load_config_readonly
    owner = getattr(agent, "session_id", None)
    if not isinstance(owner, str) or not owner or not replay_limit(load_config_readonly()):
        return clean or None
    scope = _digest(owner.encode())
    try:
        root = _root(agent)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        _sweep(root, int(time.time() // 3600))
        parts = []
        count = 0
        for p in wire_content:
            if not isinstance(p, dict):
                return clean or None
            if p.get("type") in _IMAGE_TYPES:
                count += 1
                parts.append(_capture_part(p, root, scope))
            elif p.get("type") in ("text", "input_text") and isinstance(p.get("text"), str):
                parts.append(dict(p))
            else:
                return clean or None
        if any(isinstance(p, dict) and "image" in p for p in parts):
            layout = json.dumps({"parts": parts, "projection": _digest(projected.strip().encode())},
                                ensure_ascii=False, separators=(",", ":")).encode()
            if len(layout) <= _MAX_LAYOUT:
                clean[RECEIPT] = {"owner": owner, "layout": _store(root, scope, "layout", layout), "count": count}
    except (OSError, TypeError, ValueError):
        logger.debug("Could not retain native image for session replay", exc_info=True)
    return clean or None


def replay_for_agent(agent, history, wire, historical_count):
    rows = []
    total = 0
    for i, (msg, sent) in enumerate(zip(history, wire)):
        if msg.get("role") != "user":
            continue
        content = sent.get("content")
        if isinstance(content, list):
            total += sum(isinstance(p, dict) and p.get("type") in _IMAGE_TYPES for p in content)
            continue
        metadata = msg.get("display_metadata")
        receipt = metadata.get(RECEIPT) if isinstance(metadata, dict) else None
        if i < historical_count and msg.get("_db_persisted") and isinstance(content, str) and isinstance(receipt, dict):
            count = receipt.get("count")
            if type(count) is int and count > 0:
                rows.append((sent, receipt, total))
                total += count
    if not rows:
        return
    from agent.image_routing import decide_image_input_mode
    from hermes_cli.config import load_config_readonly
    try:
        root = _root(agent)
    except (OSError, RuntimeError):
        return
    key = (agent._current_turn_timestamp, agent.provider, agent.model, agent.session_id, root)
    cached = getattr(agent, "_image_replay_window", None)
    if not isinstance(cached, tuple) or cached[0] != key:
        cfg = load_config_readonly()
        keep = replay_limit(cfg)
        if keep and decide_image_input_mode(agent.provider, agent.model, cfg) != "native":
            keep = 0
        cached = agent._image_replay_window = (key, keep, {})
    keep = cached[1]
    if not keep:
        return
    frontier = max(0, (total - keep) // keep * keep)
    owners = {agent.session_id}
    lineage_loaded = False
    turn_rows = cached[2]
    for sent, receipt, slot in rows:
        if slot + receipt["count"] <= frontier:
            continue
        owner = receipt.get("owner")
        if not isinstance(owner, str):
            continue
        if owner not in owners and not lineage_loaded:
            db = getattr(agent, "_session_db", None)
            if db is not None:
                try:
                    owners.update(db.get_compression_lineage(agent.session_id))
                except (OSError, RuntimeError, sqlite3.Error):
                    logger.debug("Image replay lineage unavailable", exc_info=True)
            lineage_loaded = True
        if owner not in owners:
            continue
        layout_id = receipt.get("layout")
        if not isinstance(layout_id, str) or not _DIGEST.fullmatch(layout_id):
            continue
        projection = _digest(sent["content"].strip().encode("utf-8", errors="surrogatepass"))
        row_key = (owner, layout_id, projection, max(0, frontier - slot))
        if row_key in turn_rows:
            if turn_rows[row_key] is not None:
                sent["content"] = deepcopy(turn_rows[row_key])
            continue
        scope = _digest(owner.encode())
        turn_rows[row_key] = None
        raw = _load(root, scope, "layout", layout_id, _MAX_LAYOUT)
        if not raw:
            continue
        try:
            layout = json.loads(raw)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(layout, dict) or layout.get("projection") != projection or not isinstance(layout.get("parts"), list):
            continue
        restored = []
        found = False
        for part in layout["parts"]:
            if part and "text" in part:
                restored.append(part)
                continue
            data = _load(root, scope, "image", part["image"], _MAX_BYTES) if part and slot >= frontier else None
            slot += 1
            if data is None:
                restored.append({"type": "text", "text": "[screenshot]"})
                continue
            image = part["template"]
            encoded = base64.b64encode(data).decode("ascii")
            url = part["prefix"] + encoded
            if image["type"] == "image":
                image["source"]["data"] = encoded
            elif isinstance(image["image_url"], dict):
                image["image_url"]["url"] = url
            else:
                image["image_url"] = url
            restored.append(image)
            found = True
        if found:
            turn_rows[row_key] = restored
            sent["content"] = deepcopy(restored)
