# app/routers/pages.py
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.services.auth import login_user, logout_user,hash_password,verify_password,get_user_safe_from_session

templates = Jinja2Templates(directory="app/templates")
router = APIRouter()

@router.get("/debug/plain")
def debug_plain():
    return {"ok": True}

@router.get("/debug/pingdb")
def pingdb(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"db": "ok"}

@router.get("/", response_class=HTMLResponse, name="homepage")
def homepage(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@router.get("/contractor", response_class=HTMLResponse, name="ctr_home")
def contractor_home(request: Request):
    cu = get_user_safe_from_session(request)
    return templates.TemplateResponse(
        "contractor/index.html",
        {
            "request": request,
            "cu": cu,  # 👈 pass current user dict into template
        },
    )

@router.get("/consultant", response_class=HTMLResponse, name="consultant_home")
def consultant_home(
    request: Request,
    db: Session = Depends(get_db),
):
    # TODO: fetch real data from DB for dashboard cards/tables
    wirs = []
    my_requests = []
    return templates.TemplateResponse(
        "consultant/index.html",
        {"request": request, "wirs": wirs, "my_requests": my_requests},
    )

@router.post("/__ping", response_class=HTMLResponse, name="ping_post")
def ping_post():
    return "ok"

# ---------- AUTH ----------

@router.get("/login", response_class=HTMLResponse, name="login_page")
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login", name="login")
def login(
    request: Request,
    db: Session = Depends(get_db),
    email: str = Form(...),
    password: str = Form(...),
):
    """
    Login:
    - Look up user by email
    - Verify password
    """
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid email or password."},
            status_code=400,
        )

    login_user(request, user)

    role = (user.role or "").upper()
    if role == "CONSULTANT":
        return RedirectResponse(url="/consultant", status_code=303)
    return RedirectResponse(url="/contractor", status_code=303)



@router.get("/register", response_class=HTMLResponse, name="register_page")
def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@router.post("/register", name="register")
def register(
    request: Request,
    db: Session = Depends(get_db),
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    consultant_role: str | None = Form(None),
    client: str | None = Form(None),
):
    """
    Create an account:
    - role: CONSULTANT or CONTRACTOR
    - If CONSULTANT -> consultant_role = HSE / QUALITY, client = None
    - If CONTRACTOR -> client = e.g. NWC, consultant_role = None
    """
    # make role consistent
    role_clean = (role or "CONTRACTOR").upper()

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "An account with this email already exists."},
            status_code=400,
        )

    consultant_role_clean: str | None = None
    client_clean: str | None = None

    if role_clean == "CONSULTANT":
        cr = (consultant_role or "").upper()
        if cr in {"HSE", "QUALITY"}:
            consultant_role_clean = cr
        # client stays None for consultants
    else:
        # contractor: ignore consultant_role, capture client
        c = (client or "").strip()
        client_clean = c or None

    user = User(
        name=name,
        email=email,
        role=role_clean,
        hashed_password=hash_password(password),
        consultant_role=consultant_role_clean,
        client=client_clean,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # auto-login after registration
    login_user(request, user)

    if role_clean == "CONSULTANT":
        return RedirectResponse(url="/consultant", status_code=303)
    return RedirectResponse(url="/contractor", status_code=303)


@router.get("/logout", name="logout")
def logout(request: Request):
    logout_user(request)
    return RedirectResponse(url="/login", status_code=303)
