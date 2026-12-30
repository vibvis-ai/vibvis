# Vibvis 视频编辑质量评测

[English](README.md) · [快速上手](#快速上手) · [对比自己的视频](#对比自己的视频) · [Vibvis 实验室 ↗](https://vibvis.ai/lab/watermark-removal)

**改了画面的一小块，其他地方也变了吗？** 给 Vibvis 一条参考视频和一条或多条编辑结果，就能检查帧数、画面和时间是否对齐，分别查看目标区、边缘和背景的变化。全程在本机用 CPU 运行，输出交互式 HTML 报告和 JSON 数据。

![城市车流实测画面。上方是带字输入和 OpenCV 修复结果，下方放大了同一位置的干净原片、带字画面和修复画面。](docs/images/real-mini.webp)

**看字标后面的楼体横线。** OpenCV Telea 修复后，字标不明显了，楼体的几条横线也模糊了。在第 2.5 秒，字标笔画内的平均颜色误差从 **108.90 降到 22.66**。还可以[查看同一帧的背景变化](#背景也变了吗)。

这组对照给算法提供了字标位置。想看不同模型的实际表现，可以到 [Vibvis 实验室查看 8 个去水印模型在 15 组样例上的视频对比 ↗](https://vibvis.ai/lab/watermark-removal)。

## 快速上手

准备 Python 3.11、[uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9.21 或更新版本，以及带 libx264 的 [FFmpeg](https://ffmpeg.org/download.html) 6+。将 ffmpeg 和 ffprobe 加入 PATH。首次安装依赖可能需要联网。下面的命令会生成一段带移动 TEST 字样的 5 秒视频，无需另找素材、申请密钥或安装显卡驱动。

~~~sh
git clone https://github.com/vibvis-ai/vibvis.git
cd vibvis
uv sync --locked
uv run --offline vibvis dataset runs/sample --cases W05
uv run --offline vibvis compare runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 --mask runs/sample/W05/alpha.npz --report runs/sample.html --include-video
~~~

用浏览器打开 **`runs/sample.html`**。点击 **Play** 同步播放两段视频，再选 **Frame 61**。右侧差异图将像素差放大了 4 倍。重复运行时请换用新的目录和报告文件名。

![命令行生成的 W05 离线报告。两条视频帧数相同，第 61 帧的差异图显示移动的 TEST 字样。](docs/images/offline-report.webp)

背景结构相似度（SSIM）高达 **0.9999**，画面里的 TEST 仍清晰可见。这个分数说明周围场景保留得很好。判断目标有没有改对，还得看目标区域。

## 对比自己的视频

~~~sh
uv run --offline vibvis inspect original.mp4 edit.mp4
uv run --offline vibvis compare original.mp4 edit-a.mp4 edit-b.mp4 --report runs/comparison.html
uv run --offline vibvis compare clean.mp4 restored.mp4 --mask target.png --report runs/regions.html
~~~

第一条检查帧数、帧率、时长和时间戳等规格。第二条把两份结果分别与原片做全画面对比。第三条用掩码把画面分成目标区、边缘和背景。掩码可用灰度 PNG、黑白 MP4 或生成的 `alpha.npz`，方向要与参考视频的编码画面一致，白色表示目标区。

### 如何看结果

| 字段 | 含义 |
| --- | --- |
| frame_delta | 输出帧数减去参考帧数。−2 表示净少两帧。无法据此定位缺失位置，也无法排除中间有重复帧。 |
| alignment | 空间和时间对齐证据。insufficient_evidence 表示缺少足够纹理或运动等证据。 |
| SSIM ↑ | 结构与纹理相似程度，1 为完全一致。 |
| MAE ↓ | 每个颜色通道的平均绝对误差，0 为完全一致。 |
| PSNR ↑ | 大偏差会显著拉低该值。完全匹配用 ∞ 表示。 |
| Temporal MAE ↓ | 与原片相比新增的帧间变化，0 最小。 |

如果帧数、时间轴等不兼容或确认发生错位，程序保留原因并停止给该结果打分。其他输出继续独立比较。命令返回 0 表示分析完成，发现异常也会返回 0。使用错误或处理失败返回 2。JSON 写到标准输出，可重定向到新文件。

**商品替换会主动改变目标区域。** 这时应看背景保护和人工验收，目标区相似度很高也可能意味着商品根本没换。只有掌握正确干净参考片时，才能用目标区相似度衡量还原程度。

报告默认含文件名和抽样画面。启用 **--include-video** 会嵌入完整原文件、音轨和元数据，总计限 50 MiB。分享前自行核实授权。仅使用自有或已获授权的素材，不把干净参考片交给受测编辑工具。

## 背景也变了吗？

![同一帧的干净原片和背景差异热图。黄色方框标出差异最大的可选背景格，下方对比原片和修复后道路上的局部细节。](docs/images/background.webp)

回到开头的城市车流画面。第 2.5 秒，修复前后的背景 SSIM 从 **0.9876 降到 0.9825**。热图越亮，表示与干净参考片的差异越大。灰色区域不参与背景计算。黄框标出了可选背景格中相似度最低的一格，局部 SSIM 为 **0.9699**。重新编码也可能造成差异。

这张图来自 [Real Mini S04-W05](docs/MINI.md#readme-images) 的单帧对照。原始视频和完整交互报告不随源码分发。如果已有获授权的数据集，可按 [Real Mini 操作说明](docs/MINI.md) 复现使用已知掩码的 OpenCV 对照。

## 已知 TEST 字样的局部残留测量（实验）

先生成 W05，再依次传入干净参考、带字输入和待测输出。下面将原样返回和干净参考作为两个对照。

~~~sh
uv run --offline vibvis residue runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 runs/sample/W05/input.mp4 runs/sample/W05/reference.mp4 --mask runs/sample/W05/alpha.npz
~~~

在有效字形区域，原样返回的原始投影应接近 1，干净参考应接近 0。先核对对齐诊断和缺失原因。字样迁移后原位置也可能接近 0，需要另查全画面。该命令只输出实验数据，不给出去除率、通过结论或总分。[协议与限制](docs/BENCHMARK.md#vibvis-projection-experimental-v1)

## 验证已知字样的局部测量

运行 `uv run --offline python -m vibvis.validation runs/controls`，目标目录需不存在。程序生成四个合成场景，分别测试两档压缩，以及有无字样迁移和重绘的配对版本。打开 `summary.json` 可查看每帧设定值、可测帧数、偏差与绝对误差。先看对齐状态，再解释局部数值。[实验设计](docs/BENCHMARK.md#projection-controls-v2)

## 在自己的 Python 项目里使用

已解码的视频可直接调用 [三区测量接口](docs/ARCHITECTURE.md#python-measurements)。只需依次提供参考帧、输出帧和目标掩码。调用方需先检查时间戳与规格。结果包含各区指标、对齐证据和缺失原因，不能单凭这些指标判断任务是否成功。

## 项目资料

[评测协议](docs/BENCHMARK.md) · [开发指南](CONTRIBUTING.md) · [技术架构](docs/ARCHITECTURE.md) · [后续计划](docs/TASKS.md) · [依赖说明](docs/DEPENDENCIES.md)

代码采用 [Apache-2.0](LICENSE) 许可。
