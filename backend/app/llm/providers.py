"""Implementasi provider: Claude (API), Claude Code (CLI), Gemini, OpenAI, dan Mock (tes tanpa API)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

from app.config import get_settings
from app.llm.base import LLMError, LLMProvider, T
from app.pipeline.models import CaptionSet, ClipCandidate, ClipCaptions, ClipSelection


class ClaudeProvider(LLMProvider):
    name = "claude"

    def complete_json(self, system, user, schema: type[T]) -> T:
        import anthropic

        s = get_settings()
        if not s.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY kosong di .env")
        client = anthropic.Anthropic(api_key=s.anthropic_api_key)
        try:
            resp = client.messages.parse(
                model=s.claude_model,
                max_tokens=16000,
                system=system,
                output_config={"effort": s.claude_effort},
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
        except anthropic.RateLimitError as e:
            raise LLMError(f"Claude rate limit: {e}") from e
        except anthropic.AuthenticationError as e:
            raise LLMError("ANTHROPIC_API_KEY tidak valid") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Claude API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError(f"Tidak bisa terhubung ke Claude API: {e}") from e
        if resp.stop_reason == "refusal":
            raise LLMError("Claude menolak permintaan ini (stop_reason=refusal)")
        if resp.parsed_output is None:
            raise LLMError(f"Claude tidak mengembalikan JSON valid (stop_reason={resp.stop_reason})")
        return resp.parsed_output


class ClaudeCodeProvider(LLMProvider):
    """Pakai CLI Claude Code (`claude -p`) yang sudah login dengan langganan Claude.

    Tidak butuh API key; pemakaian dihitung ke batas langganan Claude Code. Untuk pemakaian pribadi.
    """
    name = "claude_code"

    def complete_json(self, system, user, schema: type[T]) -> T:
        s = get_settings()
        binary = shutil.which(s.claude_code_bin) or s.claude_code_bin
        cmd = [binary, "-p", "--output-format", "json",
               "--json-schema", json.dumps(schema.model_json_schema()),
               "--system-prompt", system,
               "--tools", "", "--no-session-persistence"]
        if s.claude_code_model:
            cmd += ["--model", s.claude_code_model]
        env = dict(os.environ)
        env.pop("ANTHROPIC_API_KEY", None)  # paksa pakai login langganan, bukan API
        try:
            proc = subprocess.run(cmd, input=user, capture_output=True, text=True, encoding="utf-8",
                                  timeout=s.claude_code_timeout, env=env)
        except FileNotFoundError as e:
            raise LLMError("CLI 'claude' tidak ditemukan. Pasang Claude Code lalu login "
                           "(jalankan `claude` sekali), atau isi CLAUDE_CODE_BIN di .env") from e
        except subprocess.TimeoutExpired as e:
            raise LLMError(f"Claude Code tidak menjawab dalam {s.claude_code_timeout} detik") from e

        out = (proc.stdout or "").strip()
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            tail = (proc.stderr or out)[-500:]
            raise LLMError(f"Claude Code gagal (exit {proc.returncode}): {tail}")
        if data.get("is_error") or proc.returncode != 0:
            msg = data.get("result") or data.get("subtype") or (proc.stderr or "")[-300:]
            raise LLMError(f"Claude Code error: {msg}. Cek login (`claude`) atau batas pemakaian langganan")

        payload = data.get("structured_output")
        if payload is None:
            m = re.search(r"\{.*\}", data.get("result") or "", re.S)
            if not m:
                raise LLMError("Claude Code tidak mengembalikan JSON")
            payload = m.group(0)
        try:
            if isinstance(payload, str):
                return schema.model_validate_json(payload)
            return schema.model_validate(payload)
        except Exception as e:
            raise LLMError(f"JSON dari Claude Code tidak sesuai skema: {e}") from e


class GeminiProvider(LLMProvider):
    name = "gemini"

    def complete_json(self, system, user, schema: type[T]) -> T:
        from google import genai
        from google.genai import types

        s = get_settings()
        if not s.gemini_api_key:
            raise LLMError("GEMINI_API_KEY kosong di .env")
        client = genai.Client(api_key=s.gemini_api_key)
        try:
            resp = client.models.generate_content(
                model=s.gemini_model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except Exception as e:  # SDK genai memakai beberapa kelas error berbeda
            raise LLMError(f"Gemini API error: {e}") from e
        if isinstance(resp.parsed, schema):
            return resp.parsed
        try:
            return schema.model_validate_json(resp.text or "")
        except Exception as e:
            raise LLMError(f"Gemini tidak mengembalikan JSON valid: {e}") from e


class OpenAIProvider(LLMProvider):
    name = "openai"

    def complete_json(self, system, user, schema: type[T]) -> T:
        from openai import OpenAI

        s = get_settings()
        if not s.openai_api_key:
            raise LLMError("OPENAI_API_KEY kosong di .env")
        client = OpenAI(api_key=s.openai_api_key)
        try:
            resp = client.beta.chat.completions.parse(
                model=s.openai_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format=schema,
            )
        except Exception as e:
            raise LLMError(f"OpenAI API error: {e}") from e
        parsed = resp.choices[0].message.parsed
        if parsed is None:
            raise LLMError("OpenAI tidak mengembalikan JSON valid")
        return parsed


class MockProvider(LLMProvider):
    """Tanpa API: potong transkrip per kalimat jadi jendela berurutan. Untuk tes pipeline."""
    name = "mock"

    def complete_json(self, system, user, schema):
        raise LLMError("Mock provider tidak mendukung prompt bebas")

    def select_clips(self, transcript, n_min, n_max, dur_min, dur_max, brief=None):
        clips, cur = [], []
        for seg in transcript.segments:
            cur.append(seg)
            if cur[-1].end - cur[0].start >= dur_min:
                clips.append(ClipCandidate(
                    start_time=cur[0].start, end_time=cur[-1].end,
                    title=cur[0].text[:57] + ("..." if len(cur[0].text) > 57 else ""),
                    hook_score=max(1, 80 - 10 * len(clips)), reason="mock: jendela berurutan"))
                cur = []
            if len(clips) >= n_max:
                break
        if not clips and transcript.segments:
            segs = transcript.segments
            clips.append(ClipCandidate(start_time=segs[0].start, end_time=segs[-1].end,
                                       title=segs[0].text[:60], hook_score=50, reason="mock: seluruh video"))
        return ClipSelection(clips=clips)

    def write_captions(self, clips, transcript, brief=None):
        tags = " ".join((brief.hashtags if brief else []) + (["#iklan"] if brief else []))
        items = []
        for i, c in enumerate(clips, 1):
            base = f"{c.title} {tags}".strip()
            items.append(ClipCaptions(index=i, tiktok=base, reels=base, shorts_title=f"{c.title} #shorts",
                                      shorts_description=base, x=base))
        return CaptionSet(items=items)


PROVIDERS = {p.name: p for p in (ClaudeProvider, ClaudeCodeProvider, GeminiProvider, OpenAIProvider,
                                 MockProvider)}


def get_provider(name: str | None = None) -> LLMProvider:
    key = (name or get_settings().llm_provider).lower()
    if key not in PROVIDERS:
        raise LLMError(f"LLM_PROVIDER '{key}' tidak dikenal. Pilihan: {', '.join(PROVIDERS)}")
    return PROVIDERS[key]()
