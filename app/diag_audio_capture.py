# Voz no Terminal: teste de captura
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
from audio_capture import capture_speech_to_wav

print("Iniciando teste direto da captura...")
path = capture_speech_to_wav("tmp/diag_capture.wav")
print(f"Arquivo salvo em: {path}")
