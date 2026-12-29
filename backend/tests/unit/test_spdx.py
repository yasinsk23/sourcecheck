from app.policy_engine import spdx


def test_normalize_spdx_known_identifiers():
    assert spdx.normalize_spdx("MIT") == "MIT"
    assert spdx.normalize_spdx("mit") == "MIT"
    assert spdx.normalize_spdx("Apache-2.0") == "Apache-2.0"
    assert spdx.normalize_spdx("GPL-3.0") == "GPL-3.0-only"
    assert spdx.normalize_spdx("gpl-2.0") == "GPL-2.0-only"
    assert spdx.normalize_spdx("apache 2.0") == "Apache-2.0"
    assert spdx.normalize_spdx("CC-BY-SA-4.0") == "CC-BY-SA-4.0"


def test_normalize_spdx_empty_and_unknown():
    assert spdx.normalize_spdx(None) is None
    assert spdx.normalize_spdx("") is None
    assert spdx.normalize_spdx("NOASSERTION") is None
    assert spdx.normalize_spdx("Other") is None
    assert spdx.normalize_spdx("Some-Custom-License") is None


def test_or_later_variant_is_preserved():
    assert spdx.normalize_spdx("GPL-3.0-or-later") == "GPL-3.0-or-later"
    assert spdx.is_known_spdx("GPL-3.0-or-later") is True
    assert spdx.is_known_spdx("Some-Custom-License") is False


def test_display_name():
    assert spdx.display_name("MIT") == "MIT License"
    assert spdx.display_name(None) == "No declared license"
    assert spdx.display_name("Custom-1.0") == "Custom-1.0"
