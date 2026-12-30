# Voz no Terminal: nível do microfone ao vivo
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import sys
import os
import numpy as np

# Garante leitura de config mesmo executado de fora do diretório app/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import sounddevice as sd
from config import AUDIO_DEVICE, AUDIO_SAMPLE_RATE, AUDIO_CHANNELS, AUDIO_FRAME_MS

RATE = AUDIO_SAMPLE_RATE
CHANNELS = AUDIO_CHANNELS
FRAME_MS = AUDIO_FRAME_MS
SAMPLE_WIDTH = 2
SAMPLES_PER_FRAME = int(RATE * FRAME_MS / 1000)


def _resolve_device():
    if AUDIO_DEVICE is None or AUDIO_DEVICE == "":
        return None
    try:
        return int(AUDIO_DEVICE)
    except (ValueError, TypeError):
        return None


device = _resolve_device()
print(f"Dispositivo: {device if device is not None else 'padrão do sistema'}")
print("Dispositivos disponíveis:")
print(sd.query_devices())
print()

stream = sd.RawInputStream(
    samplerate=RATE,
    blocksize=SAMPLES_PER_FRAME,
    device=device,
    channels=CHANNELS,
    dtype="int16",
)
stream.start()

print("Fale agora por alguns segundos...")
for i in range(40):
    raw, overflowed = stream.read(SAMPLES_PER_FRAME)
    data = bytes(raw)
    if data:
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        rms = int(np.sqrt(np.mean(samples ** 2)))
        print(f"frame={i:02d} rms={rms}")
    else:
        print(f"frame={i:02d} sem dados")

stream.stop()
stream.close()
