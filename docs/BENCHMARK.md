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
