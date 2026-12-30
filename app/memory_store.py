# Voz no Terminal: memória em camadas
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

try:
    from config import (
        MEMORY_FILE as _MEMORY_FILE_CFG,
        MEMORY_MAX_ITEMS,
        MAX_MEMORY_TURNS,
        MEMORY_MAX_FACTS,
    )
except ModuleNotFoundError:
    from app.config import (
        MEMORY_FILE as _MEMORY_FILE_CFG,
        MEMORY_MAX_ITEMS,
        MAX_MEMORY_TURNS,
        MEMORY_MAX_FACTS,
    )

# Path e limites vêm do config.py (.env).
# MEMORY_MAX_ITEMS  → quantos pares ficam persistidos no arquivo
# MAX_MEMORY_TURNS  → quantos pares recentes vão ao LLM como contexto
MEMORY_FILE = Path(_MEMORY_FILE_CFG)
MEMORY_DIR = MEMORY_FILE.parent

# Camadas de médio e longo prazo
SUMMARY_FILE = MEMORY_DIR / "summary.json"
FACTS_FILE = MEMORY_DIR / "facts.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat() + "Z"


def _default_payload() -> Dict:
    return {
        "version": 1,
        "max_turns": MEMORY_MAX_ITEMS,
        "turns": [],
        "updated_at": _utc_now_iso(),
    }


def ensure_memory_file() -> Path:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    if not MEMORY_FILE.exists():
        MEMORY_FILE.write_text(
            json.dumps(_default_payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return MEMORY_FILE


def load_memory() -> Dict:
    ensure_memory_file()

    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        # se o arquivo estiver corrompido, recria limpo
        data = _default_payload()
        save_memory(data)
        return data

    if not isinstance(data, dict):
        data = _default_payload()

    if "turns" not in data or not isinstance(data["turns"], list):
        data["turns"] = []

    if "version" not in data:
        data["version"] = 1

    if "updated_at" not in data:
        data["updated_at"] = _utc_now_iso()

    # sanitiza os itens
    cleaned_turns = []
    for item in data["turns"]:
        if not isinstance(item, dict):
            continue

        user_text = str(item.get("user", "")).strip()
        assistant_text = str(item.get("assistant", "")).strip()
        timestamp = str(item.get("timestamp", _utc_now_iso())).strip()

        if not user_text and not assistant_text:
            continue

        cleaned_turns.append(
            {
                "timestamp": timestamp,
                "user": user_text,
                "assistant": assistant_text,
            }
        )

    # persiste até MEMORY_MAX_ITEMS (limite de arquivo, não de contexto)
    data["max_turns"] = MEMORY_MAX_ITEMS
    data["turns"] = cleaned_turns[-MEMORY_MAX_ITEMS:]
    return data


def save_memory(data: Dict) -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    data = dict(data)
    data["version"] = 1
    data["max_turns"] = MEMORY_MAX_ITEMS
    data["updated_at"] = _utc_now_iso()

    turns = data.get("turns", [])
    if not isinstance(turns, list):
        turns = []

    data["turns"] = turns[-MEMORY_MAX_ITEMS:]

    tmp_file = MEMORY_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_file.replace(MEMORY_FILE)


def get_recent_turns(limit: int = MAX_MEMORY_TURNS) -> List[Dict]:
    data = load_memory()
    turns = data.get("turns", [])
    return turns[-limit:]


def append_turn(user_text: str, assistant_text: str) -> List[Dict]:
    """Adiciona um turno e retorna os turnos DESCARTADOS pelo limite de
    persistência (para a camada de resumo rolante)."""
    user_text = (user_text or "").strip()
    assistant_text = (assistant_text or "").strip()

    if not user_text and not assistant_text:
        return []

    data = load_memory()
    turns = data.get("turns", [])

    turns.append(
        {
            "timestamp": _utc_now_iso(),
            "user": user_text,
            "assistant": assistant_text,
        }
    )

    dropped = turns[:-MEMORY_MAX_ITEMS] if len(turns) > MEMORY_MAX_ITEMS else []
    data["turns"] = turns[-MEMORY_MAX_ITEMS:]
    save_memory(data)
    return dropped


def build_memory_messages(limit: int = MAX_MEMORY_TURNS) -> List[Dict]:
    """Memória como lista de mensagens estruturadas para a API Responses
    (substitui o antigo bloco de texto injetado no prompt)."""
    messages = []
    for turn in get_recent_turns(limit=limit):
        user_text = turn.get("user", "").strip()
        assistant_text = turn.get("assistant", "").strip()

        if user_text:
            messages.append({"role": "user", "content": user_text})
        if assistant_text:
            messages.append({"role": "assistant", "content": assistant_text})

    return messages


def build_memory_context(limit: int = MAX_MEMORY_TURNS) -> str:
    """Legado: memória como bloco de texto. Preferir build_memory_messages()."""
    turns = get_recent_turns(limit=limit)

    if not turns:
        return "Sem memória conversacional anterior."

    lines = []
    for idx, turn in enumerate(turns, start=1):
        lines.append(f"{idx}. Usuário: {turn.get('user', '').strip()}")
        lines.append(f"   Assistente: {turn.get('assistant', '').strip()}")

    return "\n".join(lines)


def memory_stats() -> str:
    data = load_memory()
    total = len(data.get("turns", []))
    return f"{total}/{MEMORY_MAX_ITEMS} pares persistidos | contexto: últimos {MAX_MEMORY_TURNS}"


def clear_memory() -> None:
    save_memory(_default_payload())


# ─────────────────────────────────────────────────────────────────────────────
# Camada de médio prazo: resumo rolante
# ─────────────────────────────────────────────────────────────────────────────

def load_summary() -> str:
    if not SUMMARY_FILE.exists():
        return ""
    try:
        data = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
        return str(data.get("summary", "")).strip()
    except Exception:
        return ""


def save_summary(summary: str) -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"summary": (summary or "").strip(), "updated_at": _utc_now_iso()}
    tmp = SUMMARY_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(SUMMARY_FILE)


# ─────────────────────────────────────────────────────────────────────────────
# Camada de longo prazo: fatos estáveis
# ─────────────────────────────────────────────────────────────────────────────

def load_facts() -> List[Dict]:
    if not FACTS_FILE.exists():
        return []
    try:
        data = json.loads(FACTS_FILE.read_text(encoding="utf-8"))
        facts = data.get("facts", [])
        return [f for f in facts if isinstance(f, dict) and str(f.get("text", "")).strip()]
    except Exception:
        return []


def save_facts(facts: List[Dict]) -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"facts": facts[-MEMORY_MAX_FACTS:], "updated_at": _utc_now_iso()}
    tmp = FACTS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(FACTS_FILE)


