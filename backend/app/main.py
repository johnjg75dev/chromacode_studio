from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .codec.constants import DATA_CELLS, ECC_DATA_BYTES, GRID_SIZES, PALETTE, RAW_BYTES, SHAPES
from .codec.frame import encode_frame
from .codec.render import render_png, render_svg
from .codec.vision import VisionDecodeError, decode_image
from .schemas import EvaluationConfig, Profile, ReceiverCreate, TrainConfig
from .services.evaluations import EvaluationManager
from .services.models import ARCHITECTURE_LABELS, ModelManager
from .services.receiver import ReceiverStore
from .services.store import StreamStore

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("CHROMACODE_DATA_DIR", str(BASE_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

streams = StreamStore(DATA_DIR)
receivers = ReceiverStore(DATA_DIR)
models = ModelManager(DATA_DIR)
evaluations = EvaluationManager(models)

app = FastAPI(
    title="CHROMACODE Studio Pro API",
    version="1.0.0",
    description="CHROMACODE v1 encoder, camera decoder and systematic-LT fountain streaming API",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CHROMACODE_CORS", "http://localhost:5173").split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_stream_or_404(stream_id: str):
    try:
        return streams.get(stream_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(404, str(exc)) from exc


def get_receiver_or_404(receiver_id: str):
    try:
        return receivers.get(receiver_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "service": "chromacode", "version": "1.0.0"}


@app.get("/api/spec")
def spec() -> dict:
    return {
        "name": "CHROMACODE",
        "version": "1.0",
        "bits_per_cell": 3,
        "palette": PALETTE,
        "shapes": SHAPES,
        "versions": [
            {
                "version": version,
                "grid": GRID_SIZES[version],
                "data_cells": DATA_CELLS[version],
                "raw_bytes": RAW_BYTES[version],
                "ecc_data_bytes": ECC_DATA_BYTES[version],
            }
            for version in range(1, 5)
        ],
        "fountain": {
            "type": "systematic LT",
            "repair_ratio": 0.25,
            "start_anywhere": True,
            "infinite": True,
        },
        "ai": {
            "architectures": ARCHITECTURE_LABELS,
            "activations": ["relu", "gelu", "silu"],
            "configurable": [
                "depth", "width", "ffn_ratio", "attention_heads", "latent_dim",
                "spatial_radius", "psf_sigma", "batch_size", "learning_rate", "weight_decay", "gradient_clip",
            ],
        },
    }


@app.get("/api/streams")
def list_streams() -> list[dict]:
    return streams.list()


@app.post("/api/streams", status_code=201)
def create_stream(
    source: UploadFile = File(...),
    profile: str = Form("{}"),
    is_text: bool = Form(False),
) -> dict:
    try:
        parsed_profile = Profile.model_validate_json(profile)
        session = streams.create(
            source.file,
            source.filename or ("message.txt" if is_text else "payload.bin"),
            source.content_type,
            parsed_profile,
            is_text=is_text,
        )
        return session.public()
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/streams/{stream_id}")
def stream_info(stream_id: str) -> dict:
    return get_stream_or_404(stream_id).public()


@app.delete("/api/streams/{stream_id}", status_code=204)
def delete_stream(stream_id: str) -> Response:
    try:
        streams.delete(stream_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(status_code=204)


def make_encoded(stream_id: str, frame_id: int):
    session = get_stream_or_404(stream_id)
    frame = encode_frame(session.fountain_metadata, frame_id, session.profile, session.read_block)
    return session, frame


@app.get("/api/streams/{stream_id}/frames/{frame_id}.png")
def frame_png(
    stream_id: str,
    frame_id: int,
    cell_px: int | None = Query(None, ge=3, le=60),
    quiet_zone: int | None = Query(None, ge=2, le=12),
) -> Response:
    session, frame = make_encoded(stream_id, frame_id)
    profile = session.profile
    payload = render_png(
        frame.grid,
        profile.palette,
        cell_px or profile.cell_px,
        quiet_zone or profile.quiet_zone,
        profile.shape,
    )
    return Response(
        payload,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Chromacode-Frame": str(frame_id),
            "X-Chromacode-Mask": str(frame.mask_id),
            "X-Chromacode-Degree": str(len(frame.droplet.indices)),
        },
    )


@app.get("/api/streams/{stream_id}/frames/{frame_id}.svg")
def frame_svg(stream_id: str, frame_id: int) -> Response:
    session, frame = make_encoded(stream_id, frame_id)
    profile = session.profile
    svg = render_svg(frame.grid, profile.palette, profile.cell_px, profile.quiet_zone, profile.shape)
    return Response(svg, media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="chromacode-{frame_id}.svg"'})


@app.post("/api/decode/frame")
def decode_single_frame(
    image: UploadFile = File(...),
    profile: str = Form("{}"),
    model_id: str | None = Form(None),
    corners: str | None = Form(None),
) -> dict:
    try:
        parsed = Profile.model_validate_json(profile)
        model = models.get(model_id, parsed.palette)
        parsed_corners = json.loads(corners) if corners else None
        result = decode_image(image.file.read(), parsed, model, parsed_corners)
        return result.public()
    except (VisionDecodeError, ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/receivers", status_code=201)
def create_receiver(config: ReceiverCreate) -> dict:
    try:
        if config.model_id:
            models.get(config.model_id, config.profile.palette)
        receiver = receivers.create(config.profile, config.model_id)
        return receiver.status()
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/receivers/{receiver_id}")
def receiver_status(receiver_id: str) -> dict:
    return get_receiver_or_404(receiver_id).status()


@app.delete("/api/receivers/{receiver_id}", status_code=204)
def delete_receiver(receiver_id: str) -> Response:
    try:
        receivers.delete(receiver_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(status_code=204)


@app.post("/api/receivers/{receiver_id}/frames")
def receiver_frame(receiver_id: str, image: UploadFile = File(...), corners: str | None = Form(None)) -> dict:
    receiver = get_receiver_or_404(receiver_id)
    try:
        model = models.get(receiver.model_id, receiver.profile.palette)
        parsed_corners = json.loads(corners) if corners else None
        decoded = decode_image(image.file.read(), receiver.profile, model, parsed_corners)
        state = receiver.add(decoded.frame.droplet)
        return {"decode": decoded.public(), "receiver": state}
    except Exception as exc:
        receiver.note_bad_frame(str(exc))
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/receivers/{receiver_id}/download")
def receiver_download(receiver_id: str):
    receiver = get_receiver_or_404(receiver_id)
    if not receiver.complete or receiver.metadata is None or not receiver.complete_path.exists():
        raise HTTPException(409, "reception is not complete")
    return FileResponse(
        receiver.complete_path,
        media_type=receiver.metadata.mime_type,
        filename=receiver.metadata.filename,
    )


@app.get("/api/models")
def list_models() -> list[dict]:
    return models.list()


@app.post("/api/models/train", status_code=202)
def train_model(config: TrainConfig) -> dict:
    return models.start(config)


@app.get("/api/models/jobs/{job_id}")
def train_status(job_id: str) -> dict:
    try:
        return models.get_job(job_id)
    except KeyError as exc:
        raise HTTPException(404, "unknown training job") from exc


@app.delete("/api/models/{model_id}", status_code=204)
def delete_model(model_id: str) -> Response:
    try:
        models.delete(model_id)
    except KeyError as exc:
        raise HTTPException(404, "unknown model") from exc
    return Response(status_code=204)


@app.post("/api/evaluations", status_code=202)
def start_evaluation(config: EvaluationConfig) -> dict:
    try:
        return evaluations.start(config)
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/evaluations/{job_id}")
def evaluation_status(job_id: str) -> dict:
    try:
        return evaluations.get(job_id)
    except KeyError as exc:
        raise HTTPException(404, "unknown evaluation job") from exc


@app.get("/api/evaluations/{job_id}/download")
def evaluation_download(job_id: str) -> Response:
    try:
        status = evaluations.get(job_id)
    except KeyError as exc:
        raise HTTPException(404, "unknown evaluation job") from exc
    if status["state"] != "complete":
        raise HTTPException(409, "evaluation is not complete")
    return Response(
        json.dumps(status["result"], indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="chromacode-evaluation-{job_id[:8]}.json"'},
    )


@app.websocket("/ws/transmit/{stream_id}")
async def transmit_socket(websocket: WebSocket, stream_id: str):
    try:
        session = streams.get(stream_id)
    except Exception:
        await websocket.close(code=4404)
        return
    try:
        fps = max(1.0, min(30.0, float(websocket.query_params.get("fps", "5"))))
        frame_id = max(0, int(websocket.query_params.get("start", "0")))
    except ValueError:
        await websocket.close(code=4400)
        return
    await websocket.accept()
    await websocket.send_json({"type": "ready", "stream": session.public(), "fps": fps, "start": frame_id})
    try:
        while True:
            started = asyncio.get_running_loop().time()
            encoded = await asyncio.to_thread(
                encode_frame, session.fountain_metadata, frame_id, session.profile, session.read_block
            )
            png = await asyncio.to_thread(
                render_png, encoded.grid, session.profile.palette, session.profile.cell_px,
                session.profile.quiet_zone, session.profile.shape,
            )
            await websocket.send_json({
                "type": "frame", "frame_id": frame_id, "degree": len(encoded.droplet.indices),
                "mask": encoded.mask_id, "bytes": len(png),
            })
            await websocket.send_bytes(png)
            frame_id += 1
            elapsed = asyncio.get_running_loop().time() - started
            await asyncio.sleep(max(0, 1.0 / fps - elapsed))
    except (WebSocketDisconnect, RuntimeError):
        return


@app.websocket("/ws/receive/{receiver_id}")
async def receive_socket(websocket: WebSocket, receiver_id: str):
    try:
        receiver = receivers.get(receiver_id)
        model = models.get(receiver.model_id, receiver.profile.palette)
    except Exception:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    await websocket.send_json({"type": "ready", "receiver": receiver.status()})
    try:
        while True:
            image_bytes = await websocket.receive_bytes()
            try:
                decoded = await asyncio.to_thread(decode_image, image_bytes, receiver.profile, model, None)
                state = receiver.add(decoded.frame.droplet)
                await websocket.send_json({"type": "decoded", "decode": decoded.public(), "receiver": state})
            except Exception as exc:
                receiver.note_bad_frame(str(exc))
                await websocket.send_json({"type": "error", "message": str(exc), "receiver": receiver.status()})
    except WebSocketDisconnect:
        return


@app.websocket("/ws/models/jobs/{job_id}")
async def model_job_socket(websocket: WebSocket, job_id: str):
    await websocket.accept()
    try:
        last_epoch = -1
        while True:
            try:
                status = models.get_job(job_id)
            except KeyError:
                await websocket.send_json({"type": "error", "message": "unknown training job"})
                return
            if status["epoch"] != last_epoch or status["state"] in ("complete", "failed"):
                await websocket.send_json(status)
                last_epoch = status["epoch"]
            if status["state"] in ("complete", "failed"):
                return
            await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        return


@app.websocket("/ws/evaluations/{job_id}")
async def evaluation_socket(websocket: WebSocket, job_id: str):
    await websocket.accept()
    try:
        last_step = -1
        while True:
            try:
                status = evaluations.get(job_id)
            except KeyError:
                await websocket.send_json({"type": "error", "message": "unknown evaluation job"})
                return
            if status["completed_steps"] != last_step or status["state"] in ("complete", "failed"):
                await websocket.send_json(status)
                last_step = status["completed_steps"]
            if status["state"] in ("complete", "failed"):
                return
            await asyncio.sleep(0.15)
    except WebSocketDisconnect:
        return


# A production frontend build can be served by the same process. During Vite
# development this directory does not exist and the API remains standalone.
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
