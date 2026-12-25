import cv2
import numpy as np
import pytest

from vibvis.alignment import AlignmentCheck
from vibvis.models import AlignmentVerdict


@pytest.fixture(scope="module")
def texture():
    random = np.random.default_rng(14).integers(20, 235, (90, 160), dtype=np.uint8)
    gray = cv2.resize(random, (1280, 720), interpolation=cv2.INTER_CUBIC)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def diagnose(reference, outputs):
    height, width = reference[0].shape[:2]
    eligible = np.ones((height, width), dtype=bool)
    eligible[15:60, 20:90] = False
    check = AlignmentCheck(len(reference), width, height)
    for index, (clean, actual) in enumerate(zip(reference, outputs, strict=True)):
        check.add(index, clean, actual, eligible)
    return check.report()


@pytest.mark.parametrize(
    "transform",
    [
        [[1, 0, 3], [0, 1, 0]],
        [[1.022, 0, -14], [0, 1.022, -8]],
    ],
)
def test_720p_geometry_uses_source_pixel_tolerance(texture, transform):
    altered = cv2.warpAffine(
        texture,
        np.array(transform, dtype=np.float32),
        (1280, 720),
        borderMode=cv2.BORDER_REFLECT,
    )
    report = diagnose([texture] * 5, [altered] * 5)
    assert report.source_size == (1280, 720)
    assert report.spatial_probe_size == (640, 360)
    assert report.spatial_tolerance_px == 2.0
    assert report.spatial.verdict is AlignmentVerdict.MISALIGNED
    assert report.spatial.supporting_frames >= 2


def test_720p_native_moving_content_has_positive_evidence(texture):
    frames = [np.roll(texture, 19 * index, axis=1) for index in range(8)]
    report = diagnose(frames, frames)
    assert report.spatial.verdict is AlignmentVerdict.ALIGNED
    assert report.temporal.verdict is AlignmentVerdict.ALIGNED
    assert report.temporal.informative_frames == 8
    assert report.temporal_probe_size == (192, 108)
    assert report.temporal_max_lag_frames == 2


@pytest.mark.parametrize("single_frame", [True, False])
def test_720p_timing_checks_each_frame_even_if_spatial_anchors_miss_it(texture, single_frame):
    frames = [np.roll(texture, 19 * index, axis=1) for index in range(11)]
    if single_frame:
        altered = frames.copy()
        altered[4] = frames[3]
    else:
        altered = frames[:1] + frames[:-1]
    report = diagnose(frames, altered)
    assert report.temporal.verdict is AlignmentVerdict.MISALIGNED
    assert report.temporal.examined_frames == 11


def test_720p_local_spatial_transient_does_not_establish_global_alignment(texture):
    frames = [texture] * 11
    changed = texture.copy()
    changed[270:540, 360:820] = np.roll(texture[270:540, 360:820], 12, axis=1)
    altered = frames.copy()
    altered[4] = changed
    report = diagnose(frames, altered)
    assert report.spatial.verdict is AlignmentVerdict.INSUFFICIENT_EVIDENCE
    assert report.spatial.examined_frames > 9


def test_low_texture_has_insufficient_evidence_for_both_axes():
    empty = np.full((720, 1280, 3), 100, dtype=np.uint8)
    report = diagnose([empty] * 5, [empty] * 5)
    assert report.spatial.verdict is AlignmentVerdict.INSUFFICIENT_EVIDENCE
    assert report.temporal.verdict is AlignmentVerdict.INSUFFICIENT_EVIDENCE
    assert report.spatial.informative_frames == report.temporal.informative_frames == 0
