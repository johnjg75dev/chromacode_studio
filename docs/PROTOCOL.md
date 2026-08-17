# CHROMACODE Studio Pro wire protocol

This implementation uses the supplied **CHROMACODE v1.0 (March 2026)** symbol anatomy and capacity table. This document specifies the additional stream envelope needed for unbounded, start-anywhere file transfer.

## 1. Optical symbol

- Eight sRGB colors, palette indices `0..7`, encode exactly 3 bits per cell.
- Byte bits are emitted **least-significant bit first**, then sliced into 3-bit symbols.
- Grids: V1 `32×32`, V2 `48×48`, V3 `64×64`, V4 `96×96`.
- Normative payload-cell counts: `744`, `1960`, `3672`, `8520`.
- Three 7×7 red/black/white/blue finders occupy TL, TR and BL.
- The BR 7×7 patch carries all eight calibration colors.
- Row 7 and column 7 carry Black/Paper timing cells between finder zones.
- Six format cells contain duplicate `(version, ECC, mask)` values.
- A mandatory quiet zone is at least two Paper White cells.

The capacity table leaves some physically free cells unused in larger versions. They are deterministic visual padding and are not part of the byte stream. This preserves the supplied table exactly.

## 2. Masking

Only payload cells are masked.

| ID | condition | XOR |
|---|---|---|
| M0 | `(row + col) % 2 == 0` | `111` |
| M1 | `col % 3 == 0` | `101` |
| M2 | `(row * col) % 7 < 4` | `011` |
| M3 | `(row + col * 3) % 5 < 3` | `110` |

AUTO evaluates all four and chooses the minimum chi-square deviation from an even 8-color distribution.

## 3. Reed–Solomon layer

- Field: GF(256)
- Primitive polynomial: `0x11D`
- Generator: 2; first consecutive root: 0
- Codewords are no longer than 255 bytes.
- A frame is split into balanced blocks. The exact total parity is the difference between the supplied raw and post-ECC capacities.
- Blocks are column-major interleaved before bit packing, dispersing cell bursts across RS blocks.

## 4. Fountain packet

Every corrected frame independently contains all metadata needed by a receiver that joins late. Multi-byte integers are network byte order.

| Field | bytes |
|---|---:|
| Magic `CCF1` | 4 |
| Flags (`bit0 = text`) | 1 |
| Stream UUID | 16 |
| Droplet ID | 8 |
| Original file size | 8 |
| Source block size | 2 |
| Source block count K | 8 |
| Filename byte length | 2 |
| MIME byte length | 2 |
| Original SHA-256 | 32 |
| UTF-8 filename | 0–80 |
| UTF-8 MIME type | 0–48 |
| Fountain droplet | block size |
| Packet CRC-32 | 4 |
| Zero padding | to post-ECC capacity |

The 64-bit size, K and droplet fields avoid an application-level file-size or stream-duration ceiling. Storage and transport infrastructure may impose practical limits.

## 5. Infinite systematic-LT schedule

For K source blocks, one epoch has:

```
K systematic droplets + ceil(0.25 × K) LT repair droplets
```

Systematic order is an affine permutation `(a×position+b) mod K`, where `a` and `b` are derived from `(stream UUID, epoch)` and `gcd(a,K)=1`. Each epoch therefore contains every source block exactly once, in a new order.

Repair droplets deterministically select degree 2–32 and XOR unique source neighbors. The receiver runs belief-propagation peeling: known blocks reduce pending equations; each degree-1 equation reveals another block.

The schedule has no terminal frame. Starting at any arbitrary droplet ID is safe. Even if repair equations do not fill every loss immediately, the next systematic epoch guarantees another copy of every block. On completion, the receiver truncates zero padding and verifies the repeated SHA-256 before enabling download.

## 6. Camera decoder

1. Segment Signal Red candidates in HSV.
2. Select three comparable-area square rings forming a right triangle.
3. Fit a homography from all 12 outer finder corners; try both axis orientations.
4. Sample the 49 known calibration cells.
5. Fit independent affine corrections `R'=aR+b`, `G'=aG+b`, `B'=aB+b`.
6. Classify cell colors deterministically, or run the optional trained Deep MLP, Residual FFN, MHA Transformer or MLA Transformer on data cells. A model declares spatial radius `r=0..5`; the decoder edge-pads the calibrated feature grid and supplies a `(2r+1)×(2r+1)` neighborhood centered on every target. Each cell contributes raw RGB, calibrated RGB and chromaticity (9 features), giving input dimension `(2r+1)²×9`. Attention families use one 9-feature token per neighboring cell; MLA compresses shared keys/values through a configurable latent before head expansion.
7. Read format, de-mask, unpack LSB-first triples, deinterleave and RS-correct.
8. Validate fountain packet magic and CRC, then add its equation to the receiver.

The decoder also accepts exact PNG exports and caller-supplied manual corners. The receiver profile explicitly selects either deterministic classification or a saved palette-compatible neural model; selection is never implicit.

## 7. Spatial model training physics

Synthetic training examples are derived from complete valid CHROMACODE grids, not isolated colors. The full grid and quiet zone are rasterized to a 2D RGB screen image; a Gaussian point-spread function is convolved over that entire image so finder patterns, timing tracks, calibration cells and adjacent payload cells can physically bleed into one another. Global and gradient illumination, gamma, white balance, RGB quantization and sensor noise are applied before cell averaging. The calibration patch is then sampled to fit the same affine correction used by the camera decoder. Only after those whole-image operations does the trainer edge-pad the cell-feature grid and extract `(2r+1)×(2r+1)` neighborhoods at `layout.data_positions`. The displayed masked color at the center coordinate is the label.

## 8. Comparative classifier evaluation

The evaluation service generates identical seeded samples for every selected classifier across 32 optical conditions: reference, sensor noise, exposure, white balance, gamma, blur/cell bleed, calibration residual, RGB quantization and compound degradation. It reports per-condition and aggregate accuracy, balanced accuracy, macro precision/recall/F1, top-2 accuracy, confidence margin, ECE, log loss, Brier score, latency, throughput, 8×8 confusion matrices, confidence bins and per-color error counts. Pairwise condition deltas are computed from the exact same samples, making model rankings directly comparable.
