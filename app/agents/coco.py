import json
import pathlib
import aiosqlite
import ollama
import re
import logging
import requests
from typing import List, Dict
from app.services.lang_detector import detect_lang

# Configuración básica de logging
logging.basicConfig(level=logging.INFO)

ROOT = pathlib.Path(__file__).parent.parent.parent
DB_COCO = ROOT / "data" / "coco_memory.db"


class CocoOrchestrator:
    """
    cocoAI v4.5 – Orquestador híbrido (Ollama + LM Studio)
    Detecta tipo de consulta, elige sub-agente, genera reply y guarda memoria.
    """

    def __init__(self, user: str = "default", use_lmstudio: bool = False):
        self.user = user
        self.lang = "es"
        self.use_lmstudio = use_lmstudio
        self.lmstudio_url = "http://localhost:1234/v1"
        self.lmstudio_model = "gpt-oss-20b"  # Nombre del modelo cargado en LM Studio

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

    # ---------- LLM: OLLAMA ----------
    async def _llm_ollama(self, messages: List[Dict[str, str]]) -> str:
        try:
            resp = ollama.chat(model="llama3:8b", messages=messages)
            return resp["message"]["content"].strip()
        except ConnectionError:
            logging.error("Ollama no responde. Ejecuta 'ollama serve'.")
            return "[Error: Ollama no responde]"
        except Exception as e:
            logging.exception("Error en modelo Ollama")
            return f"[Error de modelo local (Ollama): {e}]"

    # ---------- LLM: LM STUDIO ----------
    async def _llm_lmstudio(self, messages: List[Dict[str, str]]) -> str:
        try:
            payload = {
                "model": self.lmstudio_model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 512,
            }
            response = requests.post(
                f"{self.lmstudio_url}/chat/completions", json=payload, timeout=60
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            logging.error(f"Error con LM Studio: {e}")
            return f"[Error: LM Studio no responde: {e}]"

    # ---------- SELECTOR AUTOMÁTICO ----------
    async def _llm(self, messages: List[Dict[str, str]]) -> str:
        if self.use_lmstudio:
            logging.info("Usando LM Studio (modo local avanzado)")
            return await self._llm_lmstudio(messages)
        else:
            logging.info("Usando Ollama (modo estándar)")
            return await self._llm_ollama(messages)

    # ---------- API PRINCIPAL ----------
    async def reply(self, msg: str) -> str:
        await self._log("user", msg)
        self.lang = detect_lang(msg)

        prefs = await self._prefs()
        style = prefs.get("style", "jarvis")

        query_type = self._detect_type(msg)
        system_prompt = {
            "code": "Eres un programador profesional, claro y breve.",
            "strategy": "Analiza con DAFO, riesgos y escenarios posibles.",
            "chat": f"Eres coco, un mayordomo cuántico con tono {style}, preciso y con un toque de humor."
        }.get(query_type, "chat")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": msg}
        ]

        answer = await self._llm(messages)
        await self._log("assistant", answer)
        return answer
