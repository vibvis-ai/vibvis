import numpy as np
import pytest

from vibvis.residue import project
from vibvis.validation import SCENES, fixture, summarize, validate, variants


@pytest.mark.parametrize("scene", SCENES)
def test_control_truth(scene):
    a, b, mask, outputs, truth = fixture(scene)
    assert len(truth) == len(outputs) == 48
    assert len({t["index"] for t in truth}) == 48
    assert sum(t["kind"] == "flash" and t["expected"] == 1 for t in truth) == 1
    assert all(t["expected"] is None for t in truth if t["kind"] in ("moved", "redrawn"))
    for frame, t in zip(outputs, truth, strict=True):
        i = t["index"]
        result = project(a[i], b[i], frame, mask)
        if t["kind"] == "moved":
            assert np.array_equal(frame[mask], a[i][mask])
            if scene != "low_contrast":
                assert result["outside_changed_pixels"] >= mask.sum()
        if scene == "low_contrast":
            assert result["raw"] is None
        elif t["expected"] is not None:
            assert result["raw"] == pytest.approx(t["expected"], abs=0.02)


def test_no_false_zero_or_hidden_denominator():
    truth = [dict(kind="level", index=i, expected=0.5) for i in range(3)]
    row = dict(
        reason="incomplete_signal",
        frames=[
            dict(index=i, raw=v, outside_changed_pixels=0) for i, v in enumerate((0.4, None, 0.5))
        ],
    )
    summary = summarize(row, truth)
    assert summary["measured"] == 2 and summary["total"] == 3
    assert summary["mae"] == pytest.approx(0.05)
    missing = summarize(dict(reason="content_mismatch", frames=[]), truth)
    assert missing["mae"] is None and missing["total"] == 3 and missing["measured"] == 0
    with pytest.raises(ValueError):
        summarize(dict(reason=None, frames=row["frames"][:2]), truth)


def test_no_overwrite(tmp_path):
    with pytest.raises(FileExistsError):
        validate(tmp_path)


def test_native_pair_only_replaces_spatial_challenges():
    a, _, _, output, truth = fixture("pan")
    native, labels = variants(a, output, truth)["native"]
    assert np.array_equal(native[:36], output[:36])
    assert np.array_equal(native[36:], a[36:])
    assert labels[:36] == truth[:36]
    assert all(t["kind"] == "clean" for t in labels[36:])
    assert truth[-1]["kind"] == "redrawn"


def test_encoded_report_keeps_truth_and_identity(tmp_path, monkeypatch):
    import json

    from vibvis import validation

    monkeypatch.setattr(validation, "SCENES", ("pan",))
    folder = tmp_path / "run"
    validate(folder)
    summary = json.loads((folder / "summary.json").read_bytes())
    report = json.loads((folder / "pan" / "measurements.json").read_bytes())
    assert len(summary["results"]) == len(report["outputs"]) == 4
    for row, record in zip(summary["results"], report["outputs"], strict=True):
        assert row["file"] == record["name"]
        assert row["total"] == 30 and row["measured"] <= row["total"]
        assert len(row["observations"]) == 48
        assert row["observations"][33]["expected"] == 1
        assert row["observations"][36]["kind"] == (
            "clean" if row["variant"] == "native" else "moved"
        )
        if row["variant"] == "native" and row["crf"] == 16:
            assert row["measured"] >= 25 and row["mae"] < 0.05
