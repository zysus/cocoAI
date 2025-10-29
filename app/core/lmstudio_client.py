import requests

class LMStudioClient:
    """
    Cliente para comunicarse con LM Studio (API local tipo OpenAI).
    """

    def __init__(self, base_url="http://localhost:1234/v1", model="gpt-oss-20b"):
        self.base_url = base_url
        self.model = model

    def chat(self, messages, temperature=0.7, max_tokens=512):
        """
        Envía un conjunto de mensajes a LM Studio y devuelve la respuesta del modelo.
        `messages` debe tener el formato OpenAI: [{"role":"user","content":"texto"}]
        """
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            return f"[Error al conectar con LM Studio: {e}]"
