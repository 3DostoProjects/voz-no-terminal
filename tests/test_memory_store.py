# Voz no Terminal: testes da memória
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
def test_append_and_limits(mem):
    mem.clear_memory()
    for i in range(mem.MEMORY_MAX_ITEMS + 5):
        mem.append_turn(f"pergunta {i}", f"resposta {i}")

    data = mem.load_memory()
    assert len(data["turns"]) == mem.MEMORY_MAX_ITEMS
    assert data["turns"][-1]["user"] == f"pergunta {mem.MEMORY_MAX_ITEMS + 4}"


def test_append_turn_returns_dropped(mem):
    mem.clear_memory()
    dropped_total = []
    for i in range(mem.MEMORY_MAX_ITEMS + 3):
        dropped_total += mem.append_turn(f"p{i}", f"r{i}")

    assert len(dropped_total) == 3
    assert dropped_total[0]["user"] == "p0"


def test_build_memory_messages_structure(mem):
    mem.clear_memory()
    mem.append_turn("oi", "olá Ana")
    msgs = mem.build_memory_messages(limit=5)
    assert msgs == [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": "olá Ana"},
    ]


def test_facts_add_dedupe_remove(mem):
    mem.save_facts([])
    assert mem.add_fact("O servidor é um mini PC") is True
    assert mem.add_fact("o servidor é um mini pc.") is False  # dedupe normalizado

    removed = mem.remove_facts("mini pc")
    assert removed == ["O servidor é um mini PC"]
    assert mem.load_facts() == []


def test_summary_roundtrip(mem):
    mem.save_summary("  Resumo de teste.  ")
    assert mem.load_summary() == "Resumo de teste."


def test_build_context_block(mem):
    mem.save_facts([])
    mem.save_summary("")
    assert mem.build_context_block() == ""

    mem.add_fact("Ana usa MacBook Air M4")
    mem.save_summary("Conversas sobre o assistente.")
    block = mem.build_context_block()
    assert "FATOS CONHECIDOS" in block
    assert "MacBook Air M4" in block
    assert "RESUMO DE CONVERSAS ANTERIORES" in block


def test_corrupted_file_recovers(mem):
    mem.MEMORY_DIR.mkdir(exist_ok=True)
    mem.MEMORY_FILE.write_text("{{{ nada válido", encoding="utf-8")
    data = mem.load_memory()
    assert data["turns"] == []
