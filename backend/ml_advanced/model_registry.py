import json

from pathlib import Path
from contextvars import ContextVar

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data" / "ml_advanced"

ACTIVE_DIRECTORY = ContextVar(
    "ml_active_directory",
    default=None
)


def read_json(path):

    try:

        return json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )

    except (
        OSError,
        ValueError
    ):

        return {}


def resolve_directory():

    current = read_json(
        DATA / "current_version.json"
    )

    version = current.get("version")

    if version:

        path = DATA / "versions" / version

        if path.is_dir():

            return path

    return DATA


def active_directory():

    return (
        ACTIVE_DIRECTORY.get()
        or resolve_directory()
    )


def worker_status():

    state = read_json(
        DATA / "worker_status.json"
    )

    return {
        "automatic_training": True,
        "worker_status": state.get(
            "status",
            "starting"
        ),
        "worker_details": state,
        "active_version": read_json(
            DATA / "current_version.json"
        )
    }


def register_version_middleware(app):

    @app.middleware("http")
    async def ml_version_middleware(
        request,
        call_next
    ):

        if request.url.path.startswith(
            "/api/ml-advanced"
        ):

            token = ACTIVE_DIRECTORY.set(
                resolve_directory()
            )

            try:

                return await call_next(
                    request
                )

            finally:

                ACTIVE_DIRECTORY.reset(token)

        return await call_next(request)
