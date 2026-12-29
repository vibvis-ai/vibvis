"""Reproducible offline stress tests for known-overlay projection."""

import argparse
import json
from pathlib import Path
from statistics import mean

import cv2
import numpy as np

from vibvis.dataset import GLYPH
from vibvis.residue import PROTOCOL, analyze_residue
from vibvis.video import ENCODER_ARGS, capture, media_version

VERSION = "projection-controls-v2"
SCENES = ("pan", "shapes", "still", "low_contrast")
LEVELS = (0, 0.25, 0.5, 0.75, 1)
H, W = 216, 384


def _backgrounds(scene):
    if scene not in SCENES:
        raise ValueError("Unknown scene")
    rng = np.random.default_rng(1049 + SCENES.index(scene))
    y, x = np.indices((H, W))
    texture = cv2.resize(rng.integers(35, 175, (42, 72, 3), dtype=np.uint8), (W, H))
    for i in range(48):
        if scene == "shapes":
            image = np.full((H, W, 3), 68, np.uint8)
            for j in range(18):
                center = ((37 * j + 7 * i) % W, (53 * j + 2 * i) % H)
                cv2.circle(image, center, 18, (150, 115 + 3 * j, 80), -1)
        elif scene == "still":
            image = texture
        elif scene == "low_contrast":
            image = np.repeat(
                (235 + ((x + 3 * i) // 18 + y // 11) % 2 * 15).astype(np.uint8)[..., None],
                3,
                axis=2,
            )
        else:
            image = np.roll(texture, 5 * i, axis=1)
        yield image


def fixture(scene):
    clean = np.stack(list(_backgrounds(scene)))
    mask = np.zeros((H, W), bool)
    mask[32:88, 96:280] = GLYPH
    marked = clean.copy()
    marked[:, mask] = 255 if scene != "low_contrast" else clean[:, mask] + 3
    moved = np.roll(mask, 96, axis=0)
    output = clean.copy()
    truth = []
    for i, frame in enumerate(output):
        expected = None
        if i < 30:
            kind = "level"
            # Rotate the order so each level occurs throughout the clip.
            expected = LEVELS[(i + i // 5) % 5]
        elif i < 36:
            kind = "flash"
            expected = float(i == 33)
        elif i < 42:
            kind = "moved"
            frame[moved] = 255 if scene != "low_contrast" else frame[moved] + 3
        else:
            kind = "redrawn"
            frame[mask] = (15, 230, 35)
        if expected is not None:
            frame[mask] = np.rint((1 - expected) * clean[i, mask] + expected * marked[i, mask])
        truth.append(dict(index=i, kind=kind, expected=expected))
    return clean, marked, mask, output, truth


def variants(clean, output, truth):
    """The paired control removes the spatial challenges, preserving the timing and flash."""
    native = output.copy()
    native_truth = []
    for t in truth:
        if t["kind"] in ("moved", "redrawn"):
            native[t["index"]] = clean[t["index"]]
            t = dict(t, kind="clean", expected=0.0)
        native_truth.append(t)
    return {"native": (native, native_truth), "stress": (output, truth)}


def summarize(row, truth):
    """Keep every expected level in the denominator, even when no estimates exist."""
    frames = row["frames"]
    if frames and [f["index"] for f in frames] != [t["index"] for t in truth]:
        raise ValueError("Incomplete or reordered timeline")
    levels = [t for t in truth if t["kind"] == "level"]
    errors = []
    observations = []
    for t in truth:
        f = frames[t["index"]] if frames else None
        value = f["raw"] if f else None
        observations.append(
            dict(**t, raw=value, outside=f["outside_changed_pixels"] if f else None)
        )
        if value is not None and t["kind"] == "level":
            errors.append(value - t["expected"])
    return dict(
        reason=row["reason"],
        total=len(levels),
        measured=len(errors),
        mae=mean(map(abs, errors)) if errors else None,
        bias=mean(errors) if errors else None,
        observations=observations,
    )


def _encode(path, frames, crf):
    args = list(ENCODER_ARGS)
    args[args.index("-crf") + 1] = str(crf)
    raw = path.with_suffix(".bgr")
    with raw.open("xb") as stream:
        frames.tofile(stream)
    try:
        capture(
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "rawvideo",
            "-pixel_format",
            "bgr24",
            "-video_size",
            f"{W}x{H}",
            "-framerate",
            "24",
            "-i",
            str(raw),
            *args,
            str(path),
        )
    finally:
        raw.unlink()


def _write(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def validate(directory):
    directory.mkdir(parents=True, exist_ok=False)
    results = []
    for scene in SCENES:
        clean, marked, mask, output, truth = fixture(scene)
        case = directory / scene
        case.mkdir()
        ref = case / "reference.mp4"
        control = case / "marked.mp4"
        target = case / "target.png"
        target.write_bytes(cv2.imencode(".png", mask.astype(np.uint8) * 255)[1].tobytes())
        _encode(ref, clean, 16)
        _encode(control, marked, 16)
        pairs = variants(clean, output, truth)
        outputs = {}
        for label, (frames, _) in pairs.items():
            for crf in (16, 30):
                path = case / f"{label}-{crf}.mp4"
                _encode(path, frames, crf)
                outputs[label, crf] = path
        report = analyze_residue(ref, control, outputs.values(), target)
        _write(case / "measurements.json", report)
        for (label, crf), row in zip(outputs, report["outputs"], strict=True):
            results.append(
                dict(
                    scene=scene,
                    variant=label,
                    crf=crf,
                    file=row["name"],
                    **summarize(row, pairs[label][1]),
                )
            )
    summary = dict(
        version=VERSION,
        protocol=PROTOCOL,
        ffmpeg=media_version("ffmpeg"),
        numpy=np.__version__,
        opencv=cv2.__version__,
        results=results,
    )
    _write(directory / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="New local directory for synthetic clips and evidence"
    )
    args = parser.parse_args()
    try:
        run = validate(args.directory)
    except FileExistsError:
        parser.error("Choose a new directory")
    for row in run["results"]:
        print(
            row["scene"],
            row["variant"],
            row["crf"],
            f"{row['measured']}/{row['total']}",
            row["reason"] or "measured",
        )
    print(args.directory / "summary.json")


if __name__ == "__main__":
    main()
