"""Provider claude_code diuji dengan CLI palsu (tanpa login / jaringan)."""
import json
import os
import stat
import sys

from app.config import get_settings
from app.llm.providers import get_provider
from app.pipeline.models import Segment, Transcript

FAKE = """#!{py}
import sys, json
args = sys.argv[1:]
assert "--json-schema" in args and "--tools" in args
sys.stdin.read()
print(json.dumps({payload}))
"""


def _fake_cli(tmp_path, payload):
    p = tmp_path / "claude"
    p.write_text(FAKE.format(py=sys.executable, payload=repr(payload)))
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def _transcript():
    return Transcript(language="id", duration=60,
                      segments=[Segment(start=0, end=40, text="halo semua", words=[])])


def test_claude_code_structured_output(tmp_path, monkeypatch):
    out = {"type": "result", "is_error": False, "result": "",
           "structured_output": {"clips": [{"start_time": 0, "end_time": 40, "title": "A",
                                            "hook_score": 90, "reason": "r"}]}}
    monkeypatch.setattr(get_settings(), "claude_code_bin", _fake_cli(tmp_path, out))
    sel = get_provider("claude_code").select_clips(_transcript(), 1, 3, 30, 60)
    assert sel.clips[0].hook_score == 90


def test_claude_code_error_message(tmp_path, monkeypatch):
    import pytest
    from app.llm.base import LLMError
    out = {"type": "result", "is_error": True, "result": "usage limit reached"}
    monkeypatch.setattr(get_settings(), "claude_code_bin", _fake_cli(tmp_path, out))
    with pytest.raises(LLMError, match="usage limit"):
        get_provider("claude_code").select_clips(_transcript(), 1, 3, 30, 60)
