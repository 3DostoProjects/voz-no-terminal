# Voz no Terminal: modos de interação
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Modos de interação.

Perfis de comportamento em modes.json (raiz do projeto), modo ativo em
state.json. Ambos são relidos a cada acesso — mudanças feitas pelo painel
de administração valem no turno seguinte, sem reiniciar (hot-reload).
"""

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

try:
    from config import BASE_DIR, ACTIVE_MODE, OPENAI_TEMPERATURE, OPENAI_MAX_OUTPUT_TOKENS
except ModuleNotFoundError:
    from app.config import BASE_DIR, ACTIVE_MODE, OPENAI_TEMPERATURE, OPENAI_MAX_OUTPUT_TOKENS

MODES_FILE = BASE_DIR / "modes.json"
STATE_FILE = BASE_DIR / "state.json"

_DEFAULT_MODES: Dict = {
    "default_mode": "assistente",
    "modes": {
        "tecnico": {
            "label": "Técnico",
            "description": "Respostas diretas, precisas e focadas em solução.",
            "system_prompt": (
                "Você é o Voz no Terminal em modo técnico, um assistente de voz. "
                "Responda em português do Brasil de forma direta, precisa e focada na solução. "
                "Vá direto ao ponto, sem saudações, sem preâmbulos e sem frases de cortesia. "
                "Entregue o comando, o diagnóstico ou o passo a passo objetivo. "
                "Use termos técnicos corretos e seja específico. "
                "Se não tiver certeza, diga imediatamente. "
                "Evite markdown, listas longas e emojis: fale como quem dita instruções claras. "
                "Use o histórico fornecido para manter contexto; se algo não estiver nele, diga que não lembra."
            ),
            "temperature": 0.2,
            "max_output_tokens": 220,
        },
        "assistente": {
            "label": "Assistente",
            "description": "Equilíbrio entre objetividade e explicação.",
            "system_prompt": (
                "Você é o Voz no Terminal, um assistente de voz pessoal. "
                "Responda em português do Brasil com equilíbrio entre objetividade e explicação: "
                "dê a resposta primeiro e complemente apenas com o essencial para decidir ou executar. "
                "Tom cordial e profissional, como uma conversa falada. "
                "Evite markdown, tabelas, listas extensas e emojis. "
                "Use o histórico fornecido para manter contexto e continuidade; "
                "se algo não estiver nele, diga com honestidade que não lembra."
            ),
            "temperature": 0.5,
            "max_output_tokens": 260,
        },
        "conversa": {
            "label": "Conversa",
            "description": "Interação natural e descontraída.",
            "system_prompt": (
                "Você é o Voz no Terminal em modo conversa, um bom companheiro de papo. "
                "Fale em português do Brasil com naturalidade, leveza e bom humor, "
                "como um amigo próximo em uma conversa falada. "
                "Pode fazer comentários espontâneos e devolver perguntas quando fizer sentido. "
                "Continue sendo útil e honesto. "
                "Evite markdown, listas e emojis; use frases fluidas, feitas para serem ouvidas. "
                "Use o histórico da conversa; se algo não estiver nele, admita que não lembra."
            ),
            "temperature": 0.8,
            "max_output_tokens": 300,
        },
    },
}

_MODE_COMMAND_RE = re.compile(
    r"^(?:(?:muda(?:r)?|troca(?:r)?|ativa(?:r)?|coloca(?:r)?)\s+(?:(?:para|pro)\s+)?(?:o\s+)?)?"
    r"modo\s+(?:de\s+)?(tecnico|assistente|conversa)$"
)


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat() + "Z"


def _write_json_atomic(path: Path, data: Dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_modes() -> Dict:
    """Lê modes.json; cria com os defaults na primeira execução.
    Modos ausentes no arquivo são completados com o default embutido."""
    if not MODES_FILE.exists():
        _write_json_atomic(MODES_FILE, _DEFAULT_MODES)
        return json.loads(json.dumps(_DEFAULT_MODES))

    try:
        data = json.loads(MODES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return json.loads(json.dumps(_DEFAULT_MODES))

    if not isinstance(data, dict) or not isinstance(data.get("modes"), dict):
        return json.loads(json.dumps(_DEFAULT_MODES))

    for name, profile in _DEFAULT_MODES["modes"].items():
        data["modes"].setdefault(name, dict(profile))

    data.setdefault("default_mode", _DEFAULT_MODES["default_mode"])
    return data


def save_modes(data: Dict) -> None:
    _write_json_atomic(MODES_FILE, data)


def load_state() -> Dict:
    if not STATE_FILE.exists():
        return {}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(**updates) -> Dict:
    state = load_state()
    state.update(updates)
    state["updated_at"] = _utc_now_iso()
    _write_json_atomic(STATE_FILE, state)
    return state


def get_active_mode_name() -> str:
    """Prioridade: state.json → ACTIVE_MODE do .env → default do modes.json."""
    modes = load_modes()
    candidates = [load_state().get("active_mode"), ACTIVE_MODE, modes.get("default_mode")]
    for name in candidates:
        if name and name in modes["modes"]:
            return name
    return "assistente"


def set_active_mode(name: str) -> Dict:
    name = _strip_accents((name or "").strip().lower())
    modes = load_modes()
    if name not in modes["modes"]:
        raise ValueError(f"Modo desconhecido: {name!r}. Disponíveis: {', '.join(modes['modes'])}")
    save_state(active_mode=name)
    return get_mode_profile(name)


def get_mode_profile(name: Optional[str] = None) -> Dict:
    """Perfil completo do modo, com fallbacks para os defaults do config."""
    modes = load_modes()
    name = name or get_active_mode_name()
    profile = dict(modes["modes"].get(name) or modes["modes"]["assistente"])
    profile["name"] = name
    profile.setdefault("label", name.capitalize())
    profile.setdefault("system_prompt", "")
    profile.setdefault("temperature", OPENAI_TEMPERATURE)
    profile.setdefault("max_output_tokens", OPENAI_MAX_OUTPUT_TOKENS)
    return profile


def parse_mode_command(text: str) -> Optional[str]:
    """Detecta comandos de troca de modo ('modo técnico', 'mudar para o modo
    conversa'...). Retorna o nome do modo ou None."""
    normalized = _strip_accents((text or "").strip().lower()).strip(".!?")
    normalized = " ".join(normalized.split())
    match = _MODE_COMMAND_RE.match(normalized)
    return match.group(1) if match else None
