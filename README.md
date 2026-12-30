# Voz no Terminal

Assistente de voz em português que roda no terminal. Você fala, ele entende, pensa e responde em voz alta.

Material aberto e gratuito para consulta, estudo e download. É a minha forma de retribuir o que aprendi com a comunidade open source.

## O que faz

- **Ouve e fala no seu computador:** a transcrição e a voz rodam localmente. Só o texto da conversa vai para a OpenAI, que escreve a resposta.
- **Começa a falar cedo:** cada frase vira voz assim que fica pronta, sem esperar a resposta inteira.
- **Voz ou teclado:** aperte Enter para falar ou digite a mensagem.
- **Três modos:** técnico, assistente e conversa, com troca no meio do papo.
- **Lembra de você:** guarda as conversas recentes, um resumo das antigas e os fatos que você pedir.
- **Busca na web quando precisa:** e nunca lê endereços de sites em voz alta.
- **Painel no navegador:** muda modos, ajustes, memória e busca sem editar arquivos.

## Como funciona

```text
Microfone --> detecção de voz --> Faster-Whisper --> OpenAI --> Piper --> alto-falante
              (local)             (local)            (nuvem)    (local)
```

## O que você precisa

- Um Mac com [Homebrew](https://brew.sh). No Linux, o som sai por `aplay`, `paplay` ou `ffplay`
- Python 3.12 ou mais novo
- Uma chave da [API da OpenAI](https://platform.openai.com/api-keys), que é paga por uso

## Como usar

1. Instale:

   ```bash
   brew install portaudio
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. Baixe a voz em português (63 MB):

   ```bash
   mkdir -p models
   python3 -m piper_tts.download_voices pt_BR-faber-medium --data-dir models
   ```

3. Copie `.env.example` para `.env` e preencha `OPENAI_API_KEY`.
4. Ligue:

   ```bash
   ./start.sh            # só o assistente
   ./start.sh --admin    # assistente e painel em http://127.0.0.1:8787
   ```

Na primeira fala, ele mede o ruído do ambiente: fique em silêncio por um instante. O modelo de transcrição é baixado nessa hora. Para sair, use Ctrl+C.

## Comandos por voz ou teclado

| Diga | O que acontece |
| --- | --- |
| "modo técnico", "modo assistente", "modo conversa" | Troca o jeito de responder |
| "ativar busca web", "desativar busca web" | Liga ou desliga a busca, que tem custo extra |
| "lembre-se que…", "esqueça…" | Guarda ou apaga um fato |
| "o que você lembra?" | Conta o que está guardado |
| "recalibrar" | Mede de novo o ruído do ambiente |

Os ajustes de microfone, modelo, memória e busca estão em [docs/configuracao.md](docs/configuracao.md).

## Testes

Os testes cobrem memória, modos, busca e textos, sem microfone e sem gastar a API:

```bash
pytest tests/
```

## Segurança e privacidade

- O `.env` guarda a sua chave. O `.gitignore` já o deixa de fora, junto com `memory/`, `logs/` e `backups/`: mantenha assim. O painel copia o `.env` para `backups/` a cada mudança.
- O áudio não sai do computador. O texto da conversa, o resumo e os fatos guardados vão para a OpenAI a cada pergunta.
- O painel não tem senha e só atende o próprio computador. Não o abra para a rede.

## Licença

MIT para o código próprio. Veja o arquivo [LICENSE](LICENSE) e os [créditos](CREDITOS.md) das ferramentas que ele usa.

---

**Dostoiewsky Carvalho** | [DostoLab Tecnologia LTDA](https://dostolab.com.br)
