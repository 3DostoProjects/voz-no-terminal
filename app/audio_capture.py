# Voz no Terminal: captura do microfone com detecção de voz
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import time
import wave
import struct
import numpy as np
from pathlib import Path
from collections import deque

import sounddevice as sd
import webrtcvad

from config import (
    AUDIO_DEVICE,
    AUDIO_SAMPLE_RATE as RATE,
    AUDIO_CHANNELS as CHANNELS,
    AUDIO_FRAME_MS as FRAME_MS,
    VAD_MODE,
    START_SPEECH_FRAMES,
    END_SILENCE_FRAMES,
    MIN_AUDIO_FRAMES,
    PRE_ROLL_FRAMES,
    CALIBRATION_SECONDS,
    RMS_MULTIPLIER,
    RMS_FLOOR,
    MAX_WAIT_START_SEC,
    MAX_RECORD_SEC,
    DEBUG_AUDIO,
)

SAMPLE_WIDTH = 2  # 16-bit = 2 bytes
SAMPLES_PER_FRAME = int(RATE * FRAME_MS / 1000)
BYTES_PER_FRAME = SAMPLES_PER_FRAME * SAMPLE_WIDTH

# Gate RMS calibrado uma vez por sessão.
# None = ainda não calibrado; reset_calibration() força nova calibração.
_gate_rms_cache: int | None = None


def reset_calibration() -> None:
    """Descarta o gate em cache; a próxima captura recalibra o ruído ambiente."""
    global _gate_rms_cache
    _gate_rms_cache = None


def _dbg(msg: str) -> None:
    if DEBUG_AUDIO:
        print(msg, flush=True)


def _rms_from_bytes(frame: bytes) -> int:
    """Calcula RMS de um frame PCM S16LE."""
    if len(frame) < 2:
        return 0
    samples = np.frombuffer(frame, dtype=np.int16).astype(np.float32)
    mean_sq = np.mean(samples ** 2)
    return int(np.sqrt(mean_sq))


def _iter_frames(data: bytes):
    usable = len(data) - (len(data) % BYTES_PER_FRAME)
    for i in range(0, usable, BYTES_PER_FRAME):
        yield data[i:i + BYTES_PER_FRAME]


# Resolve o device index: None = padrão do sistema, int = índice numérico
def _resolve_device():
    if AUDIO_DEVICE is None or AUDIO_DEVICE == "":
        return None
    try:
        return int(AUDIO_DEVICE)
    except (ValueError, TypeError):
        return None


class _SounddeviceCapture:
    """Captura síncrona frame a frame via sounddevice InputStream."""

    def __init__(self):
        self._device = _resolve_device()
        self._buffer = b""
        self._stream = sd.RawInputStream(
            samplerate=RATE,
            blocksize=SAMPLES_PER_FRAME,
            device=self._device,
            channels=CHANNELS,
            dtype="int16",
        )
        self._stream.start()

    def read(self):
        """Retorna (length, data) compatível com a API anterior."""
        raw, overflowed = self._stream.read(SAMPLES_PER_FRAME)
        data = bytes(raw)
        return len(data) // SAMPLE_WIDTH, data

    def close(self):
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass


def _open_capture() -> _SounddeviceCapture:
    device = _resolve_device()
    _dbg(f"[sounddevice] device={device} rate={RATE} channels={CHANNELS} frame_ms={FRAME_MS}")
    return _SounddeviceCapture()


def _calibrate_noise(inp: _SounddeviceCapture):
    deadline = time.time() + CALIBRATION_SECONDS
    rms_values = []

    _dbg("")
    _dbg("=== Calibrando ruído ambiente ===")
    _dbg("Fique em silêncio por um instante...")

    while time.time() < deadline:
        length, data = inp.read()
        if length <= 0 or not data:
            continue

        for frame in _iter_frames(data):
            rms_values.append(_rms_from_bytes(frame))

    base_rms = int(sum(rms_values) / len(rms_values)) if rms_values else 0
    gate_rms = max(int(base_rms * RMS_MULTIPLIER), RMS_FLOOR)

    _dbg(f"RMS base.............: {base_rms}")
    _dbg(f"RMS gate final.......: {gate_rms}")
    _dbg("=== Fim da calibração ===")
    _dbg("")

    return base_rms, gate_rms


