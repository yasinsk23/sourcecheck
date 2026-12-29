"""SPDX license catalog subset and identifier normalization."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LicenseInfo:
    spdx_id: str
    name: str
    is_osi_approved: bool
    url: str


def _lic(spdx_id: str, name: str, osi: bool, slug: str) -> tuple[str, LicenseInfo]:
    return spdx_id, LicenseInfo(spdx_id, name, osi, f"https://spdx.org/licenses/{slug}.html")


LICENSES: dict[str, LicenseInfo] = dict(
    [
        _lic("MIT", "MIT License", True, "MIT"),
        _lic("Apache-2.0", "Apache License 2.0", True, "Apache-2.0"),
        _lic("BSD-2-Clause", 'BSD 2-Clause "Simplified" License', True, "BSD-2-Clause"),
        _lic("BSD-3-Clause", 'BSD 3-Clause "New" or "Revised" License', True, "BSD-3-Clause"),
        _lic("ISC", "ISC License", True, "ISC"),
        _lic("Zlib", "zlib License", True, "Zlib"),
        _lic("MPL-2.0", "Mozilla Public License 2.0", True, "MPL-2.0"),
        _lic("LGPL-2.1-only", "GNU Lesser General Public License v2.1 only", True, "LGPL-2.1-only"),
        _lic("LGPL-3.0-only", "GNU Lesser General Public License v3.0 only", True, "LGPL-3.0-only"),
        _lic("GPL-2.0-only", "GNU General Public License v2.0 only", True, "GPL-2.0-only"),
        _lic("GPL-3.0-only", "GNU General Public License v3.0 only", True, "GPL-3.0-only"),
        _lic("AGPL-3.0-only", "GNU Affero General Public License v3.0 only", True, "AGPL-3.0-only"),
        _lic("Unlicense", "The Unlicense", True, "Unlicense"),
        _lic("CC0-1.0", "Creative Commons Zero v1.0 Universal", False, "CC0-1.0"),
        _lic("CC-BY-4.0", "Creative Commons Attribution 4.0 International", False, "CC-BY-4.0"),
        _lic("CC-BY-SA-4.0", "Creative Commons Attribution Share Alike 4.0 International", False, "CC-BY-SA-4.0"),
        _lic("CC-BY-NC-4.0", "Creative Commons Attribution Non Commercial 4.0 International", False, "CC-BY-NC-4.0"),
        _lic("CC-BY-NC-SA-4.0", "Creative Commons Attribution Non Commercial Share Alike 4.0 International", False, "CC-BY-NC-SA-4.0"),
        _lic("CC-BY-ND-4.0", "Creative Commons Attribution No Derivatives 4.0 International", False, "CC-BY-ND-4.0"),
        _lic("CC-BY-NC-ND-4.0", "Creative Commons Attribution Non Commercial No Derivatives 4.0 International", False, "CC-BY-NC-ND-4.0"),
    ]
)

# Common non-SPDX labels returned by providers and package metadata.
ALIASES: dict[str, str] = {
    "mit license": "MIT",
    "apache 2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache-2": "Apache-2.0",
    "apache2": "Apache-2.0",
    "bsd": "BSD-3-Clause",
    "bsd-3": "BSD-3-Clause",
    "bsd-2": "BSD-2-Clause",
    "gpl-2.0": "GPL-2.0-only",
    "gpl-3.0": "GPL-3.0-only",
    "gpl-3.0+": "GPL-3.0-or-later",
    "gpl-2.0+": "GPL-2.0-or-later",
    "agpl-3.0": "AGPL-3.0-only",
    "agpl-3.0+": "AGPL-3.0-or-later",
    "lgpl-2.1": "LGPL-2.1-only",
    "lgpl-3.0": "LGPL-3.0-only",
    "lgpl-3.0+": "LGPL-3.0-or-later",
    "mpl-2.0": "MPL-2.0",
    "mpl 2.0": "MPL-2.0",
    "cc0": "CC0-1.0",
    "cc0-1.0 universal": "CC0-1.0",
    "cc-by-4.0": "CC-BY-4.0",
    "cc by 4.0": "CC-BY-4.0",
    "cc-by-sa-4.0": "CC-BY-SA-4.0",
    "cc-by-nc-4.0": "CC-BY-NC-4.0",
    "cc-by-nd-4.0": "CC-BY-ND-4.0",
    "cc-by-nc-sa-4.0": "CC-BY-NC-SA-4.0",
    "cc-by-nc-nd-4.0": "CC-BY-NC-ND-4.0",
    "the unlicense": "Unlicense",
    "unlicense": "Unlicense",
    "zlib license": "Zlib",
    "isc license": "ISC",
}

# "-or-later" variants share rules with the "-only" licenses we model.
OR_LATER_BASES = {"GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0", "AGPL-3.0"}

# Values that mean "no usable license identifier".
NO_LICENSE_VALUES = {"", "none", "noassertion", "other", "unknown", "null"}


def normalize_spdx(value: str | None) -> str | None:
    """Return a canonical SPDX identifier, or None when the value is empty."""
    if value is None:
        return None
    raw = value.strip()
    if raw.lower() in NO_LICENSE_VALUES:
        return None
    if raw in LICENSES:
        return raw
    lowered = raw.lower()
    if lowered in {key.lower(): key for key in LICENSES}:
        return next(key for key in LICENSES if key.lower() == lowered)
    if lowered in ALIASES:
        return ALIASES[lowered]
    # "-or-later" variants of modeled licenses are preserved as valid SPDX ids.
    for base in OR_LATER_BASES:
        if lowered == f"{base}-or-later".lower():
            return f"{base}-or-later"
    return None


def is_known_spdx(value: str | None) -> bool:
    return normalize_spdx(value) in LICENSES or (
        normalize_spdx(value) is not None and normalize_spdx(value).endswith("-or-later")  # type: ignore[union-attr]
    )


def display_name(spdx_id: str | None) -> str:
    if not spdx_id:
        return "No declared license"
    info = LICENSES.get(spdx_id)
    return info.name if info else spdx_id