def add_fact(text: str, source: str = "comando") -> bool:
    """Adiciona um fato (deduplicado por texto normalizado). True se adicionou."""
    text = (text or "").strip().rstrip(".")
    if not text:
        return False

    facts = load_facts()
    normalized = text.lower()
    if any(f["text"].strip().rstrip(".").lower() == normalized for f in facts):
        return False

    facts.append({"text": text, "source": source, "created_at": _utc_now_iso()})
    save_facts(facts)
    return True


def remove_facts(query: str) -> List[str]:
    """Remove fatos cujo texto contenha o trecho informado (case-insensitive).
    Retorna os textos removidos."""
    query = (query or "").strip().lower()
    if not query:
        return []

    facts = load_facts()
    kept, removed = [], []
    for f in facts:
        if query in f["text"].lower():
            removed.append(f["text"])
        else:
            kept.append(f)

    if removed:
        save_facts(kept)
    return removed


def build_context_block() -> str:
    """Bloco de contexto de longo/médio prazo para as instructions da API:
    fatos estáveis + resumo de conversas antigas. Vazio se não houver nada."""
    parts = []

    facts = load_facts()
    if facts:
        lines = "\n".join(f"- {f['text']}" for f in facts)
        parts.append(f"FATOS CONHECIDOS SOBRE O USUÁRIO E SEUS PROJETOS:\n{lines}")

    summary = load_summary()
    if summary:
        parts.append(f"RESUMO DE CONVERSAS ANTERIORES (mais antigas que o histórico recente):\n{summary}")

    return "\n\n".join(parts)


if __name__ == "__main__":
    ensure_memory_file()
    print(MEMORY_FILE)
    print(memory_stats())
