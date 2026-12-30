# Voz no Terminal: testes dos modos
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
import pytest


def test_default_modes_created(modes):
    data = modes.load_modes()
    assert set(data["modes"]) >= {"tecnico", "assistente", "conversa"}
    assert modes.MODES_FILE.exists()  # criado na primeira leitura


def test_set_and_get_active_mode(modes):
    modes.set_active_mode("tecnico")
    assert modes.get_active_mode_name() == "tecnico"

    profile = modes.get_mode_profile()
    assert profile["name"] == "tecnico"
    assert profile["temperature"] == 0.2
    assert "system_prompt" in profile and profile["system_prompt"]


def test_set_active_mode_accepts_accents(modes):
    profile = modes.set_active_mode("Técnico")
    assert profile["name"] == "tecnico"


def test_set_invalid_mode_raises(modes):
    with pytest.raises(ValueError):
        modes.set_active_mode("turbo")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("modo técnico", "tecnico"),
        ("Modo tecnico!", "tecnico"),
        ("mudar para o modo conversa", "conversa"),
        ("troca pro modo assistente", "assistente"),
        ("ativar modo de conversa", "conversa"),
        ("qual o modo técnico de fazer isso?", None),  # não é comando
        ("me fala sobre o modo conversa do iPhone hoje", None),
        ("modo turbo", None),
    ],
)
def test_parse_mode_command(modes, text, expected):
    assert modes.parse_mode_command(text) == expected


def test_state_persists_across_reads(modes):
    modes.set_active_mode("conversa")
    state = modes.load_state()
    assert state["active_mode"] == "conversa"
    assert "updated_at" in state
