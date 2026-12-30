# Voz no Terminal: preparo dos testes
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Configuração comum dos testes.

Os testes cobrem o núcleo NÃO-áudio: memória, modos, decisão de web search,
utilitários de texto e consolidação. Módulos de áudio (audio_capture,
stt_engine, tts_engine, player) exigem hardware e ficam fora do escopo.

Rodar da raiz do projeto:  pytest tests/ -v
"""

import os
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "app"))

# Antes de qualquer import dos módulos do app (config lê o ambiente 1×)
os.environ.setdefault("OPENAI_API_KEY", "test-key")


@pytest.fixture(autouse=True)
def isolated_logs(tmp_path, monkeypatch):
    """Os testes não escrevem na pasta logs/ do projeto."""
    import session_logger

    monkeypatch.setattr(session_logger, "LOGS_DIR", tmp_path / "logs")


@pytest.fixture
def mem(tmp_path, monkeypatch):
    """memory_store isolado em diretório temporário."""
    import memory_store as ms

    monkeypatch.setattr(ms, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(ms, "MEMORY_FILE", tmp_path / "memory.json")
    monkeypatch.setattr(ms, "SUMMARY_FILE", tmp_path / "summary.json")
    monkeypatch.setattr(ms, "FACTS_FILE", tmp_path / "facts.json")
    return ms


@pytest.fixture
def modes(tmp_path, monkeypatch):
    """modes isolado em diretório temporário."""
    import modes as md

    monkeypatch.setattr(md, "MODES_FILE", tmp_path / "modes.json")
    monkeypatch.setattr(md, "STATE_FILE", tmp_path / "state.json")
    return md
