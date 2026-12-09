"""OpenAI client wrapper with automatic retry, JSON parsing, and Whisper transcription."""

import json
import os
import time

import streamlit as st
from openai import OpenAI

from telemetry import log_event, log_llm


def has_api_key():
    """Check whether OPENAI_API_KEY is configured."""
    if os.getenv("OPENAI_API_KEY"):
        return True
    try:
        return bool(st.secrets.get("OPENAI_API_KEY"))
    except Exception:
        return False


def _get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("OPENAI_API_KEY")
        except Exception:
            api_key = None
    return OpenAI(api_key=api_key) if api_key else None


def call_llm_json(task, prompt, temperature=0.2, model="gpt-4.1-mini", timeout=25):
    """
    Unified JSON-mode LLM call:
    - Retries once automatically (up to 2 attempts)
    - Logs every attempt to llm_log
    - Emits llm_error event on final failure
    """
    client = _get_openai_client()
    if not client:
        return None, {}, "AI is not configured. Using local rules instead."

    last_error = ""
    for attempt in range(2):
        start = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                timeout=timeout,
            )
            latency_ms = round((time.perf_counter() - start) * 1000)
            usage = getattr(resp, "usage", None)
            meta = {
                "latency_ms": latency_ms,
                "prompt_tokens": usage.prompt_tokens if usage else 0,
                "completion_tokens": usage.completion_tokens if usage else 0,
            }
            data = json.loads(resp.choices[0].message.content)
            log_llm(task, model, latency_ms, "ok", meta["prompt_tokens"], meta["completion_tokens"])
            return data, meta, None
        except Exception as e:
            latency_ms = round((time.perf_counter() - start) * 1000)
            last_error = f"{type(e).__name__}: {e}"
            log_llm(task, model, latency_ms, f"retry_{attempt}_failed", error=last_error)

    log_event("llm_error", {"task": task, "error": last_error})
    return None, {}, "AI request failed. Using local rules instead."


def transcribe_audio(data, filename="answer.wav"):
    """Transcribe recorded interview answer via Whisper."""
    client = _get_openai_client()
    if not client:
        return "", "Transcription is unavailable right now. Please type your answer instead."
    last_error = ""
    for _ in range(2):
        start = time.perf_counter()
        try:
            resp = client.audio.transcriptions.create(model="whisper-1", file=(filename, data))
            text = (resp.text or "").strip()
            log_llm("transcribe", "whisper-1", round((time.perf_counter() - start) * 1000), "ok")
            return text, None
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            log_llm(
                "transcribe", "whisper-1", round((time.perf_counter() - start) * 1000),
                "failed", error=last_error,
            )
    log_event("llm_error", {"task": "transcribe", "error": last_error})
    return "", "Transcription failed. Please type your answer or try again."
