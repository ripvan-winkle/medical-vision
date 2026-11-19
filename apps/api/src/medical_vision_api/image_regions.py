"""Reviewed region catalogs use the pixel grid of the exact saved image."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .run_contract import LABELS

# Add a catalog only after reviewing the source asset, its annotation and the
# mapping from the original asset into the saved PNG. The current five NIH
# samples have no verified entry. Tests inject geometric fixtures in-process.
REVIEWED_REGIONS: dict[str, dict] = {}

SHA256 = r"^[0-9a-f]{64}$"


class CatalogModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class RegionSource(CatalogModel):
    kind: Literal["reviewed", "synthetic"]
    title: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=100)
    locator: str = Field(min_length=1, max_length=500)
    asset_sha256: str = Field(pattern=SHA256)


class Box(CatalogModel):
    reference: Literal["E1", "E2", "E3", "E4", "E5"]
    x: float = Field(ge=0, allow_inf_nan=False)
    y: float = Field(ge=0, allow_inf_nan=False)
    width: float = Field(gt=0, allow_inf_nan=False)
    height: float = Field(gt=0, allow_inf_nan=False)


class RegionCatalog(CatalogModel):
    input_sha256: str = Field(pattern=SHA256)
    saved_sha256: str = Field(pattern=SHA256)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    coordinates: Literal["saved-image-pixels"]
    source: RegionSource
    boxes: list[Box] = Field(min_length=1, max_length=100)


def regions_for_image(row, *, local: bool) -> dict | None:
    entry = REVIEWED_REGIONS.get(row["saved_sha256"])
    if entry is None:
        return None
    try:
        catalog = RegionCatalog.model_validate(entry)
    except ValidationError:
        return None
    if (
        catalog.input_sha256 != row["input_sha256"]
        or catalog.saved_sha256 != row["saved_sha256"]
        or (catalog.width, catalog.height) != (row["width"], row["height"])
        or row["evidence_input"] != catalog.input_sha256
        or row["evidence_saved"] != catalog.saved_sha256
    ):
        return None
    if catalog.source.kind == "synthetic":
        if not (local and row["source_kind"] == "upload" and row["is_synthetic"] is True):
            return None
    elif row["is_synthetic"] is not False:
        return None
    evidence = {
        item.get("reference"): item.get("label")
        for item in (row["evidence_items"] or [])
        if isinstance(item, dict) and isinstance(item.get("reference"), str)
    }
    for box in catalog.boxes:
        if (
            box.x + box.width > catalog.width
            or box.y + box.height > catalog.height
            or evidence.get(box.reference) != LABELS[int(box.reference[-1]) - 1]
        ):
            return None
    return catalog.model_dump()
