# Verification, performance and limitations

## Language support
| Language | OCR path | OCR tested here | TTS candidates | TTS tested here |
|---|---|---|---|---|
| en | EasyOCR, Tesseract | Tesseract on synthetic text only | Edge en-IN, Coqui LJSpeech | No |
| ml | Tesseract (mal) only; EasyOCR has no model | No | Edge ml-IN, Coqui Fairseq | No |
| hi | EasyOCR, Tesseract (hin) | No | Edge hi-IN, Coqui Fairseq | No |

## Voice selection
NOT COMPLETE. The build machine had no internet, edge-tts, Coqui, torch or voice models. No voice
is verified, there are no sample outputs, latency figures or listening scores. The IDs in
`tts_manager.CANDIDATES` come from the brief. Configured first choice, pending test:
en-IN-NeerjaNeural, ml-IN-SobhanaNeural, hi-IN-SwaraNeural; second voice is the fallback.

To finish: `run.py voices`, then `tts_corpus.py`, then have fluent listeners score each file
(naturalness, pronunciation, intelligibility, each 1-5). "verified" means only that valid
audio was produced; it says nothing about quality. The corpus has 8 sentences per language
(brief suggests 20-30).

Not implemented: Google Cloud TTS, Azure Speech, Indic Parler-TTS, Piper/Sherpa, English
offline voice, cloud OCR (add an OCREngine / TTSAdapter subclass). Coqui Fairseq (MMS) weights are
CC-BY-NC 4.0 (non-commercial). The Coqui adapter was tested only against a stand-in module.

## Resources
CPU only is assumed. EasyOCR and Coqui need torch; plan for several GB of disk and about 4 GB
RAM or more (estimate, not measured). GPU is optional.

## Known limitations
- Thresholds are untested on a real webcam. Calibrate blur with `calibrate_blur`.
- Tests use synthetic English pages; photos, curved pages, glare and columns are untested.
- Perspective cropping is untested.
- Reading order is top-to-bottom; multi-column pages can interleave.
- pHash is weak between text pages; dedup relies mainly on text. OCR misreading a page
  number can cause a reread.
- A half-turned page held still for 3 s becomes a candidate.
- Concatenated MP3 chunks play in common players but were not tested here.
- Speed uses the provider's rate control; pitch behaviour is unverified.

## Benchmark
Python 3.12, 1 CPU core, 3.9 GB RAM, Tesseract 5.3.4, one 700x900 synthetic page, single run.
Tesseract starts a process per page, so there is no separate model-load time to report.
EasyOCR load, TTS generation: not measured.
blur: 15.2 ms success=True
motion: 2.8 ms success=True
ocr_first: 215.5 ms success=True
ocr_next: 208.9 ms success=True

