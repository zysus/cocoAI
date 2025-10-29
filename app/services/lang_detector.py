from langdetect import detect, DetectorFactory

# Para resultados consistentes
DetectorFactory.seed = 0

def detect_lang(text: str) -> str:
    """
    Detecta el idioma de un texto y devuelve el código ISO 639-1 (ej: 'en', 'es').
    """
    try:
        return detect(text)
    except Exception:
        return "unknown"
