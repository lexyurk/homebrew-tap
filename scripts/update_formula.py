#!/usr/bin/env python3
"""Generate the garmin-cli Homebrew formula from its latest stable release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Protocol, Sequence, Tuple


REPOSITORY = "lexyurk/garmin-cli"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
USER_AGENT = "lexyurk-homebrew-tap-formula-updater/1"
VERSION_RE = re.compile(
    r"^v(?P<version>(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))$"
)
FORMULA_VERSION_RE = re.compile(r'^\s*version\s+"([^"]+)"\s*$', re.MULTILINE)
CHECKSUM_RE = re.compile(r"^([0-9a-fA-F]{64})[ \t]+\*?(.+?)\s*$")
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_CHECKSUM_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024

TARGETS: Tuple[Tuple[str, str], ...] = (
    ("darwin", "amd64"),
    ("darwin", "arm64"),
    ("linux", "amd64"),
    ("linux", "arm64"),
)


class ReleaseError(RuntimeError):
    """The upstream release is missing or unsafe to use."""


class NoStableRelease(RuntimeError):
    """GitHub does not have a stable release for the project yet."""


class ReleaseClient(Protocol):
    def latest_release(self) -> Mapping[str, Any]:
        ...

    def download(self, url: str, max_bytes: int) -> bytes:
        ...


class GitHubClient:
    """Small, unauthenticated GitHub client for a public source repository."""

    def _request(self, url: str, accept: str, max_bytes: int) -> bytes:
        headers = {
            "Accept": accept,
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            url,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                length = response.headers.get("Content-Length")
                if length is not None and int(length) > max_bytes:
                    raise ReleaseError(f"download is larger than {max_bytes} bytes: {url}")
                body = response.read(max_bytes + 1)
        except urllib.error.HTTPError as exc:
            if url == API_URL and exc.code == 404:
                raise NoStableRelease("no stable garmin-cli release exists yet") from exc
            raise ReleaseError(f"GitHub returned HTTP {exc.code} for {url}") from exc
        except urllib.error.URLError as exc:
            raise ReleaseError(f"could not download {url}: {exc.reason}") from exc

        if len(body) > max_bytes:
            raise ReleaseError(f"download is larger than {max_bytes} bytes: {url}")
        return body

    def latest_release(self) -> Mapping[str, Any]:
        raw = self._request(API_URL, "application/vnd.github+json", MAX_JSON_BYTES)
        try:
            document = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ReleaseError("latest release response is not valid JSON") from exc
        if not isinstance(document, dict):
            raise ReleaseError("latest release response must be a JSON object")
        return document

    def download(self, url: str, max_bytes: int) -> bytes:
        return self._request(url, "application/octet-stream", max_bytes)


def archive_name(version: str, os_name: str, arch: str) -> str:
    return f"garmin-cli_{version}_{os_name}_{arch}.tar.gz"


def validate_release(document: Mapping[str, Any]) -> Tuple[str, str, Dict[str, str]]:
    tag = document.get("tag_name")
    if not isinstance(tag, str):
        raise ReleaseError("release tag_name must be a string")
    match = VERSION_RE.fullmatch(tag)
    if match is None:
        raise ReleaseError(f"release tag is not a stable semantic version: {tag!r}")
    if document.get("draft") is not False or document.get("prerelease") is not False:
        raise ReleaseError("latest release is a draft or prerelease")

    assets = document.get("assets")
    if not isinstance(assets, list):
        raise ReleaseError("release assets must be a list")

    urls: Dict[str, str] = {}
    for asset in assets:
        if not isinstance(asset, dict):
            raise ReleaseError("every release asset must be an object")
        name = asset.get("name")
        url = asset.get("browser_download_url")
        if not isinstance(name, str) or not isinstance(url, str):
            raise ReleaseError("every release asset needs a name and browser_download_url")
        if name in urls:
            raise ReleaseError(f"duplicate release asset: {name}")
        expected_url = (
            f"https://github.com/{REPOSITORY}/releases/download/"
            f"{urllib.parse.quote(tag, safe='')}/{urllib.parse.quote(name, safe='')}"
        )
        if url != expected_url:
            raise ReleaseError(f"unexpected download URL for {name}: {url}")
        urls[name] = url

    version = match.group("version")
    required = ["checksums.txt"] + [
        archive_name(version, os_name, arch) for os_name, arch in TARGETS
    ]
    missing = [name for name in required if name not in urls]
    if missing:
        raise ReleaseError(f"missing required release assets: {', '.join(missing)}")
    return tag, version, urls


def parse_checksums(text: str) -> Dict[str, str]:
    checksums: Dict[str, str] = {}
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = CHECKSUM_RE.fullmatch(line)
        if match is None:
            raise ReleaseError(f"malformed checksum line {line_number}")
        digest, name = match.groups()
        if name in checksums:
            raise ReleaseError(f"duplicate checksum entry: {name}")
        checksums[name] = digest.lower()
    return checksums


def verified_target_checksums(
    client: ReleaseClient,
    version: str,
    urls: Mapping[str, str],
) -> Dict[Tuple[str, str], str]:
    raw_checksums = client.download(urls["checksums.txt"], MAX_CHECKSUM_BYTES)
    try:
        checksums = parse_checksums(raw_checksums.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ReleaseError("checksums.txt is not UTF-8") from exc

    required_names = [archive_name(version, os_name, arch) for os_name, arch in TARGETS]
    missing = [name for name in required_names if name not in checksums]
    if missing:
        raise ReleaseError(f"missing required checksums: {', '.join(missing)}")

    verified: Dict[Tuple[str, str], str] = {}
    for os_name, arch in TARGETS:
        name = archive_name(version, os_name, arch)
        archive = client.download(urls[name], MAX_ARCHIVE_BYTES)
        actual = hashlib.sha256(archive).hexdigest()
        expected = checksums[name]
        if actual != expected:
            raise ReleaseError(f"checksum mismatch for {name}: expected {expected}, got {actual}")
        verified[(os_name, arch)] = expected
    return verified


def render_formula(
    tag: str,
    version: str,
    checksums: Mapping[Tuple[str, str], str],
) -> str:
    base = f"https://github.com/{REPOSITORY}/releases/download/{tag}"

    def stanza(os_name: str, ruby_os: str) -> Sequence[str]:
        arm_name = archive_name(version, os_name, "arm64")
        intel_name = archive_name(version, os_name, "amd64")
        return (
            f"  on_{ruby_os} do",
            "    if Hardware::CPU.arm?",
            f'      url "{base}/{arm_name}"',
            f'      sha256 "{checksums[(os_name, "arm64")]}"',
            "    else",
            f'      url "{base}/{intel_name}"',
            f'      sha256 "{checksums[(os_name, "amd64")]}"',
            "    end",
            "  end",
        )

    lines = [
        "class GarminCli < Formula",
        '  desc "Fast, ergonomic command-line client for Garmin Connect"',
        f'  homepage "https://github.com/{REPOSITORY}"',
        f'  version "{version}"',
        '  license "MIT"',
        "",
        *stanza("darwin", "macos"),
        "",
        *stanza("linux", "linux"),
        "",
        "  def install",
        '    bin.install "garmin"',
        "  end",
        "",
        "  test do",
        '    assert_match version.to_s, shell_output("#{bin}/garmin version")',
        "  end",
        "end",
        "",
    ]
    return "\n".join(lines)


def current_formula_version(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    match = FORMULA_VERSION_RE.search(path.read_text(encoding="utf-8"))
    if match is None:
        raise ReleaseError(f"existing formula has no parseable version: {path}")
    version = match.group(1)
    if VERSION_RE.fullmatch(f"v{version}") is None:
        raise ReleaseError(f"existing formula has a non-stable version: {version!r}")
    return version


def semantic_version_key(version: str) -> Tuple[int, int, int]:
    match = VERSION_RE.fullmatch(f"v{version}")
    if match is None:
        raise ReleaseError(f"not a stable semantic version: {version!r}")
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def write_if_new_release(client: ReleaseClient, output: Path) -> bool:
    document = client.latest_release()
    tag, version, urls = validate_release(document)
    current_version = current_formula_version(output)
    if current_version == version:
        print(f"Formula is already at {version}; nothing to do.")
        return False
    if current_version is not None and semantic_version_key(version) < semantic_version_key(
        current_version
    ):
        raise ReleaseError(
            f"latest published release {version} is older than current formula "
            f"{current_version}; refusing to downgrade"
        )

    checksums = verified_target_checksums(client, version, urls)
    formula = render_formula(tag, version, checksums)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=output.parent, delete=False
    ) as temporary:
        temporary.write(formula)
        temporary_path = Path(temporary.name)
    os.replace(temporary_path, output)
    os.chmod(output, 0o644)
    print(f"Generated {output} for garmin-cli {version}.")
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Formula/garmin-cli.rb"),
        help="formula path (default: Formula/garmin-cli.rb)",
    )
    args = parser.parse_args(argv)

    try:
        write_if_new_release(GitHubClient(), args.output)
    except NoStableRelease as exc:
        print(f"No update: {exc}.")
        return 0
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
