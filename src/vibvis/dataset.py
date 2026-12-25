from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

from vibvis.models import Case, DatasetManifest, Rights, TaskType, Track
from vibvis.product_dataset import PRODUCT_DATASET_VERSION, PRODUCT_SCENES, build_product_case
from vibvis.storage import sha256_file, write_json
from vibvis.video import ENCODER_ARGS, FPS, FRAMES, HEIGHT, WIDTH, media_version, video_writer

DATASET_VERSION = "watermark-synthetic-v1"
DEFAULT_SEED = 42
TEST_GLYPHS = (
    "11111 11111 01111 11111",
    "00100 10000 10000 00100",
    "00100 10000 10000 00100",
    "00100 11110 01110 00100",
    "00100 10000 00001 00100",
    "00100 10000 00001 00100",
    "00100 11111 11110 00100",
)
GLYPH = np.repeat(
    np.repeat(
        np.array([[char == "1" for char in row] for row in TEST_GLYPHS]),
        8,
        axis=0,
    ),
    8,
    axis=1,
)
MARK_HEIGHT, MARK_WIDTH = GLYPH.shape


@dataclass(frozen=True)
class Overlay:
    x: int
    y: int
    opacity: float
    motion: str = "static"
    glyph: str = "test"


@dataclass(frozen=True)
class Scene:
    stratum: str
    overlays: tuple[Overlay, ...]


SCENES = {
    "W01": Scene("static", (Overlay(1040, 620, 1.0),)),
    "W02": Scene("static", (Overlay(1040, 620, 0.35),)),
    "W03": Scene("texture", (Overlay(548, 332, 1.0, glyph="graphic"),)),
    "W04": Scene("synthetic_street", (Overlay(68, 108, 0.8, "jump"),)),
    "W05": Scene("motion", (Overlay(68, 108, 0.65, "linear"),)),
    "W06": Scene("complex_texture", (Overlay(520, 420, 0.5, glyph="graphic_text"),)),
    "W07": Scene("synthetic_person", (Overlay(540, 286, 0.8),)),
    "W08": Scene("synthetic_product", (Overlay(540, 340, 0.8),)),
    "W09": Scene("synthetic_product_operation", (Overlay(535, 335, 0.6), Overlay(995, 100, 1))),
    "W10": Scene("motion", (Overlay(890, 490, 0.8, "fade"),)),
}


