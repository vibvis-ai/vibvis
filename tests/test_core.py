"""Contract for embedding offline measurements in a Python application."""

import ast
import sys
from pathlib import Path

import numpy as np
import pytest

from vibvis import alignment, metrics, video
from vibvis.models import Run, ScoreOutcome


@pytest.mark.parametrize("module", [alignment, metrics, video])
def test_core_imports_only_measurement_dependencies(module):
    allowed = sys.stdlib_module_names | {"numpy", "skimage", "cv2"}
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module in {"alignment", "models"}
            else:
                assert node.module.split(".")[0] in allowed
        elif isinstance(node, ast.Import):
            assert all(name.name.split(".")[0] in allowed for name in node.names)


@pytest.mark.parametrize("count", [2, 3, 4])
def test_paired_streams_must_match_declared_length(count):
    run = Run(run_id="stream")
    frames = np.full((count, 48, 64, 3), 70, np.uint8)
    alpha = np.zeros(frames.shape[:3], np.uint8)
    alpha[:, 10:30, 15:40] = 180
    output = frames.copy()
    output[1, alpha[1] > 0] += 40
    result = metrics.score_stream(run, zip(frames, output), iter(alpha), (3, 48, 64))
    if count == 3:
        assert result == metrics.score_frames(run, zip(frames, output), alpha)
        assert result.problem is None
        assert len(result.metrics) == 12
    else:
        assert result.problem == ScoreOutcome.EVALUATOR_ERROR
        assert result.reason == "decoded_frame_count_mismatch"
        assert all(not row.available for row in result.metrics)
