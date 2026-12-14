


from backend.routers.analytics_live import router as analytics_live_router

from backend.routers.analytics_charts import router as analytics_charts_router



from pathlib import Path
import logging

from backend.gis_buoc85_6 import router as gis_router

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from fastapi.staticfiles import StaticFiles

from starlette.middleware.sessions import SessionMiddleware



from database.connection import ket_noi_db



from backend.routers.auth import router as auth_router

from backend.routers.rooms import router as rooms_router, tao_cot_lien_he_tin_dang

from backend.routers.admin import router as admin_router

from backend.routers.favorites import router as favorites_router
from backend.routers.support_chat import router as support_chat_router
from backend.routers.room_notifications import router as room_notifications_router, tao_bang_thong_bao

from backend.routers.analytics import router as analytics_router





# ĐƯỜNG DẪN THƯ MỤC GỐC DỰ ÁN

BASE_DIR = Path(__file__).resolve().parent.parent



# THƯ MỤC LƯU ẢNH VÀ VIDEO

UPLOAD_DIR = BASE_DIR / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)





# KHỞI TẠO FASTAPI



# ===== BUOC 93.23: AUTO AI LIFESPAN =====

from contextlib import asynccontextmanager




@asynccontextmanager

async def tronhanh_lifespan(app: FastAPI):
    try:
        tao_cot_lien_he_tin_dang()
    except Exception:
        logging.getLogger(__name__).exception("Không thể khởi tạo thông tin liên hệ tin đăng")
    try:
        tao_bang_thong_bao()
    except Exception:
        logging.getLogger(__name__).exception("Không thể khởi tạo thông báo tin đăng")
    yield





app = FastAPI(

    lifespan=tronhanh_lifespan,

    title="Tronhanh123 API",

    description="Backend quản lý website tìm kiếm phòng trọ",

    version="1.0.0"

)

app.include_router(gis_router)



# QUẢN LÝ PHIÊN ĐĂNG NHẬP

app.add_middleware(

    SessionMiddleware,

    secret_key="tronhanh123-local-development-key",

    same_site="lax",

    https_only=False

)





# CHO PHÉP REACT KẾT NỐI BACKEND

app.add_middleware(

    CORSMiddleware,

    allow_origins=["http://localhost:5173"],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],

)





# PHỤC VỤ ẢNH VÀ VIDEO ĐÃ TẢI LÊN

app.mount(

    "/uploads",

    StaticFiles(directory=str(UPLOAD_DIR)),

    name="uploads"

)





# ĐĂNG KÝ CÁC ROUTER

app.include_router(auth_router)

app.include_router(rooms_router)

app.include_router(admin_router)

app.include_router(favorites_router)
app.include_router(support_chat_router)
app.include_router(room_notifications_router)

# Legacy AI router disabled

app.include_router(analytics_live_router)

app.include_router(analytics_charts_router)

app.include_router(analytics_router)





# KIỂM TRA BACKEND

@app.get("/api/health")

def health_check():

    return {

        "status": "success",

        "message": "Tronhanh123 API đang hoạt động"

    }





# KIỂM TRA KẾT NỐI POSTGRESQL

@app.get("/api/db-check")

def database_check():

    conn = ket_noi_db()



    if conn is None:

        return {

            "status": "error",

            "message": "Không kết nối được PostgreSQL"

        }



    try:

        cursor = conn.cursor()

        cursor.execute("SELECT version()")

        version = cursor.fetchone()[0]



        cursor.close()



        return {

            "status": "success",

            "message": "Kết nối PostgreSQL thành công",

            "version": version

        }



    except Exception as e:

        return {

            "status": "error",

            "message": str(e)

        }



    finally:

        conn.close()











# Legacy AI GIS router disabled



# Legacy AI research router disabled





# BUOC 98.3 - GIS METRO FLOOD

from backend.routers.gis_v2 import router as gis_v2_router



app.include_router(gis_v2_router)





# BUOC 100.4 - ISOCHRONE MAP

from backend.routers.isochrone import router as isochrone_router



app.include_router(isochrone_router)





# BUOC 100.8 - ROUTING API

from backend.routers.routing import router as routing_router



app.include_router(routing_router)






# Legacy ML router disabled







# BUOC 109.10 - AUTO ML TRAINING





# HOUSING_V1_WORKER_DISABLED: install_auto_training(app)





# HOUSING_V1_ROUTER

from backend.routers.housing import router as housing_router



app.include_router(housing_router)





# HOUSING_ANALYTICS_V1

from backend.routers.housing_analytics import router as housing_analytics_router



app.include_router(housing_analytics_router)





# HOUSING_AI_V1_ROUTER







from backend.routers.housing_ai_v2 import router as ai_v2_router, public_router as ai_v2_public
app.include_router(ai_v2_router)
app.include_router(ai_v2_public)

from backend.routers.rental_study import router as rental_study_router
app.include_router(rental_study_router)
