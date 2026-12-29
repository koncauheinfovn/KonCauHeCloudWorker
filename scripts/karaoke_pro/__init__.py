"""KONCAUHE Karaoke 5-Layer Production System (Single Canonical Standard).

Layer 1: Gemini Director & QA (manifest, score verification, range analysis)
Layer 2: Music Factory (6 Central Highlands ensembles, MIDI/WAV 24-bit/48kHz -> AAC 384k)
Layer 3: Visuals & ASS Factory (independent 16:9 & 9:16, K'Ho orthography & semantic line split)
Layer 4: Cloud Render Worker (FFmpeg-only continuous Ken Burns, xfade, ASS, pulsing logo)
Layer 5: GitHub Actions Publisher & Lifecycle (separate per-channel publish, Exact-ID recall, 5 QA gates)
"""

SCHEMA_VERSION = "KONCAUHE_KARAOKE_5LAYER_V1"

__all__ = ["SCHEMA_VERSION"]
