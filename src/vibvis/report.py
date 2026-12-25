"""Portable offline reports. Only named local media are embedded."""

from base64 import b64encode
from html import escape
from pathlib import Path
from string import Template

import cv2

LABELS = {"full": "Full frame", "mask": "Target", "edge": "Edge", "preserve": "Background"}
KEYS = {"ssim": "SSIM ↑", "mae": "MAE ↓", "psnr": "PSNR ↑ · dB", "temporal_mae": "Temporal MAE ↓"}
REASONS = {
    "spec_mismatch": "Stream or timestamp mismatch",
    "content_timing_mismatch": "Frame content is out of sync",
    "content_geometry_mismatch": "Spatial displacement detected",
}


def image(frame):
    scale = min(1, 900 / max(frame.shape[:2]))
    if scale < 1:
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Cannot encode preview")
    return "data:image/jpeg;base64," + b64encode(jpg).decode("ascii")


def media(paths):
    if not paths:
        return ""
    if sum(p.stat().st_size for p in paths) > 50 * 1024**2:
        raise ValueError("Embedded videos exceed 50 MiB total. Omit --include-video.")
    clips = []
    for i, path in enumerate(paths):
        label = f"Output {i:02}" if i else "Reference"
        encoded = b64encode(path.read_bytes()).decode("ascii")
        clips.append(
            f"<figure><figcaption>{label} · {escape(path.name)}</figcaption>"
            f'<video muted playsinline preload="auto" src="data:video/mp4;base64,{encoded}"></video></figure>'
        )
    return (
        '<section><div class="grid videos">'
        + "".join(clips)
        + """
    </div><div class="controls"><button id="toggle">▶ Play</button>
    <input id="time" aria-label="Seek all videos" type="range" min="0" max="1" step="0.001" value="0">
    <output id="clock">0.00 s</output></div><p id="status">Muted playback · shared time in seconds</p></section>"""
    )


def metric_table(metrics):
    if not metrics:
        return "<p>Pixel scores withheld. Check stream differences and alignment evidence.</p>"
    heads = "".join(f"<th>{LABELS[name]}</th>" for name in metrics)
    rows = []
    for key, label in KEYS.items():
        cells = []
        for group in metrics.values():
            item = group[key]
            value = item["value"]
            if value is None:
                text = "∞" if item["perfect"] else "—"
            else:
                text = f"{value:.4f}" if key == "ssim" else f"{value:.2f}"
            tip = item["null_reason"] or f"Valid samples: {item['effective_frames']}"
            cells.append(f'<td title="{escape(tip)}">{text}</td>')
        rows.append(f"<tr><th>{label}</th>{''.join(cells)}</tr>")
    return f'<div class="scroll"><table><thead><tr><th>Metric</th>{heads}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def stream(spec):
    return (
        f"{spec['width']} × {spec['height']} · {spec['frames']} frames · {spec['fps']} fps · "
        f"{spec['duration_ms'] / 1000:.3f} s · {'audio' if spec['audio'] else 'silent'}"
    )


class Report:
    def __init__(self, path):
        if path.suffix.lower() != ".html":
            raise ValueError("Report must end in .html")
        if path.exists():
            raise FileExistsError(f"Report already exists: {path.name}")
        self.path = path
        self.frames = {}

    def sample(self, index, i, a, b):
        delta = cv2.convertScaleAbs(cv2.absdiff(a, b), alpha=4)
        panels = "".join(
            f'<figure><figcaption>{label}</figcaption><img alt="{label}" src="{image(frame)}"></figure>'
            for label, frame in [("Reference", a), ("Output", b), ("Absolute difference ×4", delta)]
        )
        self.frames.setdefault(index, []).append((i, panels))

    def section(self, index, row, reference):
        reason = row["reason"]
        status = REASONS.get(reason, reason) if reason else "Measured"
        notes = [f"Frame count Δ {row['frame_delta']:+}"]
        if row["differences"]:
            for key in row["differences"]:
                if key == "timestamps":
                    notes.append("Timeline mismatch")
                else:
                    notes.append(f"{key}: {reference[key]} → {row['spec'][key]}")
        if row["alignment"]:
            for axis in ("spatial", "temporal"):
                verdict = row["alignment"][axis]["verdict"].replace("_", " ")
                notes.append(f"{axis.title()}: {verdict}")
        frames = self.frames.get(index, [])
        nav = "".join(
            f'<button aria-pressed="{str(n == 0).lower()}" data-idx="{n}">Frame {i + 1}</button>'
            for n, (i, _) in enumerate(frames)
        )
        panels = "".join(
            f'<div class="grid sample" {"" if n == 0 else "hidden"}>{panel}</div>'
            for n, (_, panel) in enumerate(frames)
        )
        return f"""
        <section><div class="row"><h2><small>{index:02}</small> {escape(row["name"])}</h2>
        <b class="{"warn" if reason else "ok"}">{escape(status)}</b></div>
        <p>{stream(row["spec"])}</p><p class="notes">{" · ".join(notes)}</p>
        {metric_table(row["metrics"])}
        <nav>{nav}</nav>{panels}</section>"""

    def write(self, data, paths):
        template = Template(Path(__file__).with_name("report.html").read_text(encoding="utf-8"))
        ref = data["reference"]
        html = template.substitute(
            name=escape(ref["name"]),
            spec=stream(ref["spec"]),
            mask=escape(data["mask"]["name"]) if data["mask"] else "Full frame",
            version=escape(data["version"]),
            videos=media(paths),
            results="".join(
                self.section(i, row, ref["spec"]) for i, row in enumerate(data["outputs"], 1)
            ),
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("x", encoding="utf-8") as output:
            output.write(html)
