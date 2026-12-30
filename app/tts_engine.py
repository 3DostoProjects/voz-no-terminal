# Voz no Terminal: síntese de voz local com Piper
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import os
import shutil
import subprocess
from pathlib import Path
from config import PIPER_CONFIG_PATH, PIPER_MODEL_PATH
from utils import clean_text_for_speech


def _find_piper_bin() -> str:
    found = shutil.which("piper")
    if found:
        return found
    standalone = Path.home() / "piper" / "piper"
    if standalone.exists():
        return str(standalone)
    raise FileNotFoundError("Comando piper não encontrado. Ative o venv e rode: pip install -r requirements.txt")


def _piper_env() -> dict:
    env = os.environ.copy()
    piper_lib = Path.home() / "piper" / "lib"
    if piper_lib.exists():
        existing = env.get("DYLD_LIBRARY_PATH", "")
        env["DYLD_LIBRARY_PATH"] = f"{piper_lib}:{existing}" if existing else str(piper_lib)
    return env


def _synthesize_binary(text: str, output_file: str) -> str:
    cmd = [_find_piper_bin(), "--model", PIPER_MODEL_PATH, "--output_file", output_file]
    if os.path.exists(PIPER_CONFIG_PATH):
        cmd += ["--config", PIPER_CONFIG_PATH]
    result = subprocess.run(
        cmd,
        input=text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_piper_env(),
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Falha no Piper. returncode={result.returncode}, "
            f"stderr={result.stderr.decode('utf-8', errors='ignore')}"
        )
    return output_file


def synthesize_to_wav(text: str, output_file: str) -> str:
    text = clean_text_for_speech(text)
    if not text:
        raise ValueError("Texto vazio fornecido para síntese")

    output_file = os.path.abspath(output_file)
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    _synthesize_binary(text, output_file)

    if not os.path.exists(output_file):
        raise RuntimeError("O arquivo WAV nao foi gerado.")
    
    # 44 bytes é o tamanho de um header WAV vazio (sem frames de áudio PCM).
    if os.path.getsize(output_file) <= 44:
        raise RuntimeError(f"O Piper gerou um WAV vazio (0 frames de áudio) para o texto: '{text}'!")

    return output_file
