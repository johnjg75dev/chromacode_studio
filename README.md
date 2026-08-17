# CHROMACODE Studio Pro

A finished full-stack implementation of the supplied CHROMACODE v1.0 specification: Python/FastAPI REST + WebSocket backend, React/Vite/TypeScript frontend, optical camera decoder, exact Reed–Solomon protection, infinite start-anywhere fountain transfer, and an optional trainable neural color classifier.

![Status](https://img.shields.io/badge/spec-CHROMACODE%20v1.0-18d8ef) ![Tests](https://img.shields.io/badge/tests-28%20passing-35e991)

## What is implemented

- **Exact v1 visual anatomy:** 3 finders, calibration patch, timing strips, duplicated format cells, 2+ cell quiet zone, all 4 versions and all 4 ECC levels.
- **Normative capacities:** 744/1,960/3,672/8,520 data cells and the raw/post-ECC byte capacities from the supplied spec.
- **Real RS error correction:** GF(256), primitive polynomial `0x11D`, balanced ≤255-byte blocks, column-major interleaving.
- **Binary-safe unlimited source workflow:** FastAPI streams multipart uploads to disk in 1 MiB chunks and computes SHA-256. There is no application-configured body or file-size cap.
- **Infinite systematic-LT fountain stream:** every frame repeats self-contained metadata; receivers can join at any point, tolerate dropped/duplicate frames, peel LT repair equations, and eventually receive every systematic block.
- **Adjustable live transmission:** WebSocket PNG stream at 1–30 FPS (5 FPS default), arbitrary starting droplet, fullscreen mode, frame PNG/SVG export.
- **Real camera decode:** OpenCV finder segmentation, 12-point perspective homography, timing-aligned sampling, 49-cell affine color calibration, custom-shape foreground recovery, mask removal, RS decode, packet CRC, fountain accumulation, and SHA-256 verified download.
- **REST and WebSocket receivers:** live browser camera scanning plus batch image import. Fountain state tracks progress, duplicates, rejected frames and pending equations.
- **Full profile customization:** V1–V4, L/M/Q/H ECC, auto/manual mask, eight editable colors, cell size, quiet zone and solid/circle/diamond/triangle/cross/ring/gradient/stripe renderers.
- **Optional trainable AI:** four real NumPy architectures—Deep MLP, Residual FFN, MHA Transformer and low-rank MLA Transformer—with configurable spatial receptive radius `0..5` (`1×1` through `11×11` cells). Users also control depth, width, FFN ratio, attention heads, MLA KV latent width, activation, batch size, learning rate, weight decay and gradient clipping.
- **Whole-screen physical training simulation:** training renders complete valid symbols with finders, timing tracks, calibration patch, data and quiet zone; then applies a 2D Gaussian PSF, illumination gradients, gamma, white balance, quantization, sensor noise and calibration residual to the entire image before extracting labeled spatial neighborhoods. Cells are never synthesized as isolated independent pixels.
- **Condition-aware visual evaluation lab:** compare any set of models against the deterministic baseline across 32 seeded optical conditions. Every report displays each model's radius, context dimensions and flattened input size. The report includes a robustness leaderboard, condition heatmap, degradation curves, pairwise win/loss matrix, per-condition 8×8 confusion matrices, per-color precision/recall/F1, confidence calibration, ECE, Brier score, top-2 accuracy, margin, latency and downloadable raw JSON.
- **Explicit decoder selection:** the Camera Receive toolbar contains a visible decoder dropdown for deterministic decoding or any saved model. Evaluation results can activate a winning model directly.
- **Persistence:** source streams and model artifacts survive API restarts. Completed receiver files are served only after SHA-256 verification.
- **Production packaging:** multi-stage Docker image serves the built SPA and API from one process.

## Quick start (development)

Requirements: Python 3.11+, Node.js 20+.

```bash
cd chromacode-studio
./run-dev.sh
```

Or run the two services manually:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000

# another shell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Camera access works on `localhost`; non-local deployments must use HTTPS because browsers require a secure context for `getUserMedia`.

### Docker

```bash
docker compose up --build
```

Open <http://localhost:8000>. Uploaded streams/models live in the `chromacode-data` volume.

## Workflow

1. **Studio:** enter a message or choose a file, customize a wire/render profile, then create the stream.
2. Run **Full Self-Test** to round-trip frame 0 through the complete image decoder.
3. **Transmit:** choose FPS/start frame, start the infinite WebSocket loop, and optionally enter fullscreen.
4. On another device, **Camera Receive:** start scanning at any moment. The first valid frame identifies the stream; progress increases as systematic and repair droplets arrive.
5. Download becomes available only after all blocks are recovered and SHA-256 matches.
6. Optionally use **AI Trainer** to select and configure a palette-specific MLP, residual FFN, MHA Transformer or MLA Transformer. This is never required for baseline operation.
7. Open **Model Evaluation** to select multiple models plus the deterministic baseline, configure the stress envelope, and run the 32-condition comparative benchmark.
8. Choose the decoder explicitly from the **Camera Receive** toolbar, or activate a model directly from its evaluation microscope view.

## Neural architecture controls

| Architecture | Data path | Architecture-specific controls |
|---|---|---|
| Deep MLP | `9 × (2r+1)²` flattened spatial features → repeated dense layers → 8 colors | Radius, depth, width, activation |
| Residual FFN | Spatial input projection → residual expanded FFN blocks → 8 colors | Radius, depth, width, FFN ratio, activation |
| MHA Transformer | One 9-feature token per neighboring cell → multi-head self-attention + FFN → target-center classifier | Radius, depth, width, FFN ratio, MHA heads, activation |
| MLA Transformer | Spatial cell tokens → low-rank shared K/V latent → attention heads + FFN → target-center classifier | Radius, depth, width, FFN ratio, MLA heads, KV latent dimension, activation |

All families also expose epochs, samples per color, batch size, Adam learning rate, weight decay, gradient clipping, maximum PSF sigma, sensor noise, brightness, and color-cast augmentation. Radius `0` is a `1×1` target; radius `1` is `3×3`; radius `2` is `5×5`; and radius `5` is `11×11` (`1,089` flattened features). Parameter counts are estimated live before training and stored exactly with each saved model. Parameter counts are estimated live before training and stored exactly with each saved model.

## Evaluation condition matrix

Every selected classifier receives the same seeded samples. The 32-condition matrix contains a clean reference plus sensor-noise levels, under/overexposure, warm/cool white-balance cast, low/high gamma, neighboring-cell bleed, calibration-fit residual, RGB quantization, and mild/medium/severe compound degradation. Stress maxima and samples per class are configurable.

For every classifier × condition pair, the backend returns accuracy, balanced accuracy, macro precision/recall/F1, top-2 accuracy, confidence, prediction margin, expected calibration error, log loss, Brier score, latency, throughput, a full 8×8 confusion matrix, ten confidence-calibration bins, and per-color support/correct/FP/FN/precision/recall/F1. Pairwise deltas identify exactly where one model wins or loses against another.

## API overview

Interactive OpenAPI docs are available at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/spec` | Normative versions/capacities |
| `POST` | `/api/streams` | Streaming multipart source upload + profile |
| `GET` | `/api/streams/{id}/frames/{n}.png` | Generate any fountain frame |
| `GET` | `/api/streams/{id}/frames/{n}.svg` | Archival solid-cell SVG |
| `WS` | `/ws/transmit/{id}?fps=5&start=0` | Infinite PNG frame stream |
| `POST` | `/api/decode/frame` | Decode one camera/image frame |
| `POST` | `/api/receivers` | Create a fountain accumulator |
| `POST` | `/api/receivers/{id}/frames` | Decode and accumulate one image |
| `WS` | `/ws/receive/{id}` | Send camera JPEGs and receive live progress |
| `GET` | `/api/receivers/{id}/download` | Download verified reconstructed file |
| `POST` | `/api/models/train` | Start neural classifier training |
| `WS` | `/ws/models/jobs/{id}` | Stream epoch metrics |
| `POST` | `/api/evaluations` | Start a 32-condition comparative benchmark |
| `WS` | `/ws/evaluations/{id}` | Stream benchmark progress and final report |
| `GET` | `/api/evaluations/{id}/download` | Download every metric as JSON |

Example stream creation:

```bash
PROFILE='{"version":4,"ecc":"M","mask":-1,"palette":["#0D0D0D","#F0F0F0","#E8281E","#1EC022","#1E3DE8","#F0D010","#0CD8E0","#D81CD0"],"cell_px":6,"quiet_zone":2,"shape":"solid"}'
curl -F source=@large-file.bin -F profile="$PROFILE" \
  http://localhost:8000/api/streams
```

## Test and build

```bash
cd backend
../.venv/bin/pytest             # codec, RS, vision and lossy fountain tests

cd ../frontend
npm run typecheck
npm run build
```

The test suite includes all 16 version/ECC RS combinations, exact capacity assertions, clean and perspective/JPEG camera decoding, edge-padded `5×5` spatial inference, physically rendered full-grid training data, dynamic input-matrix sizing, start-midstream recovery with 22% randomized frame loss, train/save/reload coverage for all four neural architectures, and structural validation of the complete 32-condition evaluation report.

## Design notes

- “Any size” means no application-level cap and 64-bit protocol dimensions. Available disk, browser/proxy upload limits, and filesystem limits still apply.
- Standard wire capacity remains 3 bits/cell. Non-solid shapes are visual customizations, not extra unadvertised bits, so customized frames preserve the v1 payload math.
- Custom palettes are decodable when transmitter and receiver share the same profile. The fixed calibration patch still maps all eight indices per capture.
- The AI model is intentionally optional and palette-bound. Structural cells always use deterministic classification so a poor model cannot break finder/format interpretation.
- Full protocol details are in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Project layout

```text
backend/app/
  codec/       layout, masks, RS, fountain, renderer, vision
  services/    stream persistence, receiver peeling, model training
  main.py      FastAPI REST/WebSocket application
frontend/src/
  App.tsx      Studio, transmitter, camera receiver, AI trainer
  api.ts       typed API helpers
  styles.css   responsive self-contained UI
```
