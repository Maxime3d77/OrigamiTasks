#!/usr/bin/env python3
"""Reject private infrastructure examples and recognizable secrets in tracked files.

Public repositories must contain RFC 2606 example domains and RFC 5737
documentation addresses, not real enterprise endpoints.

The scanner reports only file, line and rule name (not sensitive content).
It checks the current working tree, not the Git history: historical commits,
branches, pull request discussions and clones need separate handling.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp",
            ".woff", ".woff2", ".ttf", ".pdf", ".zip", ".gz", ".pyc"}
PUBLIC_FRENCH_DOMAINS = ("gouv.fr", "service-public.fr", "legifrance.gouv.fr")
RULES = {
    # Conservative guard: any unapproved real country-specific hostname in a
    # published source example must be reviewed before it reaches GitHub.
    "non-example national hostname": re.compile(
        r"(?i)(?<![a-z0-9_.-])(?:[a-z0-9-]+\.)*[a-z][a-z0-9-]*\.fr(?![a-z0-9_.-])"
    ),
    "private IPv4 address": re.compile(
        r"(?<![\d.])(?:10\.(?:\d{1,3}\.){2}\d{1,3}"
        r"|192\.168\.\d{1,3}\.\d{1,3}"
        r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\d.])"
    ),
    "private infrastructure domain": re.compile(
        r"(?i)\b(?:[a-z0-9_-]+\.)*infra\.(?!example\.(?:org|com|net)\b)"
        r"[a-z0-9.-]+\b"
    ),
    "internal DNS suffix": re.compile(
        r"(?i)\b(?:[a-z0-9-]+\.)+[a-z0-9-]+\.(?:local|lan|internal|corp|intranet)\b"
    ),
    "site-specific resource identifier": re.compile(
        r"(?i)\b(?:vm|lxc|srv|node)-(?!ci-|to-)[a-z]{2}-[a-z0-9]+(?:-[a-z0-9]+)*\b"
    ),
    "GitHub token pattern": re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    "Google client secret pattern": re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{15,}\b"),
    "AWS access key pattern": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "Slack token pattern": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{25,}\b"),
    "private cryptographic key": re.compile(
        r"-----BEGIN (?:OPENSSH|RSA|EC|DSA|ENCRYPTED) PRIVATE KEY-----"
    ),
}


def unsafe_matches(text: str) -> list[tuple[int, str]]:
    """Return sanitized findings (line number, rule); never echo match text."""
    issues = []
    for label, regex in RULES.items():
        for match in regex.finditer(text):
            if label == "internal DNS suffix" and match.group().lower() == "metadata.google.internal":
                # Standard cloud metadata endpoint explicitly blocked by the application.
                continue
            if label == "non-example national hostname":
                fqdn = match.group().lower()
                if any(fqdn == domain or fqdn.endswith("." + domain)
                       for domain in PUBLIC_FRENCH_DOMAINS):
                    continue
            line = text.count("\n", 0, match.start()) + 1
            issues.append((line, label))
    # Optional private denylist stays outside Git; one literal per line.
    # This permits organization-specific checks without publishing the names.
    denylist = os.environ.get("PUBLIC_SOURCE_PRIVATE_TERMS_FILE")
    if denylist:
        for term in Path(denylist).read_text(encoding="utf-8").splitlines():
            term = term.strip()
            if not term or term.startswith("#"):
                continue
            case_sensitive = term.startswith("case:")
            if case_sensitive:
                term = term[5:].strip()
            if not term:
                continue
            pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", 0 if case_sensitive else re.IGNORECASE)
            for match in pattern.finditer(text):
                issues.append((text.count("\n", 0, match.start()) + 1, "private denylist match"))
    return sorted(set(issues))


def main() -> int:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z"],
        capture_output=True, check=True
    )
    paths = [name.decode("utf-8") for name in result.stdout.split(b"\0") if name]
    failures = 0
    count = 0
    for name in paths:
        path = ROOT / name
        path_issues = unsafe_matches(name + "\n")
        for _, label in path_issues:
            print(f"Tracked path flagged: {label}", file=sys.stderr)
            failures += 1
        if not path.is_file() or path.suffix.lower() in SKIP_EXT:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        count += 1
        for line, label in unsafe_matches(content):
            # Do not log leaked tokens or the offending hostname itself.
            safe_name = "[redacted path]" if path_issues else name
            print(f"{safe_name}:{line}: {label}", file=sys.stderr)
            failures += 1
    if failures:
        print(f"FAILED: {failures} potential public-source disclosures; "
              "replace examples and rerun the scanner.", file=sys.stderr)
        return 1
    print(f"PASS: {count} tracked text files, no flagged infrastructure or secret patterns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
