# Voz no Terminal: reprodução de áudio em fila
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import os
import queue
import shutil
import subprocess
import sys
import threading
import time


def _detect_play_command() -> list:
    """Backend de reprodução por plataforma:
    macOS → afplay; Linux → aplay/paplay/ffplay, o que existir no PATH."""
    if sys.platform == "darwin":
        return ["afplay"]

    for candidate in (["aplay", "-q"], ["paplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(candidate[0]):
            return candidate

    raise RuntimeError(
        "Nenhum player de áudio encontrado (afplay/aplay/paplay/ffplay). "
        "No Linux: sudo apt install alsa-utils"
    )


class AsyncWavPlayer:
    def __init__(self):
        self._queue = queue.Queue()
        self._thread = None
        self._stop_event = threading.Event()
        self._current_proc = None
        self._started = False
        self._play_cmd = _detect_play_command()

    def start(self):
        if self._started:
            return
        self._started = True
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self):
        while not self._stop_event.is_set():
            try:
                wav_path = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if wav_path is None:
                self._queue.task_done()
                break

            try:
                if os.path.exists(wav_path):
                    print(f"[Player] Reproduzindo arquivo gerado...", flush=True)
                    self._current_proc = subprocess.Popen(
                        self._play_cmd + [wav_path],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                    _, stderr_out = self._current_proc.communicate()

                    if self._current_proc.returncode != 0:
                        err_msg = stderr_out.decode('utf-8').strip()
                        print(f"[Player Error] {self._play_cmd[0]} falhou (code {self._current_proc.returncode}): {err_msg}", flush=True)
                else:
                    print(f"[Player Error] O arquivo '{wav_path}' nao existe!", flush=True)
            except Exception as e:
                print(f"[Player Exception] {e}", flush=True)
            finally:
                self._current_proc = None
                self._queue.task_done()

    def enqueue(self, wav_path: str):
        self.start()
        self._queue.put(wav_path)

    def wait_until_idle(self):
        # Primeiro, espera a fila esvaziar
        self._queue.join()
        
        # Depois, aguarda o processo atual terminar de tocar (se houver algum ativo)
        while True:
            if self._current_proc is None:
                break
            time.sleep(0.05)

    def stop(self):
        self._stop_event.set()
        if self._current_proc is not None:
            try:
                self._current_proc.terminate()
            except Exception:
                pass
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=1.0)
