from pathlib import Path
from datetime import datetime, timezone

import hashlib
import json
import os
import shutil
import sys
import time
import traceback
import uuid

import pandas as pd

from backend.ml_advanced import data_pipeline
from backend.ml_advanced import anomaly_detection
from backend.ml_advanced import train_base_models
from backend.ml_advanced import stacking_model
from backend.ml_advanced import gwr_model
from backend.ml_advanced import tree_shap

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data" / "ml_advanced"

VERSIONS = DATA / "versions"

STATE = DATA / "worker_status.json"

CURRENT = DATA / "current_version.json"

INTERVAL = 30

VERSIONS.mkdir(
    parents=True,
    exist_ok=True
)


def now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def write_json(path, data):

    temporary = path.with_name(
        path.name + "." + uuid.uuid4().hex + ".tmp"
    )

    temporary.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            allow_nan=False
        ),
        encoding="utf-8"
    )

    os.replace(temporary, path)


def read_json(path):

    if not path.exists():

        return {}

    return json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )


def get_snapshot():

    df = stacking_model.prepare_data(
        data_pipeline.load_training_data()
    )

    return df.sort_values(
        "id"
    ).reset_index(drop=True)


def fingerprint(df):

    content = df.to_json(
        orient="records",
        double_precision=15,
        force_ascii=False
    )

    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()


def update_status(status, **kwargs):

    write_json(
        STATE,
        {
            "automatic_training": True,
            "status": status,
            "updated_at": now(),
            "check_interval_seconds": INTERVAL,
            **kwargs
        }
    )


def train_all(snapshot, signature):

    version = (
        datetime.now(timezone.utc)
        .strftime("%Y%m%d_%H%M%S")
        + "_" + uuid.uuid4().hex[:8]
    )

    staging = VERSIONS / (
        version + "_training"
    )

    final = VERSIONS / version

    staging.mkdir(
        parents=True,
        exist_ok=False
    )

    modules = [
        data_pipeline,
        anomaly_detection,
        train_base_models,
        stacking_model,
        gwr_model
    ]

    originals = []

    try:

        for module in modules:

            for attribute in [
                "OUTPUT",
                "load_training_data"
            ]:

                if hasattr(module, attribute):

                    originals.append((
                        module,
                        attribute,
                        getattr(module, attribute)
                    ))

            if hasattr(module, "OUTPUT"):

                module.OUTPUT = staging

            if hasattr(
                module,
                "load_training_data"
            ):

                module.load_training_data = (
                    lambda: snapshot.copy(deep=True)
                )

        snapshot.to_csv(
            staging / "training_snapshot.csv",
            index=False,
            encoding="utf-8-sig"
        )

        update_status(
            "training",
            stage="Isolation Forest",
            current_rooms=len(snapshot)
        )

        anomaly_detection.run_pipeline()

        update_status(
            "training",
            stage="Base models",
            current_rooms=len(snapshot)
        )

        train_base_models.run_training()

        update_status(
            "training",
            stage="Stacking Ensemble",
            current_rooms=len(snapshot)
        )

        stacking_model.run_training()

        update_status(
            "training",
            stage="GWR",
            current_rooms=len(snapshot)
        )

        gwr_model.run_training()

        update_status(
            "training",
            stage="TreeSHAP",
            current_rooms=len(snapshot)
        )

        import joblib

        bundle = joblib.load(
            staging / "stacking_model.joblib"
        )

        summary = tree_shap.build_shap_summary(
            bundle,
            snapshot
        )

        write_json(
            staging / "shap_summary.json",
            summary
        )

        required = [
            "isolation_forest.joblib",
            "xgboost_model.joblib",
            "lightgbm_model.joblib",
            "catboost_model.joblib",
            "stacking_model.joblib",
            "gwr_model.joblib",
            "model_comparison.csv",
            "base_models_fold_metrics.csv",
            "stacking_fold_metrics.csv",
            "gwr_fold_metrics.csv",
            "base_models_oof_predictions.csv",
            "stacking_oof_predictions.csv",
            "gwr_oof_predictions.csv",
            "gwr_local_coefficients.csv",
            "anomaly_results.csv",
            "shap_summary.json"
        ]

        for filename in required:

            if not (
                staging / filename
            ).is_file():

                raise RuntimeError(
                    "Missing output: " + filename
                )

        comparison = pd.read_csv(
            staging / "model_comparison.csv"
        )

        if set(comparison["model"]) != {
            "XGBoost",
            "LightGBM",
            "CatBoost",
            "Stacking Ensemble",
            "GWR"
        }:

            raise RuntimeError(
                "Incomplete model comparison"
            )

        for filename in [
            "base_models_oof_predictions.csv",
            "stacking_oof_predictions.csv",
            "gwr_oof_predictions.csv"
        ]:

            result = pd.read_csv(
                staging / filename
            )

            if result["id"].tolist() != (
                snapshot["id"].tolist()
            ):

                raise RuntimeError(
                    "Snapshot mismatch: " + filename
                )

        metadata = {
            "version": version,
            "fingerprint": signature,
            "trained_at": now(),
            "total_rooms": len(snapshot),
            "training_rooms": bundle[
                "training_rooms"
            ],
            "best_model": str(
                comparison.sort_values("MAE")
                .iloc[0]["model"]
            )
        }

        write_json(
            staging / "metadata.json",
            metadata
        )

        staging.rename(final)

        write_json(
            CURRENT,
            metadata
        )

        update_status(
            "ready",
            **metadata
        )

        print(
            "AUTO TRAINING COMPLETED:",
            version,
            flush=True
        )

    except Exception:

        if staging.exists():

            shutil.rmtree(
                staging,
                ignore_errors=True
            )

        raise

    finally:

        for module, name, value in reversed(
            originals
        ):

            setattr(module, name, value)


