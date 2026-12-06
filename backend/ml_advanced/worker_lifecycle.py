import os
import sys
import subprocess

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data" / "ml_advanced"

process = None
log_file = None


def start_worker():

    global process, log_file

    if process is not None:

        if process.poll() is None:

            return

    DATA.mkdir(
        parents=True,
        exist_ok=True
    )

    log_file = open(
        DATA / "auto_training.log",
        "a",
        encoding="utf-8"
    )

    environment = os.environ.copy()

    environment["PYTHONUTF8"] = "1"

    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "backend.ml_advanced.auto_worker",
            str(os.getpid())
        ],
        cwd=str(ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=environment,
        creationflags=getattr(
            subprocess,
            "CREATE_NO_WINDOW",
            0
        )
    )

    print(
        "ML AUTO WORKER PID:",
        process.pid
    )


def stop_worker():

    global process, log_file

    if process is not None:

        if process.poll() is None:

            process.terminate()

            try:

                process.wait(timeout=10)

            except subprocess.TimeoutExpired:

                process.kill()

                process.wait()

        process = None

    if log_file is not None:

        log_file.close()

        log_file = None


def register_worker(app):

    app.add_event_handler(
        "startup",
        start_worker
    )

    app.add_event_handler(
        "shutdown",
        stop_worker
    )
