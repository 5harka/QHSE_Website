# app/main.py
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.routing import APIRoute
from starlette.middleware.sessions import SessionMiddleware

from app.db.session import create_all
import app.models
# Ensure models are imported before create_all()
from app.models import (
    user,
    quality_observation,
    wir,
    wir_review,
    consultant_hsse_evaluation,
    hse_monthly_report,
    electricity_rooms_checklist,
    emergency_exits_checklist,
    elevator_safety_checklist,
    chemical_material_safety_checklist,
    chlorine_building_checklist,
    compressed_gas_checklist,
    construction_project_checklist,
    building_safety_checklist,
    excavation_trenches_checklist,
    welding_cutting_checklist,
    fire_alarm_equipment_checklist,
    fixed_crane_checklist,
    forklift_checklist,housekeeping_checklist,
    consultant_hse_observation,
    ladders_checklist,
    laboratory_checklist,
    consultant_accident_report,
    machinery_equipment_checklist,
    warehouse_safety_checklist,
    vehicle_safety_checklist,
    scaffolding_safety_checklist,
    standby_generator_checklist,
    mobile_cranes_checklist,

)  # noqa: F401

# Routers
from app.routers import (
    pages,
    contractor_quality,
    contractor_requests,
    contractor_hse,
    consultant_requests,
    consultant_quality,
    consultant_hse,
    notifications
)

from app.services.auth import get_user_safe_from_session

app = FastAPI(debug=True)

# Sessions
app.add_middleware(
    SessionMiddleware,
    secret_key="dev-only-change-me",
    same_site="lax",
    https_only=False,
    max_age=60 * 60 * 24 * 7,
)

# Logging (dev)
@app.middleware("http")
async def _req_logger(request: Request, call_next):
    print(f"➡️ {request.method} {request.url.path}")
    try:
        response = await call_next(request)
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    response.headers["x-req-logger"] = "hit"
    return response

# Public paths
PUBLIC_PATHS = {
    "/",
    "/login",
    "/logout",
    "/debug/plain",
    "/debug/pingdb",
    "/__ping",
    "/healthz",
    "/__routes",
    "/__route_names",
    "/contractor/quality/wir/new",
    "/contractor/quality/wir/new/",
    "/register",
    "/register/",
}

@app.middleware("http")
async def _auth_debug_bypass(request: Request, call_next):
    if request.url.path in PUBLIC_PATHS:
        return await call_next(request)
    response = await call_next(request)
    if response.status_code == 401:
        response.headers["X-Debug-Auth"] = "blocked-downstream"
    return response

# Static + templates
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")
# Optional: expose current user helper in Jinja
templates.env.globals["current_user"] = lambda request: get_user_safe_from_session(request)

# DB tables
create_all()

# Routers
app.include_router(pages.router)
app.include_router(contractor_quality.router)
app.include_router(contractor_requests.router)
app.include_router(contractor_hse.router)
app.include_router(consultant_hse.router)
app.include_router(consultant_requests.router)
app.include_router(consultant_quality.router)
app.include_router(notifications.router)

# Diagnostics
@app.get("/healthz")
def healthz():
    return {"ok": True}

@app.get("/__routes")
def __routes():
    return [getattr(r, "path", str(r)) for r in app.routes]

@app.get("/__route_names")
def __route_names():
    out = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            out.append({"name": r.name, "path": r.path})
    return out
