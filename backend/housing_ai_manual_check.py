from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from backend.routers.admin import kiem_tra_admin
from backend.routers.housing_ai import router

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="test-only-session-key")
app.include_router(router)
app.dependency_overrides[kiem_tra_admin] = lambda: 1

client = TestClient(app)

prefix = "/api/housing-ai"

endpoints = [
    "/status",
    "/comparison",
    "/folds",
    "/predictions",
    "/stacking/weights",
    "/anomalies",
    "/gwr/coefficients",
    "/shap/summary",
    "/shap/charts/xgboost_shap_summary.png",
    "/rooms"
]

print("=" * 65)
print("HOUSING AI API TEST")
print("=" * 65)

passed = 0
failed = 0


def check(endpoint):

    global passed, failed

    try:

        response = client.get(
            prefix + endpoint
        )

        if response.status_code == 200:

            print("PASS", endpoint)

            passed += 1

            return response

        print(
            "FAIL",
            endpoint,
            response.status_code,
            response.text[:300]
        )

        failed += 1

    except Exception as exc:

        print(
            "FAIL",
            endpoint,
            str(exc)
        )

        failed += 1

    return None


for endpoint in endpoints:

    check(endpoint)


response = client.get(
    prefix + "/rooms"
)

if response.status_code == 200:

    rooms = response.json()["rooms"]

    room = next(
        (
            r for r in rooms
            if r["geocode_level"]
            == "road_approximate"
            and r["dataset_split"] == "test"
        ),
        rooms[0]
    )

    room_id = room["room_id"]

    print("=" * 65)
    print("TEST ROOM:", room_id)
    print("=" * 65)

    result = check(
        f"/rooms/{room_id}/predict"
    )

    if result is not None:

        print(result.json())

    check(
        f"/rooms/{room_id}/anomaly"
    )

    check(
        f"/rooms/{room_id}/shap?model=xgboost"
    )

    check(
        f"/rooms/{room_id}/shap?model=stacking"
    )

else:

    failed += 4

print("=" * 65)
print("PASSED:", passed)
print("FAILED:", failed)
print("=" * 65)

if failed:

    raise SystemExit(1)

print("BUOC 124.3 HOAN THANH")
