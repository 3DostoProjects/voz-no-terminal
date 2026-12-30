# Voz no Terminal: conversa com a OpenAI e busca na web
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import re
import unicodedata

from openai import OpenAI

try:
    from config import (
        OPENAI_API_KEY,
        OPENAI_MODEL,
        OPENAI_MAX_OUTPUT_TOKENS,
        OPENAI_TEMPERATURE,
        OPENAI_REASONING_EFFORT,
        OPENAI_ENABLE_WEB_SEARCH,
        OPENAI_WEB_SEARCH_MODE,
        OPENAI_WEB_SEARCH_MAX_OUTPUT_TOKENS,
        OPENAI_WEB_SEARCH_TOOL_CHOICE,
        ASSISTANT_SYSTEM_PROMPT,
        ASSISTANT_WEB_PROMPT,
    )
except ModuleNotFoundError:
    from app.config import (
        OPENAI_API_KEY,
        OPENAI_MODEL,
        OPENAI_MAX_OUTPUT_TOKENS,
        OPENAI_TEMPERATURE,
        OPENAI_REASONING_EFFORT,
        OPENAI_ENABLE_WEB_SEARCH,
        OPENAI_WEB_SEARCH_MODE,
        OPENAI_WEB_SEARCH_MAX_OUTPUT_TOKENS,
        OPENAI_WEB_SEARCH_TOOL_CHOICE,
        ASSISTANT_SYSTEM_PROMPT,
        ASSISTANT_WEB_PROMPT,
    )

_DEFAULT_SYSTEM_INSTRUCTIONS = (
    "Voce e um assistente de voz tecnico, com tom descontraido e educado. "
    "Responda em portugues do Brasil, de maneira curta, clara, objetiva e util. "
    "Priorize fluidez e naturalidade, como se estivesse falando em voz alta. "
    "Evite markdown, tabelas, listas extensas, emojis e respostas longas ou prolixas. "
    "Use o historico da conversa fornecido para manter contexto e continuidade. "
    "Se algo nao estiver no historico, diga com honestidade que nao lembra — nao invente."
)

# A instrução agora descreve o mesmo critério dos gatilhos do modo
# smart (informação atual/recente OU pedido explícito), em vez de contradizê-los.
_DEFAULT_WEB_SYSTEM_INSTRUCTIONS = (
    "Use a busca web quando a pergunta exigir informacao atual ou recente "
    "(noticias, precos, cotacoes, clima, lancamentos, fatos posteriores ao seu conhecimento) "
    "ou quando o usuario pedir explicitamente para buscar na internet. "
    "Nao use a web para perguntas conceituais, definicoes ou conhecimento estavel. "
    "Nunca invente informacoes atuais nao verificadas. "
    "Prefira respostas curtas, claras e diretas, com no maximo 5 frases objetivas. "
    "IMPORTANTE: sua resposta sera falada em voz alta. NUNCA inclua URLs, links ou "
    "enderecos de sites no texto. Se precisar citar a fonte, mencione apenas o nome "
    "do veiculo uma unica vez (ex.: 'segundo o G1'), sem endereco."
)

# Usa prompt do .env se definido; senão cai no padrão embutido
SYSTEM_INSTRUCTIONS = ASSISTANT_SYSTEM_PROMPT or _DEFAULT_SYSTEM_INSTRUCTIONS
WEB_SYSTEM_INSTRUCTIONS = ASSISTANT_WEB_PROMPT or _DEFAULT_WEB_SYSTEM_INSTRUCTIONS

# Só padrões com pouco falso positivo. O modo "auto" deixa a decisão com o modelo.
EXPLICIT_WEB_PATTERNS = [
    r"\bpesquise\b",
    r"\bprocure na internet\b",
    r"\bprocure online\b",
    r"\bveja na internet\b",
    r"\bbusque na (web|internet)\b",
    r"\bpesquise na (web|internet)\b",
    r"\bna internet\b",
    r"\bna web\b",
]

