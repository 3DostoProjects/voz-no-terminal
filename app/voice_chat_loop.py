# Voz no Terminal: loop principal
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Orquestrador.

Loop principal: input duplo (voz/teclado) → STT → LLM (streaming) → TTS por
frase → reprodução paralela.
Modos de interação em modes.json, com troca durante a conversa.
Memória em camadas: turnos recentes, resumo e fatos estáveis.
Para trocar um motor (STT, LLM ou TTS), veja os contratos em interfaces.py.
"""

import sys
import time
import traceback

from audio_capture import capture_speech_to_wav, reset_calibration
from config import BASE_DIR, MAX_MEMORY_TURNS, MEMORY_FACTS_ENABLED, MEMORY_FACTS_EVERY_TURNS
from llm_openai import stream_llm_text, web_search_enabled
from memory_store import (
    add_fact,
    append_turn,
    build_context_block,
    build_memory_messages,
    ensure_memory_file,
    get_recent_turns,
    load_facts,
    load_summary,
    memory_stats,
    remove_facts,
)
from modes import get_mode_profile, parse_mode_command, save_state, set_active_mode
from player import AsyncWavPlayer
from session_logger import log_event
from stt_engine import transcribe_wav
from summarizer import extract_facts_async, update_summary_async
from tts_engine import synthesize_to_wav
from utils import clean_text_for_speech, extract_ready_sentences, normalize_transcribed_text

TMP_DIR = BASE_DIR / "tmp"
TMP_DIR.mkdir(exist_ok=True)

# ── Cores ANSI ──────────────────────────────────────────────────────────────
_RESET  = "\033[0m"
_BOLD   = "\033[1m"
_DIM    = "\033[2m"
_CYAN   = "\033[96m"
_GREEN  = "\033[92m"
_YELLOW = "\033[93m"
_GREY   = "\033[90m"
_LINE   = _DIM + "─" * 52 + _RESET


def _print_user(text: str) -> None:
    print(f"\n{_LINE}")
    print(f"{_BOLD}{_CYAN}🎤 Você:{_RESET}  {_CYAN}{text}{_RESET}")
    print(f"{_LINE}\n", flush=True)


def _print_assistant_header() -> None:
    print(f"{_LINE}")
    print(f"{_BOLD}{_GREEN}🤖 Assistente:{_RESET}", flush=True)


def _print_assistant_footer() -> None:
    print(f"{_LINE}\n", flush=True)


def _print_info(text: str) -> None:
    print(f"{_GREY}{text}{_RESET}", flush=True)


def _clean_tmp_dir() -> None:
    """Remove WAVs de sessões anteriores no início da sessão."""
    removed = 0
    for wav in TMP_DIR.glob("*.wav"):
        try:
            wav.unlink()
            removed += 1
        except OSError:
            pass
    if removed:
        _print_info(f"[tmp] {removed} arquivo(s) WAV antigos removidos.")


# ── Streaming LLM → TTS por frase ────────────────────────────────────────────

def _stream_reply_and_speak(user_text, memory_messages, profile, context_block, player):
    full_reply_parts = []
    buffer_text = ""
    chunk_index = 0

    t_start = time.monotonic()
    first_token_ms = None
    tts_ms_total = 0.0

    _print_info(f"[LLM: stream | modo={profile['name']}]")
    _print_assistant_header()

    def _speak(sentence):
        nonlocal chunk_index, tts_ms_total
        try:
            speech_text = clean_text_for_speech(sentence)
        except Exception:
            speech_text = sentence

        if speech_text.strip():
            wav_path = str(TMP_DIR / f"assistant_chunk_{chunk_index:03d}.wav")
            t_tts = time.monotonic()
            wav_file = synthesize_to_wav(speech_text, wav_path)
            tts_ms_total += (time.monotonic() - t_tts) * 1000
            player.enqueue(wav_file)
            chunk_index += 1

    for delta in stream_llm_text(user_text, memory_messages, profile, context_block):
        if not delta:
            continue

        if first_token_ms is None:
            first_token_ms = (time.monotonic() - t_start) * 1000

        print(f"{_GREEN}{delta}{_RESET}", end="", flush=True)
        full_reply_parts.append(delta)
        buffer_text += delta

        ready_sentences, buffer_text = extract_ready_sentences(buffer_text)
        for sentence in ready_sentences:
            _speak(sentence)

    print("", flush=True)
    _print_assistant_footer()

    final_reply = "".join(full_reply_parts).strip()

    if buffer_text.strip():
        _speak(buffer_text.strip())

    llm_total_ms = (time.monotonic() - t_start) * 1000 - tts_ms_total

    metrics = {
        "llm_first_token_ms": round(first_token_ms) if first_token_ms else None,
        "llm_total_ms": round(llm_total_ms),
        "tts_ms": round(tts_ms_total),
        "tts_chunks": chunk_index,
    }

    return final_reply, metrics


# ── Comandos do sistema (voz ou teclado) ─────────────────────────────────────

_RECALIBRATE_COMMANDS = {"recalibrar", "recalibra", "recalibre", "recalibrar ruido", "recalibrar ruído"}
_WHAT_DO_YOU_REMEMBER = {
    "o que voce lembra", "o que você lembra",
    "o que voce lembra de mim", "o que você lembra de mim",
    "o que voce sabe sobre mim", "o que você sabe sobre mim",
    "do que voce lembra", "do que você lembra",
}
_REMEMBER_PREFIXES = ("lembre-se que ", "lembre-se de que ", "lembre que ", "lembra que ", "lembre se que ")
_FORGET_PREFIXES = ("esqueça que ", "esqueca que ", "esqueça ", "esqueca ", "esquece que ", "esquece ")
_WEB_ON_COMMANDS = {
    "ativar busca web", "ativa busca web", "ativar a busca web",
    "ligar busca web", "liga busca web", "ligar a busca web",
    "ativar pesquisa web", "ativar busca na internet", "ativar web search",
}
_WEB_OFF_COMMANDS = {
    "desativar busca web", "desativa busca web", "desativar a busca web",
    "desligar busca web", "desliga busca web", "desligar a busca web",
    "desativar pesquisa web", "desativar busca na internet", "desativar web search",
}


def _speak_now(text: str, player: AsyncWavPlayer) -> None:
    """Fala uma confirmação curta de comando (fora do fluxo LLM)."""
    try:
        wav_path = str(TMP_DIR / "system_reply.wav")
        synthesize_to_wav(clean_text_for_speech(text), wav_path)
        player.enqueue(wav_path)
        player.wait_until_idle()
    except Exception:
        pass


def _handle_system_command(user_text: str, player: AsyncWavPlayer):
    """Intercepta comandos locais. Retorna a resposta falada/exibida,
    ou None se o texto não é um comando (segue para o LLM)."""
    normalized = " ".join((user_text or "").strip().lower().strip(".!?").split())

    # recalibrar
    if normalized in _RECALIBRATE_COMMANDS:
        reset_calibration()
        log_event("recalibrate_requested")
        return "Ok. Vou recalibrar o ruído ambiente na próxima captura de voz."

    # toggle da busca web em runtime (state.json, sem reiniciar)
    if normalized in _WEB_ON_COMMANDS:
        save_state(web_search_enabled=True)
        log_event("web_search_toggled", enabled=True)
        return "Busca web ativada. Atenção ao custo extra por requisição."
    if normalized in _WEB_OFF_COMMANDS:
        save_state(web_search_enabled=False)
        log_event("web_search_toggled", enabled=False)
        return "Busca web desativada."

    # troca de modo
    mode_name = parse_mode_command(user_text)
    if mode_name:
        profile = set_active_mode(mode_name)
        log_event("mode_changed", mode=mode_name)
        return f"Modo {profile['label']} ativado."

    # memória de longo prazo
    for prefix in _REMEMBER_PREFIXES:
        if normalized.startswith(prefix):
            fact = user_text.strip()[len(prefix):].strip()
            added = add_fact(fact)
            log_event("fact_added" if added else "fact_duplicate", fact=fact)
            return "Anotado. Vou lembrar disso." if added else "Isso eu já sabia."

    for prefix in _FORGET_PREFIXES:
        if normalized.startswith(prefix):
            query = user_text.strip()[len(prefix):].strip()
            removed = remove_facts(query)
            log_event("facts_removed", query=query, count=len(removed))
            if removed:
                return f"Esquecido: {'; '.join(removed)}."
            return "Não encontrei nada parecido com isso na memória."

    if normalized in _WHAT_DO_YOU_REMEMBER:
        facts = load_facts()
        summary = load_summary()
        if not facts and not summary:
            return "Por enquanto não tenho fatos guardados sobre você além da conversa recente."
        parts = []
        if facts:
            parts.append("Fatos que guardei: " + " ".join(f["text"].rstrip(".") + "." for f in facts))
        if summary:
            parts.append("Resumo de conversas anteriores: " + summary)
        return " ".join(parts)

    return None


# ── Input ────────────────────────────────────────────────────────────────────

def _web_status_label() -> str:
    enabled, _ = web_search_enabled()
    return "Web: ON" if enabled else "Web: OFF"


def _prompt_user_input(mode_label: str) -> tuple[str, str]:
    """Retorna (modo, texto): ("voz", "") p/ Enter em branco, ("texto", str) p/ digitado."""
    try:
        prompt = (
            f"\n{_BOLD}{_YELLOW}┌─ [{mode_label} | {_web_status_label()}] "
            f"Pressione Enter para falar{_RESET}"
            f"{_GREY} | ou digite sua mensagem:{_RESET} "
        )
        raw = input(prompt).strip()
    except EOFError:
        return "voz", ""

    if raw:
        return "texto", raw
    return "voz", ""


# ── Loop principal ───────────────────────────────────────────────────────────

def main():
    ensure_memory_file()
    _clean_tmp_dir()
    player = AsyncWavPlayer()
    player.start()

    session_turns = 0
    profile = get_mode_profile()
    log_event("session_start", memory=memory_stats(), mode=profile["name"])

    print(f"\n{_BOLD}{_CYAN}Voz no Terminal{_RESET} — loop com streaming", flush=True)
    print(f"{_GREY}Pressione Enter para falar ou digite uma mensagem. Ctrl+C para encerrar.{_RESET}", flush=True)
    print(f"{_GREY}Comandos: 'modo técnico/assistente/conversa', 'recalibrar',{_RESET}", flush=True)
    print(f"{_GREY}          'lembre-se que…', 'esqueça…', 'o que você lembra?'{_RESET}", flush=True)
    print(
        f"{_GREY}Modo ativo: {profile['label']} | {_web_status_label()} | "
        f"Memória: {memory_stats()}{_RESET}\n",
        flush=True,
    )

    while True:
        try:
            # Perfil relido a cada turno → mudanças do painel valem já
            profile = get_mode_profile()

            mode, typed_text = _prompt_user_input(profile["label"])
            t_turn = time.monotonic()
            stt_ms = None

            if mode == "voz":
                wav_path = str(TMP_DIR / "input_auto.wav")

                _print_info("🎙  Ouvindo...")
                captured = capture_speech_to_wav(wav_path)
                _print_info(f"Áudio capturado: {captured}")

                t_stt = time.monotonic()
                user_text = transcribe_wav(captured)
                stt_ms = round((time.monotonic() - t_stt) * 1000)

                try:
                    user_text = normalize_transcribed_text(user_text)
                except Exception:
                    pass

                user_text = (user_text or "").strip()
                if not user_text:
                    _print_info("Transcrição vazia. Tente novamente.")
                    continue

                _print_user(user_text)
                _print_info(f"[STT: faster-whisper | {stt_ms} ms]")

            else:
                user_text = typed_text
                _print_user(user_text)
                _print_info("[STT: teclado]")

            # ── Comandos locais (recalibrar, modo, memória) ───────────────
            command_reply = _handle_system_command(user_text, player)
            if command_reply is not None:
                _print_info(command_reply)
                _speak_now(command_reply, player)
                continue

            # ── LLM + TTS + player ────────────────────────────────────────
            memory_messages = build_memory_messages(limit=MAX_MEMORY_TURNS)
            context_block = build_context_block()

            reply_text, metrics = _stream_reply_and_speak(
                user_text,
                memory_messages,
                profile,
                context_block,
                player,
            )

            reply_text = (reply_text or "").strip()
            if not reply_text:
                raise RuntimeError("Resposta final vazia da LLM no modo streaming.")

            # Curto prazo + consolidação das camadas em background
            dropped = append_turn(user_text, reply_text)
            if dropped:
                update_summary_async(dropped)

            session_turns += 1
            if MEMORY_FACTS_ENABLED and session_turns % MEMORY_FACTS_EVERY_TURNS == 0:
                extract_facts_async(get_recent_turns(limit=MEMORY_FACTS_EVERY_TURNS))

            _print_info(f"[Memória: {memory_stats()}]")

            player.wait_until_idle()

            turn_ms = round((time.monotonic() - t_turn) * 1000)
            log_event(
                "turn",
                input_mode=mode,
                mode=profile["name"],
                stt_ms=stt_ms,
                turn_ms=turn_ms,
                user_chars=len(user_text),
                reply_chars=len(reply_text),
                **metrics,
            )
            _print_info(
                f"[Latência: 1º token {metrics['llm_first_token_ms']} ms | "
                f"LLM {metrics['llm_total_ms']} ms | TTS {metrics['tts_ms']} ms | "
                f"turno {turn_ms} ms]"
            )

        except TimeoutError:
            _print_info("Sem fala detectada. Tente novamente.")
            continue
        except KeyboardInterrupt:
            print(f"\n{_GREY}Encerrado pelo usuário.{_RESET}", flush=True)
            log_event("session_end", reason="keyboard_interrupt", turns=session_turns)
            try:
                player.stop()
            except Exception:
                pass
            sys.exit(0)
        except Exception as e:
            print("", flush=True)
            print(f"{_YELLOW}⚠  ERRO NO LOOP:{_RESET}", flush=True)
            print(str(e), flush=True)
            print("", flush=True)
            traceback.print_exc()
            print("", flush=True)
            log_event("error", error=str(e))
            _print_info("Reiniciando em 1 segundo...")
            time.sleep(1.0)


if __name__ == "__main__":
    main()
