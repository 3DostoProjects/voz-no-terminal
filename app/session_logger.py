# Voz no Terminal: registro das sessões
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Logging estruturado JSONL por sessão.

Uma linha JSON por evento em logs/session_YYYY-MM-DD.jsonl.
Eventos principais: session_start, turn (com latências por etapa), error.
O logging NUNCA pode derrubar o loop — qualquer falha é silenciosa.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = BASE_DIR / "logs"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _log_path() -> Path:
    return LOGS_DIR / f"session_{datetime.now().strftime('%Y-%m-%d')}.jsonl"


def log_event(event: str, **fields) -> None:
    """Registra um evento como linha JSONL. Campos extras viram chaves.

    Exemplo:
        log_event("turn", input_mode="voz", stt_ms=850, llm_first_token_ms=420,
                  llm_total_ms=2100, tts_ms=600, turn_ms=3900, web_search=False)
    """
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        payload = {"ts": _now_iso(), "event": event}
        payload.update(fields)
        with _log_path().open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        pass