def run_worker(parent_pid):

    import ctypes
    import msvcrt

    kernel = ctypes.WinDLL(
        "kernel32",
        use_last_error=True
    )

    kernel.OpenProcess.restype = ctypes.c_void_p

    kernel.WaitForSingleObject.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32
    ]

    kernel.CloseHandle.argtypes = [
        ctypes.c_void_p
    ]

    parent = kernel.OpenProcess(
        0x00100000,
        False,
        parent_pid
    )

    if not parent:

        return

    lock_path = DATA / "training.lock"

    with open(lock_path, "a+b") as lock:

        lock.seek(0)

        if not lock.read(1):

            lock.write(b"0")

            lock.flush()

        try:

            while (
                kernel.WaitForSingleObject(
                    parent, 0
                ) == 258
            ):

                try:

                    lock.seek(0)

                    msvcrt.locking(
                        lock.fileno(),
                        msvcrt.LK_NBLCK,
                        1
                    )

                    break

                except OSError:

                    time.sleep(2)

            else:

                return

            print(
                "AUTO TRAINING WORKER STARTED",
                flush=True
            )

            while (
                kernel.WaitForSingleObject(
                    parent, 0
                ) == 258
            ):

                try:

                    snapshot = get_snapshot()

                    signature = fingerprint(
                        snapshot
                    )

                    current = read_json(
                        CURRENT
                    )

                    if len(snapshot) < 25:

                        update_status(
                            "insufficient_data",
                            current_rooms=len(
                                snapshot
                            ),
                            minimum_rooms=25
                        )

                    elif signature != current.get(
                        "fingerprint"
                    ):

                        print(
                            "DATA CHANGE DETECTED:",
                            len(snapshot),
                            "rooms",
                            flush=True
                        )

                        train_all(
                            snapshot,
                            signature
                        )

                    else:

                        update_status(
                            "ready",
                            **current
                        )

                except Exception as exc:

                    traceback.print_exc()

                    update_status(
                        "error",
                        error=str(exc),
                        last_good_version=read_json(
                            CURRENT
                        ).get("version")
                    )

                for _ in range(INTERVAL):

                    if (
                        kernel.WaitForSingleObject(
                            parent, 1000
                        ) != 258
                    ):

                        return

        finally:

            kernel.CloseHandle(parent)


if __name__ == "__main__":

    run_worker(
        int(sys.argv[1])
    )
