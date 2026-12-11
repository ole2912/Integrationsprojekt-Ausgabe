"""Kostenloser Dev-Stub für die externen Sentiment-Provider (Jev/OpenRouter und Ollama).

Nur für die lokale Integration (SENTIMENT_MODE=stub). Antworten sind deterministisch
und folgen exakt den Formaten, die `jev_sentiment.client.parse_decision` und
`llm_sentiment.models.SentimentScores` streng prüfen. Fachlich sind die Werte
bedeutungslos (einfache Schlüsselwort-Heuristik).

Endpunkte:
  POST /jev/decisions   – OpenRouter-Jev-Decisions-API
  GET  /api/tags        – Ollama-Modellliste (inkl. Digest)
  POST /api/chat        – Ollama-Chat (stream=false; LLM-Eskalation und services/jev_local.py)
  GET  /health
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOGGER = logging.getLogger("sentiment_stub")

JEV_MODEL = os.getenv("STUB_JEV_MODEL", "typesafe/jev-1.14-20261014")
OLLAMA_MODEL = os.getenv("STUB_OLLAMA_MODEL", "qwen3.8:27b-mlx")
OLLAMA_DIGEST = hashlib.sha256(f"stub:{OLLAMA_MODEL}".encode()).hexdigest()

POSITIVE = {
    "gut", "super", "toll", "klasse", "genial", "danke", "liebe", "stark", "endlich", "freue",
    "good", "great", "love", "awesome", "nice", "excellent", "thanks", "best", "cool", "happy",
}
NEGATIVE = {
    "schlecht", "mist", "schade", "furchtbar", "nervig", "leider", "katastrophe", "peinlich",
    "bad", "terrible", "awful", "hate", "worst", "broken", "scam", "useless", "sad", "angry",
}
WORD = re.compile(r"[a-zäöüß]+")


def score(text: str) -> tuple[Decimal, Decimal, Decimal]:
    """(positive, neutral, negative) mit zwei Nachkommastellen und Summe exakt 1."""
    words = WORD.findall(text.lower())
    pos = sum(word in POSITIVE for word in words)
    neg = sum(word in NEGATIVE for word in words)
    total = pos + neg
    polar = Decimal(min(total, 4)) / Decimal(5)  # 0 .. 0.8
    if total:
        positive = (polar * pos / total).quantize(Decimal("0.01"))
        negative = (polar * neg / total).quantize(Decimal("0.01"))
    else:
        positive = negative = Decimal("0.05")
    neutral = Decimal(1) - positive - negative
    return positive, neutral, negative


def choice_of(positive: Decimal, neutral: Decimal, negative: Decimal) -> str:
    ranked = sorted(
        (("positive", positive), ("neutral", neutral), ("negative", negative)),
        key=lambda item: item[1],
        reverse=True,
    )
    return ranked[0][0]


class Handler(BaseHTTPRequestHandler):
    server_version = "SentimentStub/1.0"

    def log_message(self, fmt: str, *args) -> None:  # noqa: D401 - stdlib signature
        LOGGER.info("%s %s", self.address_string(), fmt % args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        elif self.path == "/api/tags":
            self._send(200, {"models": [{
                "name": OLLAMA_MODEL,
                "model": OLLAMA_MODEL,
                "modified_at": "2026-01-01T00:00:00Z",
                "size": 1,
                "digest": OLLAMA_DIGEST,
                "details": {"format": "stub", "family": "stub"},
            }]})
        else:
            self._send(404, {"error": {"code": 404, "message": "not found"}})

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        try:
            body = self._json_body()
        except ValueError:
            self._send(400, {"error": {"code": 400, "message": "invalid json"}})
            return
        if self.path.rstrip("/") == "/jev/decisions":
            self._jev(body)
        elif self.path == "/api/chat":
            self._chat(body)
        else:
            self._send(404, {"error": {"code": 404, "message": "not found"}})

    def _jev(self, body: dict) -> None:
        text = str((body.get("state") or {}).get("comment", ""))
        positive, neutral, negative = score(text)
        answers = {}
        for name in (body.get("questions") or {"sentiment": None}):
            answers[name] = {
                "type": "choice",
                "choice": choice_of(positive, neutral, negative),
                "probabilities": {
                    "positive": float(positive),
                    "neutral": float(neutral),
                    "negative": float(negative),
                },
            }
        self._send(200, {
            "model": body.get("model") or JEV_MODEL,
            "answers": answers,
            "usage": {"cost": 0.0, "input_tokens": len(text.split())},
        })

    def _chat(self, body: dict) -> None:
        text = ""
        for message in body.get("messages") or []:
            if message.get("role") == "user":
                try:
                    user = json.loads(message.get("content") or "{}")
                    text = str(user.get("text") or (user.get("state") or {}).get("comment", ""))
                except (ValueError, AttributeError):
                    text = str(message.get("content") or "")
        positive, neutral, negative = score(text)
        required = (body.get("format") or {}).get("required") if isinstance(body.get("format"), dict) else None
        if required and set(required) == {"positive", "neutral", "negative"}:
            # Jev-artige Frage (services/jev_local.py)
            values = {"positive": positive, "neutral": neutral, "negative": negative}
        else:
            values = {"positiv": positive, "negativ": negative, "neutral": neutral}
        content = json.dumps({key: float(value) for key, value in values.items()})
        self._send(200, {
            "model": body.get("model") or OLLAMA_MODEL,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "message": {"role": "assistant", "content": content},
            "done": True,
            "done_reason": "stop",
        })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.getenv("SENTIMENT_STUB_PORT", "18434")))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    LOGGER.info("Sentiment stub listening on %s:%d", args.host, args.port)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
