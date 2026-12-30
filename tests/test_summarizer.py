# Voz no Terminal: testes do resumo e dos fatos
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import summarizer


def test_extract_facts_parses_json_inside_text(mem, monkeypatch):
    # redireciona persistência do summarizer para o memory_store isolado
    monkeypatch.setattr(summarizer, "load_facts", mem.load_facts)
    monkeypatch.setattr(summarizer, "save_facts", mem.save_facts)
    monkeypatch.setattr(
        summarizer,
        "_call_llm",
        lambda *a, **k: 'Claro! Aqui está: {"facts": ["Ana tem um mini PC", "Usa Piper TTS"]} fim.',
    )

    summarizer._extract_facts_sync([{"user": "oi", "assistant": "olá"}])

    texts = [f["text"] for f in mem.load_facts()]
    assert texts == ["Ana tem um mini PC", "Usa Piper TTS"]
    assert all(f["created_at"] for f in mem.load_facts())


def test_update_summary_merges(mem, monkeypatch):
    monkeypatch.setattr(summarizer, "load_summary", mem.load_summary)
    monkeypatch.setattr(summarizer, "save_summary", mem.save_summary)

    captured = {}

    def fake_llm(instructions, input_text, max_tokens):
        captured["input"] = input_text
        return "Novo resumo consolidado."

    monkeypatch.setattr(summarizer, "_call_llm", fake_llm)
    mem.save_summary("Resumo antigo.")

    summarizer._update_summary_sync([{"user": "p1", "assistant": "r1"}])

    assert mem.load_summary() == "Novo resumo consolidado."
    assert "Resumo antigo." in captured["input"]
    assert "p1" in captured["input"]


def test_extract_facts_bad_response_raises(monkeypatch):
    monkeypatch.setattr(summarizer, "_call_llm", lambda *a, **k: "sem json nenhum")
    try:
        summarizer._extract_facts_sync([{"user": "a", "assistant": "b"}])
        assert False, "deveria ter levantado ValueError"
    except ValueError:
        pass
