"""Check the native timeline before measuring pixels."""

from contextlib import ExitStack, closing
from dataclasses import asdict, dataclass
from itertools import repeat, zip_longest
from pathlib import Path

import cv2
import numpy as np

from vibvis import __version__
from vibvis.alignment import AlignmentCheck
from vibvis.dataset import load_alpha
from vibvis.metrics import score_stream
from vibvis.models import Run
from vibvis.storage import sha256_file
from vibvis.video import (
    VideoError,
    VideoSpec,
    decoded_frames,
    frame_timestamps,
    media_version,
    probe,
    timelines_match,
)


def local(path: Path, types=(".mp4",)) -> Path:
    if (
        str(path).startswith(("//", "\\\\"))
        or path.suffix.lower() not in types
        or not path.is_file()
    ):
        raise ValueError(f"Expected a local {' or '.join(types)} file: {path.name}")
    return path


@dataclass
class Clip:
    path: Path
    spec: VideoSpec
    times: tuple

    @classmethod
    def open(cls, path):
        spec = probe(local(path))
        return cls(path, spec, frame_timestamps(path, spec.frames))

    def metadata(self):
        return dict(
            name=self.path.name,
            sha256=sha256_file(self.path),
            spec={k: v if isinstance(v, int) else str(v) for k, v in asdict(self.spec).items()},
        )

    def differences(self, other):
        fields = [k for k in asdict(self.spec) if getattr(self.spec, k) != getattr(other.spec, k)]
        # MP4 containers can round the last fractional millisecond differently.
        if "duration_ms" in fields and abs(self.spec.duration_ms - other.spec.duration_ms) <= 1:
            fields.remove("duration_ms")
        if not timelines_match(self.times, other.times):
            fields.append("timestamps")
        return fields


def mask_source(path, ref):
    """Return a fresh iterator per output. Black background, white target for video masks."""
    s = ref.spec
    shape = s.frames, s.height, s.width
    if path is None:
        blank = np.zeros(shape[1:], np.uint8)
        return lambda: repeat(blank, s.frames)
    kind = local(path, (".png", ".npz", ".mp4")).suffix.lower()
    if kind == ".npz":
        alpha = load_alpha(path, shape)
        return lambda: iter(alpha)
    if kind == ".png":
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None or image.shape != shape[1:]:
            raise ValueError("PNG mask must match the coded width and height")
        return lambda: repeat(image, s.frames)
    mask = Clip.open(path)
    if set(ref.differences(mask)) - {"audio"}:
        raise ValueError("MP4 mask must match the reference geometry and timeline")

    def decode():
        with closing(decoded_frames(path, mask.spec)) as frames:
            for frame in frames:
                yield cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) >= 128

    return decode


def inspect_frames(ref, pairs):
    s = ref.spec
    check = AlignmentCheck(s.frames, s.width, s.height)
    all_pixels = np.ones((s.height, s.width), bool)
    count = 0
    for i, (a, b) in enumerate(pairs):
        if a is None or b is None or i >= s.frames:
            raise VideoError("Unexpected decoded frame count")
        check.add(i, a, b, all_pixels)
        count += 1
    if count != s.frames:
        raise VideoError("Unexpected decoded frame count")
    return check.report()


def measure(ref, other, index, masks, full, inspect, preview):
    differences = ref.differences(other)
    row = dict(
        **other.metadata(),
        differences=differences,
        frame_delta=other.spec.frames - ref.spec.frames,
        metrics={},
        alignment=None,
        reason=None,
    )
    if differences:
        row["reason"] = "spec_mismatch"
        return row
    s = ref.spec
    with ExitStack() as stack:
        streams = [
            stack.enter_context(closing(decoded_frames(c.path, c.spec))) for c in (ref, other)
        ]
        pairs = zip_longest(*streams)
        if inspect:
            alignment = inspect_frames(ref, pairs)
            row["alignment"] = alignment.model_dump(mode="json")
            for axis, reason in [
                (alignment.temporal, "content_timing_mismatch"),
                (alignment.spatial, "content_geometry_mismatch"),
            ]:
                if axis.verdict == "misaligned":
                    row["reason"] = reason
                    break
            return row
        alpha = masks()
        if hasattr(alpha, "close"):
            stack.callback(alpha.close)

        def observed():
            for i, (a, b) in enumerate(pairs):
                if (
                    preview
                    and i in {0, s.frames // 2, s.frames - 1}
                    and a is not None
                    and b is not None
                ):
                    preview(index, i, a, b)
                yield a, b

        assessment = score_stream(
            Run(run_id=f"output-{index}"), observed(), alpha, (s.frames, s.height, s.width)
        )
        if assessment.alignment:
            row["alignment"] = assessment.alignment.model_dump(mode="json")
        row["reason"] = assessment.reason
        if assessment.problem:
            return row
        for metric in assessment.metrics:
            if full and metric.region != "preserve":
                continue
            region = "full" if full else metric.region
            row["metrics"].setdefault(region, {})[metric.metric_key] = metric.model_dump(
                mode="json", exclude={"run_id", "metric_key", "region", "metric_version"}
            )
    return row


def analyze(reference, outputs, *, mask=None, inspect=False, preview=None):
    ref = Clip.open(reference)
    masks = mask_source(mask, ref)
    return dict(
        version=__version__,
        protocol=Run(run_id="protocol").metric_version,
        mode="inspect" if inspect else "compare",
        ffmpeg=media_version("ffmpeg"),
        ffprobe=media_version("ffprobe"),
        reference=ref.metadata(),
        mask=dict(name=mask.name, sha256=sha256_file(mask)) if mask else None,
        outputs=[
            measure(ref, Clip.open(path), i, masks, mask is None, inspect, preview)
            for i, path in enumerate(outputs, 1)
        ],
    )
