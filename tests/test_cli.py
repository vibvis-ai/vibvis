import json
from fractions import Fraction

import numpy as np
import pytest

from vibvis.cli import main
from vibvis.video import capture, video_writer


def clip(path, indices=range(8), width=96):
    with video_writer(path, width, 80, Fraction(12)) as stream:
        for i in indices:
            stream.write(np.full((80, width, 3), 22 * i, dtype=np.uint8).tobytes())
    return str(path)


def test_multiple_outputs(tmp_path, capsys):
    ref = clip(tmp_path / "ref.mp4")
    short = clip(tmp_path / "short.mp4", range(7))
    long = clip(tmp_path / "long.mp4", range(9))
    shifted = clip(tmp_path / "offset.mp4", [0, 0, 1, 2, 3, 4, 5, 6])
    report = tmp_path / "review.html"
    assert main(["compare", ref, ref, short, long, shifted, "--report", str(report)]) == 0
    data = json.loads(capsys.readouterr().out)
    same, less, more, offset = data["outputs"]
    assert same["metrics"]["full"]["ssim"]["value"] == 1
    assert same["metrics"]["full"]["psnr"]["perfect"]
    assert less["frame_delta"] == -1 and more["frame_delta"] == 1
    assert not less["metrics"] and "frames" in more["differences"]
    assert offset["reason"] == "content_timing_mismatch" and not offset["metrics"]
    html = report.read_text(encoding="utf-8")
    assert "data:image/jpeg" in html and "data:video/mp4" not in html
    assert str(tmp_path) not in html
    assert main(["compare", ref, ref, "--report", str(report)]) != 0
    assert report.read_text(encoding="utf-8") == html


def test_inspect_and_timestamps(tmp_path, capsys):
    ref = clip(tmp_path / "a.mp4")
    out = tmp_path / "b.mp4"
    capture(
        "ffmpeg",
        "-v",
        "error",
        "-i",
        ref,
        "-vf",
        r"settb=1/120,setpts=10*N+4*eq(N\,2)",
        "-c:v",
        "libx264",
        "-fps_mode",
        "passthrough",
        "-enc_time_base",
        "1/120",
        "-video_track_timescale",
        "120",
        str(out),
    )
    assert main(["inspect", ref, str(out)]) == 0
    row = json.loads(capsys.readouterr().out)["outputs"][0]
    assert row["frame_delta"] == 0 and "timestamps" in row["differences"]


def test_audio_and_size(tmp_path, capsys):
    ref = clip(tmp_path / "source.mp4")
    other = clip(tmp_path / "crop.mp4", width=80)
    audio = tmp_path / "sound.mp4"
    capture(
        "ffmpeg",
        "-v",
        "error",
        "-i",
        ref,
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=44100:cl=mono",
        "-shortest",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        str(audio),
    )
    assert main(["inspect", ref, other, str(audio)]) == 0
    crop, sound = json.loads(capsys.readouterr().out)["outputs"]
    assert "width" in crop["differences"]
    assert "audio" in sound["differences"]


def test_mask_and_video(tmp_path, capsys):
    ref = clip(tmp_path / "a & b.mp4")
    mask = tmp_path / "mask.npz"
    alpha = np.zeros((8, 80, 96), dtype=np.uint8)
    alpha[:, 20:50, 20:50] = 255
    np.savez_compressed(mask, alpha=alpha)
    report = tmp_path / "review.html"
    args = ["compare", ref, ref, "--mask", str(mask)]
    assert main([*args, "--include-video", "--report", str(report)]) == 0
    row = json.loads(capsys.readouterr().out)["outputs"][0]
    assert set(row["metrics"]) == {"mask", "edge", "preserve"}
    assert row["metrics"]["edge"]["ssim"]["null_reason"] == "no_valid_ssim_windows"
    html = report.read_text(encoding="utf-8")
    assert "data:video/mp4" in html and "a &amp; b.mp4" in html
    np.savez_compressed(mask, alpha=alpha[:2])
    assert main(args) != 0


def test_bad_input(tmp_path):
    bad = tmp_path / "invalid.mp4"
    bad.write_bytes(b"not a video")
    assert main(["inspect", str(bad), str(bad)]) != 0
    assert main(["compare", "https://example.invalid/test.mp4", str(bad)]) != 0


@pytest.mark.parametrize("kind", ["png", "mp4"])
def test_local_masks(tmp_path, capsys, kind):
    import cv2

    ref = clip(tmp_path / "a.mp4")
    mask = tmp_path / f"mask.{kind}"
    if kind == "png":
        cv2.imencode(".png", np.full((80, 96), 255, np.uint8))[1].tofile(mask)
    else:
        clip(mask, [10] * 8)
    assert main(["compare", ref, ref, "--mask", str(mask)]) == 0
    group = json.loads(capsys.readouterr().out)["outputs"][0]["metrics"]
    assert group["mask"]["mae"]["effective_frames"] == 8
    assert group["preserve"]["mae"]["null_reason"] == "empty_region"


def test_synthetic_manifest(tmp_path, capsys):
    import hashlib

    root = tmp_path / "generated"
    args = ["dataset", str(root), "--cases", "W05"]
    assert main(args) == 0
    capsys.readouterr()
    manifest = json.loads((root / "manifest.json").read_text())
    case = manifest["cases"][0]
    assert not case["rights"]["publish"] and not case["rights"]["remote_upload"]
    for uri, digest in case["hashes"].items():
        assert hashlib.sha256((root / uri).read_bytes()).hexdigest() == digest
    assert main(args) != 0
