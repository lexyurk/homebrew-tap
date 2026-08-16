import copy
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from scripts import update_formula


FIXTURES = Path(__file__).parent / "fixtures"
ASSETS = FIXTURES / "assets"


class FixtureClient:
    def __init__(self, release=None, overrides=None):
        if release is None:
            release = json.loads((FIXTURES / "release-v0.1.0.json").read_text())
        self.release = release
        self.overrides = overrides or {}
        self.downloads = []

    def latest_release(self):
        return copy.deepcopy(self.release)

    def download(self, url, max_bytes):
        name = urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])
        self.downloads.append(name)
        content = self.overrides.get(name, (ASSETS / name).read_bytes())
        if len(content) > max_bytes:
            raise update_formula.ReleaseError("fixture exceeds download limit")
        return content


class UpdateFormulaTest(unittest.TestCase):
    def test_github_client_authenticates_when_workflow_token_is_available(self):
        class Response:
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _limit):
                return b"ok"

        captured = []

        def open_request(request, timeout):
            captured.append((request, timeout))
            return Response()

        with mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"}), mock.patch(
            "urllib.request.urlopen", side_effect=open_request
        ):
            self.assertEqual(
                update_formula.GitHubClient()._request(
                    "https://example.com/release", "application/json", 100
                ),
                b"ok",
            )

        self.assertEqual(captured[0][0].get_header("Authorization"), "Bearer test-token")
        self.assertEqual(captured[0][1], 30)

    def test_semantic_version_order_is_numeric(self):
        self.assertGreater(
            update_formula.semantic_version_key("0.10.0"),
            update_formula.semantic_version_key("0.9.9"),
        )

    def test_generates_expected_formula_and_verifies_all_target_archives(self):
        client = FixtureClient()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "Formula" / "garmin-cli.rb"
            self.assertTrue(update_formula.write_if_new_release(client, output))
            self.assertEqual(
                output.read_text(),
                (FIXTURES / "expected" / "garmin-cli.rb").read_text(),
            )

        self.assertEqual(
            client.downloads,
            [
                "checksums.txt",
                "garmin-cli_0.1.0_darwin_amd64.tar.gz",
                "garmin-cli_0.1.0_darwin_arm64.tar.gz",
                "garmin-cli_0.1.0_linux_amd64.tar.gz",
                "garmin-cli_0.1.0_linux_arm64.tar.gz",
            ],
        )

    def test_re_release_same_version_is_a_noop_without_rewriting_or_downloading(self):
        client = FixtureClient(overrides={"checksums.txt": b"changed re-release"})
        expected = (FIXTURES / "expected" / "garmin-cli.rb").read_text()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "garmin-cli.rb"
            output.write_text(expected)
            self.assertFalse(update_formula.write_if_new_release(client, output))
            self.assertEqual(output.read_text(), expected)
        self.assertEqual(client.downloads, [])

    def test_rejects_downgrade_without_rewriting_or_downloading(self):
        client = FixtureClient()
        current = 'class GarminCli < Formula\n  version "0.2.0"\nend\n'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "garmin-cli.rb"
            output.write_text(current)
            with self.assertRaisesRegex(
                update_formula.ReleaseError,
                "older than current formula 0.2.0; refusing to downgrade",
            ):
                update_formula.write_if_new_release(client, output)
            self.assertEqual(output.read_text(), current)
        self.assertEqual(client.downloads, [])

    def test_rejects_prerelease(self):
        release = FixtureClient().release
        release["prerelease"] = True
        with self.assertRaisesRegex(update_formula.ReleaseError, "draft or prerelease"):
            update_formula.validate_release(release)

    def test_rejects_duplicate_asset(self):
        release = FixtureClient().release
        release["assets"].append(copy.deepcopy(release["assets"][1]))
        with self.assertRaisesRegex(update_formula.ReleaseError, "duplicate release asset"):
            update_formula.validate_release(release)

    def test_rejects_untrusted_asset_url(self):
        release = FixtureClient().release
        release["assets"][1]["browser_download_url"] = "https://example.com/archive"
        with self.assertRaisesRegex(update_formula.ReleaseError, "unexpected download URL"):
            update_formula.validate_release(release)

    def test_rejects_missing_target_checksum(self):
        checksums = (ASSETS / "checksums.txt").read_text().splitlines()
        content = ("\n".join(checksums[1:]) + "\n").encode()
        client = FixtureClient(overrides={"checksums.txt": content})
        _, version, urls = update_formula.validate_release(client.latest_release())
        with self.assertRaisesRegex(update_formula.ReleaseError, "missing required checksums"):
            update_formula.verified_target_checksums(client, version, urls)

    def test_rejects_duplicate_checksum(self):
        checksums = (ASSETS / "checksums.txt").read_bytes()
        first_line = checksums.splitlines(keepends=True)[0]
        client = FixtureClient(overrides={"checksums.txt": checksums + first_line})
        _, version, urls = update_formula.validate_release(client.latest_release())
        with self.assertRaisesRegex(update_formula.ReleaseError, "duplicate checksum entry"):
            update_formula.verified_target_checksums(client, version, urls)

    def test_rejects_archive_checksum_mismatch(self):
        name = "garmin-cli_0.1.0_linux_arm64.tar.gz"
        client = FixtureClient(overrides={name: b"tampered archive"})
        _, version, urls = update_formula.validate_release(client.latest_release())
        with self.assertRaisesRegex(update_formula.ReleaseError, f"checksum mismatch for {name}"):
            update_formula.verified_target_checksums(client, version, urls)


if __name__ == "__main__":
    unittest.main()
