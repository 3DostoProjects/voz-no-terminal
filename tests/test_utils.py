# Voz no Terminal: testes dos textos
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
from utils import clean_text_for_speech, extract_ready_sentences, normalize_transcribed_text


def test_extract_ready_sentences_basic():
    ready, rest = extract_ready_sentences("Primeira frase. Segunda frase! E a terceira ainda vem")
    assert ready == ["Primeira frase.", "Segunda frase!"]
    assert rest == "E a terceira ainda vem"


def test_extract_ready_sentences_empty_and_incomplete():
    assert extract_ready_sentences("") == ([], "")
    assert extract_ready_sentences("sem pontuação final") == ([], "sem pontuação final")


def test_extract_ready_sentences_with_quotes():
    ready, rest = extract_ready_sentences('Ele disse "pronto!" e saiu. Fim')
    assert ready[-1].endswith("saiu.")
    assert rest == "Fim"


def test_extract_does_not_split_inside_urls():
    text = (
        "O dólar caiu ([agenciabrasil.ebc.com.br](https://agenciabrasil.ebc.com.br/"
        "economia/noticia/2026-07/dolar-cai-122?utm_source=openai)). O real subiu."
    )
    ready, rest = extract_ready_sentences(text)
    # a citação inteira fica numa frase só — nada de fragmentos de URL no TTS
    assert len(ready) == 1
    assert ready[0].endswith("utm_source=openai)).")
    assert rest == "O real subiu."
    # e o filtro de fala elimina a citação completa
    assert clean_text_for_speech(ready[0]) == "O dólar caiu."


def test_extract_does_not_split_inside_numbers():
    ready, rest = extract_ready_sentences("A versão 3.12 saiu hoje. Use o Node 20.5 sempre")
    assert ready == ["A versão 3.12 saiu hoje."]
    assert rest == "Use o Node 20.5 sempre"


def test_clean_text_for_speech_removes_markdown():
    text = "**Negrito** e *itálico* com `código` e [link](http://x.y) ## título"
    cleaned = clean_text_for_speech(text)
    assert "*" not in cleaned and "`" not in cleaned and "#" not in cleaned
    assert "link" in cleaned and "http" not in cleaned


def test_normalize_transcribed_text_fixes_terms():
    assert normalize_transcribed_text("o home assistent usa o ESP home") == "o Home Assistant usa o ESPHome"


def test_speech_strips_urls():
    out = clean_text_for_speech("Veja em https://www.g1.com.br/noticia-x hoje.")
    assert "http" not in out and "g1" not in out
    assert out == "Veja em hoje."


def test_speech_strips_bare_domains():
    out = clean_text_for_speech("Segundo g1.globo.com, o dólar caiu. Mais em uol.com.br/economia.")
    assert "g1" not in out and "uol" not in out and "/" not in out
    assert "o dólar caiu" in out


def test_speech_strips_markdown_citation_links():
    out = clean_text_for_speech("O dólar caiu ([g1.globo.com](https://g1.globo.com/x)).")
    assert out == "O dólar caiu."


def test_speech_strips_fonte_parenthetical():
    out = clean_text_for_speech("A previsão é de chuva (Fonte: Climatempo). Leve guarda-chuva.")
    assert "Fonte" not in out and "Climatempo" not in out
    assert out == "A previsão é de chuva. Leve guarda-chuva."


def test_speech_keeps_normal_text_with_dots():
    # números e abreviações não podem ser destruídos pelo filtro de domínios
    out = clean_text_for_speech("A versão 3.12 do Python saiu. Use o Node 20.")
    assert out == "A versão 3.12 do Python saiu. Use o Node 20."
