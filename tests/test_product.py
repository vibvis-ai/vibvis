import pytest

from vibvis.dataset import build_dataset
from vibvis.product import ProductReview


def test_product_strata(tmp_path):
    with pytest.raises(ValueError):
        build_dataset(tmp_path / "mixed", ("R01", "W01"))
    manifest = build_dataset(tmp_path / "extra", ("R04", "R05"))
    assert [c.spec["stratum"] for c in manifest.cases] == ["logo_closeup", "shot_change"]
    assert all(not c.rights.remote_upload and not c.rights.publish for c in manifest.cases)
    with pytest.raises(FileExistsError):
        build_dataset(tmp_path / "extra", ("R04",))


def test_product_rubric():
    ratings = dict(appearance=5, logo=4, geometry=5, contact=5, temporal=5, preservation=5)
    form = ProductReview(ratings=ratings, blocking_defects=[])
    assert form.evaluate(True) == (97, "pass")
    for defect in ("identity", "action", "logo"):
        assert ProductReview(ratings=ratings, blocking_defects=[defect]).evaluate(True)[1] == "fail"
    assert (
        ProductReview(ratings=ratings | {"contact": 3}, blocking_defects=[]).evaluate(True)[1]
        == "fail"
    )
    with pytest.raises(ValueError):
        form.evaluate(False)
    del ratings["logo"]
    form = ProductReview(ratings=ratings, blocking_defects=[])
    assert form.evaluate(False) == (100, "pass")
    with pytest.raises(ValueError):
        form.evaluate(True)
