# Voz no Terminal: contratos dos motores
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Contratos formais dos motores do pipeline.

Cada motor tem um contrato explícito. Para trocar de
implementação (ex.: outro STT), basta implementar o Protocol correspondente
e ajustar o import no voice_chat_loop.py — erros aparecem no lugar certo.
"""

from typing import Iterator, Protocol


class STTEngine(Protocol):
    def transcribe_wav(self, wav_path: str) -> str:
        """Transcreve um WAV e retorna o texto (string vazia se nada)."""
        ...


class LLMEngine(Protocol):
    def stream_llm_text(
        self,
        user_text: str,
        memory_messages=None,
        profile=None,
        context_block=None,
    ) -> Iterator[str]:
        """Gera a resposta em streaming, emitindo deltas de texto."""
        ...


class TTSEngine(Protocol):
    def synthesize_to_wav(self, text: str, output_file: str) -> str:
        """Sintetiza o texto e retorna o path do WAV gerado."""
        ...
