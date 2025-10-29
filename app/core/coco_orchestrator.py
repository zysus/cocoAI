import json
import pathlib
import aiosqlite
import ollama
import re
import logging
from typing import List, Dict
import httpx

ROOT = pathlib.Path(__file__).parent.parent.parent
DB_COCO = ROOT / "data" / "coco_memory.db"
CHROMA_PATH = ROOT / "data" / "chroma_db"

logger = logging.getLogger("coco")


class CocoOrchestrator:
    """
    Orquestador coco v4.0 – Terminal Cuántica
    Flujo de respuesta: ChromaDB → Memoria → LM Studio → Ollama
    Respuestas siempre en español.
    """
    def __init__(self, user: str = "default", use_lmstudio: bool = False):
        self.user = user
        self.use_lmstudio = use_lmstudio
        self.lang = "es"

        # Inicializa ChromaDB
        try:
            import chromadb
            from chromadb.config import Settings
            self.chroma_client = chromadb.PersistentClient(
                path=str(CHROMA_PATH),
                settings=Settings(anonymized_telemetry=False)
            )
            self.loterias = self.chroma_client.get_collection("loterias")
        except Exception:
            self.chroma_client = None
            self.loterias = None

    # ---------- MEMORIA ----------
    async def _prefs(self) -> dict:
        async with aiosqlite.connect(DB_COCO) as db:
            async with db.execute(
                "SELECT prefs FROM user_memory WHERE user = ?", (self.user,)
            ) as cur:
                row = await cur.fetchone()
        if row and row[0]:
            try:
                return json.loads(row[0])
            except Exception:
                return {"lang": "es", "style": "jarvis"}
        return {"lang": "es", "style": "jarvis"}

    async def _log(self, role: str, content: str):
        async with aiosqlite.connect(DB_COCO) as db:
            await db.execute(
                "INSERT INTO logs (role, content) VALUES (?, ?)", (role, content)
            )
            await db.commit()

    # ---------- DETECCIÓN ----------
    def _detect_type(self, text: str) -> str:
        text_l = text.lower()
        if re.search(r"\b(código|code|def |import |print\()", text_l):
            return "code"
        if re.search(r"\b(dafo|swot|estrategia|riesgo|escenario)", text_l):
            return "strategy"
        return "chat"

    # ---------- CHROMA DB ----------
    async def _search_chroma(self, query: str) -> str:
        if not self.loterias:
            return ""
        try:
            m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", query)
            fecha = m.group(0) if m else None
            juego = "euromillones" if "euromillones" in query.lower() else None
            res = self.loterias.query(query_texts=[query], n_results=3)
            docs = res["documents"][0] if res["documents"] else []
            metas = res["metadatas"][0] if res["metadatas"] else []
            for doc, meta in zip(docs, metas):
                if fecha and meta and meta.get("fecha") == fecha:
                    return doc
            return docs[0] if docs else ""
        except Exception as e:
            logger.warning(f"ChromaDB error: {e}")
            return ""

    # ---------- MEMORIA SQLITE ----------
    async def _search_memory(self, query: str) -> str:
        async with aiosqlite.connect(DB_COCO) as db:
            async with db.execute(
                "SELECT content FROM logs WHERE role='assistant' AND content LIKE ? ORDER BY ts DESC LIMIT 3",
                (f"%{query}%",)
            ) as cur:
                rows = await cur.fetchall()
                if rows:
                    return "\n".join(r[0] for r in rows)
        return ""

    # ---------- LM STUDIO ----------
    async def _ask_lmstudio(self, query: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                prompt = f"{query}\n\nResponde estrictamente en español."
                payload = {"prompt": prompt, "model": "openai/gpt-oss-20b"}
                res = await client.post("http://192.168.1.200:1234/v1/generate", json=payload)
            if res.status_code == 200:
                return res.json()["result"][0]["content"]
            return f"[Error LM Studio: {res.status_code}]"
        except Exception as e:
            logger.warning(f"LM Studio error: {e}")
            return "[Error LM Studio]"

    # ---------- OLLAMA ----------
    async def _ask_ollama(self, messages: List[Dict[str, str]]) -> str:
        try:
            # Añadir instrucción de idioma en el system prompt
            if messages and messages[0]["role"] == "system":
                messages[0]["content"] += "\nResponde estrictamente en español."
            resp = ollama.chat(model="llama3:8b", messages=messages)
            return resp["message"]["content"].strip()
        except Exception as e:
            logger.warning(f"Ollama error: {e}")
            return "[Error Ollama]"

    # ---------- REPLY PRINCIPAL ----------
    async def reply(self, msg: str) -> str:
        await self._log("user", msg)

        # 1. Chroma
        chroma_ans = await self._search_chroma(msg)
        if chroma_ans:
            await self._log("assistant", chroma_ans)
            return f"[Datos históricos] {chroma_ans}"

        # 2. Memoria
        mem_ans = await self._search_memory(msg)
        if mem_ans:
            await self._log("assistant", mem_ans)
            return f"[Memoria] {mem_ans}"

        # 3. LM Studio
        if self.use_lmstudio:
            lm_ans = await self._ask_lmstudio(msg)
            await self._log("assistant", lm_ans)
            return lm_ans

        # 4. Ollama fallback
        prefs = await self._prefs()
        style = prefs.get("style", "jarvis")
        query_type = self._detect_type(msg)
        system_prompt = {
            "code": "Eres un programador profesional, claro y breve.",
            "strategy": "Analiza con DAFO, riesgos y escenarios.",
            "chat": f"Eres coco, un mayordomo cuántico con tono {style} y máximo 1 línea de humor."
        }.get(query_type, "chat")

        messages = [
            {"role": "system", "content": system_prompt + "\nResponde estrictamente en español."},
            {"role": "user", "content": msg}
        ]
        ollama_ans = await self._ask_ollama(messages)
        await self._log("assistant", ollama_ans)
        return ollama_ans
