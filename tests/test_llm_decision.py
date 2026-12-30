# Voz no Terminal: testes da busca na web e das requisições
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import pytest

import llm_openai as llm


@pytest.fixture(autouse=True)
def no_runtime_override(monkeypatch):
    """Isola os testes do state.json real (toggle de runtime)."""
    monkeypatch.setattr(llm, "load_state", lambda: {})


@pytest.fixture
def web_smart(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", True)
    monkeypatch.setattr(llm, "OPENAI_WEB_SEARCH_MODE", "smart")


def test_web_disabled(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", False)
    assert llm._should_use_web_search("ultimas noticias de hoje") == (False, "disabled")


def test_web_auto_mode_delegates_to_model(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", True)
    monkeypatch.setattr(llm, "OPENAI_WEB_SEARCH_MODE", "auto")
    use, reason = llm._should_use_web_search("qualquer pergunta")
    assert use is True and reason == "model_decides"

    kwargs = llm._build_request_kwargs("qualquer pergunta", use_web=True)
    assert kwargs["tool_choice"] == "auto"
    assert kwargs["tools"][0]["type"] == "web_search"


def test_runtime_toggle_overrides_env(monkeypatch):
    # .env totalmente desligado, mas toggle de runtime LIGADO → busca funciona (fallback smart)
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", False)
    monkeypatch.setattr(llm, "OPENAI_WEB_SEARCH_MODE", "off")
    monkeypatch.setattr(llm, "load_state", lambda: {"web_search_enabled": True})

    assert llm.web_search_enabled() == (True, "runtime")
    assert llm.current_web_mode() == "smart"
    use, _ = llm._should_use_web_search("ultimas noticias")
    assert use is True


def test_runtime_toggle_disables_env_enabled(monkeypatch):
    # .env ligado, toggle de runtime DESLIGADO → busca bloqueada
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", True)
    monkeypatch.setattr(llm, "OPENAI_WEB_SEARCH_MODE", "smart")
    monkeypatch.setattr(llm, "load_state", lambda: {"web_search_enabled": False})

    assert llm._should_use_web_search("ultimas noticias") == (False, "disabled_runtime")


def test_no_override_follows_env(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_ENABLE_WEB_SEARCH", True)
    monkeypatch.setattr(llm, "OPENAI_WEB_SEARCH_MODE", "smart")
    assert llm.web_search_enabled() == (True, "env")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("o que é um chip esp32?", False),
        ("meu mac tem chip m4", False),
        ("como funciona um curso online?", False),
        ("qual o preco do bitcoin?", True),
        ("busque na internet sobre isso", True),
        ("ultimas noticias", True),
        ("previsao do tempo para amanha", True),
        # acentos reais de voz/teclado — a normalização remove antes do match
        ("últimas notícias da guerra do Irã", True),
        ("qual o preço do dólar hoje?", True),
        ("Fiscise na web as últimas notícias", True),  # STT errou o verbo; "na web" basta
        ("pesquise na web sobre o assunto", True),
    ],
)
def test_web_smart_heuristics(web_smart, text, expected):
    use, _ = llm._should_use_web_search(text)
    assert use is expected


def test_request_kwargs_uses_profile(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_MODEL", "gpt-4.1-mini")
    profile = {
        "name": "tecnico",
        "system_prompt": "Seja direto.",
        "temperature": 0.2,
        "max_output_tokens": 150,
    }
    kwargs = llm._build_request_kwargs("oi", use_web=False, profile=profile)
    assert kwargs["instructions"] == "Seja direto."
    assert kwargs["temperature"] == 0.2
    assert kwargs["max_output_tokens"] == 150


def test_request_kwargs_context_block_and_memory():
    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    kwargs = llm._build_request_kwargs(
        "pergunta", use_web=False, memory_messages=msgs, context_block="FATOS: x"
    )
    assert kwargs["instructions"].endswith("FATOS: x")
    assert kwargs["input"][-1] == {"role": "user", "content": "pergunta"}
    assert len(kwargs["input"]) == 3


def test_temperature_omitted_for_reasoning_models(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_MODEL", "gpt-6-luna")
    kwargs = llm._build_request_kwargs("oi", use_web=False)
    assert "temperature" not in kwargs
    assert kwargs["reasoning"] == {"effort": "none"}

    monkeypatch.setattr(llm, "OPENAI_MODEL", "gpt-4.1-mini")
    kwargs = llm._build_request_kwargs("oi", use_web=False)
    assert "temperature" in kwargs
    assert "reasoning" not in kwargs


def test_reasoning_effort_empty_is_not_sent(monkeypatch):
    monkeypatch.setattr(llm, "OPENAI_REASONING_EFFORT", "")
    assert llm.reasoning_kwargs("gpt-6-luna") == {}