def _save_wav(frames, output_path: str) -> str:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(RATE)
        wf.writeframes(b"".join(frames))

    return str(out)


def capture_speech_to_wav(output_path: str = "tmp/input.wav") -> str:
    global _gate_rms_cache

    inp = _open_capture()
    vad = webrtcvad.Vad(VAD_MODE)

    try:
        # Calibração 1× por sessão: só recalibra se o cache estiver vazio
        if _gate_rms_cache is None:
            _, gate_rms = _calibrate_noise(inp)
            _gate_rms_cache = gate_rms
        else:
            gate_rms = _gate_rms_cache
            _dbg(f"[calibração] usando gate em cache da sessão: {gate_rms}")

        pre_roll = deque(maxlen=PRE_ROLL_FRAMES)
        captured_frames = []

        speech_count = 0
        silence_count = 0
        started = False

        wait_deadline = time.time() + MAX_WAIT_START_SEC
        started_at = None

        _dbg("Aguardando fala...")
        _dbg(
            f"[device={AUDIO_DEVICE}] "
            f"[vad={VAD_MODE}] "
            f"[start={START_SPEECH_FRAMES}] "
            f"[end={END_SILENCE_FRAMES}] "
            f"[min={MIN_AUDIO_FRAMES}] "
            f"[pre={PRE_ROLL_FRAMES}]"
        )

        while True:
            length, data = inp.read()
            if length <= 0 or not data:
                continue

            for frame in _iter_frames(data):
                rms = _rms_from_bytes(frame)
                vad_speech = vad.is_speech(frame, RATE)
                speech_like = vad_speech and (rms >= gate_rms)

                if not started:
                    pre_roll.append(frame)

                    if speech_like:
                        speech_count += 1
                    else:
                        speech_count = 0

                    if speech_count >= START_SPEECH_FRAMES:
                        started = True
                        started_at = time.time()
                        captured_frames.extend(list(pre_roll))

                        _dbg("")
                        _dbg(">>> FALA DETECTADA - iniciando captura")
                        _dbg("")

                    elif time.time() > wait_deadline:
                        raise TimeoutError("Nenhuma fala detectada dentro do tempo limite.")

                else:
                    captured_frames.append(frame)

                    if speech_like:
                        silence_count = 0
                    else:
                        silence_count += 1

                    total_frames = len(captured_frames)
                    total_sec = total_frames * FRAME_MS / 1000.0

                    if total_frames >= MIN_AUDIO_FRAMES and silence_count >= END_SILENCE_FRAMES:
                        _dbg("")
                        _dbg(">>> Silêncio sustentado detectado - encerrando captura")
                        _dbg(f"Duração capturada: {total_sec:.2f} s")
                        _dbg("")
                        return _save_wav(captured_frames, output_path)

                    if started_at is not None and (time.time() - started_at) >= MAX_RECORD_SEC:
                        _dbg("")
                        _dbg(">>> Tempo máximo de gravação atingido - encerrando captura")
                        _dbg(f"Duração capturada: {total_sec:.2f} s")
                        _dbg("")
                        return _save_wav(captured_frames, output_path)

    finally:
        try:
            inp.close()
        except Exception:
            pass


if __name__ == "__main__":
    path = capture_speech_to_wav("tmp/manual_test.wav")
    print(f"Arquivo salvo em: {path}")


# ============================================================
# Compatibilidade com versões anteriores do voice_chat_loop.py
# ============================================================

def open_input():
    return _open_capture()


def calibrate_noise(inp):
    return _calibrate_noise(inp)
