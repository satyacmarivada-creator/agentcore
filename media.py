"""Photos and speech (spec 003): checking photos, describing them with a local vision model, and turning
recorded speech into text with local Whisper. Nothing here is sent to an outside service.

Tests replace describe_photo and transcribe with stand-ins, so no model is needed to test the rules.
"""
import base64
import binascii
import io
import os
import threading

VISION_MODEL = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base.en")
MAX_PHOTO_MB = float(os.getenv("MAX_PHOTO_MB", "5"))
MAX_AUDIO_MB = float(os.getenv("MAX_AUDIO_MB", "3"))
# Loading the vision model takes minutes on a laptop CPU, so it stays loaded longer than Ollama's default 5 minutes.
VISION_KEEP_ALIVE = os.getenv("VISION_KEEP_ALIVE", "30m")

PHOTO_PROMPT = (
    "This photo was sent to a city parks department to report a problem at a park facility. "
    "In 1 to 3 short sentences, describe any damage, hazard, mess, graffiti or other maintenance problem you can see. "
    "If you see no problem, say 'No problem visible.' and briefly say what the photo shows. "
    "Do not guess the name of the park or facility."
)


class MediaError(ValueError):
    """The resident sent something that cannot be accepted. The message is shown to them."""


class MediaUnavailable(RuntimeError):
    """A local model needed for photos or speech is not available right now."""


def _decode(data: str, max_mb: float, what: str) -> bytes:
    try:
        raw = base64.b64decode(data or "", validate=True)
    except (binascii.Error, ValueError):
        raise MediaError(f"The {what} could not be read.")
    if not raw:
        raise MediaError(f"The {what} is empty.")
    if len(raw) > max_mb * 1024 * 1024:
        raise MediaError(f"{what.capitalize()}s must be {max_mb:g} MB or smaller.")
    return raw


def _image_type(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def check_photo(photo: dict) -> tuple[bytes, str]:
    """(bytes, media type) of a photo from a request. The type is read from the bytes, not trusted from the client."""
    raw = _decode((photo or {}).get("data", ""), MAX_PHOTO_MB, "photo")
    media_type = _image_type(raw)
    if not media_type:
        raise MediaError("Photos must be JPEG, PNG or WebP.")
    return raw, media_type


def describe_photo(raw: bytes) -> str:
    """What the photo shows that matters for maintenance, from the local vision model."""
    try:
        import ollama
        client = ollama.Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
        reply = client.chat(model=VISION_MODEL, options={"temperature": 0.1, "num_ctx": 4096},
                            keep_alive=VISION_KEEP_ALIVE,
                            messages=[{"role": "user", "content": PHOTO_PROMPT, "images": [raw]}])
        text = (reply.message.content or "").strip()
    except Exception as e:  # model not pulled, Ollama not running, ...
        raise MediaUnavailable(f"{VISION_MODEL}: {e}") from e
    if not text:
        raise MediaUnavailable(f"{VISION_MODEL} returned no description")
    return text


_WHISPER = None
_WHISPER_LOCK = threading.Lock()


def _whisper():
    global _WHISPER
    with _WHISPER_LOCK:
        if _WHISPER is None:
            from faster_whisper import WhisperModel
            _WHISPER = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        return _WHISPER


def check_audio(audio: dict) -> bytes:
    return _decode((audio or {}).get("data", ""), MAX_AUDIO_MB, "recording")


def transcribe(raw: bytes, hint: str = "") -> str:
    """Speech to text, entirely in memory: the recording is never written to disk.
    hint: words Whisper should expect, such as facility names, so "Tennis Court 1" is not written "court one"."""
    try:
        segments, _ = _whisper().transcribe(io.BytesIO(raw), language="en", vad_filter=True,
                                            initial_prompt=hint or None)
        return " ".join(s.text.strip() for s in segments).strip()
    except Exception as e:
        raise MediaUnavailable(str(e)) from e
