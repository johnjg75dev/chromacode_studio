from __future__ import annotations

import hashlib
import math
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..codec.fountain import Droplet, FountainMetadata
from ..schemas import Profile


class ReceiverError(ValueError):
    pass


@dataclass
class Equation:
    neighbors: set[int]
    data: bytearray


class FountainReceiver:
    MAX_REPAIR_EQUATIONS = 20_000

    def __init__(self, receiver_id: uuid.UUID, root: Path, profile: Profile, model_id: str | None):
        self.id = receiver_id
        self.root = root
        self.profile = profile
        self.model_id = model_id
        self.metadata: FountainMetadata | None = None
        self.part_path = root / f"{receiver_id}.part"
        self.complete_path = root / f"{receiver_id}.complete"
        self.known: set[int] = set()
        self.equations: dict[int, Equation] = {}
        self.seen_droplets: set[int] = set()
        self.frames_seen = 0
        self.frames_decoded = 0
        self.duplicates = 0
        self.bad_frames = 0
        self.last_error: str | None = None
        self.complete = False
        self.verified = False
        self.created_at = time.time()
        self._lock = threading.RLock()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _xor(target: bytearray, source: bytes) -> None:
        for i, value in enumerate(source):
            target[i] ^= value

    def _read_known(self, index: int) -> bytes:
        assert self.metadata is not None
        with self.part_path.open("rb") as handle:
            handle.seek(index * self.metadata.block_size)
            return handle.read(self.metadata.block_size).ljust(self.metadata.block_size, b"\0")

    def _write_known(self, index: int, data: bytes) -> bool:
        assert self.metadata is not None
        if index in self.known:
            return False
        mode = "r+b" if self.part_path.exists() else "w+b"
        with self.part_path.open(mode) as handle:
            handle.seek(index * self.metadata.block_size)
            handle.write(data[: self.metadata.block_size])
        self.known.add(index)
        return True

    def _validate_metadata(self, metadata: FountainMetadata) -> None:
        expected_k = max(1, math.ceil(metadata.file_size / metadata.block_size))
        if expected_k != metadata.source_blocks:
            raise ReceiverError("fountain source dimensions are inconsistent")
        if self.metadata is None:
            self.metadata = metadata
            return
        current = self.metadata
        if metadata.stream_id != current.stream_id:
            raise ReceiverError(f"receiver is locked to stream {current.stream_id}")
        if (
            metadata.sha256 != current.sha256
            or metadata.file_size != current.file_size
            or metadata.block_size != current.block_size
            or metadata.source_blocks != current.source_blocks
        ):
            raise ReceiverError("stream metadata changed between frames")

    def note_bad_frame(self, message: str) -> None:
        with self._lock:
            self.frames_seen += 1
            self.bad_frames += 1
            self.last_error = message

    def add(self, droplet: Droplet) -> dict:
        with self._lock:
            self.frames_seen += 1
            self._validate_metadata(droplet.metadata)
            if self.complete:
                return self.status()
            if droplet.droplet_id in self.seen_droplets:
                self.duplicates += 1
                return self.status()
            self.seen_droplets.add(droplet.droplet_id)
            self.frames_decoded += 1

            neighbors = set(droplet.indices)
            data = bytearray(droplet.data)
            for index in list(neighbors):
                if index in self.known:
                    self._xor(data, self._read_known(index))
                    neighbors.remove(index)

            queue: list[tuple[int, bytes]] = []
            if len(neighbors) == 1:
                queue.append((next(iter(neighbors)), bytes(data)))
            elif len(neighbors) > 1 and len(self.equations) < self.MAX_REPAIR_EQUATIONS:
                self.equations[droplet.droplet_id] = Equation(neighbors, data)

            while queue:
                index, block = queue.pop()
                if not self._write_known(index, block):
                    continue
                solved: list[int] = []
                for equation_id, equation in list(self.equations.items()):
                    if index not in equation.neighbors:
                        continue
                    equation.neighbors.remove(index)
                    self._xor(equation.data, block)
                    if not equation.neighbors:
                        solved.append(equation_id)
                    elif len(equation.neighbors) == 1:
                        next_index = next(iter(equation.neighbors))
                        queue.append((next_index, bytes(equation.data)))
                        solved.append(equation_id)
                for equation_id in solved:
                    self.equations.pop(equation_id, None)

            assert self.metadata is not None
            if len(self.known) == self.metadata.source_blocks:
                self._finalize()
            return self.status()

    def _finalize(self) -> None:
        assert self.metadata is not None
        with self.part_path.open("r+b") as handle:
            handle.truncate(self.metadata.file_size)
        digest = hashlib.sha256()
        with self.part_path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        self.verified = digest.digest() == self.metadata.sha256
        if not self.verified:
            self.last_error = "all blocks recovered, but SHA-256 verification failed"
            return
        self.part_path.replace(self.complete_path)
        self.complete = True
        self.equations.clear()

    def status(self) -> dict:
        metadata = self.metadata
        total = metadata.source_blocks if metadata else 0
        recovered = len(self.known)
        return {
            "id": str(self.id),
            "stream_id": str(metadata.stream_id) if metadata else None,
            "filename": metadata.filename if metadata else None,
            "mime_type": metadata.mime_type if metadata else None,
            "file_size": metadata.file_size if metadata else None,
            "source_blocks": total,
            "recovered_blocks": recovered,
            "progress": recovered / total if total else 0.0,
            "frames_seen": self.frames_seen,
            "frames_decoded": self.frames_decoded,
            "bad_frames": self.bad_frames,
            "duplicates": self.duplicates,
            "repair_equations": len(self.equations),
            "complete": self.complete,
            "verified": self.verified,
            "last_error": self.last_error,
            "model_id": self.model_id,
            "created_at": self.created_at,
        }


class ReceiverStore:
    def __init__(self, root: Path):
        self.root = root / "receivers"
        self.root.mkdir(parents=True, exist_ok=True)
        self._items: dict[uuid.UUID, FountainReceiver] = {}
        self._lock = threading.Lock()

    def create(self, profile: Profile, model_id: str | None = None) -> FountainReceiver:
        receiver = FountainReceiver(uuid.uuid4(), self.root, profile, model_id)
        with self._lock:
            self._items[receiver.id] = receiver
        return receiver

    def get(self, receiver_id: str) -> FountainReceiver:
        key = uuid.UUID(receiver_id)
        with self._lock:
            try:
                return self._items[key]
            except KeyError as exc:
                raise KeyError(f"unknown receiver {receiver_id}") from exc

    def delete(self, receiver_id: str) -> None:
        receiver = self.get(receiver_id)
        with self._lock:
            self._items.pop(receiver.id, None)
        receiver.part_path.unlink(missing_ok=True)
        receiver.complete_path.unlink(missing_ok=True)
