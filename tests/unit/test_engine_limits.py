"""Unit tests for engine resource limits and allowlists."""

from pathlib import Path
from unittest.mock import patch

import pytest

from app.core.errors import ConversionFailedError
from app.engines.ffmpeg import FFmpegEngine
from app.engines.structured_data import StructuredDataEngine


def test_ffmpeg_disallowed_codec_rejected(tmp_path: Path):
    src = tmp_path / "in.wav"
    src.write_bytes(b"RIFF" + b"\x00" * 40)
    tgt = tmp_path / "out.mp3"

    with patch.object(FFmpegEngine, "get_binary_path", return_value="ffmpeg"):
        with pytest.raises(ConversionFailedError, match="Unsupported audio codec"):
            FFmpegEngine.convert(src, tgt, "mp3", {"codec": "evil_codec;rm -rf"})


def test_structured_data_indent_clamped_and_root_tag_sanitized(tmp_path: Path):
    src = tmp_path / "in.json"
    src.write_text('{"a": 1}', encoding="utf-8")
    tgt = tmp_path / "out.xml"

    res = StructuredDataEngine.convert(
        src, tgt, "xml", {"indent": 999, "root_tag": "<script>"}
    )
    xml_text = res.read_text(encoding="utf-8")
    assert "<root>" in xml_text
    assert "<script>" not in xml_text
