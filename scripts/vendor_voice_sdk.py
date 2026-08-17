"""Vendor the ElevenLabs browser SDK, and everything it imports, into console/vendor/.

jsdelivr's "+esm" builds are not self-contained: they import their dependencies
from CDN-absolute paths like "/npm/livekit-client@2.21.0/+esm". Served from our
own host those resolve to a 404, and the browser reports only "failed to fetch
dynamically imported module" — which points at the wrong file entirely.

So this walks the import graph, downloads each module, and rewrites the paths to
local ones. The result runs offline and cannot break because a CDN is down or
because a package publishes a new build.

Run:  .venv/Scripts/python.exe scripts/vendor_voice_sdk.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import requests

from nephropath.config import PROJECT_ROOT

VENDOR_DIR = PROJECT_ROOT / "console" / "vendor"
CDN = "https://cdn.jsdelivr.net"
ENTRY = "/npm/@elevenlabs/client/+esm"
ENTRY_LOCAL = "elevenlabs.mjs"

# Matches the CDN-absolute specifiers jsdelivr emits, in import and export form.
SPECIFIER = re.compile(r'(?:from|import)\s*"(/npm/[^"]+)"')


def local_name(cdn_path: str) -> str:
    """A flat, safe filename for a CDN path: /npm/livekit-client@2.21.0/+esm -> livekit-client.mjs."""
    stem = cdn_path.removeprefix("/npm/").removesuffix("/+esm")
    stem = stem.split("@")[0] if not stem.startswith("@") else "-".join(stem.lstrip("@").split("@")[:1])
    return re.sub(r"[^a-zA-Z0-9._-]", "-", stem).strip("-") + ".mjs"


def main() -> int:
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)

    queue = [(ENTRY, ENTRY_LOCAL)]
    # Names are claimed as soon as a dependency is seen, so rewrites are stable —
    # but "claimed" is not "downloaded", and conflating the two silently skipped
    # every dependency the first time this was written.
    claimed: dict[str, str] = {ENTRY: ENTRY_LOCAL}
    fetched: dict[str, str] = {}

    while queue:
        cdn_path, filename = queue.pop()
        if cdn_path in fetched:
            continue

        try:
            response = requests.get(CDN + cdn_path, timeout=60)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"  ! could not fetch {cdn_path}: {exc}")
            return 1

        source = response.text
        fetched[cdn_path] = filename

        # Rewrite every dependency to its local path, queueing anything new.
        for dep in sorted(set(SPECIFIER.findall(source))):
            if dep not in claimed:
                claimed[dep] = local_name(dep)
                queue.append((dep, claimed[dep]))
            source = source.replace(f'"{dep}"', f'"./{claimed[dep]}"')

        (VENDOR_DIR / filename).write_text(source, encoding="utf-8")
        size = len(source) / 1024
        print(f"  {filename:34} {size:6.0f} KB   <- {cdn_path}")

    # Nothing may still point at the CDN, or it fails only in the browser.
    stragglers = []
    for path in VENDOR_DIR.glob("*.mjs"):
        text = path.read_text(encoding="utf-8")
        if SPECIFIER.search(text):
            stragglers.append(path.name)

    print()
    if stragglers:
        print(f"  ! still referencing the CDN: {', '.join(stragglers)}")
        return 1
    print(f"  {len(fetched)} module(s) vendored, no external references left.")
    print(f"  entry point: /vendor/{ENTRY_LOCAL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
