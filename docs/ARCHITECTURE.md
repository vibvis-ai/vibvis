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
