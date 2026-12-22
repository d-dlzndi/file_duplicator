from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import requests


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

GITHUB_OWNER = "d-dlzndi"
GITHUB_REPOSITORY = "file_duplicator"

GITHUB_API_BASE = (
    f"https://api.github.com/repos/"
    f"{GITHUB_OWNER}/{GITHUB_REPOSITORY}"
)

REQUEST_TIMEOUT = 30
DOWNLOAD_CHUNK_SIZE = 1024 * 1024


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag_name: str
    download_url: str
    digest: str
    asset_name: str


# ---------------------------------------------------------------------------
# GitHub API
# ---------------------------------------------------------------------------

def get_latest_release() -> ReleaseInfo:
    """
    Get the latest published GitHub Release.

    The GitHub /releases/latest endpoint returns the latest
    published non-draft, non-prerelease release.
    """

    url = f"{GITHUB_API_BASE}/releases/latest"

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2026-03-10",
        "User-Agent": "File-Duplicator",
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )

    response.raise_for_status()

    data = response.json()

    tag_name = data["tag_name"]

    if not tag_name.startswith("v"):
        raise RuntimeError(
            f"Unsupported release tag: {tag_name}"
        )

    version = tag_name[1:]

    asset = find_update_asset(
        data.get("assets", [])
    )

    return ReleaseInfo(
        version=version,
        tag_name=tag_name,
        download_url=asset["browser_download_url"],
        digest=asset.get("digest", ""),
        asset_name=asset["name"],
    )


def find_update_asset(
    assets: list[dict],
) -> dict:
    """
    Find the File Duplicator ZIP asset.

    Expected asset name:

        File-Duplicator-0.1.4.zip
    """

    for asset in assets:

        name = asset.get("name", "")

        if (
            name.startswith("File-Duplicator-")
            and name.endswith(".zip")
        ):
            return asset

    raise RuntimeError(
        "File Duplicator ZIP asset was not found."
    )


# ---------------------------------------------------------------------------
# Version comparison
# ---------------------------------------------------------------------------

def parse_version(version: str) -> tuple[int, ...]:
    """
    Parse the leading MAJOR.MINOR.PATCH of a version.

    Example:
        0.1.9                 -> (0, 1, 9)
        0.1.10                -> (0, 1, 10)
        0.2.0.dev1+gdcb7075c9 -> (0, 2, 0)   (hatch-vcs 개발 버전)
    """

    match = re.match(
        r"^v?(\d+)\.(\d+)\.(\d+)",
        version,
    )

    if match is None:
        raise ValueError(
            f"Unsupported version format: {version}"
        )

    return tuple(
        int(part)
        for part in match.groups()
    )


def is_newer_version(
    current_version: str,
    latest_version: str,
) -> bool:
    """
    Return True when latest_version is newer than current_version.
    """

    return parse_version(latest_version) > parse_version(
        current_version
    )


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_release(
    release: ReleaseInfo,
    destination: Path,
) -> None:
    """
    Download the release ZIP.
    """

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    headers = {
        "Accept": "application/octet-stream",
        "User-Agent": "File-Duplicator",
    }

    with requests.get(
        release.download_url,
        headers=headers,
        stream=True,
        timeout=REQUEST_TIMEOUT,
    ) as response:

        response.raise_for_status()

        with destination.open("wb") as file:

            for chunk in response.iter_content(
                chunk_size=DOWNLOAD_CHUNK_SIZE
            ):
                if chunk:
                    file.write(chunk)


# ---------------------------------------------------------------------------
# SHA-256
# ---------------------------------------------------------------------------

def calculate_sha256(
    file_path: Path,
) -> str:
    """
    Calculate SHA-256 hash of a file.
    """

    digest = hashlib.sha256()

    with file_path.open("rb") as file:

        while True:
            chunk = file.read(DOWNLOAD_CHUNK_SIZE)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def verify_release(
    release: ReleaseInfo,
    file_path: Path,
) -> None:
    """
    Verify the downloaded ZIP against GitHub's asset digest.
    """

    if not release.digest:
        raise RuntimeError(
            "GitHub release asset does not provide a digest."
        )

    expected = release.digest

    if expected.startswith("sha256:"):
        expected = expected.removeprefix("sha256:")

    expected = expected.lower()

    actual = calculate_sha256(file_path).lower()

    if actual != expected:
        raise RuntimeError(
            "SHA-256 verification failed.\n"
            f"Expected: {expected}\n"
            f"Actual:   {actual}"
        )