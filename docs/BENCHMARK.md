# Measurement protocol

## vibvis-regions-v1

1. Decode one local MP4 video stream with FFmpeg. Match coded dimensions, pixel aspect ratio, rotation, average frame rate, decoded frame count and audio presence. Compare duration and each presentation timestamp within 1 ms after normalizing the first timestamp to zero. Audio quality, start offset and lip sync are outside scope.
2. Check content on the background, or the full frame when unmasked. Inspect always uses the full frame. Spatial probes use up to nine anchors plus four suspect samples with a longest side of 640 px. Temporal probes compare the current frame with up to two neighbors on either side at a longest side of 192 px. Static scenes can yield insufficient evidence. Positive mismatch evidence withholds scores. Inconclusive evidence stays visible alongside descriptive measurements.
3. Decode to 8-bit BGR without autorotation. NPZ masks contain a uint8 alpha array in frame, height, width order. Positive alpha or positive PNG grayscale marks the target. MP4 grayscale at least 128 marks the target. An elliptical dilation with radius max(1, round(height × 8 / 720)) defines the outer edge ring. The remaining pixels are background.
4. Average channel absolute errors per frame for MAE. Average frame mean squared errors before computing PSNR in dB. Compute SSIM on luminance with 7 × 7 uniform windows fully contained in each region. For temporal MAE take the absolute first difference of the output-minus-reference residual, with regions derived from the union of adjacent masks. Give valid frames or pairs equal weight.
5. Report the discrete 95th percentile of errors and 5th percentile of quality. Infinite PSNR has a null value and perfect=true. Unavailable values carry null_reason. Thin rings may yield no SSIM. Scores have no commercial pass threshold.

Use a clean reference for restoration. Use the original input for measuring preservation in deliberate edits. The latter gives descriptive target differences only. No frames are rematched or synthesized to improve a score. Frame count is a net change. A dropped frame followed by a duplicate can escape detection.

## Synthetic fixtures

| Cases | Challenge |
| --- | --- |
| W01–W03 | Opaque, translucent and textured backgrounds |
| W04–W06 | Jumping, moving and combined graphic marks |
| W07–W10 | Geometric person and product proxies, two marks and fading |
| R01–R05 | Static carton, grip motion, occlusion, logo close-up and shot change |

Record the seed, manifest, environment and output hashes. Encoders may produce different bytes across builds. Compare only equivalent inputs and assistance levels. Distinguish automatic, mask-guided and manual editing.

## Experimental product-rubric-v1

Use vibvis.product.ProductReview for human ratings from 0 to 5. Weight appearance 25%, logo 15%, geometry 20%, physical contact 15%, temporal consistency 15% and preservation 10%. Declare logo applicability before review. Omit an inapplicable logo and normalize by remaining weight. Identity, functional action or applicable logo defects fail the rubric. Every applicable rating must be at least 4 for a provisional pass. Review delivery specs separately. These thresholds need human calibration.

## vibvis-projection-experimental-v1

This optional command measures the part of the output difference that follows a known synthetic overlay at the original location. It accepts a clean reference A, the paired marked input B, one or more outputs C and a matching mask. Use tight glyph masks, preferably the generated alpha NPZ. The mask rules and coded orientation match regions v1.

- Compare specs and normalized presentation times of both B and C to A. A spec mismatch or positive temporal or spatial mismatch withholds frame measurements. Background checks exclude the mark and its outer ring. Inconclusive alignment sets `alignment_unverified`. The remaining raw values then serve only as diagnostics. Check the output reason even when individual frames have values.
- On each original frame, split the coded image into 16 by 16 pixel tiles anchored at the top left. Use only positive mask pixels. With float64 BGR differences U = B − A and V = C − A, compute the raw tile projection p = dot(V,U) / dot(U,U). Preserve negative and above-one results. Zero energy yields null. Report the RMS of U and the RMS of the unexplained difference V − pU in channel levels.
- Mark tiles with signal RMS below 8 as weak, and fit RMS above 18 as poor. Preserve raw diagnostics. Empty masks, weak tiles and poor fits withhold the frame estimate. When all tiles are usable, take the pixel-count-weighted mean of tile projections. Count each glyph pixel once. Frame indices start at zero and time is in seconds. There is no averaging over time.
- Count pixels outside the mask where at least one absolute channel difference from A reaches 32. Compression, movement, blur and background edits can also trigger this indicator. A local zero can coexist with a relocated mark. Inspect the full frame independently. The diagnostic cannot separate a coincident redraw from a retained signal with the same color direction.
- Tile size and diagnostic cutoffs are experimental. Never interpret projection as a probability, a fraction of successful frames or a calibrated removal score. Verify on separate scenes before using any automatic decisions. No change to existing inspect, compare or HTML results.

Run `uv run --offline pytest -q tests/test_residue.py` to reproduce the controls for clean and marked endpoints, partial and out-of-range signals, weak or missing support, recoloring, relocation, single-frame flashes, blur, re-encoding, short outputs and equal-count time shifts.

## projection-controls-v2

Run `uv run --offline python -m vibvis.validation runs/controls`. The test uses four deterministic 384 × 216 backgrounds at 24 fps. A panning texture, moving circles, a stationary texture and a low-contrast moving pattern exercise different failure modes. The last scene deliberately adds just three channel levels at mark pixels. The known TEST glyph stays at the original position during the level sweep. Reference and marked streams use x264 CRF 16. For each scene, encode the same pre-compression frame sequence at CRF 16 and 30 in two variants.

| Zero-based indices | Native | Stress |
| --- | --- | --- |
| 0–29 | Six observations at each of 0, 0.25, 0.5, 0.75 and 1 in rotating order | Same |
| 30–35 | One fully marked frame at index 33, clean neighbors | Same |
| 36–41 | Clean | Move the glyph down 96 pixels |
| 42–47 | Clean | Recolor the glyph green at its original position |

The variant pair shares its first 36 frames before encoding. Interframe compression may change decoded observations across the pair. Coefficients refer to the uncompressed clean-to-marked difference. Compare against the measured projection from decoded files to include compression error. Moved and recolored frames have no scalar target.

Each scene stores the clips, mask and measurements.json including file hashes and alignment evidence. The summary records each observation and the original sequence index. Only indices 0–29 enter the error calculation. Bias is mean measured minus expected. MAE is mean absolute error, over available level observations only. Always report measured and total together. Missing all observations produces null errors. These are diagnostics even if an alignment issue makes the clip unusable for scoring. The generated fixtures are for local evaluation. Do not infer a removal rate or generalization from this small paired experiment.

## mini-controls-v1

See [Real Mini](MINI.md). Inputs and controls share the native presentation order. Three sampled frames illustrate local damage. They do not enter the regional protocol, estimate removal success or rank services.
