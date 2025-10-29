import pathlib
import chromadb
from chromadb.config import Settings
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()
import langdetect
import logging
import os
import httpx
import subprocess  # 🆕 para ejecutar comandos git

# ---------- CONFIGURACIÓN ----------
ROOT = pathlib.Path(__file__).parent.parent
DB_PATH = ROOT / "data" / "chroma_db"

# Motor por defecto: "ollama" o "lmstudio"
COCO_ENGINE = os.getenv("COCO_ENGINE", "ollama").lower()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("coco")

# ---------- lifespan (ChromaDB) ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        app.state.chroma = chromadb.PersistentClient(
            path=str(DB_PATH),
            settings=Settings(anonymized_telemetry=False)
        )
        logger.info("ChromaDB inicializado correctamente.")
    except Exception as e:
        logger.warning(f"No se pudo iniciar ChromaDB: {e}")
        app.state.chroma = None
    yield

# ---------- FastAPI ----------
app = FastAPI(lifespan=lifespan)
templates = Jinja2Templates(directory=str(ROOT / "app" / "static"))
app.mount("/static", StaticFiles(directory=str(ROOT / "app" / "static")), name="static")

# ---------- Routers ----------
from app.api.router import router
app.include_router(router)
from app.core.simple_auth import router as auth_router
app.include_router(auth_router)

# ---------- Modelos ----------
class ChatMsg(BaseModel):
    msg: str
    user: str = "default"

# ---------- ENDPOINTS ----------
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/chat")
async def api_chat(data: ChatMsg):
    """
    Endpoint principal del chat.
    Prioridad: ChromaDB → Memoria SQLite → LM Studio → Ollama
    """
    try:
        from app.core.coco_orchestrator import CocoOrchestrator

        use_lmstudio = COCO_ENGINE == "lmstudio"
        coco = CocoOrchestrator(user=data.user, use_lmstudio=use_lmstudio)
        reply = await coco.reply(data.msg)

        try:
            lang = langdetect.detect(data.msg)[:2]
        except Exception:
            lang = "es"

        return {"reply": reply, "lang": lang}

    except Exception as e:
        logger.exception("Error procesando /api/chat")
        raise HTTPException(status_code=500, detail=f"Error interno: {e}")

@app.get("/api/health")
async def health():
    """
    Chequea el estado de LM Studio y Ollama simultáneamente.
    """
    health_info = {"status": "ok", "engine": COCO_ENGINE, "lmstudio": False, "ollama": False}

    # Chequear LM Studio
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            res = await client.get("http://192.168.1.200:1234/v1/models")
        if res.status_code == 200:
            models = res.json().get("data", [])
            health_info["lmstudio"] = bool(models)
    except Exception:
        health_info["lmstudio"] = False

    # Chequear Ollama
    try:
        import ollama
        models = ollama.list()
        health_info["ollama"] = bool(models)
    except Exception:
        health_info["ollama"] = False

    return health_info

@app.get("/api/me")
async def api_me():
    return {"user": "admin"}

# ---------- GITHUB PUSH AUTOMÁTICO ----------
@app.post("/api/push_repo")
async def push_repo(background_tasks: BackgroundTasks):
    """
    Sube los archivos del proyecto a GitHub automáticamente.
    Requiere que existan las variables de entorno:
    GITHUB_TOKEN, GITHUB_USER, GITHUB_REPO
    """
    token = os.getenv("GITHUB_TOKEN")
    user = os.getenv("GITHUB_USER")
    repo = os.getenv("GITHUB_REPO")

    if not token or not user or not repo:
        raise HTTPException(status_code=400, detail="⚠️ Faltan variables GITHUB_TOKEN, GITHUB_USER o GITHUB_REPO")

    def push_changes():
        try:
            subprocess.run(["git", "init"], cwd=ROOT, check=True)
            subprocess.run(["git", "add", "."], cwd=ROOT, check=True)
            subprocess.run(["git", "commit", "-m", "Auto-sync desde cocoAI"], cwd=ROOT, check=False)
            subprocess.run(["git", "branch", "-M", "main"], cwd=ROOT, check=False)
            subprocess.run([
                "git", "remote", "set-url", "origin",
                f"https://{user}:{token}@github.com/{user}/{repo}.git"
            ], cwd=ROOT, check=False)
            subprocess.run(["git", "push", "-u", "origin", "main", "--force"], cwd=ROOT, check=True)
            logger.info("🚀 Repositorio subido correctamente a GitHub.")
        except subprocess.CalledProcessError as e:
            logger.error(f"Error al subir a GitHub: {e}")

    background_tasks.add_task(push_changes)
    return {"status": "ok", "msg": "🚀 Subida a GitHub iniciada en segundo plano."}

# ---------- MAIN ----------
if __name__ == "__main__":
    import uvicorn
    logger.info(f"🚀 Iniciando cocoAI con motor: {COCO_ENGINE.upper()}")
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
