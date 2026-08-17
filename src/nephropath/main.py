"""Start NephroPath with one command.

Two things have to run — the Java decision engine and the web server that hosts
both pages — but that is an implementation detail, not something anyone should
orchestrate by hand. This starts the engine as a child process (compiling it
first if the classes are stale), then serves the console and intake together.

Ctrl-C stops both.

Run:  .venv/Scripts/python.exe src/nephropath/main.py
"""

from __future__ import annotations

import atexit
import shutil
import subprocess
import sys
import time

import requests
import uvicorn

from nephropath.api import CONSOLE_PORT, create_app
from nephropath.config import ENGINE_URL, PROJECT_ROOT

ENGINE_DIR = PROJECT_ROOT / "engine"
ENGINE_OUT = ENGINE_DIR / "demo-runner" / "out"
ENGINE_CLASS = "com.rules.demo.DecisionServer"
ENGINE_PORT = 8081

_engine_process: subprocess.Popen | None = None


def engine_is_up() -> bool:
    """Whether something is already answering as the decision engine."""
    try:
        return requests.post(ENGINE_URL, json={"patientAssessment": {"egfr": 12}}, timeout=3).status_code == 200
    except requests.RequestException:
        return False


def compile_engine() -> bool:
    """Compile the Java engine if its classes are missing or older than the source."""
    sources = sorted(
        [*(ENGINE_DIR / "xom" / "src").rglob("*.java"), *(ENGINE_DIR / "demo-runner" / "src").rglob("*.java")]
    )
    if not sources:
        print(f"  ! no Java sources under {ENGINE_DIR}")
        return False

    classes = list(ENGINE_OUT.rglob("*.class"))
    if classes and min(p.stat().st_mtime for p in classes) >= max(p.stat().st_mtime for p in sources):
        return True  # already built and current

    if shutil.which("javac") is None:
        print("  ! javac not found — install a JDK, or start the engine yourself")
        return False

    print("  compiling the decision engine…")
    result = subprocess.run(
        ["javac", "-d", str(ENGINE_OUT), *[str(p) for p in sources]], capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  ! compile failed:\n{result.stderr}")
        return False
    return True


def start_engine() -> None:
    """Start the decision engine, unless one is already running."""
    global _engine_process

    if engine_is_up():
        print(f"  engine    already running on :{ENGINE_PORT}")
        return
    if not compile_engine():
        return
    if shutil.which("java") is None:
        print("  ! java not found — install a JRE, or start the engine yourself")
        return

    _engine_process = subprocess.Popen(
        ["java", "-cp", str(ENGINE_OUT), ENGINE_CLASS, str(ENGINE_PORT)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    for _ in range(20):  # let it bind before declaring success
        if engine_is_up():
            print(f"  engine    127.0.0.1:{ENGINE_PORT}")
            return
        time.sleep(0.25)
    print("  ! the engine did not come up; decisions will fail until it does")


def stop_engine() -> None:
    if _engine_process and _engine_process.poll() is None:
        _engine_process.terminate()


atexit.register(stop_engine)


def report_thresholds() -> None:
    """Print the eGFR thresholds the running engine is actually using.

    Not cosmetic: start_engine() reuses whatever already answers on the port, so
    without this you cannot tell a default engine from one someone left running
    with an overridden threshold. Deciding against the wrong cut-off while
    everything looks normal is the failure worth spending four lines to prevent.
    """
    try:
        config = requests.get(ENGINE_URL.replace("/decide", "/config"), timeout=3).json()
    except (requests.RequestException, ValueError):
        return
    mark = "" if config.get("isDefault") else "   <- OVERRIDDEN, not the spec default"
    print(
        f"  thresholds  eligible below {config['kidneyFailureThreshold']:g}, "
        f"borderline up to {config['borderlineCeiling']:g}{mark}"
    )


def main() -> int:
    print("\n  NephroPath\n")
    start_engine()
    report_thresholds()
    print(f"  console   http://127.0.0.1:{CONSOLE_PORT}          <- doctor: voice, panels, decisions")
    print(f"  intake    http://127.0.0.1:{CONSOLE_PORT}/intake   <- nurse: upload a report\n")
    print("  Ctrl-C to stop.\n")

    try:
        uvicorn.run(create_app(), host="127.0.0.1", port=CONSOLE_PORT, log_level="warning")
    except KeyboardInterrupt:
        pass
    finally:
        stop_engine()
    return 0


if __name__ == "__main__":
    sys.exit(main())
