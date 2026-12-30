# Vibvis

[简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Compare your videos](#compare-your-videos) · [Vibvis Lab ↗](https://vibvis.ai/lab/watermark-removal)

**What changed outside the edit?** Compare a reference video with one or more edits. Vibvis checks frame counts and alignment, then shows changes in the target, its edges and the background. Runs locally on CPU and writes an interactive HTML report and JSON.

![Vibvis Real Mini. A marked street scene and the OpenCV repair, with enlarged crops of the clean reference, input and result.](docs/images/real-mini.webp)

**Look at the building behind the lettering.** OpenCV Telea fills the marked area, but some horizontal lines disappear. At 2.5 seconds the mean color error inside the letters falls from **108.90 to 22.66**. [Check the background](#what-changed-in-the-background) in the same frame.

This example uses a known mask. For a separate comparison of **8 watermark removal models on 15 clips**, [watch the videos in Vibvis Lab ↗](https://vibvis.ai/lab/watermark-removal).

## Quick start

Use Python 3.11, [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9.21 or newer, and [FFmpeg](https://ffmpeg.org/download.html) 6+ with libx264 and ffprobe on your PATH. The first sync may download dependencies. The demo generates its own 5-second clip with a moving TEST overlay. No footage, API key or GPU required.

~~~sh
git clone https://github.com/vibvis-ai/vibvis.git
cd vibvis
uv sync --locked
uv run --offline vibvis dataset runs/sample --cases W05
uv run --offline vibvis compare runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 --mask runs/sample/W05/alpha.npz --report runs/sample.html --include-video
~~~

Open **`runs/sample.html`** in your browser. Press **Play** to compare both clips, then select **Frame 61**. The difference image amplifies pixel changes by 4×. Use fresh output paths when repeating the demo.

![CLI report for the synthetic W05 clip. The frame count matches and the difference view highlights the moving TEST letters.](docs/images/offline-report.webp)

The TEST letters are still visible even though background SSIM is **0.9999**. Background similarity measures how much of the surrounding scene was preserved. Check the target separately to see whether the edit worked.

## Compare your videos

~~~sh
uv run --offline vibvis inspect original.mp4 edit.mp4
uv run --offline vibvis compare original.mp4 edit-a.mp4 edit-b.mp4 --report runs/comparison.html
uv run --offline vibvis compare clean.mp4 restored.mp4 --mask target.png --report runs/regions.html
~~~

| Question | What to check |
| --- | --- |
| Did the timing change? | Check `frame_delta`, duration and timestamps. A delta of −2 means two fewer frames in total. It cannot locate a drop or rule out duplicates. |
| Are scores missing? | Check alignment and the reported reason. A thin region may have no valid SSIM windows. |
| Did the edit affect the background? | Use a mask to separate the target, its edge and the background. Review the frame previews alongside the regional metrics. |
| Was a product replaced correctly? | Inspect the result against the intended product. An unchanged source can score highly against itself. |

`inspect` checks the timeline and stream specifications. `compare` measures the full frame unless you supply a grayscale PNG, black-and-white MP4 or generated `alpha.npz` in the reference's coded orientation. Commands print JSON to stdout. Exit 0 means analysis completed, including reported mismatches. Usage and processing errors return 2.

**Before sharing a report**, check file names and preview images. `--include-video` embeds the full files, including audio and metadata, up to 50 MiB total. Playback depends on browser codecs. Use authorized media and keep clean evaluation references separate from editor inputs.

## What changed in the background?

![Real Mini reference and background difference heatmap. Yellow boxes mark the inspected tile. The two crops compare the road surface and cars.](docs/images/background.webp)

At the same 2.5-second mark, background SSIM drops from **0.9876 to 0.9825** after the repair. Brighter pixels indicate a larger difference from the clean frame. Gray marks the excluded area. The yellow box identifies the background tile with the lowest SSIM, **0.9699**. Encoding can also cause differences.

This is one frame from [Real Mini S04-W05](docs/MINI.md#readme-images). The source videos and standalone showcase are excluded from this repository. If you already have the authorized dataset, follow the [Real Mini guide](docs/MINI.md) to run the mask-guided OpenCV baseline.

## Synthetic cases

~~~sh
uv run --offline vibvis dataset runs/marks --cases W01 W02 W05 W10 --seed 42
uv run --offline vibvis dataset runs/cartons --cases R01 R02 R03 R04 R05
~~~

Each new directory has a manifest with hashes, generation settings and media roles. W01–W10 pair a clean reference and marked input. R01–R05 generate a source, mask and product reference views for manual review. Use one family per command. The synthetic cases default to local evaluation only.

## Measure a known synthetic mark

After generating the W05 example, run the experimental diagnostic with the clean reference first, the marked input second and one or more outputs last.

~~~sh
uv run --offline vibvis residue runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 runs/sample/W05/input.mp4 runs/sample/W05/reference.mp4 --mask runs/sample/W05/alpha.npz
~~~

The two controls retain the original mark and restore the clean frame respectively. Expect raw projections near 1 and 0 on measurable pixels. Check the alignment and reason fields before interpreting them. A relocated mark may disappear from the original mask. The command produces no removal percentage or overall score. [Protocol and limitations](docs/BENCHMARK.md#vibvis-projection-experimental-v1)

## Stress-test overlay measurements

Run `uv run --offline python -m vibvis.validation runs/controls` with a fresh directory. It generates four deterministic TEST scenes and compares two compression levels with and without spatial challenges. Read `summary.json` for per-frame truth, measured coverage, signed bias and absolute error. Check the alignment status before using any raw values. [Control design](docs/BENCHMARK.md#projection-controls-v2)

## Use the measurements from Python

See [the array API](docs/ARCHITECTURE.md#python-measurements) to score decoded frames without a CLI or HTML report. The caller supplies the reference, candidate and target mask. Check the clip timeline separately before comparing pixels.

## Project

[Measurement protocol](docs/BENCHMARK.md) · [Contributing](CONTRIBUTING.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/TASKS.md) · [License](LICENSE) · [Third-party components](docs/DEPENDENCIES.md)

Source code is licensed under Apache-2.0. Install from this repository or a locally built wheel. No public package registry is required at runtime.
