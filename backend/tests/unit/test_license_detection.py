from app.policy_engine import parser
from tests.helpers import APACHE_LICENSE_TEXT, GPL3_LICENSE_TEXT, MIT_LICENSE_TEXT


def test_detect_mit_from_text():
    result = parser.detect_from_text(MIT_LICENSE_TEXT, "LICENSE")
    assert result.spdx_id == "MIT"
    assert result.confidence >= 0.8


def test_detect_apache_from_text():
    assert parser.detect_from_text(APACHE_LICENSE_TEXT).spdx_id == "Apache-2.0"


def test_detect_gpl3_from_text():
    assert parser.detect_from_text(GPL3_LICENSE_TEXT).spdx_id == "GPL-3.0-only"


def test_detect_agpl_is_not_confused_with_gpl():
    text = "GNU AFFERO GENERAL PUBLIC LICENSE\nVersion 3, 19 November 2007"
    assert parser.detect_from_text(text).spdx_id == "AGPL-3.0-only"


def test_detect_bsd_variants():
    bsd_core = (
        "Redistribution and use in source and binary forms, with or without modification, "
        "are permitted provided that the following conditions are met:"
    )
    assert parser.detect_from_text(bsd_core).spdx_id == "BSD-2-Clause"
    three_clause = bsd_core + " Neither the name of the copyright holder may be used to endorse."
    assert parser.detect_from_text(three_clause).spdx_id == "BSD-3-Clause"


def test_detect_copyleft_creative_commons_ordering():
    assert parser.detect_from_text("Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International").spdx_id == "CC-BY-NC-SA-4.0"
    assert parser.detect_from_text("Creative Commons Attribution 4.0 International License").spdx_id == "CC-BY-4.0"


def test_detect_unknown_text_returns_none():
    result = parser.detect_from_text("All rights reserved. Contact legal@example.com for terms.", "LICENSE")
    assert result.spdx_id is None
    assert result.confidence == 0.0


def test_detect_from_metadata():
    spdx_id, signals = parser.detect_from_metadata({"key": "mit", "spdx_id": "MIT", "name": "MIT License"})
    assert spdx_id == "MIT"
    assert signals
    assert parser.detect_from_metadata({"spdx_id": "NOASSERTION"})[0] is None
    assert parser.detect_from_metadata(None)[0] is None


def test_combined_detection_agreement():
    result = parser.detect_license(
        metadata_license={"spdx_id": "MIT"},
        license_text=MIT_LICENSE_TEXT,
        license_filename="LICENSE",
    )
    assert result.spdx_id == "MIT"
    assert result.method == "metadata+file"
    assert result.conflict is False
    assert result.confidence == 0.99


def test_combined_detection_conflict():
    result = parser.detect_license(
        metadata_license={"spdx_id": "Apache-2.0"},
        license_text=MIT_LICENSE_TEXT,
        license_filename="LICENSE",
    )
    assert result.conflict is True
    assert result.spdx_id is None
    assert result.metadata_spdx == "Apache-2.0"
    assert result.file_spdx == "MIT"


def test_combined_detection_metadata_only():
    result = parser.detect_license(
        metadata_license={"spdx_id": "MIT"}, license_text=None, license_filename=None
    )
    assert result.spdx_id == "MIT"
    assert result.method == "metadata"
    assert result.confidence < 0.99


def test_combined_detection_missing_everything():
    result = parser.detect_license(metadata_license=None, license_text=None, license_filename=None)
    assert result.spdx_id is None
    assert result.method == "none"
    assert result.confidence == 0.0
