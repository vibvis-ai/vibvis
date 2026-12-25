"""Small synthetic packaging fixtures for the product evaluation pipeline."""

from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

from vibvis.models import Case, Rights, TaskType, Track
from vibvis.storage import sha256_file
from vibvis.video import video_writer

PRODUCT_DATASET_VERSION = "product-synthetic-v2"
PRODUCT_SCENES = {
    "R01": "static",
    "R02": "grip_motion",
    "R03": "rotation_occlusion",
    "R04": "logo_closeup",
    "R05": "shot_change",
}
WIDTH, HEIGHT, FPS, FRAMES = 640, 360, 24, 72


def carton(image, center, height, angle, *, target=False):
    """Orthographic front and side panels with a projected label."""
    x, y = center
    w = round(height * 0.56 * np.cos(angle))
    side = round(height * 0.36 * np.sin(angle))
    left = x - (w + side) // 2
    top = y - height // 2
    panel = np.full(
        (height, round(height * 0.56), 3), (126, 92, 26) if target else (46, 93, 214), np.uint8
    )
    cv2.circle(
        panel, (panel.shape[1] // 2, height // 3), height // 6, (210, 238, 250), -1, cv2.LINE_AA
    )
    cv2.putText(
        panel,
        "N7" if target else "A1",
        (height // 13, height * 3 // 4),
        cv2.FONT_HERSHEY_SIMPLEX,
        height / 110,
        (245, 250, 255),
        max(1, height // 64),
        cv2.LINE_AA,
    )
    box = (left, top, w + side, height)
    image[top : top + height, left : left + w] = cv2.resize(
        panel, (w, height), interpolation=cv2.INTER_AREA
    )
    image[top : top + height, left + w : left + w + side] = (
        (85, 57, 18) if target else (32, 59, 155)
    )
    return box


def build_product_case(root: Path, case_id: str, seed: int, rights: Rights) -> Case:
    if not rights.evaluate:
        raise PermissionError("dataset evaluation is not authorized")
    directory = root / case_id
    directory.mkdir()
    refs = []
    for label, angle in (("front", 0), ("quarter", np.pi / 4), ("side", 1.36)):
        image = np.full((400, 400, 3), 247, np.uint8)
        carton(image, (200, 200), 320, angle, target=True)
        uri = f"{case_id}/{label}.png"
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise OSError("reference encoding failed")
        encoded.tofile(root / uri)
        refs.append(uri)
    source = f"{case_id}/input.mp4"
    mask = f"{case_id}/alpha.npz"
    masks = np.zeros((FRAMES, HEIGHT, WIDTH), np.uint8)
    base = np.full((HEIGHT, WIDTH, 3), (228, 235, 242), np.uint8)
    base[259:] = (183, 199, 212)
    rng = np.random.default_rng(seed)
    for x in rng.integers(0, WIDTH, 40):
        cv2.line(base, (int(x), 260), (int(x) - 45, HEIGHT), (175, 190, 204))
    with video_writer(root / source, WIDTH, HEIGHT, Fraction(FPS)) as writer:
        for i, alpha in enumerate(masks):
            frame = base.copy()
            t = i / (FRAMES - 1)
            cut = case_id == "R05" and t >= 0.5
            if cut:
                frame[:259] = (208, 222, 211)
            x, y = (395, 174) if cut else (320, 179)
            height = 310 if case_id == "R04" else 220 if cut else 174
            angle = 0.85 if cut else 1.3 * t if case_id == "R03" else 0.24
            if case_id == "R02":
                x += round(135 * (t - 0.5))
                y -= round(53 * np.sin(np.pi * t))
                cv2.ellipse(frame, (x + 90, y + 35), (124, 43), 8, 0, 360, (124, 161, 207), -1)
            cv2.ellipse(frame, (x, 269), (85, 11), 0, 0, 360, (151, 166, 182), -1)
            left, top, w, h = carton(frame, (x, y), height, angle)
            # Keep the lifted carton and its cast shadow separate. Scoring adds the margin.
            alpha[top : top + h, left : left + w] = 255
            cv2.ellipse(alpha, (x, 269), (85, 11), 0, 0, 360, 255, -1)
            if case_id == "R02":
                for offset in (0, 18, 36):
                    for canvas, color in ((frame, (154, 193, 236)), (alpha, 255)):
                        cv2.ellipse(
                            canvas, (left + w - 16, y + offset), (38, 8), -6, 0, 360, color, -1
                        )
            if case_id == "R03":
                edge = round(167 + 305 * t)
                cv2.rectangle(frame, (edge, 50), (edge + 39, HEIGHT), (89, 104, 82), -1)
                alpha[50:, edge : edge + 40] = 0
            writer.write(frame.tobytes())
    np.savez_compressed(root / mask, alpha=masks)
    return Case(
        id=case_id,
        task_type=TaskType.PRODUCT_REPLACEMENT,
        dataset_version=PRODUCT_DATASET_VERSION,
        source_id=f"synthetic-{case_id.lower()}",
        rights_ref="self-generated-fixture",
        rights=rights,
        input_uri=source,
        mask_uri=mask,
        target_refs=tuple(refs),
        spec=dict(
            width=WIDTH,
            height=HEIGHT,
            fps=FPS,
            frame_count=FRAMES,
            duration_ms=3000,
            audio=False,
            stratum=PRODUCT_SCENES[case_id],
            logo_applicable=True,
            condition="reference_images",
        ),
        instruction="Replace the orange A1 carton with the teal N7 carton in the three views. Preserve motion, occlusions, background and framing throughout.",
        seed=seed,
        hashes={uri: sha256_file(root / uri) for uri in (source, mask, *refs)},
        tracks=(Track.AUTO, Track.MASK, Track.MANUAL),
    )
