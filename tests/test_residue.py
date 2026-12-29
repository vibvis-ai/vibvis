import json
from fractions import Fraction

import cv2
import numpy as np
import pytest

from vibvis.cli import main
from vibvis.dataset import GLYPH
from vibvis.residue import project
from vibvis.video import capture, video_writer


def sample():
    clean = np.full((96, 224, 3), 64, np.uint8)
    mask = np.zeros(clean.shape[:2], bool)
    mask[16:72, 16:200] = GLYPH
    marked = clean.copy()
    marked[mask] = 192
    return clean, marked, mask


@pytest.mark.parametrize("amount", [-0.25, 0, 0.25, 0.5, 0.75, 1, 1.25])
def test_known_signal_is_not_clipped(amount):
    a, b, mask = sample()
    c = a.copy()
    c[mask] = 64 + round(amount * 128)
    row = project(a, b, c, mask)
    assert row["raw"] == pytest.approx(amount)
    assert row["valid_pixels"] == mask.sum()


def test_partial_and_unknown_pixels():
    a, b, mask = sample()
    c = b.copy()
    c[:, 96:] = a[:, 96:]
    result = project(a, b, c, mask)
    assert result["raw"] == pytest.approx(mask[:, :96].sum() / mask.sum())
    assert {t["raw"] for t in result["tiles"]} == {0, 1}
    assert project(a, b, c, mask & False)["reason"] == "empty_mask"
    weak = a.copy()
    weak[mask] += 2
    assert project(a, weak, c, mask)["reason"] == "weak_signal"
    c[mask] = (0, 255, 0)
    assert project(a, b, c, mask)["reason"] == "poor_fit"
    b[:, :96] = a[:, :96]
    mixed = project(a, b, b, mask)
    assert 0 < mixed["valid_pixels"] < mask.sum()
    assert mixed["raw"] is None


def test_local_measurement_cannot_exclude_migration():
    a, b, mask = sample()
    a, b = [np.pad(x, ((0, 0), (0, 224), (0, 0)), constant_values=64) for x in (a, b)]
    target = np.pad(mask, ((0, 0), (0, 224)))
    moved = np.roll(b, 224, axis=1)
    row = project(a, b, moved, target)
    assert row["raw"] == 0
    assert row["outside_changed_pixels"] >= mask.sum()


def test_flash_and_missing_frame_on_encoded_timeline(tmp_path, capsys):
    rng = np.random.default_rng(101)
    clean = rng.integers(55, 130, (8, 96, 224, 3), dtype=np.uint8)
    mask = sample()[2]
    marked = clean.copy()
    marked[:, mask] = 230
    flash = clean.copy()
    flash[3] = marked[3]

    def encode(name, frames):
        path = tmp_path / (name + ".mp4")
        with video_writer(path, 224, 96, Fraction(12)) as out:
            for frame in frames:
                out.write(frame.tobytes())
        return str(path)

    a, b, c, d, shifted = [
        encode(name, seq)
        for name, seq in [
            ("clean", clean),
            ("marked", marked),
            ("flash", flash),
            ("short", flash[:-1]),
            ("shifted", np.concatenate((clean[:1], clean[:-1]))),
        ]
    ]
    np.savez(tmp_path / "alpha.npz", alpha=np.repeat(mask[None], 8, axis=0).astype(np.uint8) * 255)
    assert main(["residue", a, b, c, d, shifted, "--mask", str(tmp_path / "alpha.npz")]) == 0
    report = json.loads(capsys.readouterr().out)
    row, short, offset = report["outputs"]
    assert offset["reason"] == "content_mismatch" and not offset["frames"]
    assert short["reason"] == "spec_mismatch" and not short["frames"]
    assert row["frames"][3]["time"] == 0.25
    assert row["frames"][3]["raw"] == pytest.approx(1, abs=0.08)
    assert abs(row["frames"][2]["raw"]) < 0.08
    assert "score" not in row


def test_local_blur_is_not_a_clean_control():
    clean, marked, mask = sample()
    blurred = cv2.GaussianBlur(marked, (17, 17), 4)
    result = project(clean, marked, blurred, mask)
    assert result["outside_changed_pixels"] > 0
    assert any(t["raw"] > 0 for t in result["tiles"])


def test_reencoded_static_controls(tmp_path, capsys):
    clean, marked, mask = sample()

    def encode(name, image):
        path = tmp_path / (name + ".mp4")
        with video_writer(path, 224, 96, Fraction(12)) as out:
            for _ in range(5):
                out.write(image.tobytes())
        return str(path)

    a = encode("clean", clean)
    b = encode("marked", marked)
    c = str(tmp_path / "reencoded.mp4")
    capture("ffmpeg", "-v", "error", "-i", b, "-c:v", "libx264", "-crf", "25", c)
    path = tmp_path / "target.png"
    path.write_bytes(cv2.imencode(".png", mask.astype(np.uint8) * 255)[1].tobytes())
    assert main(["residue", a, b, a, b, c, "--mask", str(path)]) == 0
    rows = json.loads(capsys.readouterr().out)["outputs"]
    for row, raw in zip(rows, (0, 1, 1), strict=True):
        assert row["reason"] == "alignment_unverified"
        assert all(f["raw"] == pytest.approx(raw, abs=0.05) for f in row["frames"])
