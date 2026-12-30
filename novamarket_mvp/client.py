"""Only talk to the local Ollama process. No outbound requests or downloads."""
from http.client import HTTPConnection, HTTPException
import json
import math
import os

EMBED = "bge-m3"
CHAT = "qwen2.5:1.5b"


class LabError(Exception):
    pass


class Ollama:
    def __init__(self, offline=None):
        self.offline = os.environ.get("NOVAMARKET_LEXICAL") == "1" if offline is None else offline
        self.mode = "facts"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def request(self, endpoint, payload=None):
        if self.offline:
            raise LabError("Выбран поиск по словам")
        conn = HTTPConnection("127.0.0.1", 11434, timeout={"tags":2,"embed":30,"chat":45}[endpoint])
        try:
            body = json.dumps(payload).encode() if payload is not None else None
            conn.request("POST" if body else "GET", "/api/" + endpoint, body,
                         {"Content-Type":"application/json"})
            reply = conn.getresponse()
            if reply.status != 200:
                raise LabError("Ошибка локальной модели")
            result = json.loads(reply.read(4_000_000))
            if not isinstance(result, dict) or "error" in result:
                raise LabError("Некорректный ответ модели")
            return result
        except (HTTPException, OSError, ValueError) as exc:
            raise LabError("Ollama недоступна") from exc
        finally:
            conn.close()

    def tags(self):
        models = self.request("tags").get("models")
        try:
            return {m["name"].removesuffix(":latest"): {"digest": m["digest"], "size": m.get("size")}
                    for m in models if m["digest"]}
        except (AttributeError, TypeError, KeyError) as exc:
            raise LabError("Ошибка списка моделей") from exc

    def embed(self, texts):
        result = self.request("embed", {"model": EMBED, "input": texts, "truncate": False,
                                        "options": {"num_gpu": 0}})
        vecs = result.get("embeddings")
        if (not isinstance(vecs, list) or len(vecs) != len(texts) or not vecs
                or any(not isinstance(v, list) or not v or len(v) != len(vecs[0])
                       or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)
                       for v in vecs)):
            raise LabError("Некорректное число или размерность векторов")
        return vecs

    def chat(self, messages, schema):
        data = self.request("chat", {"model": CHAT, "messages": messages, "stream": False,
                                     "format": schema, "options": {"temperature": 0, "num_ctx": 4096,
                                                                    "num_predict": 384, "num_gpu": 0}})
        if data.get("done_reason") == "length":
            raise LabError("Превышен лимит ответа модели")
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LabError("Ошибка формата ответа модели")
        return message["content"]
