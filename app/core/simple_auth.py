import pathlib
import json
import uuid
import datetime
from fastapi import Request, APIRouter, Form, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse

ROOT = pathlib.Path(__file__).parent.parent.parent
AUTH_FILE = ROOT / "data" / "users.json"   # {"admin": "coco1234"}
SESSION_FILE = ROOT / "data" / "sessions.json"

router = APIRouter()


# ---------- utilidades ----------
def _load_users() -> dict:
    if not AUTH_FILE.exists():
        AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
        AUTH_FILE.write_text(json.dumps({"admin": "coco1234"}, indent=2, ensure_ascii=False))
    try:
        return json.loads(AUTH_FILE.read_text())
    except json.JSONDecodeError:
        return {"admin": "coco1234"}


def _save_users(users: dict):
    AUTH_FILE.write_text(json.dumps(users, indent=2, ensure_ascii=False))


# ---------- rutas ----------
@router.get("/login", response_class=HTMLResponse)
def login_page(msg: str = ""):
    html = f"""
    <!doctype html>
    <title>cocoAI – Login</title>
    <style>
        body{{background:#0d1117;color:#c9d1d9;font-family:Fira Code,monospace;display:flex;justify-content:center;align-items:center;height:100vh}}
        form{{background:rgba(0,30,60,.25);backdrop-filter:blur(12px);border:1px solid rgba(0,255,255,.4);border-radius:12px;padding:32px 40px;box-shadow:0 0 20px rgba(0,255,255,.25)}}
        h1{{margin-bottom:24px;font-size:24px;text-align:center;text-shadow:0 0 4px #00ffff}}
        label{{display:block;margin-bottom:8px;font-size:14px}}
        input{{width:260px;padding:10px 12px;border:1px solid rgba(0,255,255,.4);border-radius:6px;background:rgba(0,0,0,.3);color:#e0f7ff;margin-bottom:16px}}
        button{{width:100%;padding:10px;border:none;border-radius:6px;background:rgba(0,255,255,.15);color:#00ffff;font-size:16px;cursor:pointer;text-shadow:0 0 4px #00ffff}}
        button:hover{{background:rgba(0,255,255,.3)}}
        .error{{color:#ff4d4d;margin-top:12px;font-size:13px;text-align:center}}
    </style>
    <form method="post">
        <h1>cocoAI</h1>
        <label>Usuario</label>
        <input name="username" required autofocus>
        <label>Contraseña</label>
        <input type="password" name="password" required>
        <button type="submit">Entrar</button>
        <div class="error">{msg}</div>
    </form>
    """
    return HTMLResponse(html)


@router.post("/login")
def login_post(username: str = Form(...), password: str = Form(...)):
    users = _load_users()
    if users.get(username) != password:
        return login_page("Usuario o contraseña incorrectos")
    
    session_id = str(uuid.uuid4())
    SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    sessions = json.loads(SESSION_FILE.read_text()) if SESSION_FILE.exists() else {}
    sessions[session_id] = {
        "user": username,
        "exp": (datetime.datetime.utcnow() + datetime.timedelta(hours=24)).isoformat()
    }
    SESSION_FILE.write_text(json.dumps(sessions, indent=2, ensure_ascii=False))

    resp = RedirectResponse(url="/control", status_code=302)
    resp.set_cookie(key="coco_session", value=session_id, httponly=True, max_age=86400, samesite="lax")
    return resp


@router.post("/logout")
def logout():
    resp = RedirectResponse(url="/login", status_code=302)
    resp.delete_cookie("coco_session")
    return resp


# ---------- dependencia protegida ----------
async def get_current_user(request: Request):
    session_cookie = request.cookies.get("coco_session")
    if not session_cookie:
        raise HTTPException(status_code=403, detail="No autenticado")
    if not SESSION_FILE.exists():
        raise HTTPException(status_code=403, detail="Sesión no encontrada")

    sessions = json.loads(SESSION_FILE.read_text())
    sess = sessions.get(session_cookie)
    if not sess or datetime.datetime.utcnow() > datetime.datetime.fromisoformat(sess["exp"]):
        raise HTTPException(status_code=403, detail="Sesión inválida o expirada")
    return sess["user"]


# ---------- servir panel visual ----------
@router.get("/control", response_class=HTMLResponse)
def control_html(request: Request, user: str = Depends(get_current_user)):
    from fastapi.templating import Jinja2Templates
    templates = Jinja2Templates(directory=str(ROOT / "app" / "static"))
    return templates.TemplateResponse("control.html", {"request": request, "user": user})
