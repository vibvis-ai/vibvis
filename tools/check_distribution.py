"""Check a clean checkout and its wheel against the reviewed file list."""

import subprocess
import sys
import tomllib
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check(label, actual, expected):
    if set(actual) != expected or len(actual) != len(expected):
        raise SystemExit(
            f"{label} file list differs or has duplicates. "
            f"Extra {sorted(set(actual) - expected)}, missing {sorted(expected - set(actual))}"
        )


def main(wheel):
    allowed = set((ROOT / "tools/public-files.txt").read_text(encoding="utf8").splitlines())
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode()
    check("Git", tracked.rstrip("\0").split("\0"), allowed)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"][
        "version"
    ]
    info = f"vibvis-{version}.dist-info"
    payload = {name[4:]: name for name in allowed if name.startswith("src/vibvis/")}
    payload[f"{info}/licenses/LICENSE"] = "LICENSE"
    metadata = {f"{info}/{name}" for name in ("METADATA", "WHEEL", "entry_points.txt", "RECORD")}
    with ZipFile(wheel) as archive:
        check("Wheel", archive.namelist(), set(payload) | metadata)
        for name, source in payload.items():
            if archive.read(name) != (ROOT / source).read_bytes():
                raise SystemExit(f"Wheel differs from checkout at {name}")
    print(f"Verified {len(allowed)} tracked files and {len(payload)} wheel payloads.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
