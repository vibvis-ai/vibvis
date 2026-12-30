# Vibvis

[中文说明](README.zh-CN.md) · [Measurement protocol](docs/BENCHMARK.md) · [Contributing](CONTRIBUTING.md)

Find out where a video edit changed pixels, whether it disturbed the background, and whether frames still line up. Compare one reference with multiple local MP4s. Each output gets its own timing checks, regional metrics and visual evidence. Runs offline on CPU.

## Real Mini · original vibvis.ai clips

Explore gameplay, a talking head, product handling, traffic and a forest road. Compare the original artificial wordmark with a mask-guided OpenCV baseline. Switch scenes and timestamps, inspect the glyphs up close and select a background tile on a heatmap.

[Dataset and report guide](docs/MINI.md) · [Vibvis](https://vibvis.ai/)

The original media and standalone report are separate local release candidates. They are excluded from the code distribution. If you have the authorized dataset, unpack it and run the following after setup.

~~~sh
uv run --offline --locked python -m vibvis.mini runs/Vibvis-Real-Mini-01
uv run --offline --locked python -m vibvis.showcase runs/Vibvis-Real-Mini-01 runs/my-report
~~~

Open `runs/my-report/index.html`. The report is in Chinese. Without the dataset, use the generated fixtures below.

## Try a moving TEST overlay

Install Python 3.11, uv 0.9.21 or newer, and FFmpeg 6+ with ffprobe and libx264 on PATH. Run from this source checkout. The first sync may download dependencies.

~~~sh
uv sync --locked
uv run --offline vibvis dataset runs/sample --cases W05
uv run --offline vibvis compare runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 --mask runs/sample/W05/alpha.npz --report runs/sample.html --include-video
~~~

Open **runs/sample.html** in a browser. The reference is clean and the second clip still has the artificial TEST overlay. Compare the target and background errors. Switch sample frames to follow the moving text. This is a synthetic control. No model or API key is involved. Choose fresh names on repeat runs.

## Inspect your own edits

~~~sh
uv run --offline vibvis inspect original.mp4 edit.mp4
uv run --offline vibvis compare original.mp4 edit-a.mp4 edit-b.mp4 --report runs/comparison.html
uv run --offline vibvis compare clean.mp4 restored.mp4 --mask target.png --report runs/regions.html
~~~

| Question | Where to look |
| --- | --- |
| Did the output lose frames? | Check frame_delta, duration and timestamps. A net change of −2 cannot locate the missing frames. |
| Did the editor alter the background? | Use a mask and compare the Background and Edge columns. |
| Is a replacement accurate? | Inspect the new object against its target views. Differences inside an intentional replacement are expected. |
| Why are the scores missing? | Check reason, differences and alignment in the JSON. A thin region may have no valid SSIM windows. |

Commands write JSON to stdout. Redirect it to a fresh file for automation. Exit 0 means analysis finished, including detected mismatches. Exit 2 indicates a usage or processing error. Inspect skips pixel metrics. Compare measures the full frame by default. Use a grayscale PNG, a black/white MP4, or a generated alpha.npz for three regions. Always supply a trusted mask in the reference's coded orientation.

Reports contain file names and preview images. **--include-video embeds the entire original files, including audio and metadata**, up to 50 MiB total. Review sharing rights before sending any report. Playback depends on browser codecs. Use only owned or authorized media. Keep evaluation references separate from editor inputs.

## Synthetic cases

~~~sh
uv run --offline vibvis dataset runs/marks --cases W01 W02 W05 W10 --seed 42
uv run --offline vibvis dataset runs/cartons --cases R01 R02 R03 R04 R05
~~~

Each new directory has a manifest with hashes, generation settings and media roles. W01–W10 pair a clean reference and marked input. R01–R05 generate a source, mask and product reference views for manual review. Use one family per command. The synthetic cases default to local evaluation only.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/TASKS.md) · [License](LICENSE) · [Third-party components](docs/DEPENDENCIES.md)

Source code is licensed under Apache-2.0. Install from this repository or a locally built wheel. No public package registry is required at runtime.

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
