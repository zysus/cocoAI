import pathlib
import chromadb
import aiosqlite
import ollama
import re
import asyncio
from typing import Optional

ROOT = pathlib.Path(__file__).parent.parent.parent
CHROMA_PATH = ROOT / "data" / "chroma_db"
DB_COCO = ROOT / "data" / "coco_memory.db"

class CocoOracle:
    """
    Agente híbrido:
    1. ChromaDB → loterías
    2. SQLite → memoria de asistente
    3. Ollama → LLM local
    """

    def __init__(self, user: str = "default"):
        self.user = user
        try:
            self.chroma = chromadb.PersistentClient(path=str(CHROMA_PATH))
            self.loterias = self.chroma.get_or_create_collection("loterias")
        except Exception:
            self.chroma = None
            self.loterias = None

    # ---------- 1. CHROMA ----------
    async def _search_chroma(self, query: str, top_k: int = 3) -> str:
        if not self.loterias:
            return ""
        try:
            # extraer fecha flexible
            m = re.search(r"\b(\d{1,4}[-/]\d{1,2}[-/]\d{1,4})\b", query)
            if not m:
                return ""
            fecha = m.group(0)
            # búsqueda genérica
            res = self.loterias.query(query_texts=[query], n_results=top_k)
            docs = res["documents"][0] if res["documents"] else []
            metas = res["metadatas"][0] if res["metadatas"] else []

            for doc, meta in zip(docs, metas):
                if meta and meta.get("fecha") == fecha:
                    return doc
        except Exception:
            return ""
        return ""

    # ---------- 2. SQLITE ----------
    async def _search_memory(self, query: str) -> str:
        async with aiosqlite.connect(DB_COCO) as db:
            async with db.execute(
                "SELECT content FROM logs WHERE content LIKE ? ORDER BY ts DESC LIMIT 3",
                (f"%{query}%",)
            ) as cur:
                rows = await cur.fetchall()
                if rows:
                    return "\n".join(r[0] for r in rows)
        return ""

    # ---------- 3. OLLAMA ----------
    async def _ask_ollama(self, query: str) -> str:
        try:
            # usar thread para no bloquear async
            def sync_call():
                resp = ollama.chat(model="llama3:8b", messages=[{"role": "user", "content": query}])
                return resp["message"]["content"].strip()
            return await asyncio.to_thread(sync_call)
        except Exception:
            return "[Error: Ollama no disponible]"

    # ---------- API PÚBLICA ----------
    async def reply(self, query: str) -> str:
        chroma_ans = await self._search_chroma(query)
        if chroma_ans:
            return f"[Datos históricos] {chroma_ans}"

        mem_ans = await self._search_memory(query)
        if mem_ans:
            return f"[Memoria] {mem_ans}"

        return await self._ask_ollama(query)
