# Voz no Terminal: configuração (lê o .env)
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import os
from pathlib import Path

from dotenv import load_dotenv

# Raiz do projeto (pai da pasta app/) — independe do cwd
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _resolve_path(value: str, default_relative: str) -> str:
    """Resolve um path do .env: expande ~, e paths relativos são
    resolvidos contra a raiz do projeto (não contra o cwd)."""
    raw = (value or "").strip() or default_relative
    p = Path(os.path.expanduser(raw))
    if not p.is_absolute():
        p = BASE_DIR / p
    return str(p)

# =============================================================================
# OpenAI / LLM
# =============================================================================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
OPENAI_MAX_OUTPUT_TOKENS = int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "220"))
OPENAI_TEMPERATURE = float(os.getenv("OPENAI_TEMPERATURE", "0.6"))
# none | low | medium | high | vazio (não envia). Só vale para modelos de raciocínio.
OPENAI_REASONING_EFFORT = os.getenv("OPENAI_REASONING_EFFORT", "none").strip().lower()

# Web Search
OPENAI_ENABLE_WEB_SEARCH = os.getenv("OPENAI_ENABLE_WEB_SEARCH", "1").strip().lower() in {"1", "true", "yes", "on"}
OPENAI_WEB_SEARCH_MODE = os.getenv("OPENAI_WEB_SEARCH_MODE", "smart").strip().lower()
OPENAI_WEB_SEARCH_MAX_OUTPUT_TOKENS = int(os.getenv("OPENAI_WEB_SEARCH_MAX_OUTPUT_TOKENS", "280"))
OPENAI_WEB_SEARCH_TOOL_CHOICE = os.getenv("OPENAI_WEB_SEARCH_TOOL_CHOICE", "auto").strip().lower()

# Prompts configuráveis (deixe vazio no .env para usar o padrão embutido)
ASSISTANT_SYSTEM_PROMPT = os.getenv("ASSISTANT_SYSTEM_PROMPT", "").strip()
ASSISTANT_WEB_PROMPT = os.getenv("ASSISTANT_WEB_PROMPT", "").strip()

# =============================================================================
# STT (Faster-Whisper)
# =============================================================================
STT_MODEL_SIZE = os.getenv("STT_MODEL_SIZE", "base")
STT_COMPUTE_TYPE = os.getenv("STT_COMPUTE_TYPE", "int8")
STT_LANGUAGE = os.getenv("STT_LANGUAGE", "pt")

# =============================================================================
# Áudio e VAD
# =============================================================================
AUDIO_DEVICE = os.getenv("AUDIO_DEVICE", "")  # índice numérico do dispositivo (ex: "0") ou vazio para padrão do sistema
AUDIO_SAMPLE_RATE = int(os.getenv("AUDIO_SAMPLE_RATE", "16000"))
AUDIO_CHANNELS = int(os.getenv("AUDIO_CHANNELS", "1"))
AUDIO_FRAME_MS = int(os.getenv("AUDIO_FRAME_MS", "30"))

VAD_MODE = int(os.getenv("VAD_MODE", "2"))
START_SPEECH_FRAMES = int(os.getenv("START_SPEECH_FRAMES", "5"))
END_SILENCE_FRAMES = int(os.getenv("END_SILENCE_FRAMES", "40"))
MIN_AUDIO_FRAMES = int(os.getenv("MIN_AUDIO_FRAMES", "20"))
PRE_ROLL_FRAMES = int(os.getenv("PRE_ROLL_FRAMES", "12"))

CALIBRATION_SECONDS = float(os.getenv("CALIBRATION_SECONDS", "1.5"))
RMS_MULTIPLIER = float(os.getenv("RMS_MULTIPLIER", "1.8"))
RMS_FLOOR = int(os.getenv("RMS_FLOOR", "120"))

MAX_WAIT_START_SEC = float(os.getenv("MAX_WAIT_START_SEC", "12"))
MAX_RECORD_SEC = float(os.getenv("MAX_RECORD_SEC", "20"))
DEBUG_AUDIO = os.getenv("DEBUG_AUDIO", "1").strip().lower() in {"1", "true", "yes", "on"}

# =============================================================================
# TTS (Piper)
# =============================================================================
PIPER_MODEL_PATH = _resolve_path(os.getenv("PIPER_MODEL_PATH", ""), "models/pt_BR-faber-medium.onnx")
PIPER_CONFIG_PATH = _resolve_path(os.getenv("PIPER_CONFIG_PATH", ""), "models/pt_BR-faber-medium.onnx.json")

# =============================================================================
# Memória
# =============================================================================
# MEMORY_MAX_ITEMS = quantos pares persistem no arquivo (histórico)
# MAX_MEMORY_TURNS = quantos pares recentes vão ao LLM como contexto
MEMORY_MAX_ITEMS = int(os.getenv("MEMORY_MAX_ITEMS", "40"))
MEMORY_FILE = _resolve_path(os.getenv("MEMORY_FILE", ""), "memory/memory.json")
MAX_MEMORY_TURNS = int(os.getenv("MAX_MEMORY_TURNS", "20"))

# Memória em camadas
MEMORY_SUMMARY_ENABLED = os.getenv("MEMORY_SUMMARY_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}
MEMORY_FACTS_ENABLED = os.getenv("MEMORY_FACTS_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}
MEMORY_FACTS_EVERY_TURNS = int(os.getenv("MEMORY_FACTS_EVERY_TURNS", "10"))
MEMORY_MAX_FACTS = int(os.getenv("MEMORY_MAX_FACTS", "30"))
MEMORY_SUMMARY_MODEL = os.getenv("MEMORY_SUMMARY_MODEL", "").strip()  # vazio = usa OPENAI_MODEL

# =============================================================================
# Modos de interação
# =============================================================================
# Default inicial caso não exista state.json (tecnico | assistente | conversa)
ACTIVE_MODE = os.getenv("ACTIVE_MODE", "assistente").strip().lower()
