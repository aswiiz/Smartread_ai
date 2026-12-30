"""TTS engines (Indic-TTS on Coqui, Edge, Sarvam, MMS) and the voice catalogue."""
import asyncio
import base64
import io
import json
import logging
import threading
import time
import wave
from datetime import date

import requests
from django.conf import settings
from app.services.speech.audio_generator import chunk as split_text, prepare_text

log = logging.getLogger(__name__)
CHUNK_CHARS = 1500  # long pages are split; Sarvam rejects requests over 2500
CANDIDATES = {
    "en": ["en-IN-NeerjaNeural", "en-IN-PrabhatNeural"],
    "ml": ["ml-IN-SobhanaNeural", "ml-IN-MidhunNeural"],
    "hi": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"],
}
SARVAM_SPEAKERS = ["priya", "shubh"]
MMS = {"ml": "facebook/mms-tts-mal", "hi": "facebook/mms-tts-hin"}
_live = {"at": 0.0, "ids": None}
_indic_models, _indic_lock, _quota_lock = {}, threading.Lock(), threading.Lock()


class SpeechError(Exception):
    pass


def _live_voices():
    """IDs from the live Edge catalogue, or None if it cannot be checked."""
    if settings.AI_MODE == "mock":
        return None
    if time.time() - _live["at"] > 3600:
        _live["at"] = time.time()
        try:
            import edge_tts
            voices = asyncio.run(asyncio.wait_for(edge_tts.list_voices(), 10))
            _live["ids"] = {v["ShortName"] for v in voices}
        except Exception as exc:
            log.warning("Voice catalogue unavailable: %s", type(exc).__name__)
            _live["ids"] = None
    return _live["ids"]


def indic_paths(language):
    root = settings.INDIC_TTS_DIR / language
    return {"tts_checkpoint": root / "fastpitch" / "best_model.pth",
            "tts_config_path": root / "fastpitch" / "config.json",
            "tts_speakers_file": root / "fastpitch" / "speakers.pth",
            "vocoder_checkpoint": root / "hifigan" / "best_model.pth",
            "vocoder_config": root / "hifigan" / "config.json"}


def indic_installed(language):
    return all(p.is_file() for p in indic_paths(language).values())


def _entry(voice_id, language, provider, name, online, verified=None):
    return {"voice_id": voice_id, "language": language, "locale": f"{language}-IN",
            "provider": provider, "display_name": name, "requires_internet": online,
            "offline_available": not online, "verified": verified}


def catalogue():
    if settings.AI_MODE == "local":
        from . import local_ai  # lazy: local_ai imports this module
        return local_ai.voices()
    live = _live_voices()
    voices = []
    for lang, ids in CANDIDATES.items():
        if indic_installed(lang):
            voices += [_entry(f"indic-{lang}-{g}", lang, "indic", f"Indic {g}", False)
                       for g in ("female", "male")]
        voices += [_entry(v, lang, "edge-tts", v.split("-")[2].replace("Neural", ""), True,
                          None if live is None else v in live) for v in ids]
        if settings.SARVAM_API_KEY:
            voices += [_entry(f"sarvam-{lang}-{n}", lang, "sarvam", f"Sarvam {n.title()}", True)
                       for n in SARVAM_SPEAKERS]
    return voices


def provider_of(voice_id):
    prefix = voice_id.split("-")[0]
    return prefix if prefix in ("indic", "sarvam") else "edge-tts"


def check_voice(language, voice_id):
    entry = next((v for v in catalogue()
                  if v["voice_id"] == voice_id and v["language"] == language), None)
    if not entry:
        raise SpeechError("That voice is not available for the selected language.")
    # Local voices are listed unverified until first use; only the cloud catalogue can reject.
    if settings.AI_MODE != "local" and entry["verified"] is False:
        raise SpeechError("That voice is not in the live catalogue.")


def _wav(samples_int16, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples_int16)
    return buf.getvalue()


def _edge(text, voice, speed):
    import edge_tts

    async def run():
        out = bytearray()
        rate = f"{round((speed - 1) * 100):+d}%"
        async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
            if chunk["type"] == "audio":
                out += chunk["data"]
        return bytes(out)

    data = asyncio.run(asyncio.wait_for(run(), settings.TTS_TIMEOUT))
    if not data:
        raise SpeechError("Edge TTS returned no audio.")
    return data, "audio/mpeg", len(data) * 8 / 48000  # default stream is 48 kbit/s


def _mms(text, language, speed):
    import numpy as np
    import torch
    from transformers import AutoTokenizer, VitsModel
    name = MMS[language]
    # local_files_only: never download large models while the app is running
    tokenizer = AutoTokenizer.from_pretrained(name, local_files_only=True)
    model = VitsModel.from_pretrained(name, local_files_only=True)
    model.speaking_rate = speed
    with torch.no_grad():
        audio = model(**tokenizer(text, return_tensors="pt")).waveform[0].numpy()
    rate = model.config.sampling_rate
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    return _wav(pcm, rate), "audio/wav", len(audio) / rate


def _wav_seconds(data):
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()


