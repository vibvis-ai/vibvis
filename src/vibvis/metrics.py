from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import zip_longest
from math import inf, isinf, log10

import cv2
import numpy as np
from skimage.metrics import structural_similarity

from vibvis.alignment import AlignmentCheck
from vibvis.models import AlignmentVerdict, Metric, MetricAssessment, Run, ScoreOutcome

REGIONS = ("mask", "edge", "preserve")
DEFINITIONS = {
    "mae": ("8-bit_channel_levels", 95),
    "psnr": ("dB", 5),
    "ssim": ("ratio", 5),
    "temporal_mae": ("8-bit_channel_levels", 95),
}
SSIM_WINDOW = 7
PERFECT_VALUES = {"mae": 0, "psnr": inf, "ssim": 1, "temporal_mae": 0}


def unavailable_metrics(run: Run, reason: str) -> list[Metric]:
    return [
        Metric(
            run_id=run.run_id,
            metric_key=key,
            region=region,
            value=None,
            unit=unit,
            metric_version=run.metric_version,
            effective_frames=0,
            null_reason=reason,
            tail_percentile=percentile,
        )
        for region in REGIONS
        for key, (unit, percentile) in DEFINITIONS.items()
    ]


def unavailable_assessment(run: Run, reason: str, problem: ScoreOutcome) -> MetricAssessment:
    return MetricAssessment(
        metrics=tuple(unavailable_metrics(run, reason)), problem=problem, reason=reason
    )


def edge_kernel(height: int) -> np.ndarray:
    radius = max(1, round(height * 8 / 720))
    width = 2 * radius + 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width))


def split_regions(target: np.ndarray, kernel: np.ndarray) -> tuple[np.ndarray, ...]:
    expanded = cv2.dilate(target.astype(np.uint8), kernel).astype(bool)
    return target, expanded & ~target, ~expanded


def psnr(mse: float) -> float:
    return 10 * log10(255**2 / mse) if mse > 0 else inf


@dataclass
class FrameScores:
    mae: list[float] = field(default_factory=list)
    mse: list[float] = field(default_factory=list)
    ssim: list[float] = field(default_factory=list)
    temporal_mae: list[float] = field(default_factory=list)

    def metrics(self, run: Run, region: str, frame_count: int, ssim_failed: bool) -> list[Metric]:
        result = []
        for key, (unit, percentile) in DEFINITIONS.items():
            if key == "ssim" and ssim_failed:
                samples, average = [], None
            elif key == "psnr":
                # Equal frame weighting in the error domain retains mixed perfect frames.
                samples = [psnr(mse) for mse in self.mse]
                average = psnr(float(np.mean(self.mse))) if self.mse else None
            else:
                samples = getattr(self, key)
                average = float(np.mean(samples)) if samples else None
            if samples:
                tail = float(np.percentile(samples, percentile, method="inverted_cdf"))
                perfect = average == PERFECT_VALUES[key]
                tail_infinite = isinf(tail)
                result.append(
                    Metric(
                        run_id=run.run_id,
                        metric_key=key,
                        region=region,
                        value=None if average == inf else average,
                        unit=unit,
                        metric_version=run.metric_version,
                        effective_frames=len(samples),
                        perfect=perfect,
                        tail_percentile=percentile,
                        tail_value=None if tail_infinite else tail,
                        tail_perfect=tail_infinite,
                    )
                )
            else:
                reason = "empty_region"
                if key == "ssim" and self.mae:
                    reason = "ssim_evaluator_error" if ssim_failed else "no_valid_ssim_windows"
                if key == "temporal_mae" and frame_count < 2:
                    reason = "too_few_frames"
                result.append(
                    Metric(
                        run_id=run.run_id,
                        metric_key=key,
                        region=region,
                        value=None,
                        unit=unit,
                        metric_version=run.metric_version,
                        effective_frames=0,
                        null_reason=reason,
                        tail_percentile=percentile,
                    )
                )
        return result


def score_frames(
    run: Run,
    frames: Iterable[tuple[np.ndarray | None, np.ndarray | None]],
    alpha: np.ndarray,
) -> MetricAssessment:
    return score_stream(run, frames, alpha, alpha.shape)


