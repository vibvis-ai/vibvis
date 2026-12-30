# Vibvis 视频编辑质量评测工具箱

[English](README.md) · [评测协议](docs/BENCHMARK.md) · [开发指南](CONTRIBUTING.md)

对比一份参考视频和一份或多份编辑结果，检查缺帧、画面错位、目标区变化、边缘损伤和背景闪烁。所有分析都在本机完成。

## Real Mini · 原版 vibvis.ai 字标

在游戏草地、人物口播、商品操作、城市车流和林间道路中切换。观察固定、半透明和移动字标，查看修复前后的局部细节、同步视频和背景差异。[数据与报告说明](docs/MINI.md) · [Vibvis 模型库](https://vibvis.ai/)

原版素材与交互报告是单独的本地候选包，不随源码分发。已有获授权数据集时，按下节准备环境，解压后执行以下命令。

~~~sh
uv run --offline --locked python -m vibvis.mini runs/Vibvis-Real-Mini-01
uv run --offline --locked python -m vibvis.showcase runs/Vibvis-Real-Mini-01 runs/my-report
~~~

打开 `runs/my-report/index.html`。对照使用 OpenCV Telea 和已知掩码，仅用于演示。没有原版素材时，可以先运行下面的合成示例。

## 先跑一个例子

准备 Python 3.11、uv 0.9.21 或更新版本，以及带 libx264 的 FFmpeg 6+。将 ffmpeg 和 ffprobe 放到 PATH。在项目目录运行，首次安装依赖可能需要联网。

~~~sh
uv sync --locked
uv run --offline vibvis dataset runs/sample --cases W05
uv run --offline vibvis compare runs/sample/W05/reference.mp4 runs/sample/W05/input.mp4 --mask runs/sample/W05/alpha.npz --report runs/sample.html --include-video
~~~

打开 **runs/sample.html**。左边是干净参考片，右边是叠加了移动 TEST 字样的合成视频。点击播放、拖动进度条，或切换首帧、中间帧和末帧。第三张差异图把像素差放大 4 倍，方便找出变化。重复执行时请使用新的目录和报告文件名。

这是保留 TEST 的对照实验。合成材料默认只允许本地评测。工具无需密钥、模型或付费接口。

## 换成自己的视频

~~~sh
uv run --offline vibvis inspect original.mp4 edited.mp4
uv run --offline vibvis compare original.mp4 a.mp4 b.mp4 --report runs/compare.html
uv run --offline vibvis compare clean.mp4 restored.mp4 --mask target.png --report runs/regions.html
~~~

- **inspect** 检查分辨率、帧率、帧数、时长、像素宽高比、旋转、音轨有无、逐帧时间戳。规格一致时再看画面内容是否对齐。
- **compare** 默认比较全画面。掩码可以是同尺寸的灰度 PNG、同时间轴的黑白 MP4 或生成器输出的 alpha.npz。白色表示编辑区。报告对目标、边缘、其余背景分别计分。
- **dataset** 生成 W01–W10 人工测试标识或 R01–R05 商品替换样例。每次选择一组。商品样例附三张目标参考图，商品是否换对仍需人审。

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

代码采用 [Apache-2.0](LICENSE)。[技术口径](docs/BENCHMARK.md) · [后续计划](docs/TASKS.md)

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
