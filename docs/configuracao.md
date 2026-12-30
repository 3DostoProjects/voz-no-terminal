# Configuração

Tudo fica no arquivo `.env`. O `.env.example` lista todas as opções. Quem usa o painel muda as principais por lá.

Mudanças no `.env` valem depois de reiniciar o assistente. Modo, perfis e o botão da busca web valem na pergunta seguinte.

## Microfone

Para ver os aparelhos de áudio:

```bash
python3 -c "import sounddevice; print(sounddevice.query_devices())"
```

Coloque o número do microfone em `AUDIO_DEVICE`, ou deixe vazio para usar o padrão do sistema. No Mac, o iPhone também aparece na lista e funciona como microfone sem fio.

| Problema | Ajuste |
| --- | --- |
| Corta no meio da fala | Aumente `END_SILENCE_FRAMES` (50 a 60) |
| Demora para encerrar | Diminua `END_SILENCE_FRAMES` (25 a 30) |
| Pega barulho do ambiente | Aumente `RMS_MULTIPLIER` (2.5) ou `RMS_FLOOR` |
| Não pega voz baixa | Diminua `RMS_MULTIPLIER` (1.3) ou `RMS_FLOOR` (80) |
| Começa sem ninguém falar | Aumente `START_SPEECH_FRAMES` (7 a 8) |
| Corta o início da fala | Aumente `PRE_ROLL_FRAMES` |

Para medir o microfone e testar a gravação:

```bash
python3 app/diag_rms_live.py
python3 app/diag_audio_capture.py
```

## Modelo da OpenAI

| Opção | O que faz |
| --- | --- |
| `OPENAI_MODEL` | Modelo que responde |
| `OPENAI_REASONING_EFFORT` | Esforço de raciocínio. `none` responde mais rápido. Vazio não envia a opção |
| `OPENAI_MAX_OUTPUT_TOKENS` | Tamanho da resposta. Se aumentar o raciocínio, aumente aqui também |
| `OPENAI_TEMPERATURE` | Criatividade. Só vai para modelos sem raciocínio |

A OpenAI aposenta modelos de tempos em tempos. Se a resposta der erro de modelo, veja a [lista de datas](https://developers.openai.com/api/docs/deprecations) e troque `OPENAI_MODEL`.

Cada modo tem o próprio texto, temperatura e tamanho de resposta em `modes.json`.

## Busca na web

| `OPENAI_WEB_SEARCH_MODE` | Quando busca |
| --- | --- |
| `smart` | Quando a pergunta tem palavras como "hoje", "notícias" ou "preço" |
| `auto` | Quando o modelo achar que precisa |
| `always` | Sempre |
| `off` | Nunca |

O botão do painel e os comandos de voz têm prioridade sobre o `.env`.

## Memória

| Camada | O que guarda | Arquivo |
| --- | --- | --- |
| Curta | Últimas conversas | `memory/memory.json` |
| Média | Resumo das conversas antigas | `memory/summary.json` |
| Longa | Fatos, ditos por você ou percebidos pelo assistente | `memory/facts.json` |

- `MAX_MEMORY_TURNS`: quantas conversas recentes vão em cada pergunta.
- `MEMORY_MAX_ITEMS`: quantas ficam guardadas no arquivo.
- `MEMORY_SUMMARY_ENABLED` e `MEMORY_FACTS_ENABLED`: ligam o resumo e os fatos automáticos, que fazem chamadas extras à API.

Para começar do zero, apague a pasta `memory/`.

## Transcrição

`STT_MODEL_SIZE` aceita `tiny`, `base`, `small`, `medium` e `large`. Os maiores acertam mais e demoram mais.

O arquivo `app/utils.py` corrige palavras que a transcrição costuma errar, como "ESP home". Ajuste a lista para o seu vocabulário.
