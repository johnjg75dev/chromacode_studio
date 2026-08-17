from __future__ import annotations

import hashlib
import math
import random
import uuid
from pathlib import Path

import pytest
import cv2
import numpy as np

from app.codec.bits import bytes_to_symbols, symbols_to_bytes
from app.codec.constants import DATA_CELLS, ECC_DATA_BYTES, RAW_BYTES
from app.codec.ecc import decode as ecc_decode, encode as ecc_encode
from app.codec.fountain import FountainMetadata, make_droplet, packet_overhead
from app.codec.frame import decode_grid, encode_frame
from app.codec.layout import GridLayout
from app.codec.render import render_png
from app.codec.vision import decode_image
from app.schemas import Profile
from app.services.receiver import FountainReceiver


def metadata_for(data: bytes, profile: Profile) -> tuple[FountainMetadata, callable]:
    block_size = ECC_DATA_BYTES[profile.version][profile.ecc] - packet_overhead("payload.bin", "application/octet-stream")
    k = max(1, math.ceil(len(data) / block_size))
    metadata = FountainMetadata(
        uuid.uuid4(), "payload.bin", "application/octet-stream", len(data),
        hashlib.sha256(data).digest(), block_size, k,
    )
    return metadata, lambda index: data[index * block_size : (index + 1) * block_size]


def test_normative_layout_capacities():
    for version in range(1, 5):
        layout = GridLayout(version)
        assert len(layout.data_positions) == DATA_CELLS[version]
        assert DATA_CELLS[version] * 3 // 8 == RAW_BYTES[version]


@pytest.mark.parametrize("version", [1, 2, 3, 4])
@pytest.mark.parametrize("level", ["L", "M", "Q", "H"])
def test_rs_and_bit_packing_round_trip(version: int, level: str):
    rng = random.Random(version * 10 + ord(level))
    data = bytes(rng.randrange(256) for _ in range(ECC_DATA_BYTES[version][level]))
    encoded = bytearray(ecc_encode(data, version, level))
    # Stay conservatively inside every block's correction budget.
    for position in rng.sample(range(len(encoded)), min(3, len(encoded))):
        encoded[position] ^= rng.randrange(1, 256)
    symbols = bytes_to_symbols(bytes(encoded), version)
    codewords = symbols_to_bytes(symbols, version)
    recovered, corrected = ecc_decode(codewords, version, level)
    assert recovered == data
    assert corrected >= 1


def test_grid_and_clean_camera_decode():
    profile = Profile(version=1, ecc="M", cell_px=12, quiet_zone=2)
    data = b"camera decode integration" * 20
    metadata, read = metadata_for(data, profile)
    encoded = encode_frame(metadata, 8, profile, read)
    values = [[cell.value for cell in row] for row in encoded.grid]
    direct = decode_grid(values, profile)
    assert direct.droplet.metadata.stream_id == metadata.stream_id
    png = render_png(encoded.grid, profile.palette, profile.cell_px, profile.quiet_zone, profile.shape)
    vision = decode_image(png, profile)
    assert vision.frame.droplet.droplet_id == 8
    assert vision.frame.droplet.data == encoded.droplet.data


def test_spatial_decoder_extracts_edge_padded_neighborhoods():
    profile = Profile(version=1, ecc="M", cell_px=12, quiet_zone=2)
    data = b"spatial receptive neighborhood" * 10
    metadata, read = metadata_for(data, profile)
    encoded = encode_frame(metadata, 3, profile, read)
    png = render_png(encoded.grid, profile.palette, profile.cell_px, profile.quiet_zone, profile.shape)
    references = np.array([[int(color[i : i + 2], 16) for i in (1, 3, 5)] for color in profile.palette])

    class SpatialNearest:
        config = {"spatial_radius": 2}

        @staticmethod
        def predict(features):
            assert features.shape[1] == 5 * 5 * 9
            patches = features.reshape(-1, 5, 5, 9)
            corrected_center = patches[:, 2, 2, 3:6] * 255.0
            distances = np.linalg.norm(corrected_center[:, None, :] - references[None, :, :], axis=2)
            labels = distances.argmin(axis=1)
            return labels, np.ones(len(labels), dtype=np.float32)

    decoded = decode_image(png, profile, SpatialNearest())  # type: ignore[arg-type]
    assert decoded.frame.droplet.droplet_id == 3
    assert decoded.frame.droplet.data == encoded.droplet.data


def test_perspective_jpeg_camera_decode():
    profile = Profile(version=1, ecc="H", cell_px=16, quiet_zone=2)
    data = b"perspective camera frame" * 8
    metadata, read = metadata_for(data, profile)
    encoded = encode_frame(metadata, 5, profile, read)
    png = render_png(encoded.grid, profile.palette, profile.cell_px, profile.quiet_zone, profile.shape)
    clean = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
    height, width = clean.shape[:2]
    source = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    destination = np.float32([[80, 70], [width + 120, 25], [width + 180, height + 95], [35, height + 130]])
    transform = cv2.getPerspectiveTransform(source, destination)
    camera = cv2.warpPerspective(clean, transform, (width + 220, height + 180), borderValue=(180, 180, 180))
    ok, jpeg = cv2.imencode(".jpg", camera, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert ok
    decoded = decode_image(jpeg.tobytes(), profile)
    assert decoded.frame.droplet.droplet_id == 5
    assert decoded.frame.droplet.data == encoded.droplet.data
    assert "finder homography" in decoded.geometry


def test_fountain_receiver_starts_midstream_and_tolerates_loss(tmp_path: Path):
    data = bytes((index * 17) % 256 for index in range(12_000))
    profile = Profile()
    metadata, read = metadata_for(data, profile)
    receiver = FountainReceiver(uuid.uuid4(), tmp_path, profile, None)
    rng = random.Random(42)
    start = metadata.source_blocks // 2 + 7
    max_frames = metadata.source_blocks * 8
    for frame_id in range(start, start + max_frames):
        if rng.random() < 0.22:
            continue
        receiver.add(make_droplet(metadata, frame_id, read))
        if receiver.complete:
            break
    assert receiver.complete
    assert receiver.verified
    assert receiver.complete_path.read_bytes() == data
