"""Cliente minimo da API de chat do Ollama (sem dependencias externas)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .config import OLLAMA_URL_PADRAO, MODELO_PADRAO


class OllamaError(RuntimeError):
    pass


def chat(model: str, prompt: str, temperature: float = 0.0, num_predict: int = 256,
         num_ctx: int = 4096, timeout: int = 300, url: str = OLLAMA_URL_PADRAO,
         keep_alive: str = "15m") -> dict:
    body = {
        "model": model or MODELO_PADRAO,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "keep_alive": keep_alive,
        "options": {
            "temperature": temperature,
            "top_p": 0.9,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
        },
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise OllamaError("HTTP %s do Ollama: %s" % (exc.code, detail)) from exc
    except Exception as exc:
        raise OllamaError("falha ao chamar o Ollama em %s: %s" % (url, exc)) from exc
    elapsed = time.time() - t0
    content = ((payload.get("message") or {}).get("content") or "").strip()
    return {
        "content": content,
        "elapsed": elapsed,
        "wall_total": payload.get("total_duration", 0) / 1e9,
        "eval_count": payload.get("eval_count", 0),
        "prompt_eval_count": payload.get("prompt_eval_count", 0),
        "raw": payload,
    }