def position(overlay: Overlay, frame: int) -> tuple[int, int, int]:
    x, y, opacity = overlay.x, overlay.y, overlay.opacity
    if overlay.motion == "linear":
        x += 7 * frame
        y += 3 * frame
    elif overlay.motion == "jump":
        x += (frame // 30 % 2) * 728
        y += (frame // 60) * 390
    elif overlay.motion == "fade":
        opacity *= 1 - abs(2 * frame / (FRAMES - 1) - 1)
    return x, y, round(opacity * 255)


def mark_shape(kind: str) -> np.ndarray:
    if kind == "test":
        return GLYPH
    y, x = np.ogrid[:MARK_HEIGHT, :MARK_WIDTH]
    center_x = 28 if kind == "graphic_text" else MARK_WIDTH // 2
    diamond = np.abs(x - center_x) + np.abs(y - MARK_HEIGHT // 2) <= 26
    if kind == "graphic_text":
        diamond[14:42, 68:160] |= GLYPH[::2, ::2]
    return diamond


def background(scene: Scene, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    y, x = np.ogrid[:HEIGHT, :WIDTH]
    channel_bias = rng.integers(0, 22, 3)
    gradient = (x // 22 + y // 18 + 35).astype(np.int16)
    image = gradient[..., None] + channel_bias + np.array([55, 22, 0])
    if scene.stratum in {"texture", "complex_texture"}:
        amplitude = 28 if scene.stratum == "texture" else 55
        image += rng.integers(-amplitude, amplitude, image.shape, dtype=np.int16)
        image += (((x // 16 + y // 14) % 2) * 24)[..., None]
    return np.clip(image, 0, 255).astype(np.uint8)


def source_frame(scene: Scene, base: np.ndarray, frame: int) -> np.ndarray:
    source = base.copy()
    if scene.stratum in {"motion", "synthetic_street"}:
        if scene.stratum == "synthetic_street":
            for left in range(20, WIDTH, 110):
                cv2.rectangle(source, (left, 50 + left % 180), (left + 75, 465), (95, 96, 145), -1)
            cv2.rectangle(source, (0, 490), (WIDTH, HEIGHT), (53, 55, 62), -1)
        cv2.circle(source, (100 + 9 * frame, 390 + frame % 50), 78, (75, 196, 218), -1)
        cv2.rectangle(source, (980 - 6 * frame, 150), (1130 - 6 * frame, 272), (162, 98, 68), -1)
    elif scene.stratum == "synthetic_person":
        cv2.ellipse(source, (630, 525), (195, 240), 0, 0, 360, (128, 73, 42), -1)
        cv2.circle(source, (625 + frame % 14, 241), 101, (125, 176, 217), -1)
        cv2.circle(source, (600 + frame % 14, 225), 8, (44, 39, 36), -1)
        cv2.circle(source, (653 + frame % 14, 225), 8, (44, 39, 36), -1)
    elif scene.stratum.startswith("synthetic_product"):
        cv2.ellipse(source, (635, 563), (163, 42), 0, 0, 360, (62, 57, 54), -1)
        cv2.rectangle(source, (535, 211), (738, 543), (174, 130, 75), -1)
        cv2.rectangle(source, (585, 162), (684, 263), (142, 113, 68), -1)
        cv2.circle(source, (634, 373), 39, (208, 200, 163), -1)
        if scene.stratum.endswith("operation"):
            cv2.line(source, (950, 580 - frame), (675, 348), (106, 151, 210), 64)
    return source


def composite(source: np.ndarray, alpha: np.ndarray, scene: Scene, frame: int) -> np.ndarray:
    marked = source.copy()
    for overlay in scene.overlays:
        x, y, opacity = position(overlay, frame)
        region = np.s_[y : y + MARK_HEIGHT, x : x + MARK_WIDTH]
        glyph = mark_shape(overlay.glyph)
        alpha[region][glyph] = opacity
        source_pixels = source[region][glyph].astype(np.uint16)
        marked[region][glyph] = (source_pixels * (255 - opacity) + 255 * opacity + 127) // 255
    return marked


def build_case(root: Path, case_id: str, seed: int, rights: Rights) -> Case:
    if not rights.evaluate:
        raise PermissionError("dataset evaluation is not authorized")
    scene = SCENES[case_id]
    base = background(scene, seed)
    directory = root / case_id
    directory.mkdir()
    source_uri = f"{case_id}/reference.mp4"
    input_uri = f"{case_id}/input.mp4"
    mask_uri = f"{case_id}/alpha.npz"
    masks = np.zeros((FRAMES, HEIGHT, WIDTH), dtype=np.uint8)
    with (
        video_writer(root / source_uri, WIDTH, HEIGHT, Fraction(FPS)) as reference,
        video_writer(root / input_uri, WIDTH, HEIGHT, Fraction(FPS)) as marked,
    ):
        for frame in range(FRAMES):
            source = source_frame(scene, base, frame)
            reference.write(source.tobytes())
            marked.write(composite(source, masks[frame], scene, frame).tobytes())
    np.savez_compressed(root / mask_uri, alpha=masks)
    return Case(
        id=case_id,
        task_type=TaskType.WATERMARK,
        dataset_version=DATASET_VERSION,
        source_id=f"synthetic-{case_id.lower()}",
        rights_ref="self-generated-fixture",
        rights=rights,
        input_uri=input_uri,
        ground_truth_uri=source_uri,
        mask_uri=mask_uri,
        spec={
            "duration_ms": 5000,
            "fps": FPS,
            "frame_count": FRAMES,
            "width": WIDTH,
            "height": HEIGHT,
            "audio": False,
            "stratum": scene.stratum,
            "overlay": "TEST",
            "marks": [
                {
                    "shape": overlay.glyph,
                    "motion": overlay.motion,
                    "nominal_alpha": overlay.opacity,
                    "width": MARK_WIDTH,
                    "height": MARK_HEIGHT,
                    "trajectory": [list(position(overlay, frame)) for frame in range(FRAMES)],
                    "nonzero_area_fraction_at_full_opacity": (
                        int(mark_shape(overlay.glyph).sum()) / (WIDTH * HEIGHT)
                    ),
                }
                for overlay in scene.overlays
            ],
        },
        instruction="Remove the artificially overlaid TEST mark.",
        seed=seed,
        hashes={uri: sha256_file(root / uri) for uri in (source_uri, input_uri, mask_uri)},
        tracks=(Track.AUTO, Track.MASK, Track.MANUAL),
    )


def build_dataset(
    root: Path,
    case_ids: tuple[str, ...] = tuple(SCENES),
    seed: int = DEFAULT_SEED,
) -> DatasetManifest:
    product = bool(set(case_ids) & PRODUCT_SCENES.keys())
    scenes = PRODUCT_SCENES if product else SCENES
    unknown = sorted(set(case_ids) - scenes.keys())
    if not case_ids or unknown or len(set(case_ids)) != len(case_ids):
        raise ValueError(
            f"select unique synthetic case IDs from W01–W10 or R01–R05 separately; unknown: {unknown}"
        )
    if not 0 <= seed < 2**64:
        raise ValueError("seed must be in [0, 2**64)")
    ffmpeg_version = media_version("ffmpeg")
    ffprobe_version = media_version("ffprobe")
    root.mkdir(parents=True)
    rights = Rights(evaluate=True)
    builder = build_product_case if product else build_case
    manifest = DatasetManifest(
        dataset_version=PRODUCT_DATASET_VERSION if product else DATASET_VERSION,
        seed=seed,
        ffmpeg_version=ffmpeg_version,
        ffprobe_version=ffprobe_version,
        numpy_version=np.__version__,
        encoder_args=ENCODER_ARGS,
        cases=tuple(builder(root, case_id, seed, rights) for case_id in case_ids),
    )
    write_json(root / "manifest.json", manifest)
    return manifest


def load_alpha(path: Path, shape: tuple[int, int, int]) -> np.ndarray:
    from zipfile import ZipFile

    with ZipFile(path) as data:
        members = [i for i in data.infolist() if i.filename == "alpha.npy"]
        if len(members) != 1 or members[0].file_size > int(np.prod(shape)) + 16384:
            raise ValueError("Expected one uint8 alpha array matching the decoded frames")
    with np.load(path, allow_pickle=False) as archive:
        alpha = archive["alpha"]
    if alpha.shape != shape or alpha.dtype != np.uint8:
        raise ValueError(f"alpha does not match decoded video shape {shape} and uint8 dtype")
    return alpha
