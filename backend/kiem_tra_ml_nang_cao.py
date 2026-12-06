import importlib

packages = [
    "numpy",
    "pandas",
    "scipy",
    "sklearn",
    "matplotlib",
    "seaborn",
    "joblib",
    "xgboost",
    "lightgbm",
    "catboost",
    "shap",
    "mgwr",
    "libpysal",
    "spglm",
    "pyproj",
    "psycopg2"
]

errors = []

print("=" * 60)
print("ADVANCED MACHINE LEARNING - TRONHANH123")
print("=" * 60)

for name in packages:

    try:

        module = importlib.import_module(name)

        version = getattr(
            module,
            "__version__",
            "Installed"
        )

        print(f"[OK] {name:<20} {version}")

    except Exception as exc:

        errors.append(name)

        print(f"[ERROR] {name}: {exc}")

print("=" * 60)

if errors:

    print("FAILED:", errors)

else:

    print("ALL LIBRARIES READY")
    print("BUOC 101.2 COMPLETED")
