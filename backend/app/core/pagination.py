"""Cursor-based pagination helpers."""

from __future__ import annotations

import base64
import binascii
import uuid

from app.core.errors import ValidationError


def encode_cursor(value: str, item_id: uuid.UUID) -> str:
    raw = f"{value}|{item_id}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[str, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        value, raw_id = raw.rsplit("|", 1)
        return value, uuid.UUID(raw_id)
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise ValidationError("The pagination cursor is not valid.") from exc
