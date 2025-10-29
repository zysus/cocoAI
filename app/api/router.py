import pathlib
import json
import datetime
import aiosqlite
import os
import subprocess
from fastapi import APIRouter, Form, HTTPException, Depends
from pydantic import BaseModel
from app.core.simple_auth import get_current_user
from app.agents.coco_oracle import CocoOracle
import chromadb
from chromadb.config import Settings

# ---------- modelos ----------
class ChatMsg(BaseModel):
    msg: str
    user: str = "default"

# ---------- rutas a bases de datos ----------
ROOT = pathlib.Path(__file__).parent.parent.parent
DB_COCO = ROOT / "data" / "coco_memory.db"
DB_AGENTS = ROOT / "data" / "agentes_memory.db"
CHROMA_PATH = ROOT / "data" / "chroma_db"

router = APIRouter()

# ---------- FEEDBACK ----------
@router.post("/api/feedback")
async def feedback(score: int = Form(...), comment: str = Form("")):
    if not 1 <= score <= 10:
        raise HTTPException(status_code=400, detail="Score debe estar entre 1 y 10")
    async with aiosqlite.connect(DB_COCO) as db:
        await db.execute(
            "INSERT INTO logs (role, content) VALUES (?, ?)",
            (
                "feedback",
                json.dumps({
                    "score": score,
                    "comment": comment,
                    "ts": datetime.datetime.utcnow().isoformat()
                })
            )
        )
        await db.commit()
    return {"status": "ok"}

# ---------- MEMORIA USUARIO ----------
@router.get("/api/user/{user}")
async def get_user(user: str):
    async with aiosqlite.connect(DB_COCO) as db:
        async with db.execute(
            "SELECT prefs FROM user_memory WHERE user = ?", (user,)
        ) as cur:
            row = await cur.fetchone()
    if not row:
        return {"user": user, "prefs": {}}
    return {"user": user, "prefs": json.loads(row[0])}

@router.post("/api/user/{user}")
async def set_user(user: str, prefs: dict):
    async with aiosqlite.connect(DB_COCO) as db:
        await db.execute(
            "INSERT OR REPLACE INTO user_memory (user, prefs) VALUES (?, ?)",
            (user, json.dumps(prefs))
        )
        await db.commit()
    return {"status": "ok"}

# ---------- AGENTES ----------
@router.get("/api/agents")
async def list_agents():
    async with aiosqlite.connect(DB_AGENTS) as db:
        async with db.execute("SELECT name, config FROM agents") as cur:
            rows = await cur.fetchall()
    return {"agents": [{"name": r[0], "config": json.loads(r[1])} for r in rows]}

@router.post("/api/agents")
async def add_agent(name: str = Form(...), config: str = Form(...)):
    async with aiosqlite.connect(DB_AGENTS) as db:
        await db.execute(
            "INSERT OR REPLACE INTO agents (name, config) VALUES (?, ?)",
            (name, config)
        )
        await db.commit()
    return {"status": "ok", "agent": name}

# ---------- ORACLE ----------
@router.post("/api/oracle")
async def oracle_chat(data: ChatMsg, user: str = Depends(get_current_user)):
    oracle = CocoOracle(user=data.user)
    answer = await oracle.reply(data.msg)
    return {"reply": answer, "source": "oracle"}

# ---------- ENDPOINTS PANEL ----------
@router.get("/api/me")
async def api_me(user: str = Depends(get_current_user)):
    return {"user": user}

@router.get("/api/logs/last")
async def api_logs_last(user: str = Depends(get_current_user)):
    async with aiosqlite.connect(DB_COCO) as db:
        async with db.execute("SELECT COUNT(*) FROM logs") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT content FROM logs ORDER BY id DESC LIMIT 1"
        ) as cur:
            row = await cur.fetchone()
            last = row[0] if row else None
    return {"total": total, "last": last}

@router.post("/api/memory/clear")
async def api_memory_clear(user: str = Depends(get_current_user)):
    async with aiosqlite.connect(DB_COCO) as db:
        await db.execute("DELETE FROM logs")
        await db.commit()
    return {"status": "ok"}

# ---------- DEBUG LOTERÍA ----------
@router.get("/api/debug/loteria2")
async def debug_loteria2(fecha: str, user: str = Depends(get_current_user)):
    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH),
        settings=Settings(anonymized_telemetry=False)
    )
    try:
        col = client.get_collection("loterias")
    except Exception:
        return {"error": "Colección 'loterias' no encontrada."}

    res = col.query(query_texts=[fecha], n_results=5)
    docs = res["documents"][0] if res["documents"] else []
    metas = res["metadatas"][0] if res["metadatas"] else []

    hits = [{"doc": d, "meta": m} for d, m in zip(docs, metas) if m and m.get("fecha") == fecha]
    return {"fecha_buscada": fecha, "total_docs": len(docs), "hits": hits}

# ---------- PUSH REPO A GITHUB ----------
@router.post("/api/push_repo")
async def push_repo(user: str = Depends(get_current_user)):
    """
    Sube el proyecto actual a GitHub usando git push.
    Requiere GITHUB_TOKEN y GITHUB_REPO definidos en el entorno (.env).
    """
    GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
    GITHUB_REPO = os.getenv("GITHUB_REPO")

    if not GITHUB_TOKEN or not GITHUB_REPO:
        raise HTTPException(status_code=400, detail="Faltan credenciales GITHUB_TOKEN o GITHUB_REPO")

    try:
        repo_url = GITHUB_REPO.replace("https://", f"https://{GITHUB_TOKEN}@")
        cmds = [
            ["git", "init"],
            ["git", "remote", "remove", "origin"],
            ["git", "remote", "add", "origin", repo_url],
            ["git", "add", "."],
            ["git", "commit", "-m", "Actualización automática desde cocoAI"],
            ["git", "branch", "-M", "main"],
            ["git", "push", "-u", "origin", "main", "--force"]
        ]

        for cmd in cmds:
            subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        return {"msg": "Proyecto subido correctamente a GitHub 🚀"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al subir el repositorio: {e}")


# ---------- FIN DEL ROUTER ----------
