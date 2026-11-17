"""Local, label-only retrieval from the v0.9 knowledge catalog.

This module does not interpret requests or generate an explanation. Catalog
variants may be supplied for local tests; the default is the shipped catalog.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from .knowledge import CATALOG, FIELDS
from .run_contract import LABELS

CORPUS_VERSION = "vision-v0.10-corpus-1"
BASE_CATALOG_SHA256 = "93955b68fe36587f08b88d97a3e6ce8c6c545701721e9691e6764065908b388d"

# These licenses apply to the linked sources, not necessarily to embedded images.
SOURCES = {
    "E1": (
        "K1",
        "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/atelectasis",
        "NCI text reuse policy",
        "https://www.cancer.gov/policies/copyright-reuse",
    ),
    "E2": (
        "K2",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC12499798/",
        "CC BY 4.0; Chinese concept adapted",
        "https://creativecommons.org/licenses/by/4.0/",
    ),
    "E3": (
        "K3",
        "https://www.nhlbi.nih.gov/health/pleural-disorders/types",
        "NHLBI public-domain text policy; excludes credited images",
        "https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo",
    ),
    "E4": (
        "K4",
        "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/pneumothorax",
        "NCI text reuse policy",
        "https://www.cancer.gov/policies/copyright-reuse",
    ),
    "E5": (
        "K5",
        "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/mass",
        "NCI text reuse policy",
        "https://www.cancer.gov/policies/copyright-reuse",
    ),
}


def retrieve_by_label(
    label: str, *, catalog_path: Path | None = None
) -> dict[str, Any]:
    """Return a hit, no match, or read failure without consulting expected results.

    A missing item is a valid no-match. An unreadable or invalid catalog is an
    error, not an empty result. No evidence, task text, or user identity is read.
    """
    if not isinstance(label, str) or not label.strip():
        raise ValueError("label must be a non-empty string")
    path = Path(catalog_path) if catalog_path is not None else CATALOG
    try:
        raw = path.read_bytes()
        catalog = json.loads(raw)
        if not isinstance(catalog, dict) or not set(catalog).issubset(SOURCES):
            raise ValueError("invalid catalog")
        labels = set()
        for reference, entry in catalog.items():
            if not isinstance(entry, dict) or any(
                not isinstance(entry.get(key), str) or not entry[key].strip()
                for key in FIELDS
            ):
                raise ValueError("invalid entry")
            if entry["url"] != SOURCES[reference][1] or entry["label"] in labels:
                raise ValueError("invalid source or duplicate label")
            if entry["label"] != LABELS[int(reference[1:]) - 1]:
                raise ValueError("label does not match reference")
            labels.add(entry["label"])
        digest = hashlib.sha256(raw).hexdigest()
        if catalog_path is None and digest != BASE_CATALOG_SHA256:
            raise ValueError("unrecognized packaged catalog")
        entries = []
        for reference, entry in catalog.items():
            if entry["label"] != label:
                continue
            knowledge_id, _, license_name, license_url = SOURCES[reference]
            entries.append(
                {
                    "knowledge_id": knowledge_id,
                    "label": entry["label"],
                    "excerpt": {"text": entry["excerpt"], "kind": "source_quote"},
                    "concept": {
                        "text": entry["concept"],
                        "kind": "authored_explanation",
                    },
                    "limitation": entry["limitation"],
                    "source": {
                        key: entry[key]
                        for key in (
                            "title",
                            "organization",
                            "version",
                            "location",
                            "url",
                        )
                    },
                    "license": {"name": license_name, "url": license_url},
                }
            )
        return {
            "status": "matched" if entries else "no_match",
            "entries": entries,
            "corpus_version": CORPUS_VERSION,
            "base_catalog_sha256": BASE_CATALOG_SHA256,
            "catalog_sha256": digest,
        }
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
        return {
            "status": "read_failed",
            "entries": [],
            "corpus_version": CORPUS_VERSION,
            "base_catalog_sha256": BASE_CATALOG_SHA256,
            "catalog_sha256": None,
        }
