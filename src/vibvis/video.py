import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryFile
from typing import BinaryIO

import numpy as np

WIDTH, HEIGHT, FPS, FRAMES = 1280, 720, 24, 120
ENCODER_ARGS = (
    "-an",
    "-c:v",
    "libx264",
    "-preset",
    "fast",
    "-crf",
    "16",
    "-pix_fmt",
    "yuv420p",
    "-threads",
    "1",
    "-fflags",
    "+bitexact",
    "-map_metadata",
    "-1",
    "-movflags",
    "+faststart",
)


class VideoError(RuntimeError):
    pass


class VideoToolError(VideoError):
    """The evaluator could not execute a media tool reliably."""


@dataclass(frozen=True)
class VideoSpec:
    width: int
    height: int
    fps: Fraction
    frames: int
    duration_ms: int
    audio: bool
    sample_aspect_ratio: Fraction = Fraction(1)
    rotation: int = 0


def media_version(tool: str) -> str:
    return capture(tool, "-version").splitlines()[0]


def capture(tool: str, *args: str) -> str:
    try:
        result = subprocess.run(
            [tool, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    except OSError as exc:
        raise VideoToolError(f"could not start {tool}") from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoToolError(f"{tool} timed out") from exc
    if result.returncode or (tool == "ffprobe" and result.stderr.strip()):
        if tool == "ffprobe" and result.returncode == 1:
            try:
                code = json.loads(result.stdout).get("error", {}).get("code")
            except (ValueError, AttributeError):
                code = None
            if code == -1094995529:  # FFmpeg AVERROR_INVALIDDATA
                raise VideoError("ffprobe confirmed invalid media data")
        raise VideoToolError(f"{tool} failed without a confirmed media error")
    return result.stdout


def mp4_options(path: Path) -> tuple[str, ...]:
    # Restrict MP4 input to its demuxer and disable external media references.
    return ("-f", "mov", "-enable_drefs", "0") if path.suffix.lower() == ".mp4" else ()


def probe(path: Path) -> VideoSpec:
    document = json.loads(
        capture(
            "ffprobe",
            "-v",
            "error",
            "-show_error",
            "-protocol_whitelist",
            "file,pipe",
            *mp4_options(path),
            "-count_frames",
            "-show_entries",
            "stream=codec_type,width,height,avg_frame_rate,nb_read_frames,duration,"
            "sample_aspect_ratio:stream_side_data=rotation:format=duration",
            "-of",
            "json",
            str(path.resolve()),
        )
    )
    streams = document.get("streams", [])
    videos = [stream for stream in streams if stream["codec_type"] == "video"]
    if len(videos) != 1:
        raise VideoError("expected exactly one video stream")
    try:
        video = videos[0]
        duration = video.get("duration", document.get("format", {}).get("duration"))
        aspect_ratio = video.get("sample_aspect_ratio", "N/A")
        rotation = next(
            (entry["rotation"] for entry in video.get("side_data_list", []) if "rotation" in entry),
            0,
        )
        spec = VideoSpec(
            width=int(video["width"]),
            height=int(video["height"]),
            fps=Fraction(video["avg_frame_rate"]),
            frames=int(video["nb_read_frames"]),
            duration_ms=round(float(duration) * 1000),
            audio=any(stream["codec_type"] == "audio" for stream in streams),
            sample_aspect_ratio=(
                Fraction(1)
                if aspect_ratio in {"N/A", "0:1"}
                else Fraction(aspect_ratio.replace(":", "/"))
            ),
            rotation=int(rotation) % 360,
        )
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        raise VideoError("incomplete or invalid video metadata") from exc
    if (
        min(
            spec.width,
            spec.height,
            spec.fps,
            spec.frames,
            spec.duration_ms,
            spec.sample_aspect_ratio,
        )
        <= 0
    ):
        raise VideoError("video stream has no usable frames or timing")
    return spec


def frame_timestamps(path: Path, expected_frames: int) -> tuple[Fraction, ...]:
    document = json.loads(
        capture(
            "ffprobe",
            "-v",
            "error",
            "-show_error",
            "-protocol_whitelist",
            "file,pipe",
            *mp4_options(path),
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "stream=time_base:frame=best_effort_timestamp",
            "-of",
            "json",
            str(path.resolve()),
        )
    )
    try:
        scale = Fraction(document["streams"][0]["time_base"])
        timestamps = [int(frame["best_effort_timestamp"]) for frame in document["frames"]]
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise VideoError("video has missing frame presentation timestamps") from exc
    if (
        scale <= 0
        or not timestamps
        or len(timestamps) != expected_frames
        or any(b <= a for a, b in zip(timestamps, timestamps[1:], strict=False))
    ):
        raise VideoError("video has an incomplete or non-monotonic presentation timeline")
    start = timestamps[0]
    return tuple((timestamp - start) * scale for timestamp in timestamps)


def timelines_match(first: tuple[Fraction, ...], second: tuple[Fraction, ...]) -> bool:
    return len(first) == len(second) and all(
        abs(a - b) <= Fraction(1, 1000) for a, b in zip(first, second, strict=True)
    )


@contextmanager
def video_writer(path: Path, width: int, height: int, fps: Fraction) -> Iterator[BinaryIO]:
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-n",
        "-filter_threads",
        "1",
        "-f",
        "rawvideo",
        "-pixel_format",
        "bgr24",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(fps),
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        "pipe:0",
        *ENCODER_ARGS,
        str(path.resolve()),
    ]
    with TemporaryFile() as errors:
        try:
            process = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=errors)
        except FileNotFoundError as exc:
            raise VideoToolError("ffmpeg is required on PATH") from exc
        with process:
            assert process.stdin is not None
            try:
                yield process.stdin
                process.stdin.close()
                if process.wait(timeout=60) != 0:
                    raise VideoError(ffmpeg_error(errors))
            except BrokenPipeError as exc:
                process.wait(timeout=60)
                raise VideoError(ffmpeg_error(errors)) from exc
            except subprocess.TimeoutExpired as exc:
                raise VideoError("ffmpeg encoding timed out") from exc
            finally:
                if process.poll() is None:
                    process.kill()


def ffmpeg_error(errors: BinaryIO) -> str:
    errors.seek(0)
    return "ffmpeg: " + errors.read().decode("utf-8", errors="replace").strip()[:2000]


def decoded_frames(path: Path, spec: VideoSpec) -> Iterator[np.ndarray]:
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "1",
        "-filter_threads",
        "1",
        "-protocol_whitelist",
        "file,pipe",
        "-noautorotate",
        *mp4_options(path),
        "-i",
        str(path.resolve()),
        "-map",
        "0:v:0",
        "-f",
        "rawvideo",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "bgr24",
        "-threads",
        "1",
        "pipe:1",
    ]
    frame_bytes = spec.width * spec.height * 3
    with TemporaryFile() as errors:
        try:
            process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors)
        except FileNotFoundError as exc:
            raise VideoToolError("ffmpeg is required on PATH") from exc
        with process:
            assert process.stdout is not None
            try:
                while data := process.stdout.read(frame_bytes):
                    if len(data) != frame_bytes:
                        raise VideoError("incomplete decoded frame")
                    yield np.frombuffer(data, dtype=np.uint8).reshape(spec.height, spec.width, 3)
                if process.wait(timeout=60) != 0:
                    raise VideoError(ffmpeg_error(errors))
            except subprocess.TimeoutExpired as exc:
                raise VideoToolError("ffmpeg decoding timed out") from exc
            finally:
                if process.poll() is None:
                    process.kill()
