"""Verify the original Vibvis Real Mini wordmark release candidate."""

import argparse
import json
from pathlib import Path

from vibvis.storage import sha256_file

MANIFEST_SHA = "b5c9789f3d7a601a32d88649218cbd7594c24ce1eac67418fc01e8aa93eebda6"
SCENES = ("S01", "S02", "S03", "S04", "S05")
KINDS = ("W01", "W02", "W05")
FILES = {
    f"{scene}/{name}"
    for scene in SCENES
    for name in [
        "reference.mp4",
        *[f"{k}{suffix}" for k in KINDS for suffix in (".mp4", "-alpha.npz")],
    ]
}


def validate_pack(root):
    from hashlib import sha256

    manifest = root / "manifest.json"
    raw = manifest.read_bytes()
    if sha256(raw).hexdigest() != MANIFEST_SHA:
        raise ValueError("Expected the original Vibvis Real Mini v1 manifest")
    hashes = json.loads(raw)["hashes"]
    if set(hashes) != FILES:
        raise ValueError("Unexpected file list")
    for name in sorted(FILES):
        path = root / name
        if not path.resolve().is_relative_to(root.resolve()) or sha256_file(path) != hashes[name]:
            raise ValueError(f"Missing or changed media for {name}")
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(f"Verified {len(validate_pack(parser.parse_args().root))} original files")
