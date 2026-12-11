"""Implementasi provider: Claude, Gemini, OpenAI, dan Mock (untuk tes tanpa API key)."""
from __future__ import annotations

from app.config import get_settings
from app.llm.base import SYSTEM_PROMPT, LLMError, LLMProvider, build_user_prompt
from app.pipeline.models import ClipCandidate, ClipSelection, Transcript


class ClaudeProvider(LLMProvider):
    name = "claude"

    def select_clips(self, transcript, n_min, n_max, dur_min, dur_max):
        import anthropic

        s = get_settings()
        if not s.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY kosong di .env")
        client = anthropic.Anthropic(api_key=s.anthropic_api_key)
        try:
            resp = client.messages.parse(
                model=s.claude_model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                output_config={"effort": s.claude_effort},
                messages=[{"role": "user",
                           "content": build_user_prompt(transcript, n_min, n_max, dur_min, dur_max)}],
                output_format=ClipSelection,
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


class GeminiProvider(LLMProvider):
    name = "gemini"

    def select_clips(self, transcript, n_min, n_max, dur_min, dur_max):
        from google import genai
        from google.genai import types

        s = get_settings()
        if not s.gemini_api_key:
            raise LLMError("GEMINI_API_KEY kosong di .env")
        client = genai.Client(api_key=s.gemini_api_key)
        try:
            resp = client.models.generate_content(
                model=s.gemini_model,
                contents=build_user_prompt(transcript, n_min, n_max, dur_min, dur_max),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=ClipSelection,
                ),
            )
        except Exception as e:  # SDK genai memakai beberapa kelas error berbeda
            raise LLMError(f"Gemini API error: {e}") from e
        if isinstance(resp.parsed, ClipSelection):
            return resp.parsed
        try:
            return ClipSelection.model_validate_json(resp.text or "")
        except Exception as e:
            raise LLMError(f"Gemini tidak mengembalikan JSON valid: {e}") from e


class OpenAIProvider(LLMProvider):
    name = "openai"

    def select_clips(self, transcript, n_min, n_max, dur_min, dur_max):
        from openai import OpenAI

        s = get_settings()
        if not s.openai_api_key:
            raise LLMError("OPENAI_API_KEY kosong di .env")
        client = OpenAI(api_key=s.openai_api_key)
        try:
            resp = client.beta.chat.completions.parse(
                model=s.openai_model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": build_user_prompt(transcript, n_min, n_max, dur_min, dur_max)}],
                response_format=ClipSelection,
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

    def select_clips(self, transcript, n_min, n_max, dur_min, dur_max):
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


PROVIDERS = {p.name: p for p in (ClaudeProvider, GeminiProvider, OpenAIProvider, MockProvider)}


def get_provider(name: str | None = None) -> LLMProvider:
    key = (name or get_settings().llm_provider).lower()
    if key not in PROVIDERS:
        raise LLMError(f"LLM_PROVIDER '{key}' tidak dikenal. Pilihan: {', '.join(PROVIDERS)}")
    return PROVIDERS[key]()
