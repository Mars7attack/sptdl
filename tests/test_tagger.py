"""Tests for tagger network guards."""

from __future__ import annotations

from sptdl import tagger


def test_download_artwork_rejects_non_http_scheme(monkeypatch):
    def fail_get(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("httpx.get should not be called for non-http URLs")

    monkeypatch.setattr(tagger.httpx, "get", fail_get)

    assert tagger._download_artwork("file:///etc/passwd") is None
    assert tagger._download_artwork("ftp://example.com/cover.jpg") is None