def _indic(text, language, speed, voice_id=None):
    """AI4Bharat Indic-TTS checkpoints (FastPitch + HiFi-GAN) run with Coqui TTS."""
    if not indic_installed(language):
        raise SpeechError("Indic-TTS model is not downloaded for this language.")
    from TTS.utils.synthesizer import Synthesizer
    speaker = voice_id.rsplit("-", 1)[1] if voice_id else settings.INDIC_SPEAKER
    with _indic_lock:  # one model load or inference at a time
        if language not in _indic_models:
            _indic_models[language] = Synthesizer(
                use_cuda=False, **{k: str(v) for k, v in indic_paths(language).items()})
        model = _indic_models[language]
        model.tts_model.length_scale = 1.0 / speed
        samples = model.tts(text, speaker_name=speaker)
        rate = model.output_sample_rate
    import numpy as np
    pcm = (np.clip(np.asarray(samples), -1, 1) * 32767).astype("<i2").tobytes()
    data = _wav(pcm, rate)
    return data, "audio/wav", _wav_seconds(data), f"indic-{language}-{speaker}"


def _spend_sarvam(characters):
    """Daily character budget so Sarvam is only used a little. Counts attempts."""
    path = settings.BASE_DIR / ".sarvam_usage.json"
    with _quota_lock:
        try:
            usage = json.loads(path.read_text())
        except (OSError, ValueError):
            usage = {}
        used = usage.get("used", 0) if usage.get("date") == date.today().isoformat() else 0
        if used + characters > settings.SARVAM_DAILY_CHAR_LIMIT:
            raise SpeechError("Sarvam daily limit reached.")
        path.write_text(json.dumps({"date": date.today().isoformat(), "used": used + characters}))


def _sarvam(text, language, speed, voice_id=None):
    if not settings.SARVAM_API_KEY:
        raise SpeechError("Sarvam key is not set.")
    if len(text) > 2500:
        raise SpeechError("Text is too long for one Sarvam request.")
    speaker = voice_id.rsplit("-", 1)[1] if voice_id else settings.SARVAM_SPEAKER
    _spend_sarvam(len(text))
    r = requests.post("https://api.sarvam.ai/text-to-speech",
                      headers={"api-subscription-key": settings.SARVAM_API_KEY},
                      json={"text": text, "language_code": f"{language}-IN",
                            "model": settings.SARVAM_MODEL, "speaker": speaker, "pace": speed},
                      timeout=30)
    if r.status_code != 200:
        raise SpeechError(f"Sarvam HTTP {r.status_code}")
    data = base64.b64decode(r.json()["audios"][0])
    return data, "audio/wav", _wav_seconds(data), f"sarvam-{language}-{speaker}"


def _edge_engine(text, language, speed, voice_id=None):
    voice = voice_id or settings.TTS_VOICES[language]
    check_voice(language, voice)
    return (*_edge(text, voice, speed), voice)


def _join(parts):
    """Joins audio chunks of one provider. WAV is re-framed; MP3 is concatenated."""
    kind = parts[0][1]
    if len(parts) == 1:
        return parts[0][0], kind
    if kind == "audio/wav":
        params, frames = None, []
        for data, _, _, _ in parts:
            with wave.open(io.BytesIO(data)) as w:
                if params is None:
                    params = w.getparams()
                elif w.getparams()[:3] != params[:3]:
                    raise SpeechError("Voice returned mixed audio formats.")
                frames.append(w.readframes(w.getnframes()))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams(params)
            out.writeframes(b"".join(frames))
        return buf.getvalue(), kind
    return b"".join(p[0] for p in parts), kind


def synthesize(text, language, speed, voice_id=None):
    """Returns (bytes, content_type, seconds, provider, voice_id). Language never changes."""
    if settings.AI_MODE == "mock":  # silence, clearly labelled
        return _wav(b"\x00\x00" * 8000, 8000), "audio/wav", 1.0, "mock", "mock-silence"
    text = prepare_text(text or "")
    pieces = split_text(text, CHUNK_CHARS)
    if not pieces:
        raise SpeechError("There is no text to read.")
    engines = {"indic": _indic, "edge-tts": _edge_engine, "sarvam": _sarvam}
    order = [p for p in settings.TTS_PROVIDERS if p in engines]
    chosen = provider_of(voice_id) if voice_id else None
    if chosen:
        order = [chosen] + [p for p in order if p != chosen]
    for name in order:
        try:
            parts = [engines[name](piece, language, speed, voice_id if name == chosen else None)
                     for piece in pieces]
            data, kind = _join(parts)
            return data, kind, sum(p[2] for p in parts), name, parts[0][3]
        except Exception as exc:
            log.warning("TTS %s failed: %s: %s", name, type(exc).__name__,
                        exc if isinstance(exc, SpeechError) else "")
    if (settings.TTS_OFFLINE_FALLBACK and language in MMS
            and language in settings.TTS_OFFLINE_VERIFIED_LANGUAGES):
        try:
            return (*_mms(text, language, speed), "mms", MMS[language])
        except Exception as exc:
            log.warning("MMS TTS failed: %s", type(exc).__name__)
    raise SpeechError(f"No working voice for '{language}' right now.")
