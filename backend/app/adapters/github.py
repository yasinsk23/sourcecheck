"""GitHub repository adapter."""

from __future__ import annotations

import base64
import re
from typing import Any

import httpx

from app.adapters.base import (
    Change,
    ChangeReport,
    EvidenceDraft,
    Fingerprint,
    NormalizedSource,
    SourceAdapter,
    SourceMetadata,
    canonical_json_bytes,
    sha256_hex,
    worst_change_class,
)
from app.config import Settings
from app.core.errors import (
    AdapterError,
    RateLimitedError,
    SourceUnavailableError,
    UnsafeUrlError,
    ValidationError,
)
from app.core.url_guard import validate_public_url
from app.domain.enums import ChangeClass, EvidenceType, SourceCategory
from app.policy_engine import parser as license_parser

GITHUB_HOSTS = ("github.com", "www.github.com")
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class GitHubAdapter(SourceAdapter):
    provider = "github"
    category = SourceCategory.GITHUB_REPOSITORY.value

    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self._transport = transport

    # -- URL handling -----------------------------------------------------
    def validate_url(self, url: str) -> NormalizedSource:
        validated = validate_public_url(url, allowed_hosts=GITHUB_HOSTS, resolve_dns=False)
        segments = [segment for segment in validated.path.split("/") if segment]
        if len(segments) < 2:
            raise ValidationError("A GitHub repository URL must contain an owner and a repository name.")
        owner = segments[0]
        repo = segments[1]
        if repo.endswith(".git"):
            repo = repo[: -len(".git")]
        if not _OWNER_RE.match(owner) or not _REPO_RE.match(repo) or repo in {".", ".."}:
            raise ValidationError("The GitHub owner or repository name is not valid.")
        canonical_id = f"github:{owner.lower()}/{repo.lower()}"
        return NormalizedSource(
            provider=self.provider,
            category=self.category,
            canonical_id=canonical_id,
            url=f"https://github.com/{owner}/{repo}",
            owner=owner,
            name=repo,
        )

    # -- HTTP -------------------------------------------------------------
    def _client(self) -> httpx.AsyncClient:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "SourceCheck/0.1",
        }
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"
        return httpx.AsyncClient(
            base_url=self.settings.github_api_base.rstrip("/"),
            headers=headers,
            timeout=self.settings.http_timeout_seconds,
            transport=self._transport,
        )

    async def _get(self, client: httpx.AsyncClient, path: str, *, params: dict | None = None) -> Any:
        try:
            response = await client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise AdapterError("The GitHub request timed out.") from exc
        except httpx.HTTPError as exc:
            raise AdapterError("The GitHub request failed.") from exc

        if response.status_code == 404 or response.status_code == 451:
            raise SourceUnavailableError("The GitHub repository was not found or is not public.")
        if response.status_code in (403, 429) and (
            response.status_code == 429 or response.headers.get("x-ratelimit-remaining") == "0"
        ):
            raise RateLimitedError()
        if response.status_code >= 400:
            raise AdapterError(
                f"GitHub returned HTTP {response.status_code}.",
                details={"status": response.status_code},
            )
        if len(response.content) > self.settings.max_download_bytes:
            raise AdapterError("The GitHub response is larger than the allowed size limit.")
        try:
            return response.json()
        except ValueError as exc:
            raise AdapterError("GitHub returned a response that is not valid JSON.") from exc

    # -- Metadata ---------------------------------------------------------
    async def fetch_metadata(self, source: NormalizedSource) -> SourceMetadata:
        owner, repo = source.owner, source.name
        async with self._client() as client:
            repository = await self._get(client, f"/repos/{owner}/{repo}")
            if not isinstance(repository, dict):
                raise AdapterError("GitHub returned unexpected repository metadata.")
            default_branch = repository.get("default_branch") or "HEAD"

            commit_sha = None
            commit_date = None
            commits = await self._get(
                client, f"/repos/{owner}/{repo}/commits", params={"sha": default_branch, "per_page": 1}
            )
            if isinstance(commits, list) and commits:
                commit_sha = commits[0].get("sha")
                commit = commits[0].get("commit") or {}
                commit_date = (commit.get("committer") or {}).get("date")

            files: dict[str, str] = {}
            license_path: str | None = None
            root_entries = await self._get(client, f"/repos/{owner}/{repo}/contents")
            if isinstance(root_entries, list):
                for entry in root_entries:
                    if not isinstance(entry, dict) or entry.get("type") != "file":
                        continue
                    entry_name = str(entry.get("name", ""))
                    if license_parser.is_license_file_name(entry_name):
                        path = str(entry.get("path") or entry_name)
                        blob_sha = entry.get("sha")
                        if blob_sha:
                            files[path] = str(blob_sha)
                        if license_path is None or entry_name.lower() in {"license", "license.md", "license.txt"}:
                            license_path = path

            releases: list[dict] = []
            try:
                releases_raw = await self._get(
                    client, f"/repos/{owner}/{repo}/releases", params={"per_page": 5}
                )
                if isinstance(releases_raw, list):
                    releases = [
                        {
                            "tag_name": item.get("tag_name"),
                            "name": item.get("name"),
                            "published_at": item.get("published_at"),
                            "prerelease": item.get("prerelease"),
                        }
                        for item in releases_raw[:5]
                        if isinstance(item, dict)
                    ]
            except (AdapterError, SourceUnavailableError):
                releases = []

        license_block = repository.get("license") if isinstance(repository.get("license"), dict) else None
        spdx_id, _signals = license_parser.detect_from_metadata(license_block)
        license_name = None
        if license_block:
            license_name = license_block.get("name") or spdx_id

        raw = {
            "repo_id": repository.get("id"),
            "full_name": repository.get("full_name"),
            "html_url": repository.get("html_url"),
            "description": repository.get("description"),
            "default_branch": default_branch,
            "license": license_block,
            "archived": repository.get("archived"),
            "disabled": repository.get("disabled"),
            "fork": repository.get("fork"),
            "private": repository.get("private", False),
            "pushed_at": repository.get("pushed_at"),
            "updated_at": repository.get("updated_at"),
            "latest_commit_sha": commit_sha,
            "latest_commit_date": commit_date,
            "releases": releases,
        }

        return SourceMetadata(
            provider=self.provider,
            canonical_id=source.canonical_id,
            url=source.url,
            name=repository.get("full_name") or f"{owner}/{repo}",
            description=repository.get("description"),
            default_branch=default_branch,
            revision=commit_sha,
            license_spdx=spdx_id,
            license_name=license_name,
            license_declared=license_block is not None,
            license_file_path=license_path,
            files=files,
            raw=raw,
        )

    # -- Evidence ---------------------------------------------------------
    async def _fetch_license_text(
        self, client: httpx.AsyncClient, owner: str, repo: str, path: str
    ) -> str | None:
        payload = await self._get(client, f"/repos/{owner}/{repo}/contents/{path}")
        if not isinstance(payload, dict):
            raise AdapterError("GitHub returned unexpected license file metadata.")
        if payload.get("size", 0) > self.settings.max_download_bytes:
            raise AdapterError("The license file is larger than the allowed size limit.")
        encoding = payload.get("encoding")
        content = payload.get("content")
        if encoding != "base64" or not isinstance(content, str):
            raise AdapterError("The license file content could not be read.")
        try:
            decoded = base64.b64decode(content)
        except Exception as exc:  # binascii.Error
            raise AdapterError("The license file content is not valid base64.") from exc
        if len(decoded) > self.settings.max_download_bytes:
            raise AdapterError("The license file is larger than the allowed size limit.")
        if b"\x00" in decoded[:4096]:
            raise AdapterError("The license file looks binary and was not parsed.")
        return decoded.decode("utf-8", errors="replace")

    async def collect_evidence(
        self, source: NormalizedSource, metadata: SourceMetadata
    ) -> list[EvidenceDraft]:
        owner, repo = source.owner, source.name
        drafts: list[EvidenceDraft] = []

        # The document must be stable for identical repository state so that
        # content hashes stay comparable across analyses.
        metadata_doc = dict(metadata.raw)
        drafts.append(
            EvidenceDraft(
                evidence_type=EvidenceType.SOURCE_METADATA,
                title=f"GitHub repository metadata: {metadata.name}",
                url=metadata.url,
                content=canonical_json_bytes(metadata_doc).decode("utf-8"),
                content_type="application/json",
                extracted={
                    "license_spdx": metadata.license_spdx,
                    "license_declared": metadata.license_declared,
                    "license_file_path": metadata.license_file_path,
                    "latest_commit_sha": metadata.revision,
                    "default_branch": metadata.default_branch,
                },
            )
        )

        if metadata.license_file_path:
            async with self._client() as client:
                text = await self._fetch_license_text(client, owner, repo, metadata.license_file_path)
            if text is not None:
                text_detection = license_parser.detect_from_text(text, metadata.license_file_path)
                blob_url = (
                    f"{metadata.url}/blob/{metadata.default_branch}/{metadata.license_file_path}"
                )
                drafts.append(
                    EvidenceDraft(
                        evidence_type=EvidenceType.REPOSITORY_LICENSE_FILE,
                        title=f"License file: {metadata.license_file_path}",
                        url=blob_url,
                        content=text,
                        content_type="text/plain",
                        extracted={
                            "path": metadata.license_file_path,
                            "detected_spdx": text_detection.spdx_id,
                            "detection_confidence": text_detection.confidence,
                            "detection_signals": text_detection.signals,
                            "commit_sha": metadata.revision,
                            "file_sha256": sha256_hex(text.encode("utf-8")),
                        },
                    )
                )
        return drafts

    # -- Fingerprint and change detection ---------------------------------
    def calculate_fingerprint(self, metadata: SourceMetadata) -> Fingerprint:
        components = {
            "provider": self.provider,
            "canonical_id": metadata.canonical_id,
            "default_branch": metadata.default_branch,
            "commit_sha": metadata.revision,
            "license_spdx": metadata.license_spdx,
            "license_file_path": metadata.license_file_path,
            "files": dict(sorted(metadata.files.items())),
        }
        return Fingerprint(primary=sha256_hex(canonical_json_bytes(components)), components=components)

    def detect_changes(self, previous: dict, current: dict) -> ChangeReport:
        changes: list[Change] = []
        prev_files = previous.get("files") or {}
        curr_files = current.get("files") or {}

        prev_license_path = previous.get("license_file_path")
        curr_license_path = current.get("license_file_path")

        # License file changes are material.
        previous_license_hashes = {prev_files[p] for p in prev_files if p == prev_license_path} if prev_license_path else set()
        current_license_hashes = {curr_files[p] for p in curr_files if p == curr_license_path} if curr_license_path else set()
        if prev_license_path and not curr_license_path:
            changes.append(
                Change("license_file", ChangeClass.MATERIAL, "The license file was removed.", prev_license_path, None)
            )
        elif curr_license_path and not prev_license_path:
            changes.append(
                Change("license_file", ChangeClass.MATERIAL, "A license file was added.", None, curr_license_path)
            )
        elif previous_license_hashes != current_license_hashes:
            changes.append(
                Change(
                    "license_file",
                    ChangeClass.MATERIAL,
                    "The license file content changed.",
                    sorted(previous_license_hashes),
                    sorted(current_license_hashes),
                )
            )

        # Provider license metadata change.
        if previous.get("license_spdx") != current.get("license_spdx"):
            changes.append(
                Change(
                    "license_spdx",
                    ChangeClass.MATERIAL,
                    "The declared license identifier changed.",
                    previous.get("license_spdx"),
                    current.get("license_spdx"),
                )
            )

        # Default branch switch changes the served tree.
        if previous.get("default_branch") != current.get("default_branch"):
            changes.append(
                Change(
                    "default_branch",
                    ChangeClass.MATERIAL,
                    "The default branch changed.",
                    previous.get("default_branch"),
                    current.get("default_branch"),
                )
            )

        # New commits that do not touch license-relevant files are cosmetic.
        if previous.get("commit_sha") != current.get("commit_sha") and not any(
            change.classification == ChangeClass.MATERIAL for change in changes
        ):
            changes.append(
                Change(
                    "commit_sha",
                    ChangeClass.COSMETIC,
                    "New commits were pushed without changes to license-relevant files.",
                    previous.get("commit_sha"),
                    current.get("commit_sha"),
                )
            )

        return ChangeReport(classification=worst_change_class(changes), changes=changes)
