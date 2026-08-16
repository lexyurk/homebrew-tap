# Homebrew tap

Homebrew packages maintained by [lexyurk](https://github.com/lexyurk).

## garmin-cli

Install [garmin-cli](https://github.com/lexyurk/garmin-cli):

```sh
brew install lexyurk/tap/garmin-cli
```

Upgrade it after a new stable release:

```sh
brew update
brew upgrade garmin-cli
```

The formula will appear after the first stable `garmin-cli` release. Prereleases
are never packaged.

## Automation and security

An hourly GitHub Actions workflow, also available through manual dispatch,
queries the latest stable `lexyurk/garmin-cli` GitHub Release. For a new
version, the repository-owned generator:

- requires exactly one release asset for each supported Homebrew target:
  macOS and Linux on amd64 and arm64;
- downloads `checksums.txt` and independently hashes every selected archive;
- rejects missing, duplicate, malformed, mismatched, or non-GitHub assets;
- refuses to downgrade if GitHub's latest-published release has a lower version;
- generates the formula deterministically and commits only version changes.

The workflow uses only an official, commit-pinned `actions/checkout` action.
Its built-in `GITHUB_TOKEN` has `contents: write` permission only in this tap,
uses authenticated read access for the public upstream release, and no personal
access token or cross-repository write credential is used.
