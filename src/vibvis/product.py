"""Product-specific evidence. A background match alone never identifies a product."""

from typing import Annotated, Literal

from pydantic import Strict

from vibvis.models import ID, Rating, Record

PRODUCT_RUBRIC = "product-rubric-v1"

WEIGHTS = dict(appearance=25, logo=15, geometry=20, contact=15, temporal=15, preservation=10)


class ProductReview(Record):
    ratings: dict[ID, Annotated[Rating, Strict()]]
    blocking_defects: tuple[Literal["identity", "action", "logo"], ...]

    def evaluate(self, logo_applicable: bool) -> tuple[float, str]:
        keys = set(WEIGHTS)
        if not logo_applicable:
            keys.remove("logo")
            if "logo" in self.blocking_defects:
                raise ValueError("logo not applicable to this case")
        if self.ratings.keys() != keys:
            raise ValueError("ratings must match the predeclared criteria")
        score = sum(WEIGHTS[k] * self.ratings[k] for k in keys) * 20 / sum(WEIGHTS[k] for k in keys)
        passed = not self.blocking_defects and min(self.ratings.values()) >= 4
        return round(score, 2), "pass" if passed else "fail"
