"""On-demand local capability probes. Never pass through arbitrary upstream fields."""

import asyncio
import os
import re
from pathlib import Path

import httpx


async def probe(name, audio, translations):
    async def get(client, path, headers=None):
        response = await client.get(path, headers=headers, timeout=3)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise TypeError
        return data

    result = {"name": name, "state": "Unverified", "device": "Unknown"}
    try:
        async with asyncio.timeout(5):
            if name == "English":
                health = await get(audio.http, "/health")
                revision = await get(audio.http, "/v1/narration/revision")
                available = (
                    health.get("sample_rate") == 24000 and health.get("voices", 0) > 0
                )
            elif name == "Translation":
                key = (
                    "m" * 40
                    if getattr(translations, "synthetic", False)
                    else (
                        Path(os.environ["READER_TRANSLATION_KEY_FILE"])
                        .read_text("ascii")
                        .strip()
                    )
                )
                if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", key):
                    raise OSError
                headers = {"Authorization": "Bearer " + key}
                health = await get(translations.client, "/v1/health", headers)
                caps = await get(translations.client, "/v1/capabilities", headers)
                available = (
                    health.get("api") == 1
                    and caps.get("target") == "zh-Hans"
                    and caps.get("primary") == "Qwen3-8B"
                )
                revision = await get(translations.client, "/v1/revision", headers)
            else:
                headers = audio.zh.headers()
                health = await get(audio.zh.http, "/v1/health", headers)
                caps = await get(audio.zh.http, "/v1/capabilities", headers)
                revision = await get(audio.zh.http, "/v1/revision", headers)
                available = (
                    caps.get("rate") == 24000
                    and audio.cache.p.zh_voice
                    in caps["voices"][audio.cache.p.zh_provider]
                )
                if audio.cache.p.zh_provider == "ko":
                    result["phonemes"] = (
                        "Supported"
                        if caps.get("english_phonemes") is True
                        else "Unverified"
                    )
            device = health.get("device")
            if name == "Translation" and available:
                result["model"] = "Qwen3-8B"
            elif name == "English" and available:
                result["model"] = "Kokoro"
            elif name == "Mandarin" and available:
                result["model"] = {"ko": "Kokoro", "default": "MeloTTS"}.get(
                    audio.cache.p.zh_provider, "Qwen3-TTS"
                )
            if device in ("cpu", "cuda"):
                result["device"] = device.upper()
            digest = revision.get("revision", revision.get("version"))
            if name == "Translation" and isinstance(revision.get("versions"), dict):
                digest = revision["versions"].get("Qwen3-8B", digest)
            if isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest):
                result["revision"] = digest[:10]
            status = str(health.get("status", "")).split(" ", 1)[0]
            result["state"] = (
                "Check compatibility"
                if not available
                else "Busy"
                if health.get("ready") is False
                else status
                if status in ("Idle", "Loading", "Synthesizing")
                else "Available"
            )
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        result["state"] = (
            "Check credentials"
            if code in (401, 403)
            else "Check compatibility"
            if code in (404, 405)
            else "Unavailable"
        )
    except (TimeoutError, httpx.TimeoutException):
        result["state"] = "Timed out"
    except (OSError, httpx.HTTPError):
        result["state"] = "Unavailable"
    except (ValueError, KeyError, TypeError, AttributeError):
        result["state"] = "Check compatibility"
    return result
