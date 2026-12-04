# sync_relay

[English](README.md) | Português | [Español](README.es.md)

![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue) ![Version 0.3.0](https://img.shields.io/badge/version-0.3.0-informational) ![CLI: Claude Code | Codex (validação pendente)](https://img.shields.io/badge/CLI-Claude%20Code%20%7C%20Codex%20(valida%C3%A7%C3%A3o%20pendente)-lightgrey)

Mantém a sessão principal só na orquestração, manda o trabalho para subagentes e passa uma sessão longa para uma nova, com um arquivo de passagem, antes de o contexto ficar caro.

## Instalação

Rode os comandos na raiz deste checkout.

Se estiver vindo da 0.2.1, siga primeiro a [migração](docs/faq.md#how-do-i-upgrade-from-021), principalmente se o Codex já roda o hook do setup.

Claude Code:

```sh
claude plugin marketplace add ./
claude plugin install sync-relay@sync-relay
```

Codex (falta validar este candidato por completo no TUI ao vivo, veja [CLIs suportadas](#clis-suportadas)):

```sh
codex plugin marketplace add .
codex plugin add sync_relay@sync_relay
```

Requer Python 3.9 ou mais novo como `python3` no PATH. No Claude Code, o plugin acrescenta o comando `/relay`, um botão e uma linha de estado. No Codex, revise e aprove os ganchos do plugin em `/hooks`.

O Claude Code aceita `sync_relay` de um catálogo local. O aviso de nome faz `claude plugin validate --strict` falhar, e a sincronização de catálogos pelo Claude.ai exige hífen. Veja como remover e atualizar no [FAQ](docs/faq.md) (em inglês).

## Destaques

- A sessão principal só orquestra: leitura, busca, shell, escrita, web e MCP vão para um subagente, conforme uma tabela de delegação que você pode editar. `claude -p` e `codex exec` nunca são bloqueados.
- Uma palavra, `relay`, grava o estado do trabalho num arquivo, e a próxima sessão na mesma pasta começa com ele. O arquivo leva o seu `/goal`, as tarefas agendadas e o trabalho em segundo plano, que o `/clear` apagaria ou deixaria solto.
- O plugin aprende o ponto de troca com o histórico local e limita esse ponto antes da compactação automática quando o limite é conhecido. O cálculo de custo e suas premissas estão em [docs/how-it-works.md](docs/how-it-works.md).
- O gancho custa cerca de 196 ms por chamada no Windows com o atalho `python3` da Microsoft Store, e cerca de 26 ms de interpretador com o Python do python.org.
- O plugin não faz chamadas de rede. As passagens ficam no seu perfil de usuário e têm até 9.000 caracteres. O plugin apaga suas próprias passagens na pasta padrão após sete dias.
- `/clear` sem passagem (Claude Code): a tela mostra um cabeçalho com contagens e até 5 tarefas abertas (o app Remote Control põe um prefixo em cada linha) da sessão que acabou. `"recap": false` desliga; `"recap_context": true` também a põe, marcada como histórico, no contexto da sessão nova, o que a envia ao provedor do modelo. O Codex não tem esse recap.

## Início rápido

1. Instale o plugin (acima) e abra uma sessão como de costume. A sessão principal passa a delegar.
2. Quando o contexto crescer, digite a palavra `relay` sozinha na mensagem (no Claude Code, `/relay` também funciona). O modelo grava a passagem.
3. Digite `/clear` (no Codex, `/new`). A sessão nova começa com a passagem.

No Claude Code, `/relay` faz os passos 2 e 3 por você, e `/relay auto` faz sozinho no ponto de troca.

## Comandos

| Comando | O que faz |
|---|---|
| `/relay` | Grava a passagem e abre a sessão nova agora (Claude Code). |
| `/relay auto` | Liga ou desliga a troca automática. Lembra entre sessões. |
| `/relay button` | Mostra ou esconde o botão fixo `sync_relay auto: ligado` ou `sync_relay auto: desligado` (en: `on/off`; es: `activado/desactivado`). Lembra entre sessões. A linha de estado fica. |
| `/relay status` | Modo da trava e de onde vem (esta sessão, `SYNC_RELAY_MODE`, arquivo de configuração, padrão), auto, contexto atual, ponto de troca e a origem dele, pasta das passagens. |
| `/relay learn` | Lê seu histórico agora e aprende o ponto de troca (o mesmo que mandar a mensagem `relay learn`, que também vale no Codex). |
| `/relay off` | Trava e lembretes desligados SÓ nesta sessão. Sem reiniciar. |
| `/relay remind` | Só o lembrete nesta sessão; nada é bloqueado. |
| `/relay on` | A trava de volta nesta sessão. |
| `relay` | A mensagem inteira. Igual a `/relay`, e é o jeito no Codex (depois `/new`) ou no Claude Code sem o mod. |
| `relay off`, `relay remind`, `relay on` | A mensagem inteira (maiúsculas não importam, `/` no começo vale). Igual aos três comandos acima; é o jeito sem o mod e no Codex. Vem da sua mensagem, nunca de uma chamada de ferramenta; um prompt agendado (`/loop`) não se distingue de um digitado por você. |

Qualquer outro argumento mostra o uso. A linha de estado, ao lado da sua, fica assim: `sync_relay: auto desligado · 45k de 150k` (ou `medindo`, `trocando…`).

## CLIs suportadas

| CLI | Situação |
|---|---|
| Claude Code 2.1.323 ou mais novo | Instalação local e testes do mod conferidos no Windows em candidatos anteriores da 0.3.0. |
| Codex CLI 0.172.0 | Instalação local e replay dos ganchos conferidos no Windows em candidatos anteriores da 0.3.0. Falta validar este candidato por completo numa sessão real do TUI. |
| Linux (Ubuntu 24.04.5 LTS no WSL2) | As suítes Python e do mod passaram no commit anterior `81a6ef3`; este candidato ainda precisa de qualificação. |
| Linux nativo fora do WSL2 e macOS | Não verificados. |

Em QA anterior ao vivo do Codex, o resumo da passagem recuperada apareceu no primeiro turno. A exibição anterior ao primeiro prompt não foi verificada.

## Configuração

Um arquivo JSON para as duas CLIs: `%APPDATA%\sync_relay\config.json` no Windows, `~/.config/sync_relay/config.json` nos outros. Toda chave é opcional. Todas as chaves, padrões e variáveis de ambiente: [docs/configuration.md](docs/configuration.md) (em inglês).

Para receber lembretes a partir de 150.000 tokens acima do piso da sessão, use `{"mode":"remind","threshold_tokens":150000}`.

| Chave | Padrão | O que faz |
|---|---|---|
| `mode` | `enforce` | `enforce` bloqueia ferramentas de trabalho na sessão principal, `remind` só lembra, `off` não faz nenhum dos dois. |
| `threshold_tokens` | aprendido (150000 até haver histórico) | Crescimento fixo que dispara a troca; escrito, vale mais que o aprendido. |
| `adaptive` | `true` | Aprende do seu próprio histórico o crescimento que dispara a troca (só números, local). `false` volta à regra fixa. |
| `button` | `true` | Mostrar o botão fixo (Claude Code). |
| `auto` | `false` | Começar com a troca automática ligada (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` ou `es`. Com `auto` o idioma segue a chave `language` do Claude Code e depois o sistema. Ordem e detalhes: [docs/configuration.md](docs/configuration.md). |
| `recap` | `true` | `/clear` sem passagem (Claude Code) mostra contagens e as tarefas abertas da sessão que acabou. `false` não lê nem guarda nada. |
| `recap_context` | `false` | Também põe esse recap, marcado como histórico, no contexto da sessão nova (vai ao provedor do modelo). |
| `handoff_dir` | por usuário | Onde ficam os arquivos de passagem. |
| `routing` | veja os docs | Agente, modelo e esforço por camada e por CLI. |
| `allow_reads` | `true` | `false` desliga a exceção de leitura abaixo. |
| `read_commands` | uma semente pequena | Padrões de comando que a sessão principal travada pode rodar. É um ponto de partida: ajuste ao seu contexto. |

Para desligar a trava numa sessão, digite `/relay off` (ou só `relay off`). Sem reiniciar.

A sessão principal também pode rodar alguns comandos inofensivos (`git status`, `ls`, `cat` de arquivo pequeno...) e fazer `Read` de arquivo pequeno. Essa lista é só uma semente em `read_commands`: troque, acrescente ou esvazie com `[]`. Um repositório pode somar a dele com `.claude/sync_relay.json`. A única regra fixa: o comando inteiro tem de ser UM comando simples, sem `|`, `;`, `&`, redirecionamento, crase, `$`, quebra de linha, aspas, barra invertida nem curinga, e a primeira palavra de um padrão é literal. `cat`, `head` e `tail` só leem arquivo regular existente dentro do limite de tamanho. Detalhes: [docs/configuration.md](docs/configuration.md) (em inglês).

### Ferramentas de tarefa no Claude Code

Algumas sessões do Claude Code abrem sem as ferramentas de tarefa (`TaskCreate`, `TaskUpdate`): por exemplo, uma sessão comum de terminal num modelo mais novo. O recap do `/clear` lista as tarefas abertas da sessão que acabou, e o `continuar` as recria, então os dois dependem dessas ferramentas. Ligue-as no `~/.claude/settings.json` (dentro do bloco `env`, se você já tiver um) e abra uma sessão nova:

```json
{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }
```

Sem elas o recap do `/clear` sem passagem mostra só o seu último pedido, e, só com `recap_context` ligado (desligado por padrão: o recap fica então só na tela), o modelo escreve os passos abertos como uma lista em texto em vez de tarefas. Com o padrão, o `continuar` não traz os passos de volta.

## Como funciona

```mermaid
flowchart LR
  A[Sessão principal] -->|ferramentas de trabalho negadas| B[Subagente]
  A -->|relay| C[Arquivo de passagem]
  C -->|/clear ou /new| D[Sessão nova]
```

1. O `PreToolUse` nega ferramentas de trabalho na sessão principal interativa. Subagentes e automação passam.
2. No início da sessão, o plugin injeta uma tabela de delegação montada a partir da sua configuração.
3. `relay` pede ao modelo uma passagem em Markdown, gravada numa pasta do seu perfil de usuário.
4. No ponto de troca, o gancho `Stop` (ou o mod) avisa que é hora de trocar. A próxima sessão na mesma pasta recebe o arquivo uma vez.
5. A troca espera os subagentes que ainda não reportaram.

Regras, privacidade e medições: [docs/how-it-works.md](docs/how-it-works.md) (em inglês).

## Projetos relacionados

- O [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide o trabalho em tarefas e delega a agentes especializados. O [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) é um projeto arquivado de regras de fluxo no Claude Code.
- O [auto-handoff](https://github.com/obie/auto-handoff) grava a passagem quando a sessão fica ociosa. O [Pass the Baton](https://github.com/not-modest/passthebaton) escreve e testa documentos de passagem. O sync_relay combina a trava de delegação com um ponto de troca aprendido do histórico local. As medições acima são do sync_relay.

## Contribuição

Relatos de bug, ideias e perguntas entram por [issues](https://github.com/Sync-Labs-team/sync_relay/issues/new/choose). Pull requests de fora não são aceitos. Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Segurança

Relate vulnerabilidades em particular, pelos avisos de segurança do repositório: [SECURITY.md](SECURITY.md).

## Licença

MIT ou Apache-2.0, à sua escolha: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE). Notas de versão: [CHANGELOG.md](CHANGELOG.md).
