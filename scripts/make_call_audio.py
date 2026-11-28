"""Make the short recorded customer call used by the phone-call demo, with ElevenLabs text-to-speech.

Run once, only when ELEVENLABS_API_KEY is in .env. It makes ONE short audio file (about 25 seconds of speech,
invented names, a standard pre-made voice: never a cloned or real person's voice) in static/calls/. The app later sends that file to ElevenLabs speech-to-text when the demo control
"A customer phones in an order" is pressed. API details checked in the ElevenLabs docs on 28 Nov 2026.

Usage:  .venv/bin/python scripts/make_call_audio.py
"""
import os
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402,F401  (loads .env)
import mock_calls  # noqa: E402

key = os.getenv("ELEVENLABS_API_KEY", "")
if not key:
    sys.exit("No ELEVENLABS_API_KEY in .env: nothing made. The demo uses the labelled stand-in transcript.")
headers = {"xi-api-key": key}
voices = httpx.get("https://api.elevenlabs.io/v2/voices", headers=headers, params={"page_size": 50}, timeout=30)
voices.raise_for_status()
# Only a standard pre-made voice: never a cloned or "professional" voice, which is a real person's.
premade = [v for v in voices.json()["voices"] if v.get("category") == "premade"]
if not premade:
    sys.exit("No pre-made voice on this account: nothing made.")
wanted = ("Alice", "George", "Daniel", "Lily")
voice = next((v for name in wanted for v in premade if v.get("name", "").startswith(name)), premade[0])
mock_calls.AUDIO_DIR.mkdir(parents=True, exist_ok=True)
for call in mock_calls.CALLS:
    out = mock_calls.AUDIO_DIR / call["audio"]
    r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice['voice_id']}", headers=headers,
                   params={"output_format": "mp3_44100_64"},
                   json={"text": call["script"], "model_id": "eleven_multilingual_v2"}, timeout=120)
    r.raise_for_status()
    out.write_bytes(r.content)
    print(f"made {out.name}: {len(r.content)} bytes, pre-made voice '{voice.get('name', '?')}'")
