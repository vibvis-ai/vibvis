# Architecture

The CLI accepts local files. The analysis layer probes each stream, compares timing, then streams frame pairs to alignment and metric code. The HTML renderer receives sampled frames and the same result object as the JSON output. No accounts, network clients, databases or background workers are required.

| Module | Role |
| --- | --- |
| video | FFmpeg and ffprobe, restricted local MP4 decoding, raw frame writer |
| alignment | Temporal and spatial evidence with an inconclusive state |
| analysis, metrics, models | Validation, regional measurements and typed result records |
| dataset, product_dataset, storage | Seeded synthetic scenes, rights flags and hashes |
| product | Experimental human rubric |
| report, cli | Portable HTML, CLI and structured JSON |

Prefer short clips. Full-resolution SSIM requires several frame-sized arrays. Timelines and scalar frame metrics are kept in memory. NPZ masks load in memory, PNG and MP4 masks can be reused or streamed. The FFmpeg probe timeout is 60 seconds per command. Use trusted inputs. This tool does not isolate third-party decoders.

## Experimental residue measurements

The residue command reuses the local clip reader, mask iterators, presentation times and alignment diagnostics. It streams three clips on the original timeline and keeps numeric tile observations for JSON. Use short clips and tight masks to limit memory. The module runs separately from the regional quality metrics and report renderer.

## Synthetic validation

The optional `vibvis.validation` entry point generates its own frames, labels and masks and calls the normal projection analyzer. Truth labels are used only for summarizing observations after measurement. Each run creates a new directory. Private measurements stay outside this toolkit.

## Python measurements

`video` reads local media, `alignment` checks content correspondence and `metrics` computes raw regional measurements. Their only local dependencies are the relative alignment and data model imports. Keep CLI, presentation, dataset generation and experimental projection outside this calculation. Use the installed package with its own models.

```python
import numpy as np
from vibvis.metrics import score_frames
from vibvis.models import Run

reference = np.full((3, 48, 64, 3), 70, np.uint8)
alpha = np.zeros(reference.shape[:3], np.uint8)
alpha[:, 10:30, 15:40] = 255
candidate = reference.copy()
candidate[1, alpha[1] > 0] += 40
result = score_frames(Run(run_id="example"), zip(reference, candidate), alpha)
print(result.model_dump_json(indent=2))
```

Use 8-bit BGR frames of identical shape, in native presentation order. Alpha has shape (frames, height, width). For lazy masks use `score_stream(run, pairs, masks, shape)`. Shape is the expected mask shape for the entire clip. Preserve missing or extra frames with `itertools.zip_longest` when pairing streams of uncertain lengths. The array API cannot see container specs, timestamps or a frame discarded by the caller. Check `problem`, `reason`, alignment and each metric's availability before using values. See [the protocol](BENCHMARK.md#vibvis-regions-v1).

## Real Mini

`mini` verifies a pinned media inventory. `showcase` runs a local mask-guided control on the marked frames and renders static assets in a fresh directory. Comparison reads the reference only after the editor input roles have been separated. The report uses an explicit ZIP member list. No browser request is needed for playback. The external website link is user-initiated.
