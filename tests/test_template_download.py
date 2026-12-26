import hashlib
import http.client
import io

import pytest

from vcinject import template
from vcinject.errors import InjectError


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_a_failed_download_is_tried_again(monkeypatch):
    data = b"template part"
    calls = []

    def urlopen(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("connection reset")
        if len(calls) == 2:
            raise http.client.IncompleteRead(b"temp")
        return _Response(data)

    monkeypatch.setattr(template.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(template.time, "sleep", lambda s: None)
    assert template._fetch("x.bin", "https://example.invalid/x", hashlib.sha256(data).hexdigest()) == data
    assert len(calls) == 3


def test_a_download_that_keeps_failing_says_so(monkeypatch):
    calls = []

    def urlopen(url, timeout):
        calls.append(url)
        return _Response(b"wrong bytes")

    monkeypatch.setattr(template.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(template.time, "sleep", lambda s: None)
    with pytest.raises(InjectError, match="Checksum mismatch.*tried 3 times"):
        template._fetch("x.bin", "https://example.invalid/x", "0" * 64)
    assert len(calls) == template._ATTEMPTS
