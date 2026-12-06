from contextlib import asynccontextmanager

from backend.ml_advanced.worker_lifecycle import (
    start_worker,
    stop_worker
)

from backend.ml_advanced.model_registry import (
    register_version_middleware
)


def install_auto_training(app):

    if getattr(
        app.state,
        "ml_auto_training_installed",
        False
    ):

        return

    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def combined_lifespan(application):

        async with original_lifespan(application) as state:

            start_worker()

            try:

                yield state

            finally:

                stop_worker()

    app.router.lifespan_context = combined_lifespan

    register_version_middleware(app)

    app.state.ml_auto_training_installed = True

    print("ML AUTO TRAINING INSTALLED")
