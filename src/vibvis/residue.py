"""Experimental known-position signal measurement on the original timeline."""

from contextlib import ExitStack, closing
from itertools import zip_longest

import numpy as np

from vibvis.alignment import AlignmentCheck
from vibvis.analysis import Clip, mask_source
from vibvis.metrics import edge_kernel, split_regions
from vibvis.models import AlignmentVerdict
from vibvis.storage import sha256_file
from vibvis.video import VideoError, decoded_frames, media_version

PROTOCOL = "vibvis-projection-experimental-v1"
TILE = 16
MIN_SIGNAL_RMS = 8
MAX_FIT_RMS = 18
OUTSIDE_CHANGE = 32


def _tile(a, b, c):
    signal = b.astype(np.float64) - a
    delta = c.astype(np.float64) - a
    power = float(np.mean(signal**2))
    raw = float(np.mean(delta * signal) / power) if power else None
    fit = float(np.sqrt(np.mean((delta - (raw or 0) * signal) ** 2)))
    reason = None
    if power < MIN_SIGNAL_RMS**2:
        reason = "weak_signal"
    elif fit > MAX_FIT_RMS:
        reason = "poor_fit"
    return dict(pixels=len(a), raw=raw, signal_rms=power**0.5, fit_rms=fit, reason=reason)


def project(clean, marked, output, target):
    """Retain each raw tile projection, including negative and out-of-range values."""
    if (
        clean.shape != marked.shape
        or clean.shape != output.shape
        or clean.shape != (*target.shape, 3)
        or target.ndim != 2
        or any(x.dtype != np.uint8 for x in (clean, marked, output))
    ):
        raise ValueError("Expected matching uint8 BGR frames and a 2D target")
    target = target > 0
    changed = np.any(np.abs(output.astype(np.int16) - clean) >= OUTSIDE_CHANGE, axis=2)
    outside = int(np.count_nonzero(changed & ~target))
    y, x = np.nonzero(target)
    cols = (target.shape[1] + TILE - 1) // TILE
    cells = (y // TILE) * cols + x // TILE
    tiles = []
    for cell in np.unique(cells):
        top, left = divmod(int(cell), cols)
        top *= TILE
        left *= TILE
        box = np.s_[top : top + TILE, left : left + TILE]
        selected = target[box]
        tile = _tile(clean[box][selected], marked[box][selected], output[box][selected])
        tiles.append(dict(x=left, y=top, **tile))
    valid = sum(t["pixels"] for t in tiles if not t["reason"])
    reason = next((t["reason"] for t in tiles if t["reason"]), None) if tiles else "empty_mask"
    raw = None if reason else sum(t["raw"] * t["pixels"] for t in tiles) / valid
    return dict(
        raw=raw,
        reason=reason,
        tiles=tiles,
        pixels=len(y),
        valid_pixels=valid,
        outside_changed_pixels=outside,
    )


def _measure(ref, marked, output, masks):
    diffs = {"marked": ref.differences(marked), "output": ref.differences(output)}
    row = dict(**output.metadata(), differences=diffs, frames=[], alignment={}, reason=None)
    if any(diffs.values()):
        row["reason"] = "spec_mismatch"
        return row
    spec = ref.spec
    checks = {k: AlignmentCheck(spec.frames, spec.width, spec.height) for k in diffs}
    kernel = edge_kernel(spec.height)
    with ExitStack() as stack:
        streams = [
            stack.enter_context(closing(decoded_frames(c.path, c.spec)))
            for c in (ref, marked, output)
        ]
        alpha = masks()
        if hasattr(alpha, "close"):
            stack.callback(alpha.close)
        for i, (a, b, c, mask, time) in enumerate(zip_longest(*streams, alpha, ref.times)):
            if any(z is None for z in (a, b, c, mask, time)):
                raise VideoError("Incomplete frame series")
            target = mask > 0
            background = split_regions(target, kernel)[2]
            checks["marked"].add(i, a, b, background)
            checks["output"].add(i, a, c, background)
            row["frames"].append(dict(index=i, time=float(time), **project(a, b, c, target)))
    reports = {k: check.report() for k, check in checks.items()}
    row["alignment"] = {k: report.model_dump(mode="json") for k, report in reports.items()}
    axes = {
        axis.verdict for report in reports.values() for axis in (report.spatial, report.temporal)
    }
    if AlignmentVerdict.MISALIGNED in axes:
        row.update(reason="content_mismatch", frames=[])
    elif AlignmentVerdict.INSUFFICIENT_EVIDENCE in axes:
        row["reason"] = "alignment_unverified"
    elif any(f["reason"] for f in row["frames"]):
        row["reason"] = "incomplete_signal"
    return row


def analyze_residue(reference, marked, outputs, mask):
    ref = Clip.open(reference)
    control = Clip.open(marked)
    masks = mask_source(mask, ref)
    return dict(
        protocol=PROTOCOL,
        ffmpeg=media_version("ffmpeg"),
        ffprobe=media_version("ffprobe"),
        reference=ref.metadata(),
        marked=control.metadata(),
        mask=dict(name=mask.name, sha256=sha256_file(mask)),
        outputs=[_measure(ref, control, Clip.open(path), masks) for path in outputs],
    )
