import json
from hashlib import sha256

import numpy as np
import pytest

from vibvis import mini
from vibvis.showcase import compare, render


def test_reject_untrusted_manifest(tmp_path):
    (tmp_path / "manifest.json").write_text('{"hashes": {"../file": ""}}')
    with pytest.raises(ValueError):
        mini.validate_pack(tmp_path)


def test_validate_all_assets(tmp_path, monkeypatch):
    hashes = {}
    for name in mini.FILES:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(name.encode())
        hashes[name] = sha256(name.encode()).hexdigest()
    raw = json.dumps({"hashes": hashes}).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(mini, "MANIFEST_SHA", sha256(raw).hexdigest())
    assert len(mini.validate_pack(tmp_path)) == 35
    (tmp_path / "S03/W05-alpha.npz").write_bytes(b"changed")
    with pytest.raises(ValueError):
        mini.validate_pack(tmp_path)


def test_background_excludes_mark_and_edges():
    a = np.zeros((720, 1280, 3), np.uint8)
    mask = np.zeros(a.shape[:2], np.uint8)
    mask[200:260, 200:400] = 1
    b = a.copy()
    b[mask > 0] = 255
    result, heat = compare(a, b, mask)
    assert result["background"] == pytest.approx(1)
    assert result["target_mae"] == 255
    assert None in result["tiles"] and len(result["tiles"]) == 64
    assert heat.shape == a.shape
    b[:90, :160] = 160
    changed, _ = compare(a, b, mask)
    assert changed["tiles"][0] < 0.01 and changed["background"] < 1


def test_render_omits_metadata_and_never_replaces(tmp_path):
    info = dict(cases={}, internal="do-not-ship")
    render(tmp_path, info)
    text = (tmp_path / "index.html").read_text(encoding="utf8")
    assert "do-not-ship" not in text and "__CASES__" not in text
    with pytest.raises(FileExistsError):
        render(tmp_path, info)