def score_stream(
    run: Run,
    frames: Iterable[tuple[np.ndarray | None, np.ndarray | None]],
    alpha: Iterable[np.ndarray],
    shape: tuple[int, int, int],
) -> MetricAssessment:
    frame_count, height, width = shape
    if not frame_count:
        return unavailable_assessment(run, "empty_video", ScoreOutcome.INSUFFICIENT_DATA)
    kernel = edge_kernel(height)
    ssim_window = np.ones((SSIM_WINDOW, SSIM_WINDOW), dtype=np.uint8)
    scores = [FrameScores() for _ in REGIONS]
    alignment = AlignmentCheck(frame_count, width, height)
    ssim_failed = False
    previous_delta = previous_target = None
    count = 0
    for index, (pair, mask) in enumerate(zip_longest(frames, alpha)):
        count += 1
        if (
            count > frame_count
            or pair is None
            or mask is None
            or pair[0] is None
            or pair[1] is None
        ):
            return unavailable_assessment(
                run, "decoded_frame_count_mismatch", ScoreOutcome.EVALUATOR_ERROR
            )
        reference, output = pair
        if reference.shape != (height, width, 3) or output.shape != reference.shape:
            return unavailable_assessment(
                run, "decoded_geometry_mismatch", ScoreOutcome.EVALUATOR_ERROR
            )
        target = mask > 0
        regions = split_regions(target, kernel)
        if alignment is not None:
            try:
                alignment.add(index, reference, output, regions[2])
            except (cv2.error, RuntimeError, ValueError):
                # A diagnostic implementation failure does not change the measured pixels.
                alignment = None
        delta = output.astype(np.int16) - reference
        exact = not np.any(delta)
        ssim_map = None
        if not ssim_failed and not exact and min(height, width) >= SSIM_WINDOW:
            try:
                _, ssim_map = structural_similarity(
                    cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY).astype(np.float32),
                    cv2.cvtColor(output, cv2.COLOR_BGR2GRAY).astype(np.float32),
                    data_range=255,
                    win_size=SSIM_WINDOW,
                    full=True,
                )
                ssim_failed = not np.isfinite(ssim_map).all()
            except (RuntimeError, ValueError, ArithmeticError, cv2.error):
                ssim_failed = True
        mae_map = np.abs(delta).sum(axis=2, dtype=np.int32) if not exact else None
        mse_map = (
            np.square(delta, dtype=np.int32).sum(axis=2, dtype=np.int32) if not exact else None
        )
        for region, values in zip(regions, scores, strict=True):
            if not region.any():
                continue
            values.mae.append(0.0 if mae_map is None else float(mae_map[region].mean() / 3))
            values.mse.append(0.0 if mse_map is None else float(mse_map[region].mean() / 3))
            valid = cv2.erode(
                region.astype(np.uint8),
                ssim_window,
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            ).astype(bool)
            if not ssim_failed and valid.any():
                values.ssim.append(1.0 if exact else float(np.clip(ssim_map[valid], -1, 1).mean()))
        if previous_delta is not None:
            assert previous_target is not None
            residual_change = np.abs(delta - previous_delta).sum(axis=2, dtype=np.int32)
            for region, values in zip(
                split_regions(target | previous_target, kernel), scores, strict=True
            ):
                if region.any():
                    values.temporal_mae.append(float(residual_change[region].mean() / 3))
        previous_delta, previous_target = delta, target

    if count != frame_count:
        return unavailable_assessment(
            run, "decoded_frame_count_mismatch", ScoreOutcome.EVALUATOR_ERROR
        )
    report = alignment.report() if alignment is not None else None
    issue = None
    if report is not None:
        if report.temporal.verdict is AlignmentVerdict.MISALIGNED:
            issue = "content_timing_mismatch"
        elif report.spatial.verdict is AlignmentVerdict.MISALIGNED:
            issue = "content_geometry_mismatch"
    if issue is not None:
        return unavailable_assessment(run, issue, ScoreOutcome.OUTPUT_FAILED).model_copy(
            update={"alignment": report},
        )

    metrics = tuple(
        metric
        for region, values in zip(REGIONS, scores, strict=True)
        for metric in values.metrics(run, region, frame_count, ssim_failed)
    )
    if ssim_failed or report is None:
        return MetricAssessment(
            metrics=metrics,
            problem=ScoreOutcome.EVALUATOR_ERROR,
            alignment=report,
            reason="ssim_evaluator_error" if ssim_failed else "alignment_evaluator_error",
        )
    return MetricAssessment(metrics=metrics, alignment=report)
