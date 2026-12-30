# Real Mini v1 · vibvis.ai

The candidate archive contains 35 original assets plus a readme and manifest. Keep the files together. Verify using `python -m vibvis.mini PATH` in the synced project environment. Verification checks the pinned manifest SHA-256 and all asset digests. Use only trusted local archives.

| Scene | Content |
| --- | --- |
| S01 | Gameplay and grass |
| S02 | Talking head and striped shirt |
| S03 | Product handling, hands and packaging |
| S04 | Roads, traffic and buildings |
| S05 | Forest road, foliage and camera motion |

Each folder has a silent five-second 1280 × 720 reference at 24 fps, three marked inputs and three matching alpha arrays. W01 is fixed at 100%, W02 fixed at nominal 35%, W05 moving at nominal 65%. These IDs belong to the original wordmark dataset, separate from the procedural TEST fixtures. Only the artificial mark is in scope.

## Offline use

With the archive extracted under `runs/Vibvis-Real-Mini-01`, run from the project root.

~~~sh
uv sync --locked
uv run --offline --locked python -m vibvis.mini runs/Vibvis-Real-Mini-01
uv run --offline --locked python -m vibvis.showcase runs/Vibvis-Real-Mini-01 runs/example
uv run --offline --locked vibvis compare runs/Vibvis-Real-Mini-01/S03/reference.mp4 runs/Vibvis-Real-Mini-01/S03/W05.mp4 --mask runs/Vibvis-Real-Mini-01/S03/W05-alpha.npz
~~~

Choose a new report directory and ZIP name. Open index.html in the directory or after full extraction. Local playback requires H.264 support. The JSON contains measurements and hashes. The editor sees the marked clip and mask only. Do not give an editor the clean reference. The example compare command measures an unchanged marked input. Original videos, masks, output clips and reports are outside the code license. This candidate has no public download or automatic upload.

## Reading the controls

The baseline dilates nonzero mask support by one pixel with a 3 × 3 square, runs OpenCV Telea with radius 3 on each decoded BGR frame, and encodes silent H.264. It has access to the mask and cannot be compared directly with unassisted tools. Video playback uses a shared timeline for visual inspection. Measurements use decoded frames before WebP display encoding.

Indices 12, 60 and 108 correspond to 0.5, 2.5 and 4.5 seconds. Target MAE is the mean absolute channel difference inside positive alpha. Background SSIM uses grayscale 7 × 7 windows fully outside the mark and its eight-pixel elliptical dilation. Tile selection excludes any of the 8 × 8 cells intersecting the mark or dilation. Heatmaps use the square root of 1 − SSIM clipped to [0,1] for display. Read both the original input and restored output against the same clean frame. The three probes do not measure the whole clip or temporal stability.

## 数据范围

每组包含一条干净参考片、三条人工带字片及对应的逐帧掩码。打包过程保留原始字标位置和轨迹。打开交互报告后先选场景、字标和时刻，点击背景图或用方向键移动选区。同步视频用于观察，精确读数以抽帧位置为准。原始素材、字标和生成的对照视频按单独授权管理。

## README images

The street comparison and heatmap show S04-W05 at 2.5 s (zero-based frame 60). The screenshots use the Real Mini viewer with English labels and a compact layout for GitHub. The target MAE and background SSIM are single-frame readings against the clean reference. The selected tile is the lowest-scoring eligible background cell. The standalone report, full videos and masks are separate from the screenshots.

Footage by Ranch9613, *Hyperlapse Frisco main St and Coleman Blvd - July 2026*, Wikimedia Commons, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Vibvis added its own test wordmark, applied mask-guided OpenCV Telea and rendered the comparison. The Vibvis brand identifies the project. The code license does not grant trademark rights.

The CLI screenshot uses the generated W05 TEST fixture. Run the [quick start](../README.md#quick-start) and select Frame 61. Its table summarizes the clip. The three images below the table show only the selected frame.