RECENCY_PATTERNS = [
    r"\bhoje\b",
    r"\bagora\b",
    r"\batualmente\b",
    r"\bmais recente\b",
    r"\brecente\b",
    r"\bultim[ao]s?\b",
    r"\bnoticias\b",
    r"\blancamento\b",
    r"\blancou\b",
    r"\bpreco\b",
    r"\bcotacao\b",
    r"\bvalor atual\b",
    r"\bversao atual\b",
    r"\bmodelo atual\b",
    r"\bprevisao do tempo\b",
]

TEMPORAL_ENTITY_PATTERNS = [
    r"\bapple\b",
    r"\bopenai\b",
    r"\bmicrosoft\b",
    r"\bgoogle\b",
    r"\bnvidia\b",
    r"\bintel\b",
    r"\bamd\b",
    r"\btesla\b",
    r"\bpresidente\b",
    r"\bceo\b",
]

try:
    from modes import load_state
except ModuleNotFoundError:
    from app.modes import load_state

_client = None


def web_search_enabled():
    """Estado efetivo da busca web. O toggle de runtime (state.json, via painel
    ou comando de voz) tem prioridade sobre o .env — hot-reload, sem restart.
    Retorna (enabled: bool, source: 'runtime' | 'env')."""
    override = load_state().get("web_search_enabled")
    if override is not None:
        return bool(override), "runtime"
    return OPENAI_ENABLE_WEB_SEARCH, "env"


def current_web_mode() -> str:
    """Modo efetivo. Se o usuário LIGOU em runtime mas o .env está 'off',
    cai para 'smart' (senão o toggle não teria efeito)."""
    enabled, source = web_search_enabled()
    if source == "runtime" and enabled and OPENAI_WEB_SEARCH_MODE == "off":
        return "smart"
    return OPENAI_WEB_SEARCH_MODE


def get_client():
    global _client
    if _client is None:
        if not OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY nao configurada no arquivo .env")
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


def _normalize_text(text: str) -> str:
    """Minúsculas + espaços colapsados + SEM acentos — os padrões de busca são
    escritos sem acento, então 'últimas notícias' precisa virar 'ultimas
    noticias' antes do match (bug: a heurística nunca casava com voz acentuada)."""
    text = " ".join((text or "").strip().lower().split())
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def _matches_any(text: str, patterns) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _should_use_web_search(user_text: str):
    enabled, source = web_search_enabled()
    if not enabled:
        return False, "disabled_runtime" if source == "runtime" else "disabled"

    mode = current_web_mode()
    normalized = _normalize_text(user_text)

    if mode == "always":
        return True, "always"

    if mode == "off":
        return False, "off"

    # Modo "auto": a ferramenta é sempre anexada com tool_choice=auto
    # e o PRÓPRIO MODELO decide se busca — sem heurística de regex.
    if mode == "auto":
        return True, "model_decides"

    if _matches_any(normalized, EXPLICIT_WEB_PATTERNS):
        return True, "explicit_user_request"

    if _matches_any(normalized, RECENCY_PATTERNS):
        return True, "recent_or_current_info"

    if _matches_any(normalized, TEMPORAL_ENTITY_PATTERNS) and (
        "atual" in normalized or
        "recente" in normalized or
        "hoje" in normalized or
        "agora" in normalized or
        "ultim" in normalized
    ):
        return True, "temporal_entity"

    return False, "local_knowledge_enough"


def _is_reasoning_model(model: str) -> bool:
    """Modelos de raciocínio: série o e GPT-5 em diante."""
    return bool(re.match(r"(o\d|gpt-([5-9]|\d\d))", (model or "").lower()))


def _model_supports_temperature(model: str) -> bool:
    """Modelos de raciocínio podem recusar 'temperature', então ela não vai."""
    return not _is_reasoning_model(model)


def reasoning_kwargs(model: str) -> dict:
    """Esforço de raciocínio (OPENAI_REASONING_EFFORT). Os tokens de raciocínio
    contam em max_output_tokens: com respostas curtas, o esforço alto pode
    gastar o limite antes de sair qualquer texto."""
    if _is_reasoning_model(model) and OPENAI_REASONING_EFFORT:
        return {"reasoning": {"effort": OPENAI_REASONING_EFFORT}}
    return {}


def _build_input(user_text: str, memory_messages=None):
    """Monta o input da API Responses: histórico como mensagens estruturadas + pergunta atual. Sem memória, mantém string simples."""
    if not memory_messages:
        return user_text

    return list(memory_messages) + [{"role": "user", "content": user_text}]


