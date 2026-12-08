"""Prevent accidental reintroduction of internal endpoints or secrets in Git."""
from pathlib import Path

from tools.check_public_source_safety import unsafe_matches

ROOT = Path(__file__).resolve().parents[1]


def test_examples_and_official_documentation_are_safe():
    assert not unsafe_matches(
        "https://matrix.example.org\nhttps://pve.example.org:8006\n"
        "https://docs.example.com\nhttps://service-public.fr"
    )


def test_private_domains_and_ranges_are_detected_without_real_examples():
    # Build synthetic inputs at runtime; do not commit real endpoints even
    # inside a negative test case.
    synthetic_host = ".".join(("testnode", "corp", "fr"))
    findings = unsafe_matches("https://" + synthetic_host)
    assert any(label == "non-example national hostname" for _, label in findings)
    ip = "10" + "." + "42.9.9"
    assert any(label == "private IPv4 address" for _, label in unsafe_matches(ip))


def test_credential_patterns_are_detected_without_embedding_tokens():
    mock_pat = "ghp_" + ("Z" * 24)
    assert any(label == "GitHub token pattern"
               for _, label in unsafe_matches(mock_pat))


def test_published_docs_and_ui_have_no_private_examples():
    for path in [*sorted((ROOT / "docs").rglob("*.md")), ROOT / "README.md",
                 ROOT / "static" / "app.js"]:
        findings = unsafe_matches(path.read_text(encoding="utf-8"))
        assert not findings, (path, findings)


def test_external_private_denylist(tmp_path, monkeypatch):
    path = tmp_path / "private-terms.txt"
    name = "Synthetic" + "Organization"
    path.write_text(name + "\ncase:" + "XY" + "\n", encoding="utf-8")
    monkeypatch.setenv("PUBLIC_SOURCE_PRIVATE_TERMS_FILE", str(path))
    assert unsafe_matches(name.lower()) == [(1, "private denylist match")]
    assert unsafe_matches("XY") == [(1, "private denylist match")]
    assert not unsafe_matches("xy")
