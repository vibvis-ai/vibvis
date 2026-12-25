from collections import deque
from dataclasses import dataclass
from math import ceil

import cv2
import numpy as np

from vibvis.models import AlignmentReport, AlignmentVerdict, AxisDiagnostic

SPATIAL_PROBE_SIDE = 640
TEMPORAL_PROBE_SIDE = 192
MAX_LAG = 2


@dataclass(frozen=True)
class Sample:
    index: int
    reference: np.ndarray
    output: np.ndarray
    preserve: np.ndarray


@dataclass(frozen=True)
class SpatialObservation:
    informative: bool = False
    aligned: bool = False
    displacement: np.ndarray | None = None
    strong: bool = False


def _size(width: int, height: int, limit: int) -> tuple[int, int]:
    scale = min(1, limit / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def _sample(
    index: int,
    reference: np.ndarray,
    output: np.ndarray,
    preserve: np.ndarray,
    size: tuple[int, int],
) -> Sample:
    def gray(frame: np.ndarray) -> np.ndarray:
        value = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.resize(value, size, interpolation=cv2.INTER_AREA).astype(np.float32)

    area = cv2.resize(preserve.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    return Sample(index, gray(reference), gray(output), area >= 0.999)


def _mae(first: np.ndarray, second: np.ndarray, region: np.ndarray) -> float:
    return float(np.abs(first[region] - second[region]).mean())


class AlignmentCheck:
    """Record positive, negative and insufficient content evidence on the native timeline."""

    def __init__(self, frame_count: int, width: int, height: int) -> None:
        self.frame_count = frame_count
        self.source_size = (width, height)
        self.spatial_size = _size(width, height, SPATIAL_PROBE_SIDE)
        self.temporal_size = _size(width, height, TEMPORAL_PROBE_SIDE)
        self.tolerance = max(2.0, 2.0 * height / 720)
        self.anchors = set(np.linspace(0, frame_count - 1, min(9, frame_count), dtype=int))
        self.spatial: list[SpatialObservation] = []
        self.extra_spatial = 0
        self.unresolved_spatial = 0
        self.window: deque[Sample] = deque(maxlen=2 * MAX_LAG + 1)
        self.next_temporal = 0
        self.timing_informative = 0
        self.timing_aligned = 0
        self.timing_hits = 0
        self.last_lag: tuple[int, int] | None = None
        self.temporal_mismatch = False

    def add(
        self, index: int, reference: np.ndarray, output: np.ndarray, preserve: np.ndarray
    ) -> None:
        thumbnail = _sample(index, reference, output, preserve, self.temporal_size)
        self.window.append(thumbnail)
        if index >= MAX_LAG:
            self._check_timing()
        area = thumbnail.preserve
        pixels = np.count_nonzero(area)
        suspect = bool(
            pixels >= 64
            and np.count_nonzero(np.abs(thumbnail.reference[area] - thumbnail.output[area]) >= 12)
            >= 0.015 * pixels
        )
        if index in self.anchors or (suspect and self.extra_spatial < 4):
            if index not in self.anchors:
                self.extra_spatial += 1
            spatial = _sample(index, reference, output, preserve, self.spatial_size)
            observation = _spatial_observation(spatial, self.source_size, self.tolerance, suspect)
            self.spatial.append(observation)
            if suspect and not observation.aligned and observation.displacement is None:
                self.unresolved_spatial += 1
        elif suspect:
            self.unresolved_spatial += 1

    def report(self) -> AlignmentReport:
        while self.next_temporal < self.frame_count:
            self._check_timing()

        spatial = self._spatial_report()
        if self.temporal_mismatch:
            temporal = AxisDiagnostic(
                verdict=AlignmentVerdict.MISALIGNED,
                reason="alternative_frame_match",
                examined_frames=self.next_temporal,
                informative_frames=self.timing_informative,
                supporting_frames=self.timing_hits,
            )
        elif self.timing_hits == 0 and self.timing_aligned >= max(
            3, ceil(self.timing_informative * 0.85)
        ):
            temporal = AxisDiagnostic(
                verdict=AlignmentVerdict.ALIGNED,
                reason="native_frames_match_moving_reference",
                examined_frames=self.next_temporal,
                informative_frames=self.timing_informative,
                supporting_frames=self.timing_aligned,
            )
        else:
            temporal = AxisDiagnostic(
                verdict=AlignmentVerdict.INSUFFICIENT_EVIDENCE,
                reason="insufficient_distinct_motion",
                examined_frames=self.next_temporal,
                informative_frames=self.timing_informative,
                supporting_frames=self.timing_aligned,
            )
        return AlignmentReport(
            spatial=spatial,
            temporal=temporal,
            source_size=self.source_size,
            spatial_probe_size=self.spatial_size,
            spatial_tolerance_px=self.tolerance,
            temporal_probe_size=self.temporal_size,
            temporal_max_lag_frames=MAX_LAG,
        )

    def _check_timing(self) -> None:
        index = self.next_temporal
        self.next_temporal += 1
        center = next(sample for sample in self.window if sample.index == index)
        comparisons = []
        for sample in self.window:
            if sample.index == index or abs(sample.index - index) > MAX_LAG:
                continue
            area = center.preserve & sample.preserve
            if np.count_nonzero(area) < 64 or _mae(center.reference, sample.reference, area) < 1.5:
                continue
            direct = _mae(center.output, center.reference, area)
            alternate = _mae(center.output, sample.reference, area)
            comparisons.append((sample.index - index, direct, alternate))
        if not comparisons:
            return
        self.timing_informative += 1
        offset, direct, alternate = min(comparisons, key=lambda item: item[2])
        if direct - alternate >= 1 and alternate <= 0.60 * direct:
            self.timing_hits += 1
            strong_frame = direct - alternate >= 2 and alternate <= min(0.75, 0.15 * direct)
            repeated_lag = self.last_lag == (index - 1, offset)
            self.temporal_mismatch |= strong_frame or repeated_lag
            self.last_lag = (index, offset)
        elif all(direct + 0.5 < alternate for _, direct, alternate in comparisons):
            self.timing_aligned += 1

    def _spatial_report(self) -> AxisDiagnostic:
        informative = sum(obs.informative for obs in self.spatial)
        aligned = sum(obs.aligned for obs in self.spatial)
        offsets = [obs.displacement for obs in self.spatial if obs.displacement is not None]
        consistent = max(
            (
                sum(np.max(np.abs(offset - other)) <= max(1.5, self.tolerance) for other in offsets)
                for offset in offsets
            ),
            default=0,
        )
        if consistent >= 2 or any(obs.strong for obs in self.spatial):
            verdict, reason, support = (
                AlignmentVerdict.MISALIGNED,
                "verified_spatial_transform",
                consistent,
            )
        elif (
            not offsets
            and not self.unresolved_spatial
            and aligned >= max(2, ceil(len(self.spatial) * 0.80))
        ):
            verdict, reason, support = (
                AlignmentVerdict.ALIGNED,
                "consistent_native_geometry",
                aligned,
            )
        else:
            verdict, reason, support = (
                AlignmentVerdict.INSUFFICIENT_EVIDENCE,
                "inconclusive_spatial_evidence",
                aligned,
            )
        return AxisDiagnostic(
            verdict=verdict,
            reason=reason,
            examined_frames=len(self.spatial),
            informative_frames=informative,
            supporting_frames=support,
        )


def _spatial_observation(
    sample: Sample,
    source_size: tuple[int, int],
    tolerance: float,
    suspect: bool,
) -> SpatialObservation:
    clean, output, area = sample.reference, sample.output, sample.preserve
    if min(clean.shape) < 16 or np.count_nonzero(area) < 128:
        return SpatialObservation()
    corners = cv2.goodFeaturesToTrack(clean, 50, 0.02, 5, mask=area.astype(np.uint8))
    if corners is None or len(corners) < 8:
        return SpatialObservation()
    if not suspect and _mae(clean, output, area) <= 1:
        return SpatialObservation(informative=True, aligned=True)

    size = (output.shape[1], output.shape[0])
    window = cv2.createHanningWindow(size, cv2.CV_32F)
    shift, response = cv2.phaseCorrelate(clean - clean.mean(), output - output.mean(), window)
    if response >= 0.25 and np.isfinite(shift).all():
        translation = np.eye(2, 3, dtype=np.float32)
        translation[:, 2] = shift
        evidence = _confirmed_transform(sample, translation, source_size, tolerance, suspect)
        if evidence.displacement is not None or evidence.aligned:
            return evidence
    try:
        correlation, matrix = cv2.findTransformECC(
            clean,
            output,
            np.eye(2, 3, dtype=np.float32),
            cv2.MOTION_AFFINE,
            (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 40, 1e-4),
            area.astype(np.uint8),
            5,
        )
    except cv2.error:
        return SpatialObservation(informative=True)
    if np.isfinite(matrix).all() and correlation >= 0.85:
        return _confirmed_transform(sample, matrix, source_size, tolerance, suspect)
    return SpatialObservation(informative=True)


def _confirmed_transform(
    sample: Sample,
    matrix: np.ndarray,
    source_size: tuple[int, int],
    tolerance: float,
    suspect: bool,
) -> SpatialObservation:
    height, width = sample.output.shape
    size = (width, height)
    corners = np.array(
        [[0, 0, 1], [width - 1, 0, 1], [0, height - 1, 1], [width - 1, height - 1, 1]]
    )
    displacement = (corners @ matrix.T - corners[:, :2]) * (np.array(source_size) / size)
    movement = np.linalg.norm(displacement, axis=1).max()
    overlap = (
        cv2.warpAffine(
            sample.preserve.astype(np.uint8),
            matrix,
            size,
            flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP,
        ).astype(bool)
        & sample.preserve
    )
    if np.count_nonzero(overlap) < 0.75 * np.count_nonzero(sample.preserve):
        return SpatialObservation(informative=True)
    aligned = cv2.warpAffine(
        sample.output, matrix, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )
    before = _mae(sample.reference, sample.output, overlap)
    after = _mae(sample.reference, aligned, overlap)
    if movement >= tolerance and before - after >= 0.5 and after <= 0.60 * before:
        return SpatialObservation(
            True, displacement=displacement, strong=suspect and after <= 0.30 * before
        )
    if movement < tolerance and not suspect and before <= 2:
        return SpatialObservation(informative=True, aligned=True)
    return SpatialObservation(informative=True)
