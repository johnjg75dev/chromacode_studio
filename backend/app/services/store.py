from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ..codec.constants import DATA_CELLS, ECC_DATA_BYTES, GRID_SIZES, RAW_BYTES
from ..codec.fountain import FountainMetadata, packet_overhead, safe_field_text, safe_metadata_text
from ..schemas import Profile


@dataclass
class StreamSession:
    stream_id: uuid.UUID
    path: Path
    filename: str
    mime_type: str
    file_size: int
    sha256_hex: str
    block_size: int
    source_blocks: int
    profile: Profile
    flags: int = 0

    @property
    def fountain_metadata(self) -> FountainMetadata:
        return FountainMetadata(
            stream_id=self.stream_id,
            filename=self.filename,
            mime_type=self.mime_type,
            file_size=self.file_size,
            sha256=bytes.fromhex(self.sha256_hex),
            block_size=self.block_size,
            source_blocks=self.source_blocks,
            flags=self.flags,
        )

    def read_block(self, index: int) -> bytes:
        if not 0 <= index < self.source_blocks:
            raise IndexError(index)
        with self.path.open("rb") as handle:
            handle.seek(index * self.block_size)
            return handle.read(self.block_size)

    def public(self) -> dict:
        data_capacity = ECC_DATA_BYTES[self.profile.version][self.profile.ecc]
        return {
            "id": str(self.stream_id),
            "filename": self.filename,
            "mime_type": self.mime_type,
            "file_size": self.file_size,
            "sha256": self.sha256_hex,
            "block_size": self.block_size,
            "source_blocks": self.source_blocks,
            "cycle_frames": self.source_blocks + max(1, math.ceil(self.source_blocks * 0.25)),
            "profile": self.profile.model_dump(),
            "capacity": {
                "grid": GRID_SIZES[self.profile.version],
                "data_cells": DATA_CELLS[self.profile.version],
                "raw_bytes": RAW_BYTES[self.profile.version],
                "post_ecc_bytes": data_capacity,
                "metadata_bytes": data_capacity - self.block_size,
                "droplet_bytes": self.block_size,
            },
        }


class StreamStore:
    def __init__(self, root: Path):
        self.root = root
        self.uploads = root / "streams"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[uuid.UUID, StreamSession] = {}
        self._lock = threading.RLock()
        self._load()

    def _load(self) -> None:
        for metadata_path in self.uploads.glob("*.json"):
            try:
                raw = json.loads(metadata_path.read_text())
                session = StreamSession(
                    stream_id=uuid.UUID(raw["id"]),
                    path=self.uploads / raw["stored_name"],
                    filename=raw["filename"],
                    mime_type=raw["mime_type"],
                    file_size=raw["file_size"],
                    sha256_hex=raw["sha256"],
                    block_size=raw["block_size"],
                    source_blocks=raw["source_blocks"],
                    profile=Profile.model_validate(raw["profile"]),
                    flags=raw.get("flags", 0),
                )
                if session.path.exists():
                    self._sessions[session.stream_id] = session
            except Exception:
                continue

    def create(
        self,
        source: BinaryIO,
        filename: str,
        mime_type: str | None,
        profile: Profile,
        is_text: bool = False,
    ) -> StreamSession:
        stream_id = uuid.uuid4()
        filename, _ = safe_metadata_text(filename, 80, "payload.bin")
        mime_type = mime_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        mime_type, _ = safe_field_text(mime_type, 48, "application/octet-stream")
        stored_name = f"{stream_id}.bin"
        destination = self.uploads / stored_name
        digest = hashlib.sha256()
        size = 0
        try:
            with destination.open("wb") as out:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            capacity = ECC_DATA_BYTES[profile.version][profile.ecc]
            block_size = capacity - packet_overhead(filename, mime_type)
            if block_size < 16:
                raise ValueError(
                    f"V{profile.version}-{profile.ecc} leaves only {block_size} payload bytes; "
                    "use a larger version, lower ECC, or shorter filename"
                )
            source_blocks = max(1, math.ceil(size / block_size))
            session = StreamSession(
                stream_id=stream_id,
                path=destination,
                filename=filename,
                mime_type=mime_type,
                file_size=size,
                sha256_hex=digest.hexdigest(),
                block_size=block_size,
                source_blocks=source_blocks,
                profile=profile,
                flags=1 if is_text else 0,
            )
            raw = {
                **session.public(),
                "stored_name": stored_name,
                "flags": session.flags,
            }
            metadata_path = self.uploads / f"{stream_id}.json"
            metadata_path.write_text(json.dumps(raw, indent=2))
            with self._lock:
                self._sessions[stream_id] = session
            return session
        except Exception:
            destination.unlink(missing_ok=True)
            raise

    def get(self, stream_id: str | uuid.UUID) -> StreamSession:
        key = stream_id if isinstance(stream_id, uuid.UUID) else uuid.UUID(stream_id)
        with self._lock:
            try:
                return self._sessions[key]
            except KeyError as exc:
                raise KeyError(f"unknown stream {key}") from exc

    def list(self) -> list[dict]:
        with self._lock:
            return [session.public() for session in sorted(self._sessions.values(), key=lambda s: s.path.stat().st_mtime, reverse=True)]

    def delete(self, stream_id: str) -> None:
        session = self.get(stream_id)
        with self._lock:
            self._sessions.pop(session.stream_id, None)
        session.path.unlink(missing_ok=True)
        (self.uploads / f"{session.stream_id}.json").unlink(missing_ok=True)
