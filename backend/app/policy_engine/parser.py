"""Automated license detection from provider metadata and license text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.policy_engine import spdx

LICENSE_FILE_NAMES = (
    "license",
    "license.md",
    "license.txt",
    "license.rst",
    "licence",
    "licence.md",
    "licence.txt",
    "copying",
    "copying.md",
    "copying.txt",
    "unlicense",
    "unlicense.txt",
)

# Distinctive phrases per license. All phrases in a group must match.
TEXT_SIGNATURES: list[tuple[str, tuple[str, ...]]] = [
    ("AGPL-3.0-only", ("gnu affero general public license", "version 3")),
    ("LGPL-3.0-only", ("gnu lesser general public license", "version 3")),
    ("LGPL-2.1-only", ("gnu lesser general public license", "version 2.1")),
    ("GPL-3.0-only", ("gnu general public license", "version 3")),
    ("GPL-2.0-only", ("gnu general public license", "version 2")),
    ("MPL-2.0", ("mozilla public license", "version 2.0")),
    ("Apache-2.0", ("apache license", "version 2.0")),
    ("CC-BY-NC-SA-4.0", ("attribution-noncommercial-sharealike 4.0",)),
    ("CC-BY-NC-ND-4.0", ("attribution-noncommercial-noderivatives 4.0",)),
    ("CC-BY-NC-4.0", ("attribution-noncommercial 4.0",)),
    ("CC-BY-SA-4.0", ("attribution-sharealike 4.0",)),
    ("CC-BY-ND-4.0", ("attribution-noderivatives 4.0",)),
    ("CC-BY-4.0", ("attribution 4.0 international",)),
    ("CC0-1.0", ("cc0 1.0 universal",)),
    ("Unlicense", ("free and unencumbered software released into the public domain",)),
    ("Zlib", ("origin of this software must not be misrepresented", "altered source versions must be plainly marked")),
    ("ISC", ("permission to use, copy, modify, and/or distribute this software for any purpose",)),
    ("MIT", ("permission is hereby granted, free of charge", "the above copyright notice")),
]

# Phrases that make BSD-3 different from BSD-2.
_BSD_REDISTRIBUTION = "redistribution and use in source and binary forms"
_BSD_ENDORSEMENT = "neither the name of"


@dataclass
class TextDetection:
    spdx_id: str | None
    confidence: float
    signals: list[str] = field(default_factory=list)


@dataclass
class DetectionResult:
    """Combined result of metadata + license-file detection."""

    spdx_id: str | None
    confidence: float
    method: str  # "metadata+file", "metadata", "file_text", "none"
    metadata_spdx: str | None = None
    file_spdx: str | None = None
    conflict: bool = False
    signals: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def is_license_file_name(name: str) -> bool:
    lowered = name.strip().lower()
    return lowered in LICENSE_FILE_NAMES


def detect_from_text(text: str | None, filename: str | None = None) -> TextDetection:
    """Detect a license from file text using explicit phrase signatures."""
    if not text or not text.strip():
        return TextDetection(None, 0.0, [])
    normalized = re.sub(r"\s+", " ", text).lower()
    signals: list[str] = []

    for spdx_id, phrases in TEXT_SIGNATURES:
        if all(phrase in normalized for phrase in phrases):
            confidence = 0.90 if len(phrases) > 1 else 0.80
            signals.append(f"text signature: {spdx_id}")
            return TextDetection(spdx_id, confidence, signals)

    if _BSD_REDISTRIBUTION in normalized:
        if _BSD_ENDORSEMENT in normalized:
            return TextDetection("BSD-3-Clause", 0.85, ["text signature: BSD redistribution + endorsement clause"])
        return TextDetection("BSD-2-Clause", 0.80, ["text signature: BSD redistribution clause"])

    if filename and is_license_file_name(filename):
        signals.append(f"license file name: {filename}")
    return TextDetection(None, 0.0, signals)


def detect_from_metadata(license_info: dict | None) -> tuple[str | None, list[str]]:
    """Read the license block returned by a provider (for example GitHub)."""
    if not license_info or not isinstance(license_info, dict):
        return None, []
    signals: list[str] = []
    spdx_value = license_info.get("spdx_id")
    key = license_info.get("key")
    name = license_info.get("name")
    candidate = spdx.normalize_spdx(spdx_value) or spdx.normalize_spdx(key) or spdx.normalize_spdx(name)
    if candidate:
        signals.append(f"provider metadata: {candidate}")
    return candidate, signals


def detect_license(
    *,
    metadata_license: dict | None,
    license_text: str | None,
    license_filename: str | None = None,
) -> DetectionResult:
    """Combine provider metadata and license-file text into one finding."""
    meta_spdx, meta_signals = detect_from_metadata(metadata_license)
    text = detect_from_text(license_text, license_filename)
    signals = [*meta_signals, *text.signals]
    notes: list[str] = []

    if meta_spdx and text.spdx_id:
        if meta_spdx == text.spdx_id:
            return DetectionResult(
                meta_spdx, 0.99, "metadata+file", meta_spdx, text.spdx_id, False, signals, notes
            )
        # A metadata license that only differs by "-or-later" suffix is not a conflict.
        if meta_spdx.split("-or-later")[0] == text.spdx_id.split("-or-later")[0]:
            return DetectionResult(
                meta_spdx, 0.95, "metadata+file", meta_spdx, text.spdx_id, False, signals, notes
            )
        notes.append(
            f"Provider metadata declares {meta_spdx}, but the license file text matches {text.spdx_id}."
        )
        return DetectionResult(
            None, 0.0, "metadata+file", meta_spdx, text.spdx_id, True, signals, notes
        )

    if meta_spdx:
        notes.append("License identifier comes from provider metadata only; the file text was not confirmed.")
        return DetectionResult(meta_spdx, 0.85, "metadata", meta_spdx, None, False, signals, notes)

    if text.spdx_id:
        return DetectionResult(text.spdx_id, text.confidence, "file_text", None, text.spdx_id, False, signals, notes)

    if license_text is not None and license_filename:
        notes.append("A license file exists, but its text did not match a known license template.")
    elif not license_text:
        notes.append("No license file or license declaration was found.")
    return DetectionResult(None, 0.0, "none", None, None, False, signals, notes)
