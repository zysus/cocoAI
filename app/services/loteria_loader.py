import os
import pathlib
import csv
import pandas as pd
import chromadb
import time
from chromadb.config import Settings
from chromadb.utils.embedding_functions.ollama_embedding_function import OllamaEmbeddingFunction
from typing import List

# 🔇 Desactivar telemetría de Chroma (evita warnings)
os.environ["ANONYMIZED_TELEMETRY"] = "False"

# 📂 Definir rutas absolutas
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "app" / "tutoriales" / "loterias"
CHROMA_PATH = ROOT / "data" / "chroma_db"

def load_all(batch_size: int = 10) -> None:
    """Carga todos los sorteos desde CSV/XLSX y los indexa en ChromaDB."""

    # 🔠 Función de embeddings (usando Ollama)
    emb_fn = OllamaEmbeddingFunction(
        model_name="llama3:8b",
        url="http://localhost:11434/api/embeddings"
    )

    # 🧠 Inicializar cliente persistente de Chroma
    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH),
        settings=Settings(anonymized_telemetry=False)
    )

    # 🗂️ Obtener o crear colección
    collection = client.get_or_create_collection(
        name="loterias",
        embedding_function=emb_fn
    )

    docs: List[str] = []
    metas: List[dict] = []
    ids: List[str] = []

    print(f"[LoteriaLoader] 📂 Leyendo archivos desde: {DATA_DIR}")

    if not DATA_DIR.exists():
        print(f"[LoteriaLoader] ❌ Carpeta no encontrada: {DATA_DIR}")
        return

    for file in DATA_DIR.iterdir():
        if file.suffix.lower() == ".csv":
            print(f"[LoteriaLoader] Procesando CSV: {file.name}")
            with file.open(newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    fecha = row.get("FECHA", "")
                    comb = " ".join([v for k, v in row.items() if "COMB" in k and v])
                    extra = " ".join([v for k, v in row.items() if k not in ["FECHA", "COMB. GANADORA"] and v])
                    text = f"Sorteo {file.stem} del {fecha}: combinación {comb}. {extra}"
                    docs.append(text)
                    metas.append({"fecha": fecha, "juego": file.stem})
                    ids.append(f"{file.stem}_{fecha}")

        elif file.suffix.lower() in [".xls", ".xlsx"]:
            print(f"[LoteriaLoader] Procesando Excel: {file.name}")
            df = pd.read_excel(file, engine='openpyxl')
            for _, row in df.iterrows():
                fecha = str(row.get("FECHA", ""))
                comb = " ".join(str(x) for x in row[1:7] if pd.notna(x))
                extra = " ".join(str(x) for x in row[7:] if pd.notna(x))
                text = f"Sorteo {file.stem} del {fecha}: combinación {comb}. {extra}"
                docs.append(text)
                metas.append({"fecha": fecha, "juego": file.stem})
                ids.append(f"{file.stem}_{fecha}")

    total = len(docs)
    if total == 0:
        print("[LoteriaLoader] ⚠️ No se encontraron datos para indexar.")
        return

    print(f"[LoteriaLoader] 🔢 Indexando {total} documentos en lotes de {batch_size}...")

    for i in range(0, total, batch_size):
        batch_docs = docs[i:i + batch_size]
        batch_metas = metas[i:i + batch_size]
        batch_ids = ids[i:i + batch_size]
        try:
            collection.add(
                documents=batch_docs,
                metadatas=batch_metas,
                ids=batch_ids
            )
            print(f"[LoteriaLoader] ✅ Lote {i + 1}-{i + len(batch_docs)} agregado correctamente.")
            time.sleep(0.3)
        except Exception as e:
            print(f"[LoteriaLoader] ❌ Error al indexar lote {i + 1}: {e}")
            continue

    # 💾 Guardar cambios en disco
    try:
        client.persist()
        print(f"[LoteriaLoader] 💾 Base de datos guardada en: {CHROMA_PATH}")
    except Exception as e:
        print(f"[LoteriaLoader] ⚠️ No se pudo persistir automáticamente: {e}")

    print(f"[LoteriaLoader] 🎯 ¡Indexación completada! {total} documentos en ChromaDB.")

if __name__ == "__main__":
    load_all(batch_size=5)  # puedes ajustar el tamaño del lote según el rendimiento
