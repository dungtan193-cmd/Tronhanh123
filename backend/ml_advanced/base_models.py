import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from catboost import CatBoostRegressor

from backend.ml_advanced.data_pipeline import (
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURES
)


def build_preprocessor():

    numeric_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="median")
        )
    ])

    categorical_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="most_frequent")
        ),
        (
            "encoder",
            OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False
            )
        )
    ])

    return ColumnTransformer(
        transformers=[
            (
                "numeric",
                numeric_pipeline,
                NUMERIC_FEATURES
            ),
            (
                "categorical",
                categorical_pipeline,
                CATEGORICAL_FEATURES
            )
        ],
        remainder="drop"
    )


def build_base_models():

    return {

        "XGBoost": XGBRegressor(
            objective="reg:squarederror",
            n_estimators=100,
            max_depth=2,
            learning_rate=0.05,
            min_child_weight=2,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_alpha=0.1,
            reg_lambda=2.0,
            random_state=42,
            n_jobs=2,
            verbosity=0
        ),

        "LightGBM": LGBMRegressor(
            objective="regression",
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            num_leaves=7,
            min_child_samples=3,
            reg_alpha=0.1,
            reg_lambda=2.0,
            random_state=42,
            n_jobs=2,
            verbosity=-1
        ),

        "CatBoost": CatBoostRegressor(
            iterations=100,
            depth=3,
            learning_rate=0.05,
            loss_function="RMSE",
            l2_leaf_reg=5,
            random_seed=42,
            thread_count=2,
            verbose=False,
            allow_writing_files=False
        )

    }


def build_model_pipelines():

    models = build_base_models()

    pipelines = {}

    for name, model in models.items():

        pipelines[name] = Pipeline([
            (
                "preprocessor",
                build_preprocessor()
            ),
            (
                "model",
                model
            )
        ])

    return pipelines
