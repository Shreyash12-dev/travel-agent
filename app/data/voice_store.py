"""Voice notes: check, store, sign and expire uploaded audio (Backend Guide sections 6 and 13).

- Accepted: WAV (RIFF/WAVE) and M4A (MP4 audio, an "ftyp" box). The format is read from the file's
  own bytes, never from its name or Content-Type, so a renamed file cannot slip through.
- Limits: VOICE_MAX_BYTES (5 MB) and VOICE_MAX_SECONDS (30 s). WAV duration = data bytes /
  byte rate (from the fmt chunk); M4A duration = mvhd duration / timescale.
- Storage: VOICE_DIR/<voice_id>.<ext> on local disk (not in Git). No user id in the file or
  name: the file is reachable only through its signed URL and is deleted after 24 h.
- audio_url: /v1/voice/files/<file>?expires=<unix>&sig=<hmac>; the HMAC (SHA-256, JWT_SECRET)
  covers the file name and expiry, so the URL can be handed to the ASR service without a token
  and stops working after VOICE_URL_TTL_H hours.
- delete_expired(): removes files older than the TTL; run hourly by the worker
  (cleanup_voice_job) so voice data is gone within 24 h even if nobody asks for it.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

AudioFormat = Literal["wav", "m4a"]
MEDIA_TYPES: dict[AudioFormat, str] = {"wav": "audio/wav", "m4a": "audio/mp4"}
M4A_BRANDS = frozenset({b"M4A ", b"M4B ", b"mp41", b"mp42", b"isom", b"iso2", b"3gp4", b"3gp5"})
SIG_HEX = 32  # characters of the HMAC kept in the URL (128 bits)


class AudioError(ValueError):
    """A file the endpoint must refuse; `code` and `status_code` go to the error response."""

    def __init__(self, message: str, code: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class StoredVoice:
    file_name: str
    format: AudioFormat
    duration_s: float
    size_bytes: int
    expires_at: int  # unix seconds


# --------------------------------------------------------------------------- format and length


def sniff_format(head: bytes) -> AudioFormat | None:
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in M4A_BRANDS:
        return "m4a"
    return None


def wav_duration_s(data: bytes) -> float:
    """Walk the RIFF chunks: byte rate from "fmt ", length from "data"."""
    pos, byte_rate, data_size = 12, 0, None
    while pos + 8 <= len(data):
        chunk_id, size = data[pos : pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if chunk_id == b"fmt " and size >= 16:
            byte_rate = struct.unpack_from("<I", data, body + 8)[0]
        elif chunk_id == b"data":
            data_size = min(size, len(data) - body)  # a streamed WAV may claim more than it has
            break
        pos = body + size + (size & 1)  # chunks are padded to an even length
    if not byte_rate or data_size is None:
        raise ValueError("WAV has no fmt or data chunk")
    return float(data_size) / float(byte_rate)


def _boxes(data: bytes, start: int, end: int) -> list[tuple[bytes, int, int]]:
    """(type, body_start, box_end) for each MP4 box in data[start:end]."""
    boxes, pos = [], start
    while pos + 8 <= end:
        size, kind = struct.unpack_from(">I4s", data, pos)
        header = 8
        if size == 1 and pos + 16 <= end:  # 64-bit size
            size, header = struct.unpack_from(">Q", data, pos + 8)[0], 16
        elif size == 0:  # box runs to the end of the file
            size = end - pos
        if size < header:
            break
        boxes.append((kind, pos + header, min(pos + size, end)))
        pos += size
    return boxes


def m4a_duration_s(data: bytes) -> float:
    """moov / mvhd: duration / timescale (version 0 and 1 layouts)."""
    for kind, body, end in _boxes(data, 0, len(data)):
        if kind != b"moov":
            continue
        for inner, ibody, _ in _boxes(data, body, end):
            if inner != b"mvhd":
                continue
            version = data[ibody]
            if version == 1:
                timescale, duration = struct.unpack_from(">IQ", data, ibody + 20)
            else:
                timescale, duration = struct.unpack_from(">II", data, ibody + 12)
            if timescale:
                return float(duration) / float(timescale)
    raise ValueError("M4A has no moov/mvhd box")


def check_audio(data: bytes, settings: Settings) -> tuple[AudioFormat, float]:
    """(format, duration_s) or AudioError with the HTTP status to answer."""
    if not data:
        raise AudioError("the audio file is empty", "validation_error", 422)
    if len(data) > settings.voice_max_bytes:
        mb = settings.voice_max_bytes / (1024 * 1024)
        raise AudioError(f"audio file is larger than {mb:g} MB", "payload_too_large", 413)
    fmt = sniff_format(data[:12])
    if fmt is None:
        raise AudioError("only WAV and M4A audio are accepted", "unsupported_media_type", 415)
    try:
        duration = wav_duration_s(data) if fmt == "wav" else m4a_duration_s(data)
    except (ValueError, struct.error) as exc:
        raise AudioError(f"cannot read the audio file: {exc}", "validation_error", 422) from exc
    if duration > settings.voice_max_seconds:
        raise AudioError(
            f"audio is {duration:.1f} s; the limit is {settings.voice_max_seconds:g} s",
            "audio_too_long",
            422,
        )
    return fmt, round(duration, 2)


# --------------------------------------------------------------------------- signing


def sign(file_name: str, expires: int, settings: Settings) -> str:
    message = f"{file_name}:{expires}".encode()
    digest = hmac.new(settings.jwt_secret.encode(), message, hashlib.sha256).hexdigest()
    return digest[:SIG_HEX]


def verify(
    file_name: str, expires: int, sig: str, settings: Settings, now: float | None = None
) -> Literal["ok", "bad_signature", "expired"]:
    if not hmac.compare_digest(sign(file_name, expires, settings), sig):
        return "bad_signature"
    if (now if now is not None else time.time()) > expires:
        return "expired"
    return "ok"


# --------------------------------------------------------------------------- files


def voice_dir(settings: Settings) -> Path:
    path = Path(settings.voice_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def store(data: bytes, settings: Settings, now: float | None = None) -> StoredVoice:
    """Check and save an upload; raises AudioError for anything the endpoint must refuse."""
    fmt, duration = check_audio(data, settings)
    file_name = f"v_{secrets.token_hex(12)}.{fmt}"
    (voice_dir(settings) / file_name).write_bytes(data)
    issued = int(now if now is not None else time.time())
    return StoredVoice(
        file_name=file_name,
        format=fmt,
        duration_s=duration,
        size_bytes=len(data),
        expires_at=issued + settings.voice_url_ttl_h * 3600,
    )


def path_of(file_name: str, settings: Settings) -> Path | None:
    """The stored file for a name from a URL, or None (also for anything path-like)."""
    if Path(file_name).name != file_name or not file_name.startswith("v_"):
        return None
    path = Path(settings.voice_dir) / file_name
    return path if path.is_file() else None


def delete_expired(settings: Settings, now: float | None = None) -> int:
    """Delete voice files older than VOICE_URL_TTL_H hours; returns how many were removed."""
    folder = Path(settings.voice_dir)
    if not folder.is_dir():
        return 0
    cutoff = (now if now is not None else time.time()) - settings.voice_url_ttl_h * 3600
    removed = 0
    for path in folder.glob("v_*"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError as exc:  # a file in use or already gone: try again next run
            log.warning("could not delete %s: %s", path.name, exc)
    if removed:
        log.info("voice cleanup removed %d file(s)", removed)
    return removed


async def cleanup_voice_job(ctx: dict[str, Any]) -> int:
    """arq job (worker, hourly cron): delete voice files older than 24 h."""
    settings = ctx.get("settings") if isinstance(ctx.get("settings"), Settings) else None
    return delete_expired(settings or get_settings())
