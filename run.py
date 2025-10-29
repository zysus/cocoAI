import os
import sys
import subprocess
import venv
from pathlib import Path
import asyncio

ROOT = Path(__file__).parent
VENV_DIR = ROOT / "coco_env"
REQ = ROOT / "requirements.txt"


def run_cmd(cmd, cwd=None):
    """Ejecuta un comando en shell y muestra su salida."""
    print(f">> {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd)
    if result.returncode != 0:
        print(f"[ERROR] El comando falló: {cmd}")
        sys.exit(result.returncode)


def ensure_venv():
    """Crea el entorno virtual si no existe."""
    if not VENV_DIR.exists():
        print("🧩 Creando entorno virtual…")
        venv.create(VENV_DIR, with_pip=True)

    # Detecta si estamos en Windows o Linux/macOS
    scripts_dir = "Scripts" if os.name == "nt" else "bin"
    return VENV_DIR / scripts_dir / "python.exe"


def install_deps(py):
    """Instala dependencias desde requirements.txt"""
    print("📦 Instalando dependencias…")
    run_cmd(f'"{py}" -m pip install --upgrade pip')
    if REQ.exists():
        run_cmd(f'"{py}" -m pip install -r "{REQ}"')
    else:
        print("[WARN] No se encontró requirements.txt, se omite instalación.")


def create_dirs():
    """Crea toda la estructura de carpetas esperada."""
    folders = [
        "data", "data/chroma_db",
        "app", "app/api", "app/agents", "app/core", "app/db", "app/models",
        "app/services", "app/static", "app/static/css", "app/static/js",
        "app/tutoriales", "assets/voice/piper", "assets/lang"
    ]
    for f in folders:
        (ROOT / f).mkdir(parents=True, exist_ok=True)
    print("📁 Estructura de carpetas creada.")


async def create_empty_dbs():
    """Crea las bases SQLite necesarias para la memoria local."""
    import aiosqlite

    db_path_1 = ROOT / "data" / "coco_memory.db"
    db_path_2 = ROOT / "data" / "agentes_memory.db"

    async with aiosqlite.connect(db_path_1) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS quirks (
                id INTEGER PRIMARY KEY,
                key TEXT UNIQUE,
                value TEXT
            )"""
        )
        await db.execute(
            """CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY,
                ts DATETIME DEFAULT CURRENT_TIMESTAMP,
                role TEXT,
                content TEXT
            )"""
        )
        await db.execute(
            """CREATE TABLE IF NOT EXISTS user_memory (
                id INTEGER PRIMARY KEY,
                user TEXT UNIQUE,
                prefs TEXT
            )"""
        )
        await db.commit()

    async with aiosqlite.connect(db_path_2) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY,
                name TEXT UNIQUE,
                config TEXT
            )"""
        )
        await db.commit()

    print("🧠 Bases de datos SQLite creadas.")


def main():
    py = ensure_venv()
    install_deps(py)
    create_dirs()

    try:
        asyncio.run(create_empty_dbs())
    except Exception as e:
        print(f"[ERROR] Al crear bases de datos: {e}")

    print("🚀 Arrancando FastAPI…")
    os.execv(str(py), [str(py), "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"])


if __name__ == "__main__":
    main()
