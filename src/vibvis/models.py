from enum import StrEnum
from pathlib import PureWindowsPath
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)


def relative_uri(value: str) -> str:
    parts = value.split("/")
    if any(char in '\\:*?"<>|%#' or ord(char) < 32 for char in value) or any(
        part in {"", ".", ".."} or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        for part in parts
    ):
        raise ValueError("artifact URI must be a portable relative path")
    return value


URI = Annotated[str, AfterValidator(relative_uri)]
ID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]
SHA256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


Rating = Annotated[int, Field(ge=0, le=5)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TaskType(StrEnum):
    WATERMARK = "watermark"
    PRODUCT_REPLACEMENT = "product_replacement"


class Track(StrEnum):
    AUTO = "auto"
    MASK = "mask"
    MANUAL = "manual"


class ScoreOutcome(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    OUTPUT_FAILED = "output_failed"
    INSUFFICIENT_DATA = "insufficient_data"
    EVALUATOR_ERROR = "evaluator_error"


class AlignmentVerdict(StrEnum):
    MISALIGNED = "misaligned"
    ALIGNED = "aligned"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class AxisDiagnostic(Record):
    verdict: AlignmentVerdict
    reason: ID
    examined_frames: Annotated[int, Field(ge=0)]
    informative_frames: Annotated[int, Field(ge=0)]
    supporting_frames: Annotated[int, Field(ge=0)]


class AlignmentReport(Record):
    spatial: AxisDiagnostic
    temporal: AxisDiagnostic
    source_size: tuple[int, int]
    spatial_probe_size: tuple[int, int]
    spatial_tolerance_px: float
    temporal_probe_size: tuple[int, int]
    temporal_max_lag_frames: int


class Rights(Record):
    evaluate: bool
    remote_upload: bool = False
    publish: bool = False


class Case(Record):
    id: ID
    task_type: TaskType
    dataset_version: ID
    source_id: ID
    rights_ref: Text
    rights: Rights
    input_uri: URI
    target_refs: tuple[URI, ...] = ()
    ground_truth_uri: URI | None = None
    mask_uri: URI | None = None
    spec: dict[str, JsonValue] = Field(default_factory=dict)
    instruction: Text | None = None
    seed: Annotated[int, Field(ge=0, lt=2**64)] | None = None
    hashes: dict[URI, SHA256] = Field(default_factory=dict)
    tracks: Annotated[tuple[Track, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def distinct_artifact_roles(self) -> "Case":
        input_roles = (self.input_uri, *self.target_refs)
        editable = (*input_roles, self.mask_uri)
        if self.mask_uri in input_roles or self.ground_truth_uri in [
            uri for uri in editable if uri is not None
        ]:
            raise ValueError("reference, mask, and editable media must have distinct URIs")
        if Track.MASK in self.tracks and self.mask_uri is None:
            raise ValueError("mask track requires a mask URI")
        return self


class Run(Record):
    run_id: ID
    metric_version: ID = "vibvis-regions-v1"


class Metric(Record):
    run_id: ID
    metric_key: ID
    region: ID
    value: float | None
    unit: Text
    metric_version: ID
    null_reason: Text | None = None
    perfect: bool = False
    effective_frames: Annotated[int, Field(ge=0)] | None = None
    tail_percentile: Literal[5, 95] | None = None
    tail_value: float | None = None
    tail_perfect: bool = False

    @property
    def available(self) -> bool:
        return self.value is not None or self.perfect

    @model_validator(mode="after")
    def validate_null(self) -> "Metric":
        if self.value is None:
            if self.perfect == (self.null_reason is not None):
                raise ValueError("a null metric must specify either perfection or a reason")
        elif self.null_reason is not None:
            raise ValueError("a numeric metric cannot have a null reason")
        if self.tail_percentile is None and (self.tail_value is not None or self.tail_perfect):
            raise ValueError("a tail measurement requires its percentile")
        if self.tail_perfect and self.tail_value is not None:
            raise ValueError("a perfect infinite tail must use a null value")
        return self


class MetricAssessment(Record):
    metrics: tuple[Metric, ...]
    problem: (
        Literal[
            ScoreOutcome.OUTPUT_FAILED, ScoreOutcome.INSUFFICIENT_DATA, ScoreOutcome.EVALUATOR_ERROR
        ]
        | None
    ) = None
    reason: ID | None = None
    alignment: AlignmentReport | None = None


class DatasetManifest(Record):
    dataset_version: ID
    seed: Annotated[int, Field(ge=0, lt=2**64)]
    ffmpeg_version: Text
    ffprobe_version: Text
    numpy_version: Text
    encoder_args: tuple[str, ...]
    mask_format: Literal["npz-alpha-uint8-fhw"] = "npz-alpha-uint8-fhw"
    cases: tuple[Case, ...]
