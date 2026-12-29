"""Test helpers: fake GitHub API transport and API client helpers."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Any

import httpx

MIT_LICENSE_TEXT = """MIT License

Copyright (c) 2024 Acme Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.
"""

APACHE_LICENSE_TEXT = """                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

Copyright 2024 Acme Corporation

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
"""

GPL3_LICENSE_TEXT = """GNU GENERAL PUBLIC LICENSE
                       Version 3, 29 June 2007

Copyright (C) 2007 Free Software Foundation, Inc.
Everyone is permitted to copy and distribute verbatim copies.
"""


@dataclass
class RepoSpec:
    owner: str = "acme"
    name: str = "demo"
    description: str | None = "Demo repository"
    default_branch: str = "main"
    license_key: str | None = "mit"
    license_spdx: str | None = "MIT"
    license_name: str | None = "MIT License"
    commit_sha: str = "a" * 40
    commit_date: str = "2026-01-01T00:00:00Z"
    license_file_name: str | None = "LICENSE"
    license_file_text: str | None = MIT_LICENSE_TEXT
    status: int = 200
    releases: list[dict] = field(default_factory=list)


@dataclass
class FakeGitHub:
    """In-memory GitHub API used through httpx.MockTransport."""

    repos: dict[str, RepoSpec] = field(default_factory=dict)
    requested_paths: list[str] = field(default_factory=list)

    def add(self, spec: RepoSpec) -> RepoSpec:
        self.repos[f"{spec.owner}/{spec.name}".lower()] = spec
        return spec

    def _json(self, status: int, payload: Any) -> httpx.Response:
        return httpx.Response(status, json=payload, headers={"content-type": "application/json"})

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requested_paths.append(path)
        parts = [part for part in path.split("/") if part]
        if len(parts) < 3 or parts[0] != "repos":
            return self._json(404, {"message": "Not Found"})
        owner, repo = parts[1], parts[2]
        spec = self.repos.get(f"{owner}/{repo}".lower())
        if spec is None:
            return self._json(404, {"message": "Not Found"})
        if spec.status != 200:
            return self._json(spec.status, {"message": "error"})
        rest = parts[3:]

        if not rest:
            return self._json(200, self._repo_payload(spec))
        if rest == ["commits"]:
            return self._json(
                200,
                [
                    {
                        "sha": spec.commit_sha,
                        "commit": {"committer": {"date": spec.commit_date}},
                    }
                ],
            )
        if rest == ["releases"]:
            return self._json(200, spec.releases)
        if rest == ["contents"]:
            entries = []
            if spec.license_file_name:
                import hashlib

                blob_sha = hashlib.sha1((spec.license_file_text or "").encode("utf-8")).hexdigest()
                entries.append(
                    {
                        "name": spec.license_file_name,
                        "path": spec.license_file_name,
                        "type": "file",
                        "sha": blob_sha,
                        "size": len((spec.license_file_text or "").encode("utf-8")),
                    }
                )
            entries.append({"name": "README.md", "path": "README.md", "type": "file", "sha": "c" * 40})
            return self._json(200, entries)
        if rest[0] == "contents" and len(rest) == 2 and rest[1] == spec.license_file_name and spec.license_file_text is not None:
            content = base64.b64encode(spec.license_file_text.encode("utf-8")).decode("ascii")
            return self._json(
                200,
                {
                    "name": rest[1],
                    "path": rest[1],
                    "encoding": "base64",
                    "content": content,
                    "size": len(spec.license_file_text.encode("utf-8")),
                },
            )
        return self._json(404, {"message": "Not Found"})

    def _repo_payload(self, spec: RepoSpec) -> dict:
        license_block = None
        if spec.license_key and spec.license_spdx:
            license_block = {
                "key": spec.license_key,
                "name": spec.license_name,
                "spdx_id": spec.license_spdx,
                "url": f"https://api.github.com/licenses/{spec.license_key}",
            }
        return {
            "id": abs(hash(spec.owner + spec.name)) % 10_000,
            "full_name": f"{spec.owner}/{spec.name}",
            "html_url": f"https://github.com/{spec.owner}/{spec.name}",
            "description": spec.description,
            "default_branch": spec.default_branch,
            "license": license_block,
            "archived": False,
            "disabled": False,
            "fork": False,
            "private": False,
            "pushed_at": spec.commit_date,
            "updated_at": spec.commit_date,
        }

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


# --- API helpers ---------------------------------------------------------
def register(client, email: str = "dev@example.com", password: str = "correct-horse-battery") -> dict:
    response = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Dev", "organization_name": "Acme"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_github_source(client, token: str, url: str = "https://github.com/acme/demo", **extra) -> httpx.Response:
    payload = {"url": url, "category": "github_repository", "intended_use": "commercial web application"}
    payload.update(extra)
    return client.post("/v1/sources", json=payload, headers=auth_headers(token))


def decode_json(response: httpx.Response) -> dict:
    return json.loads(response.text)
