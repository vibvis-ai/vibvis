"""Render an offline, three-instant comparison from the reviewed Real Mini clips."""

import argparse
import json
from contextlib import closing
from fractions import Fraction
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

import cv2
import numpy as np
from skimage.metrics import structural_similarity

from vibvis.dataset import load_alpha
from vibvis.metrics import edge_kernel, split_regions
from vibvis.mini import KINDS, MANIFEST_SHA, SCENES, validate_pack
from vibvis.storage import sha256_file
from vibvis.video import decoded_frames, media_version, probe, video_writer

STILLS = (12, 60, 108)


def save(path, frame):
    ok, content = cv2.imencode(".webp", frame, [cv2.IMWRITE_WEBP_QUALITY, 95])
    if not ok:
        raise ValueError("Failed to encode still")
    with path.open("xb") as f:
        f.write(content.tobytes())


def compare(a, b, mask):
    target = mask > 0
    outside = split_regions(target, edge_kernel(720))[2]
    valid = cv2.erode(
        outside.astype(np.uint8),
        np.ones((7, 7), np.uint8),
        borderType=cv2.BORDER_CONSTANT,
        borderValue=0,
    ).astype(bool)

    def gray(x):
        return cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32)

    _, ssim = structural_similarity(gray(a), gray(b), data_range=255, win_size=7, full=True)
    ssim = np.clip(ssim, -1, 1)

    def blocks(x):
        return x.reshape(8, 90, 8, 160).sum(axis=(1, 3), dtype=np.float64).ravel()

    means = blocks(ssim * valid) / np.maximum(blocks(valid), 1)
    tiles = [
        round(float(x), 5) if allowed else None
        for x, allowed in zip(means, blocks(~outside) == 0, strict=True)
    ]
    heat = cv2.applyColorMap(
        np.rint(np.sqrt(np.clip(1 - ssim, 0, 1)) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO
    )
    heat[~valid] = (110, 102, 98)
    return dict(
        background=round(float(ssim[valid].mean()), 5),
        tiles=tiles,
        target_mae=round(float(cv2.absdiff(a, b)[target].mean()), 3),
    ), heat


def samples(path):
    with closing(decoded_frames(path, probe(path))) as stream:
        return {i: a for i, a in enumerate(stream) if i in STILLS}


def restore(path, alpha, output):
    # Only the marked input and its known artificial glyph mask enter this baseline.
    with (
        closing(decoded_frames(path, probe(path))) as stream,
        video_writer(output, 1280, 720, Fraction(24)) as writer,
    ):
        for frame, mask in zip(stream, alpha, strict=True):
            area = cv2.dilate((mask > 0).astype(np.uint8), np.ones((3, 3), np.uint8))
            writer.write(cv2.inpaint(frame, area, 3, cv2.INPAINT_TELEA).tobytes())


def case_data(folder, scene, kind, refs, assets):
    prefix = f"{scene}-{kind}"
    alpha = load_alpha(folder / f"{kind}-alpha.npz", (120, 720, 1280))
    path = folder / f"{kind}.mp4"
    out = assets / f"{prefix}.mp4"
    copyfile(path, assets / f"{prefix}-input.mp4")
    restore(path, alpha, out)
    marked = samples(path)
    restored = samples(out)
    rows = []
    for i in STILLS:
        mask = alpha[i]
        x, y, w, h = cv2.boundingRect(mask)
        record = dict(frame=i, box=[x, y, w, h])
        for key, image in [("input", marked[i]), ("result", restored[i])]:
            record[key], heat = compare(refs[i], image, mask)
            save(assets / f"{prefix}-{i}-{key}.webp", image)
            save(assets / f"{prefix}-{i}-{key}-heat.webp", heat)
        rows.append(record)
    return dict(samples=rows, output_sha256=sha256_file(out))


def prepare(root, dest):
    validate_pack(root)
    dest.mkdir(parents=True)
    assets = dest / "assets"
    assets.mkdir()
    records = {}
    for scene in SCENES:
        folder = root / scene
        refs = samples(folder / "reference.mp4")
        for i, frame in refs.items():
            save(assets / f"{scene}-{i}.webp", frame)
        for kind in KINDS:
            records[f"{scene}-{kind}"] = case_data(folder, scene, kind, refs, assets)
        print(scene, flush=True)
    info = dict(
        version="mini-controls-v1",
        manifest=MANIFEST_SHA,
        opencv=cv2.__version__,
        ffmpeg=media_version("ffmpeg"),
        cases=records,
    )
    (dest / "observations.json").write_text(json.dumps(info, allow_nan=False), encoding="utf8")
    return info


def render(dest, info):
    template = Path(__file__).with_name("showcase.html").read_text(encoding="utf8")
    text = template.replace("__CASES__", json.dumps(info["cases"], allow_nan=False))
    with (dest / "index.html").open("x", encoding="utf8") as f:
        f.write(text)


def pack_report(dest):
    archive = dest.with_name(dest.name + ".zip")
    names = ["index.html", "observations.json"]
    for scene in SCENES:
        names.extend(f"assets/{scene}-{i}.webp" for i in STILLS)
        for kind in KINDS:
            names.append(f"assets/{scene}-{kind}.mp4")
            names.append(f"assets/{scene}-{kind}-input.mp4")
            names.extend(
                f"assets/{scene}-{kind}-{i}-{role}.webp"
                for i in STILLS
                for role in ("input", "result", "input-heat", "result-heat")
            )
    with ZipFile(archive, "x") as z:
        for name in names:
            z.write(dest / name, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.destination.with_name(args.destination.name + ".zip").exists():
        parser.error("Select a fresh directory and ZIP name")
    render(args.destination, prepare(args.dataset, args.destination))
    pack_report(args.destination)