def _build_request_kwargs(user_text: str, use_web: bool, memory_messages=None,
                          profile=None, context_block=None):
    """Monta a requisição. `profile` é o modo de interação ativo:
    define system_prompt, temperature e max_output_tokens. `context_block`
    é a memória de médio/longo prazo — fatos + resumo."""
    profile = profile or {}

    instructions = (profile.get("system_prompt") or "").strip() or SYSTEM_INSTRUCTIONS
    temperature = profile.get("temperature", OPENAI_TEMPERATURE)
    max_tokens = int(profile.get("max_output_tokens", OPENAI_MAX_OUTPUT_TOKENS))

    if use_web:
        instructions = instructions + " " + WEB_SYSTEM_INSTRUCTIONS
        max_tokens = max(max_tokens, OPENAI_WEB_SEARCH_MAX_OUTPUT_TOKENS)

    if context_block:
        instructions = instructions + "\n\n" + context_block

    request_kwargs = {
        "model": OPENAI_MODEL,
        "instructions": instructions,
        "input": _build_input(user_text, memory_messages),
        "max_output_tokens": max_tokens,
    }

    if _model_supports_temperature(OPENAI_MODEL):
        request_kwargs["temperature"] = float(temperature)
    request_kwargs.update(reasoning_kwargs(OPENAI_MODEL))

    if use_web:
        request_kwargs["tools"] = [
            {
                "type": "web_search",
                "search_context_size": "low",
            }
        ]
        # No modo "auto" quem decide é o modelo — tool_choice forçado a auto
        if current_web_mode() == "auto":
            request_kwargs["tool_choice"] = "auto"
        else:
            request_kwargs["tool_choice"] = OPENAI_WEB_SEARCH_TOOL_CHOICE

    return request_kwargs


def _extract_text_from_response(response):
    text = (getattr(response, "output_text", None) or "").strip()
    if text:
        return text

    output_items = getattr(response, "output", None) or []
    parts = []

    for item in output_items:
        item_type = getattr(item, "type", None)

        if item_type == "message":
            content_list = getattr(item, "content", None) or []
            for content in content_list:
                content_type = getattr(content, "type", None)
                if content_type in ("output_text", "text"):
                    value = getattr(content, "text", None)
                    if value:
                        parts.append(str(value).strip())

    return "\n".join(p for p in parts if p).strip()


def ask_llm(user_text: str, memory_messages=None, profile=None, context_block=None) -> str:
    user_text = (user_text or "").strip()
    if not user_text:
        return "Nao recebi nenhum texto para processar."

    client = get_client()
    use_web, reason = _should_use_web_search(user_text)

    response = client.responses.create(
        **_build_request_kwargs(user_text, use_web, memory_messages, profile, context_block)
    )
    text = _extract_text_from_response(response)

    if text:
        return text

    status = getattr(response, "status", None)
    incomplete = getattr(response, "incomplete_details", None)

    raise RuntimeError(
        f"Resposta vazia da OpenAI. status={status}, incomplete_details={incomplete}, "
        f"use_web={use_web}, reason={reason}"
    )


def stream_llm_text(user_text: str, memory_messages=None, profile=None, context_block=None):
    user_text = (user_text or "").strip()
    if not user_text:
        return

    client = get_client()
    use_web, reason = _should_use_web_search(user_text)

    kwargs = _build_request_kwargs(user_text, use_web, memory_messages, profile, context_block)

    with client.responses.stream(**kwargs) as stream:
        for event in stream:
            event_type = getattr(event, "type", "")

            if event_type == "response.output_text.delta":
                delta = getattr(event, "delta", "")
                if delta:
                    yield str(delta)

            elif event_type == "response.completed":
                break

        final_response = stream.get_final_response()

    final_text = _extract_text_from_response(final_response)

    if not final_text:
        status = getattr(final_response, "status", None)
        incomplete = getattr(final_response, "incomplete_details", None)
        raise RuntimeError(
            f"Streaming sem texto final. status={status}, incomplete_details={incomplete}, "
            f"use_web={use_web}, reason={reason}"
        )
