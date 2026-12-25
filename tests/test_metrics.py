import json
from fractions import Fraction
from math import log10

import cv2
import numpy as np
import pytest

from vibvis.metrics import REGIONS, score_frames
from vibvis.models import Run
from vibvis.video import timelines_match


@pytest.fixture
def run():
    return Run(run_id="fixture")


def evaluate(run, reference, output, alpha):
    return {
        (row.region, row.metric_key): row
        for row in score_frames(run, zip(reference, output, strict=True), alpha).metrics
    }


def constant_frames(count=4):
    clean = np.full((count, 80, 96, 3), 90, dtype=np.uint8)
    mask = np.zeros(clean.shape[:3], dtype=np.uint8)
    mask[:, 18:54, 24:57] = 128
    return clean, mask


def test_identical_motion_has_perfect_metrics_and_standard_json(run):
    clean, mask = constant_frames()
    clean[:, 60:, :, :] += np.arange(len(clean), dtype=np.uint8)[:, None, None, None] * 20
    rows = evaluate(run, clean, clean.copy(), mask)
    for region in REGIONS:
        assert rows[region, "mae"].value == 0
        assert rows[region, "temporal_mae"].value == 0
        assert rows[region, "temporal_mae"].effective_frames == 3
        psnr = rows[region, "psnr"]
        assert (
            psnr.value is None and psnr.perfect and psnr.tail_perfect and psnr.null_reason is None
        )
        json.dumps(psnr.model_dump(mode="json"), allow_nan=False)
    assert rows["mask", "ssim"].value == 1
    assert rows["preserve", "ssim"].value == 1


def test_residual_damage_and_flicker_are_separable(run):
    clean, mask = constant_frames()
    residual = clean.copy()
    residual[mask > 0] = 130
    constant = evaluate(run, clean, residual, mask)
    assert constant["mask", "mae"].value == 40
    assert constant["mask", "mae"].tail_value == 40
    assert constant["edge", "mae"].value == constant["preserve", "mae"].value == 0
    assert constant["mask", "temporal_mae"].value == 0

    flicker = residual.copy()
    flicker[1::2] = clean[1::2]
    changing = evaluate(run, clean, flicker, mask)
    assert changing["mask", "mae"].value == 20
    assert changing["mask", "mae"].tail_value == 40
    assert changing["mask", "temporal_mae"].value == 40
    assert changing["mask", "psnr"].value == pytest.approx(10 * log10(255**2 / 800))
    assert changing["mask", "psnr"].tail_value == pytest.approx(10 * log10(255**2 / 1600))

    damaged = clean.copy()
    damaged[:, 18:54, 57, :] = 160  # One pixel outside the mask, inside the edge ring.
    damaged[:, 67:, 70:, :] = 150
    non_target = evaluate(run, clean, damaged, mask)
    assert non_target["mask", "ssim"].value == 1
    assert non_target["mask", "mae"].value == 0
    assert non_target["edge", "mae"].value > 0 and non_target["preserve", "mae"].value > 0


def test_empty_and_thin_regions_report_distinct_reasons(run):
    clean, mask = constant_frames(1)
    mask[:] = 0
    rows = evaluate(run, clean, clean, mask)
    assert rows["mask", "mae"].null_reason == "empty_region"
    assert rows["edge", "psnr"].null_reason == "empty_region"
    assert rows["preserve", "temporal_mae"].null_reason == "too_few_frames"
    mask[:, 32, 24] = 1
    rows = evaluate(run, clean, clean, mask)
    assert rows["mask", "mae"].value == 0
    assert rows["mask", "ssim"].null_reason == "no_valid_ssim_windows"


def test_moving_mask_uses_union_for_temporal_error(run):
    clean, mask = constant_frames(2)
    mask[1] = np.roll(mask[0], 36, axis=1)
    altered = clean.copy()
    altered[0, mask[0] > 0] = 140
    rows = evaluate(run, clean, altered, mask)
    assert rows["mask", "temporal_mae"].value > 0
    assert rows["preserve", "temporal_mae"].value == 0


@pytest.mark.parametrize("transform", ["translate", "crop"])
def test_consistent_spatial_changes_are_unscorable(run, transform):
    _, alpha = constant_frames(7)
    rng = np.random.default_rng(2134)
    gray = cv2.GaussianBlur(rng.integers(0, 255, (80, 96), dtype=np.uint8), (5, 5), 0)
    textured = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if transform == "translate":
        altered = cv2.warpAffine(
            textured,
            np.array([[1, 0, 5], [0, 1, 3]], dtype=np.float32),
            (96, 80),
            borderMode=cv2.BORDER_REFLECT,
        )
    else:
        altered = cv2.resize(textured[4:-4, 5:-5], (96, 80), interpolation=cv2.INTER_LINEAR)
    rows = evaluate(run, [textured] * 7, [altered] * 7, alpha)
    assert {row.null_reason for row in rows.values()} == {"content_geometry_mismatch"}
    assert all(row.value is None and not row.perfect for row in rows.values())


def test_shifted_frames_and_missing_frames_are_unscorable(run):
    _, alpha = constant_frames(9)
    rng = np.random.default_rng(9)
    clean = rng.integers(15, 210, (9, 80, 96, 3), dtype=np.uint8)
    output = np.concatenate((clean[:1], clean[:-1]))
    rows = evaluate(run, clean, output, alpha)
    assert {row.null_reason for row in rows.values()} == {"content_timing_mismatch"}

    incomplete = score_frames(run, zip(clean[:-1], clean[:-1], strict=True), alpha)
    assert {row.null_reason for row in incomplete.metrics} == {"decoded_frame_count_mismatch"}


def test_frame_timeline_tolerance_and_count():
    reference = (Fraction(0), Fraction(1, 24), Fraction(2, 24))
    assert timelines_match(
        reference, (reference[0], reference[1] + Fraction(1, 1000), reference[2])
    )
    assert not timelines_match(
        reference, (reference[0], reference[1] + Fraction(2, 1000), reference[2])
    )
    assert not timelines_match(reference, reference[:-1])
