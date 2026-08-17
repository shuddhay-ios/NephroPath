"""Create or update DocBot as an ElevenLabs agent, from src/nephropath/voice_persona.py.

The agent's configuration — prompt, opening line, voice, tools — lives in code so
it can be reviewed and diffed. Running this pushes that file to ElevenLabs; it
never edits the persona in the other direction. If the agent is changed by hand
in their web UI, re-running this overwrites it, which is the intended direction
of authority for a clinical assistant's instructions.

Run:  .venv/Scripts/python.exe scripts/setup_docbot_agent.py
Then: paste the printed agent id into ELEVENLABS_AGENT_ID in .env
"""

from __future__ import annotations

import sys

import requests

from nephropath.config import ELEVENLABS_AGENT_ID, ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID
from nephropath.voice_persona import (
    AGENT_NAME,
    FIRST_MESSAGE,
    PREFERRED_VOICE_NAMES,
    SYSTEM_PROMPT,
    TOOL_SPECS,
)

BASE = "https://api.elevenlabs.io/v1/convai"
HEADERS = {"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"}

# Long enough for the decision engine plus a store read, short enough that the
# clinician is not left in silence if something hangs.
TOOL_TIMEOUT_SECS = 20


def as_elevenlabs_tool(spec: dict) -> dict:
    """Convert a neutral tool spec into ElevenLabs' client-tool shape.

    "client" means the browser executes it and returns a result — which is how the
    grounding contract is kept: the page forwards the call to our server and never
    answers anything itself, so DocBot can only say what the server returns.
    """
    properties = {}
    required = []
    for param in spec["parameters"]:
        properties[param["name"]] = {"type": param["type"], "description": param["description"]}
        if param.get("required"):
            required.append(param["name"])

    return {
        "type": "client",
        "name": spec["name"],
        "description": spec["description"],
        "expects_response": True,
        "response_timeout_secs": TOOL_TIMEOUT_SECS,
        "parameters": {"type": "object", "properties": properties, "required": required},
    }


def pick_voice() -> tuple[str | None, str]:
    """Choose a voice id: the configured one, else the first preferred name available."""
    if ELEVENLABS_VOICE_ID:
        return ELEVENLABS_VOICE_ID, "from ELEVENLABS_VOICE_ID"

    try:
        response = requests.get("https://api.elevenlabs.io/v1/voices", headers=HEADERS, timeout=20)
        response.raise_for_status()
        voices = response.json().get("voices", [])
    except (requests.RequestException, ValueError) as exc:
        print(f"  ! could not list voices ({exc}); the agent will use the account default")
        return None, ""

    for wanted in PREFERRED_VOICE_NAMES:
        for voice in voices:
            if voice.get("name", "").lower().startswith(wanted.lower()):
                return voice["voice_id"], f"matched preferred voice {voice['name'].split(' -')[0]}"
    if voices:
        return voices[0]["voice_id"], f"fell back to {voices[0]['name'].split(' -')[0]}"
    return None, ""


def build_config(voice_id: str | None) -> dict:
    agent: dict = {
        "prompt": {
            "prompt": SYSTEM_PROMPT,
            "tools": [as_elevenlabs_tool(spec) for spec in TOOL_SPECS],
        },
        "first_message": FIRST_MESSAGE,
        "language": "en",
    }
    config: dict = {"agent": agent}
    if voice_id:
        config["tts"] = {"voice_id": voice_id}
    return config


def main() -> int:
    if not ELEVENLABS_API_KEY:
        print("ELEVENLABS_API_KEY is not set in .env — nothing to do.")
        return 1

    voice_id, why = pick_voice()
    if voice_id:
        print(f"  voice     {voice_id}  ({why})")

    payload = {"name": f"{AGENT_NAME} — NephroPath", "conversation_config": build_config(voice_id)}
    tool_names = ", ".join(spec["name"] for spec in TOOL_SPECS)

    if ELEVENLABS_AGENT_ID:
        print(f"  updating  {ELEVENLABS_AGENT_ID}")
        response = requests.patch(
            f"{BASE}/agents/{ELEVENLABS_AGENT_ID}", headers=HEADERS, json=payload, timeout=30
        )
    else:
        print("  creating  a new agent")
        response = requests.post(f"{BASE}/agents/create", headers=HEADERS, json=payload, timeout=30)

    if not response.ok:
        print(f"\n  ! ElevenLabs refused: HTTP {response.status_code}\n    {response.text[:400]}")
        if response.status_code in (401, 403):
            print("\n  A key without the ElevenAgents scope fails here and nowhere else.")
            print("  Check the key has ElevenAgents = Write.")
        return 1

    agent_id = response.json().get("agent_id", ELEVENLABS_AGENT_ID)
    print(f"  tools     {tool_names}")
    print(f"\n  {AGENT_NAME} is ready.\n")

    if not ELEVENLABS_AGENT_ID:
        print("  Paste this into .env, then restart NephroPath:\n")
        print(f"    ELEVENLABS_AGENT_ID={agent_id}\n")
    else:
        print("  Configuration updated in place. Restart NephroPath to pick it up.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
