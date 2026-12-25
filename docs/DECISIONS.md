# Decisions

## 001 · Standalone offline toolkit

Keep the public package independent of provider accounts, paid submission infrastructure, transcripts and historical reports. Use a fresh repository with a source allowlist. Findings stay local. HTML embedding of entire MP4 files requires an explicit flag.

## 002 · Report integrity before similarity

Use the native reference timeline. Allow 1 ms of timestamp and total duration rounding. A synthetic eight-frame fixture produced 666 and 667 ms in MP4 containers with identical presentation times. The tolerance allows content checks to detect the repeated first frame. A separate fixture changes a single presentation timestamp without changing the frame count. Confirmed misalignment withholds pixel scores.
