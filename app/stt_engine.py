# Voz no Terminal: transcrição local com Faster-Whisper
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
from faster_whisper import WhisperModel
from config import STT_MODEL_SIZE, STT_COMPUTE_TYPE, STT_LANGUAGE

_model = None

INITIAL_PROMPT = (
    "Transcricao em portugues do Brasil com termos tecnicos de programacao, "
    "eletronica embarcada e automacao. "
    "Palavras e nomes esperados incluem: "
    "Python, C, firmware, microcontrolador, "
    "ESP8266, ESP32, GPIO, UART, I2C, SPI, MQTT, Mosquitto, Docker, "
    "Portainer, FastAPI, Home Assistant, ESPHome, Linux Mint, Orange Pi, VPS, "
    "OpenAI, ChatGPT, Whisper, Piper. "
    "Comandos comuns: pesquise na web, busque na internet, ultimas noticias, "
    "modo tecnico, modo assistente, modo conversa, ativar busca web, "
    "desativar busca web, recalibrar, lembre-se que, o que voce lembra."
)

def get_model():
    global _model
    if _model is None:
        _model = WhisperModel(
            STT_MODEL_SIZE,
            device="cpu",
            compute_type=STT_COMPUTE_TYPE,
        )
    return _model

def transcribe_wav(wav_path: str) -> str:
    model = get_model()

    segments, info = model.transcribe(
        wav_path,
        language=STT_LANGUAGE,
        vad_filter=False,
        beam_size=3,
        initial_prompt=INITIAL_PROMPT,
    )

    parts = []
    for seg in segments:
        text = (seg.text or "").strip()
        if text:
            parts.append(text)

    final_text = " ".join(parts).strip()
    return final_text
