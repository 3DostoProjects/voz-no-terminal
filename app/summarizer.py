# Voz no Terminal: resumo e fatos em segundo plano
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Consolidação de memória em background.

Duas responsabilidades, ambas executadas em threads daemon para nunca
bloquear o loop de voz:

1. Resumo rolante — quando turnos antigos são descartados do memory.json,
   eles são condensados no resumo persistente (memory/summary.json).
2. Extração de fatos — a cada N turnos, extrai fatos estáveis sobre o
   usuário/projetos das interações recentes (memory/facts.json).

Falhas aqui são registradas no log e silenciosas para o usuário.
"""

import json
import threading
from typing import Dict, List

try:
    from config import (
        OPENAI_MODEL,
        MEMORY_SUMMARY_MODEL,
        MEMORY_MAX_FACTS,
        MEMORY_SUMMARY_ENABLED,
        MEMORY_FACTS_ENABLED,
    )
    from llm_openai import get_client, reasoning_kwargs
    from memory_store import load_facts, load_summary, save_facts, save_summary
    from session_logger import log_event
except ModuleNotFoundError:
    from app.config import (
        OPENAI_MODEL,
        MEMORY_SUMMARY_MODEL,
        MEMORY_MAX_FACTS,
        MEMORY_SUMMARY_ENABLED,
        MEMORY_FACTS_ENABLED,
    )
    from app.llm_openai import get_client, reasoning_kwargs
    from app.memory_store import load_facts, load_summary, save_facts, save_summary
    from app.session_logger import log_event

_SUMMARY_INSTRUCTIONS = (
    "Você mantém o resumo de longo prazo das conversas entre o usuário "
    "e seu assistente de voz. Receberá o resumo atual e turnos antigos que estão "
    "sendo arquivados. Produza o NOVO resumo consolidado em português do Brasil: "
    "um texto corrido de no máximo 150 palavras, preservando decisões, projetos, "
    "pendências e preferências relevantes. Descarte small talk. "
    "Responda APENAS com o texto do resumo, sem títulos nem comentários."
)

_FACTS_INSTRUCTIONS = (
    "Você mantém a lista de fatos estáveis sobre o usuário e seus projetos, "
    "usada como memória de longo prazo de um assistente de voz. "
    "Receberá a lista atual de fatos e as interações recentes. "
    "Devolva a lista ATUALIZADA: mantenha fatos ainda válidos, corrija os que mudaram, "
    "acrescente fatos novos DURADOUROS (preferências, equipamentos, projetos, pessoas, decisões). "
    "NÃO inclua eventos passageiros, perguntas pontuais nem small talk. "
    f"Máximo de {MEMORY_MAX_FACTS} fatos, cada um com uma frase curta e autocontida. "
    'Responda APENAS com JSON válido no formato: {"facts": ["fato 1", "fato 2"]}'
)


def _summary_model() -> str:
    return MEMORY_SUMMARY_MODEL or OPENAI_MODEL


def _format_turns(turns: List[Dict]) -> str:
    lines = []
    for t in turns:
        lines.append(f"Usuário: {t.get('user', '').strip()}")
        lines.append(f"Assistente: {t.get('assistant', '').strip()}")
    return "\n".join(lines)


def _call_llm(instructions: str, input_text: str, max_tokens: int) -> str:
    client = get_client()
    response = client.responses.create(
        model=_summary_model(),
        instructions=instructions,
        input=input_text,
        max_output_tokens=max_tokens,
        **reasoning_kwargs(_summary_model()),
    )
    return (getattr(response, "output_text", None) or "").strip()


def _update_summary_sync(dropped_turns: List[Dict]) -> None:
    current = load_summary()
    input_text = (
        f"RESUMO ATUAL:\n{current or '(vazio)'}\n\n"
        f"TURNOS SENDO ARQUIVADOS:\n{_format_turns(dropped_turns)}"
    )
    new_summary = _call_llm(_SUMMARY_INSTRUCTIONS, input_text, max_tokens=400)
    if new_summary:
        save_summary(new_summary)
        log_event("summary_updated", dropped_turns=len(dropped_turns), chars=len(new_summary))


def _extract_facts_sync(recent_turns: List[Dict]) -> None:
    current = [f["text"] for f in load_facts()]
    input_text = (
        f"FATOS ATUAIS:\n{json.dumps(current, ensure_ascii=False)}\n\n"
        f"INTERAÇÕES RECENTES:\n{_format_turns(recent_turns)}"
    )
    raw = _call_llm(_FACTS_INSTRUCTIONS, input_text, max_tokens=600)

    # Parse robusto: aceita JSON puro ou JSON dentro de texto
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"Resposta sem JSON: {raw[:120]!r}")
    parsed = json.loads(raw[start : end + 1])
    new_texts = [str(t).strip() for t in parsed.get("facts", []) if str(t).strip()]

    if not new_texts:
        return

    old_by_text = {f["text"]: f for f in load_facts()}
    merged = []
    for text in new_texts[:MEMORY_MAX_FACTS]:
        existing = old_by_text.get(text)
        merged.append(existing or {"text": text, "source": "auto", "created_at": None})

    from memory_store import _utc_now_iso  # import tardio p/ evitar ciclo em testes

    for f in merged:
        if not f.get("created_at"):
            f["created_at"] = _utc_now_iso()

    save_facts(merged)
    log_event("facts_updated", total=len(merged))


def _run_safe(fn, *args) -> None:
    try:
        fn(*args)
    except Exception as e:
        log_event("memory_consolidation_error", error=str(e), step=fn.__name__)


def update_summary_async(dropped_turns: List[Dict]) -> None:
    """Consolida turnos descartados no resumo rolante (thread daemon)."""
    if not MEMORY_SUMMARY_ENABLED or not dropped_turns:
        return
    threading.Thread(
        target=_run_safe, args=(_update_summary_sync, dropped_turns), daemon=True
    ).start()


def extract_facts_async(recent_turns: List[Dict]) -> None:
    """Atualiza os fatos estáveis a partir das interações recentes (thread daemon)."""
    if not MEMORY_FACTS_ENABLED or not recent_turns:
        return
    threading.Thread(
        target=_run_safe, args=(_extract_facts_sync, recent_turns), daemon=True
    ).start()
