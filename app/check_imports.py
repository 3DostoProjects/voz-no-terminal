# Voz no Terminal: confere as bibliotecas instaladas
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
def check(name, import_fn):
    try:
        import_fn()
        print(f"[OK] {name}")
    except Exception as e:
        print(f"[ERRO] {name}: {e}")

def main():
    check("openai", lambda: __import__("openai"))
    check("dotenv", lambda: __import__("dotenv"))
    check("faster_whisper", lambda: __import__("faster_whisper"))
    check("webrtcvad", lambda: __import__("webrtcvad"))
    check("sounddevice", lambda: __import__("sounddevice"))
    check("numpy", lambda: __import__("numpy"))
    check("soundfile", lambda: __import__("soundfile"))

if __name__ == "__main__":
    main()
