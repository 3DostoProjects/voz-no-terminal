# Voz no Terminal: textos para fala e transcrição
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import re

# Fim de frase = pontuação seguida de espaço (obrigatório). Isso impede cortar
# no meio de URLs/domínios ("agenciabrasil.ebc.com.br") e números ("3.12"),
# que era o que mandava fragmentos de link para o TTS. O texto sem pontuação
# final fica no remainder e é falado no flush do fim do streaming.
SENTENCE_END_RE = re.compile(r'([.!?]+["\')\]]*\s+)')

# Correções de palavras que o STT costuma errar. Ajuste para o seu vocabulário.
TECH_TERM_REPLACEMENTS = [
    (r"\bHome assistent\b", "Home Assistant"),
    (r"\bHome assistant\b", "Home Assistant"),
    (r"\bESP home\b", "ESPHome"),
    (r"\bEsp home\b", "ESPHome"),
    (r"\bMosquito\b", "Mosquitto"),
    (r"\bFast API\b", "FastAPI"),
]

def clean_text_for_speech(text: str) -> str:
    """Prepara texto para o TTS. Este filtro afeta APENAS a fala — o texto
    completo (com links e fontes) continua sendo exibido no terminal."""
    text = (text or "").strip()

    if not text:
        return ""

    # Markdown → texto puro
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", text)

    # URLs, domínios e citações de fonte NÃO são falados (experiência de voz)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\bwww\.\S+", " ", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|gov|edu|io|ai|co|uk|br)(?:\.[a-z]{2})?\b(?:/\S*)?",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\(\s*(?:fontes?|source)\s*:?[^)]*\)", " ", text, flags=re.IGNORECASE)

    # Limpeza de sobras: parênteses/colchetes vazios e pontuação órfã
    text = re.sub(r"\(\s*\)|\[\s*\]", " ", text)
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()

def normalize_transcribed_text(text: str) -> str:
    text = (text or "").strip()

    if not text:
        return ""

    for pattern, replacement in TECH_TERM_REPLACEMENTS:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_ready_sentences(buffer_text: str):
    """Separa as frases completas ([.!?]) do resto do buffer de streaming.
    Retorna (lista_de_frases_prontas, resto_incompleto)."""
    ready = []
    start = 0

    for match in SENTENCE_END_RE.finditer(buffer_text):
        end = match.end()
        sentence = buffer_text[start:end].strip()
        if sentence:
            ready.append(sentence)
        start = end

    # NÃO usar .strip() aqui: o buffer pode terminar no meio de uma frase e o
    # espaço final é significativo — remover engolia espaços entre deltas do
    # streaming ("nível" + " em" virava "nívelem" na fala).
    remainder = buffer_text[start:]
    return ready, remainder
