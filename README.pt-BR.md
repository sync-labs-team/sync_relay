<div align="center">

<img src="docs/assets/logo.svg" alt="Logo do sync_relay" width="88" />

# sync_relay

[English](README.md) | Português | [Español](README.es.md)

**Orquestração de agentes que segue para a próxima sessão.** A sessão principal planeja e delega, os subagentes executam e, quando o contexto cresce, um arquivo de passagem leva o trabalho para uma sessão nova, no Claude Code e no Codex.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Versão mais recente" /></a>
<a href="#licença"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="Licença: MIT ou Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Testado no Windows e no Linux sob WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Feito em Python 3.9 ou mais recente" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Rede: nenhuma chamada" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Plugin para Claude Code" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Plugin para Codex" />

**[Instalação](#instalação) · [Início rápido](#início-rápido) · [Documentação](#documentação) · [Site](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="Uma sessão principal do Claude Code tenta ler um arquivo e o sync_relay nega, então um subagente faz o trabalho; com a troca automática ligada, a linha de estado chega ao ponto de troca, a faixa conta 15 segundos, grava a passagem e abre sozinha uma sessão nova; a sessão nova mostra o resumo da passagem, a contagem de próximos passos e pendências e o aviso da trava" width="880" />

</div>

<!-- s:why -->
## Por que usar

Uma sessão principal que faz o trabalho por conta própria enche o contexto com conteúdo de arquivo e saída de comando, e cada turno seguinte relê tudo isso. A compactação automática resume num ponto que você não escolhe. O `/clear` começa do zero, mas medimos no Claude Code 2.1.329 que ele apaga o `/goal` ativo, enquanto as tarefas agendadas e o trabalho em segundo plano continuam rodando sem que a sessão nova saiba deles.

O sync_relay faz da sessão principal uma orquestradora. Ela guarda o plano e distribui o trabalho: leitura, busca, shell, escrita, web e chamadas MCP são negadas ali, salvo uma lista curta de leituras que você configura, e vão para um subagente escolhido por uma tabela de delegação, que trabalha no próprio contexto e devolve um relato. Quando o contexto cresce mesmo assim, uma palavra, `relay`, grava o estado do trabalho num arquivo de passagem, e a próxima sessão começa com ele quando as [regras de entrega](docs/how-it-works.md) são cumpridas, no Claude Code ou no Codex. O ponto de troca é aprendido do seu próprio histórico e cai antes da compactação automática quando o limite é conhecido. O custo: toda chamada de ferramenta passa por um gancho em Python (mediana de 196 ms no Windows com o atalho `python3` da Microsoft Store; 25,5 ms de interpretador com o Python do python.org), e a trava nega ferramentas que às vezes você quer na sessão principal, por isso o `/relay off` a desliga numa sessão ([detalhes](docs/how-it-works.md)).

Projetos parecidos: o [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide o trabalho em tarefas para agentes especializados, o [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) é um projeto arquivado de regras de fluxo, o [auto-handoff](https://github.com/obie/auto-handoff) grava a passagem quando a sessão fica ociosa e o [Pass the Baton](https://github.com/not-modest/passthebaton) escreve e testa documentos de passagem. O sync_relay junta uma trava de delegação com um ponto de troca aprendido do histórico local.

<!-- s:highlights -->
## Destaques

<table>
<tr>
<td width="50%" valign="top">

### A sessão principal só orquestra

Leitura, busca, shell, escrita, web e chamadas MCP são negadas na sessão principal interativa, salvo uma lista curta de leituras que você configura, e vão para um subagente, conforme uma tabela de delegação que você pode editar. Por padrão, `claude -p` e `codex exec` não são bloqueados.

<img src="docs/assets/lock.png" alt="Sessão principal do Claude Code: o hook do sync_relay nega a chamada Edit, e o modelo passa a correção para um subagente em segundo plano" width="100%" />

[Como funciona →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### Uma palavra para trocar de sessão

Digite `relay`. O modelo grava uma passagem de até 8.000 caracteres, e a sessão que abre em seguida, pelo mod ou com `/clear` (no Codex, `/new`), começa com ela quando as [regras de entrega](docs/how-it-works.md) são cumpridas. O Claude Code e o Codex pegam a passagem um do outro na mesma pasta por 30 minutos.

<img src="docs/assets/handoff.png" alt="Depois do /relay, uma sessão nova do Claude Code abre sozinha e mostra o resumo da passagem, as contagens de próximos passos e pendências e o aviso da trava" width="100%" />

[Documentação →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Um resumo que dá para ler no celular

Novo na 0.3.0. Depois do `/clear`, a sessão nova mostra duas ou três linhas curtas, uma por seção, porque o app Remote Control põe um prefixo em cada linha. Sem passagem (Claude Code):

<img src="docs/assets/recap.png" alt="Depois do /clear sem passagem, a sessão nova mostra as contagens da sessão que terminou, as tarefas abertas com a que está em andamento primeiro e o aviso da trava" width="100%" />

[Documentação →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### Ponto de troca aprendido do seu histórico

O plugin lê contagens de tokens nas transcrições locais e aprende onde a troca compensa. O ponto tem teto antes da compactação automática: `piso + min(D, 0.8 x (C - piso))`. No Claude Code com o mod, a faixa oferece a troca nesse ponto e, com o modo automático ligado (`/relay auto`), a realiza sozinha.

<img src="docs/assets/banner.png" alt="A faixa depois do ponto de troca, com Switch session, Later e o botão do auto; a linha de estado mostra sync-relay: auto off · 9k of 5k, com um limiar de teste de 5k" width="100%" />

[Documentação →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Leva o que o `/clear` deixa para trás

A passagem guarda o `/goal` palavra por palavra, cada tarefa agendada e cada comando ou agente que ainda roda em segundo plano. A troca espera os subagentes ainda pendentes ou rodando; **Trocar mesmo assim** pula a espera.

<img src="docs/assets/wait.png" alt="Depois do /relay, a faixa espera 1 agente terminar antes de gravar a passagem, com um botão Cancel, enquanto o subagente ainda roda" width="100%" />

[Documentação →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### Nenhuma chamada de rede

Por padrão, as passagens ficam numa pasta do seu perfil de usuário, fora do repositório, e o plugin apaga os próprios arquivos da pasta padrão depois de 7 dias.

[Documentação →](docs/how-it-works.md#privacy)

</td>
</tr>
</table>

<!-- s:install -->
## Instalação

Claude Code:

```sh
claude plugin marketplace add sync-labs-team/plugins
claude plugin install sync-relay@sync-labs
```

Codex:

```sh
codex plugin marketplace add sync-labs-team/plugins
codex plugin add sync_relay@sync-labs
```

<details>
<summary>Por checkout local</summary>

Clone o repositório e rode os comandos na raiz dele:

```sh
git clone https://github.com/sync-labs-team/sync_relay
cd sync_relay
```

Claude Code:

```sh
claude plugin marketplace add ./
claude plugin install sync-relay@sync-relay
```

Codex:

```sh
codex plugin marketplace add .
codex plugin add sync_relay@sync_relay
```
</details>

Requer Python 3.9 ou mais novo como `python3` no `PATH`. No Codex, revise e aprove os ganchos do plugin em `/hooks`; até lá o Codex os ignora. Vindo da 0.2.1: siga antes os [passos de migração](docs/faq.md#how-do-i-upgrade-from-021).

No Claude Code o nome técnico é `sync-relay`, com hífen, que a validação estrita e a sincronização de catálogos pelo Claude.ai exigem. A marca, as pastas e os manifestos do Codex continuam `sync_relay`.

<!-- s:quickstart -->
## Início rápido

```text
relay      a mensagem inteira: o modelo grava a passagem
/clear     só sem o mod (no Codex, /new). A sessão nova começa com a passagem
```

Instale e abra uma sessão como de costume: a sessão principal passa a delegar. Quando o contexto crescer, mande `relay`. No Claude Code com o mod, a sessão nova abre sozinha assim que a passagem é gravada; sem o mod, e no Codex, mande em seguida `/clear` (no Codex, `/new`). No Claude Code, o `/relay auto` faz a troca inteira sozinho no ponto de troca.

<!-- s:commands -->
## Comandos

```text
# Claude Code, pelo mod
/relay              grava a passagem e abre a sessão nova agora
/relay auto         liga ou desliga a troca automática (lembra entre sessões)
/relay status       modo da trava, auto, contexto, ponto de troca, pasta das passagens
/relay learn        lê seu histórico agora e aprende o ponto de troca
/relay button       mostra ou esconde o botão fixo (a linha de estado fica)
/relay off          trava desligada só nesta sessão; também remind, on

# Digitado como a mensagem inteira: Codex, e Claude Code sem o mod
relay               grava a passagem; depois /clear (no Codex, /new)
relay learn         o mesmo que /relay learn
relay off           o mesmo que /relay off; também relay remind, relay on
```

<details>
<summary>Linha de estado, botão e modo da sessão</summary>

Qualquer outro argumento mostra o uso. Os comandos digitados ignoram maiúsculas e aceitam `/` no começo. A linha de estado fica assim: `sync-relay: auto desligado · 45k de 150k`, o crescimento acima do piso da sessão e depois o ponto de troca acima do piso (ou `medindo`, `trocando…`). O botão fixo mostra `relay auto: ligado` / `desligado`. O modo da sessão vem só da sua mensagem, nunca de uma chamada de ferramenta; um prompt agendado (`/loop`) não se distingue de um digitado por você.

</details>

<!-- s:how -->
## Como funciona

```mermaid
flowchart LR
    U["seu pedido"] --> M["sessão principal"]
    M -- "Agent, tarefas, menu, leitura pequena" --> M
    M -- "leitura, busca, shell, escrita, web, MCP" --> X["negada pelo PreToolUse"] --> S["subagente, pela tabela de delegação"]
    M -- "relay, ou o ponto de troca" --> H["arquivo de passagem, até 8.000 caracteres"]
    H -- "/clear ou /new" --> N["sessão nova: passagem + resumo"]
    M -- "/clear sem passagem, Claude Code" --> R["resumo: contagens + tarefas abertas"]
```

No início da sessão o plugin injeta uma tabela de delegação montada a partir da sua configuração (cinco camadas: consulta, julgamento técnico, implementação, depuração difícil, plano). No `PreToolUse` ele nega ferramentas de trabalho na sessão principal interativa; subagentes e automação passam, e, se o plugin não consegue saber em que sessão está, não bloqueia (falha aberta). O `relay` pede ao modelo uma passagem em Markdown na pasta das passagens; o `SessionStart` da próxima sessão a pega uma vez, em até 30 minutos (no Claude Code, depois do `/clear` no mesmo processo, ou uma passagem do Codex da mesma pasta; no Codex, a mais recente da mesma pasta), e a põe em primeiro lugar num contexto de no máximo 9.000 caracteres. O gancho `Stop` (ou a linha de estado do mod) avisa no ponto de troca; a troca espera os subagentes ainda pendentes ou rodando. Regras de entrega, privacidade e medições: [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuração

Um arquivo JSON para as duas CLIs. Por padrão ele fica em `%APPDATA%\sync_relay\config.json` no Windows e em `~/.config/sync_relay/config.json` nos outros; `SYNC_RELAY_CONFIG` ou `XDG_CONFIG_HOME` mudam o lugar. Toda chave é opcional. Só lembretes, com troca fixa em 150.000 tokens acima do piso da sessão:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

Um repositório pode liberar os próprios comandos em `.claude/sync_relay.json`. Cada item tem de ser UM comando simples, sem `|`, `;`, `&`, redirecionamento, crase, `$`, aspas, barra invertida nem curinga ([detalhes](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Chaves principais e padrões</summary>

| Chave | Padrão | O que faz |
|---|---|---|
| `mode` | `enforce` | `enforce` bloqueia ferramentas de trabalho na sessão principal, `remind` só lembra, `off` não faz nenhum dos dois. |
| `threshold_tokens` | aprendido (150000 até haver histórico) | Crescimento fixo que dispara a troca; escrito, vale mais que o aprendido. |
| `adaptive` | `true` | Aprende o ponto de troca das suas transcrições (só números, local). |
| `auto` | `false` | Começar com a troca automática ligada (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` ou `es`. `auto` segue a chave `language` do Claude Code e depois o sistema. |
| `recap` | `true` | `/clear` sem passagem (Claude Code) mostra contagens e tarefas abertas da sessão que acabou. |
| `recap_context` | `false` | Também põe esse resumo, marcado como histórico, no contexto da sessão nova, o que o envia ao provedor do modelo. |
| `read_commands` | uma semente pequena | Comandos que a sessão principal travada pode rodar (`git status`, `ls`, `cat` de arquivo pequeno...). É um ponto de partida: ajuste. |

Todas as chaves, padrões e variáveis de ambiente: [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agentes

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agente | O que recebe | Conferido |
|---|---|---|
| Claude Code 2.1.323 ou mais novo | ganchos (trava, tabela de delegação, passagem, aviso no `Stop`, resumo do `/clear`) e o mod: `/relay`, o botão auto, a linha de estado | só testes: instalação e testes do mod no Windows em candidatos anteriores da 0.3.0; sem validação ao vivo do commit da release |
| Codex CLI 0.172.0 | os mesmos ganchos, menos o `SessionEnd`, depois de aprovados em `/hooks`; `relay` digitado como mensagem, depois `/new`; sem mod e sem resumo quando não há passagem | só testes: instalação e replay dos ganchos no Windows em candidatos anteriores da 0.3.0; sem validação no TUI ao vivo; a suíte no Linux não rodou no commit da release |

As suítes Python e do mod passaram no Ubuntu 24.04.5 LTS sob WSL2 no commit anterior `81a6ef3`. Linux nativo fora do WSL2 e macOS não foram verificados.

<!-- s:measurements -->
## Medições

Toda chamada de ferramenta passa por um gancho em Python. Pelo Git Bash no Windows, a mediana foi de 196 ms com o atalho `python3` da Microsoft Store, e só a partida do interpretador levou 115,6 ms com esse atalho contra 25,5 ms com o Python do python.org. O início de sessão com o aprendiz levou 0,215 s e 0,242 s no percentil 90, em duas rodadas.

<details>
<summary>Tabela completa e condições</summary>

| Medida | Resultado |
|---|---|
| Custo do gancho `PreToolUse`, 50 chamadas pelo Git Bash no Windows, `python3` = atalho da Microsoft Store | mediana de 196 ms (percentil 90 de 225 ms) |
| Só a partida do interpretador: atalho da Store contra Python do python.org | 115,6 ms contra 25,5 ms |
| Início de sessão com o aprendiz, 60 execuções reais do `SessionStart`, 300 transcrições sintéticas (319 MB) | percentil 90 de 0,215 s e 0,242 s (0.1.1: 0,150 s e 0,202 s) |
| O que o `/clear` mantém, `claude -p` 2.1.329 | apaga o `/goal`; mantém tarefas agendadas e trabalho em segundo plano |

</details>

<details>
<summary>Como o aprendiz calcula o preço de uma troca</summary>

Uma sessão nova não começa do zero: em 7 execuções do Claude Code 2.1.328 (`claude -p`, haiku e opus), um prefixo de cerca de 70.000 tokens veio quase todo do cache, e entre 0 e cerca de 68.000 tokens foram gravados em cache na primeira mensagem. O aprendiz usa as razões de preço publicadas pelos provedores como aproximação de custo, mede o piso e o custo de abertura na primeira resposta de cada sessão e escolhe o menor crescimento, em passos de 10.000, em que o percentil 25 da economia cobre o custo da troca (pelo menos 8 sessões precisam chegar lá). Não medimos como as cotas de assinatura pesam esses tokens. Fórmula, preços e premissas: [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Limites

- A trava mantém o modelo na tarefa; não é sandbox. Um subagente pode gravar qualquer arquivo, inclusive o arquivo de modo da sessão, e um prompt agendado (`/loop`) pode mandar `relay off`. Mais em [SECURITY.md](SECURITY.md).
- A trava lê sinais que as CLIs não documentam (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, o `originator` e o `source` do Codex). Se uma atualização da CLI os esconder, a trava fica desligada naquela sessão; se o `agent_id` sumir, os subagentes seriam negados: use `SYNC_RELAY_MODE=off` até o plugin ser atualizado.
- O resumo sem passagem existe só no Claude Code e tem 0,9 s dos 1,5 s que o `SessionEnd` divide entre todos os ganchos, então uma transcrição muito longa pode ficar sem resumo. Ele só lista tarefas quando a sessão tem as ferramentas de tarefa; algumas sessões abrem sem elas, então ligue-as no `~/.claude/settings.json` com `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- A passagem, e o resumo com `recap_context` ligado, entram no contexto da sessão nova e chegam ao provedor do modelo. Uma passagem pode citar clientes ou projetos; por padrão ela fica no seu perfil de usuário, e o Codex pode ler uma passagem do Claude Code na mesma pasta por 30 minutos.
- O mod usa a API de mods do Claude Code, que está em acesso antecipado e pode mudar.

<!-- s:docs -->
## Documentação

- [Como funciona](docs/how-it-works.md)
- [Configuração](docs/configuration.md)
- [Perguntas frequentes](docs/faq.md)
- [README do plugin](plugins/sync_relay/README.md)
- [Changelog](CHANGELOG.md)
- [Política de segurança](SECURITY.md)

<!-- s:contributing -->
## Como contribuir

Bugs, ideias e perguntas são bem-vindos como [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose), com um formulário para cada; procure nas existentes antes. Pull requests de fora não são aceitos: um bom relato ajuda mais que um patch que não poderíamos mesclar ([CONTRIBUTING.md](CONTRIBUTING.md)). Vulnerabilidades vão em particular pelo [SECURITY.md](SECURITY.md), nunca numa issue pública. Agentes de código trabalhando aqui: leiam o [AGENTS.md](AGENTS.md).

<!-- s:license -->
## Licença

MIT ou Apache-2.0, à sua escolha: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
