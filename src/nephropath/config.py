"""Runtime configuration, read once from the environment or the project ``.env``.

Resolved from this file's location rather than the working directory so that
scripts, notebooks and the app all find the same ``.env`` however they are
launched.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

# The LLM behind DocBot's reasoning. A rolling "-latest" alias by default:
# pinned Gemini versions get retired server-side, and a hard pin turns that into
# a 404 on a machine that worked yesterday.
MODEL = os.environ.get("DOCBOT_MODEL", "google_genai:gemini-flash-latest")

# Reading a lab report is transcription, not judgement — a lighter model does it
# just as well. Splitting it also splits the quota: Gemini's free tier meters
# requests per-model per-day, so extraction runs no longer eat into the budget
# DocBot needs for the conversation that follows.
EXTRACTION_MODEL = os.environ.get("NEPHROPATH_EXTRACTION_MODEL", "google_genai:gemini-flash-lite-latest")

# The decision engine. Defaults to the local Java demo server in engine/; point
# this at a deployed ODM REST decision service in any real deployment.
ENGINE_URL = os.environ.get("ODM_DECISION_URL", "http://127.0.0.1:8081/decide")

FIXTURE_REPORTS = PROJECT_ROOT / "data" / "fixture_reports"

# Voice (optional). Without these the console still runs — panels, case lookup
# and the decision all work; only the spoken conversation is unavailable, and
# the page says so rather than failing silently.
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_AGENT_ID = os.environ.get("ELEVENLABS_AGENT_ID", "").strip()
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
