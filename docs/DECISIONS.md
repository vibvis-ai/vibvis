# Decisions

## 001 · Standalone offline toolkit

Keep the public package independent of provider accounts, paid submission infrastructure, transcripts and historical reports. Use a fresh repository with a source allowlist. Findings stay local. HTML embedding of entire MP4 files requires an explicit flag.

## 002 · Report integrity before similarity

Use the native reference timeline. Allow 1 ms of timestamp and total duration rounding. A synthetic eight-frame fixture produced 666 and 667 ms in MP4 containers with identical presentation times. The tolerance allows content checks to detect the repeated first frame. A separate fixture changes a single presentation timestamp without changing the frame count. Confirmed misalignment withholds pixel scores.

## 003 · Keep raw overlay projections separate

An artificial mark may move outside its original mask. A low local signal alone cannot establish removal. Preserve the raw projection, fit error, original timing, outside changes and alignment status. Withhold the frame estimate when part of its support is unmeasurable. Do not turn this experiment into a score or change earlier reports.

## 004 · Reusable offline measurements

Keep media I/O, alignment and regional metrics usable without the CLI. Limit their local imports to the alignment and record interfaces. This lets integrators pin a reviewed revision while keeping policies and presentation independent. No change to measurement semantics. Review tracked paths and wheel contents together before distribution.

## 005 · Separate media distribution

Keep the original wordmark inputs byte-for-byte so sample IDs refer to the same material across evaluations. Match the manifest and every asset before processing. Package media separately from source. Include a traditional control with known masks in a dedicated example report. Three sampled instants cannot establish task success.
