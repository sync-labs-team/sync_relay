<div align="center">

<img src="docs/assets/logo.svg" alt="Logo do sync_relay" width="88" />

# sync_relay

[English](README.md) | Português | [Español](README.es.md)

**Orquestração de agentes com continuidade entre sessões.** A sessão principal planeja e delega as tarefas, enquanto os subagentes as executam. Quando o contexto cresce, o trabalho pode ser retomado em uma nova sessão por meio de um arquivo de passagem, tanto no Claude Code quanto no Codex.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Versão mais recente" /></a>
<a href="#licença"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="Licença: MIT ou Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Testado no Windows e no Linux sob WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Feito em Python 3.9 ou mais recente" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Rede: nenhuma chamada" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Plugin para Claude Code" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Plugin para Codex" />

**[Instalação](#instalação) · [Início rápido](#início-rápido) · [Documentação](#documentação) · [Site](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="Uma sessão principal do Claude Code tenta ler um arquivo e o sync_relay nega, então um subagente faz o trabalho; com a troca automática ligada, a linha de estado indica que o ponto de troca foi atingido, o banner exibe uma contagem regressiva de 15 segundos, a passagem é gravada e uma nova sessão abre automaticamente; a sessão nova mostra o resumo da passagem, a contagem de próximos passos e pendências e o aviso da trava" width="880" />

</div>

<!-- s:why -->
## Por que usar

Quando a sessão principal executa as tarefas diretamente, o contexto acumula o conteúdo dos arquivos e as saídas dos comandos. A cada turno, o modelo relê todas essas informações. A compactação automática resume o contexto em um momento que você não controla. O `/clear` inicia uma sessão do zero, mas nossos testes com o Claude Code 2.1.329 mostraram que ele apaga o `/goal` ativo. As tarefas agendadas e o trabalho em segundo plano continuam em execução sem que a nova sessão tenha conhecimento deles.

Com o sync_relay, a sessão principal mantém o plano e distribui as tarefas. Nela, ferramentas de leitura, busca, shell, escrita, web e chamadas MCP são bloqueadas, com exceção de uma pequena lista configurável de operações de leitura permitidas. As tarefas são delegadas a um subagente conforme a tabela de delegação; ele trabalha em seu próprio contexto e retorna um relatório à sessão principal. Quando o contexto cresce mesmo assim, basta enviar `relay` para registrar o andamento do trabalho em um arquivo de passagem. A próxima sessão, no Claude Code ou no Codex, começa com esse arquivo quando são atendidas as [condições de carregamento do arquivo](docs/how-it-works.md). O plugin estima o ponto de troca a partir do seu histórico e limita esse ponto a um valor abaixo do limiar de compactação automática quando ele é conhecido. Há um custo: cada chamada de ferramenta passa por um hook em Python (mediana de 196 ms no Windows com o atalho `python3` da Microsoft Store; 25,5 ms para iniciar o interpretador com o Python do python.org). A trava também pode bloquear ferramentas de que você precisa na sessão principal. O `/relay off` permite desativá-la apenas nessa sessão ([detalhes](docs/how-it-works.md)).

Há outros projetos com propostas semelhantes. O [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide o trabalho em tarefas para agentes especializados, e o [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) é um projeto arquivado de regras de fluxo de trabalho. O [auto-handoff](https://github.com/obie/auto-handoff) grava a passagem quando a sessão fica ociosa, e o [Pass the Baton](https://github.com/not-modest/passthebaton) escreve e testa documentos de passagem. O sync_relay combina uma trava que exige a delegação das tarefas com um ponto de troca calculado a partir do histórico local.

<!-- s:highlights -->
## Destaques

<table>
<tr>
<td width="50%" valign="top">

### A sessão principal planeja e delega as tarefas

Na sessão principal interativa, a trava bloqueia ferramentas de leitura, busca, shell, escrita, web e chamadas MCP, com exceção de uma pequena lista configurável de operações de leitura permitidas. As tarefas são delegadas a um subagente conforme a tabela de delegação editável. Por padrão, `claude -p` e `codex exec` não são bloqueados.

<img src="docs/assets/lock.png" alt="Sessão principal do Claude Code: o hook do sync_relay nega a chamada Edit, e o modelo passa a correção para um subagente em segundo plano" width="100%" />

[Como funciona →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### Uma palavra para trocar de sessão

Digite `relay`. O modelo grava um arquivo de passagem de até 8.000 caracteres. A próxima sessão, aberta pelo mod ou com `/clear` (no Codex, `/new`), carrega esse arquivo quando são atendidas as [condições de carregamento do arquivo](docs/how-it-works.md). Durante 30 minutos, o Claude Code e o Codex podem carregar a passagem gerada um pelo outro na mesma pasta.

<img src="docs/assets/handoff.png" alt="Depois do /relay, uma sessão nova do Claude Code abre sozinha e mostra o resumo da passagem, as contagens de próximos passos e pendências e o aviso da trava" width="100%" />

[Documentação →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Resumo de sessão adaptado ao celular

A partir da versão 0.3.0, a nova sessão mostra duas ou três linhas curtas após o `/clear`, uma por seção, porque o app Remote Control adiciona um prefixo a cada linha. Veja o resumo sem passagem no Claude Code:

<img src="docs/assets/recap.png" alt="Depois do /clear sem passagem, a sessão nova mostra as contagens da sessão que terminou, as tarefas em aberto, começando pela que está em andamento e o aviso da trava" width="100%" />

[Documentação →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### Ponto de troca calculado com base no histórico

O plugin usa as contagens de tokens das transcrições locais para estimar em que ponto vale a pena trocar de sessão. Se você não definir `threshold_tokens`, o plugin aplica um mínimo de 150.000 tokens de crescimento ao valor estimado. O ponto de troca é limitado a um valor abaixo do limiar de compactação automática: `piso + min(D, 0.8 x (C - piso))`. No Claude Code com o mod, o banner sugere a troca nesse ponto. Com o modo automático ligado (`/relay auto`), a troca ocorre sem intervenção do usuário.

<img src="docs/assets/banner.png" alt="O banner exibido após atingir o ponto de troca, com Switch session, Later e o botão de troca automática; a linha de estado mostra sync-relay: auto off · 9k of 5k, com um limiar de teste de 5k" width="100%" />

[Documentação →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Estado do trabalho que o `/clear` não preserva

A passagem registra o `/goal` na íntegra, todas as tarefas agendadas e os comandos ou agentes ainda em execução em segundo plano. Antes da troca, o plugin espera que os subagentes pendentes ou em execução terminem. A opção **Trocar mesmo assim** dispensa essa espera.

<img src="docs/assets/wait.png" alt="Depois do /relay, o banner indica que ainda falta 1 agente terminar antes de gravar a passagem, com um botão Cancel, enquanto o subagente ainda roda" width="100%" />

[Documentação →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### Nenhuma chamada de rede

Por padrão, os arquivos de passagem ficam em uma pasta do seu perfil de usuário, fora do repositório. Após 7 dias, o plugin exclui seus próprios arquivos da pasta padrão.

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
<summary>A partir de um clone local</summary>

Clone o repositório e execute os comandos na raiz:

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

Requer Python 3.9 ou superior, disponível como `python3` no `PATH`. No Codex, revise e aprove os hooks do plugin em `/hooks`; antes da aprovação, o Codex os ignora. Se estiver atualizando a versão 0.2.1, siga primeiro os [passos de migração](docs/faq.md#how-do-i-upgrade-from-021).

No Claude Code, o nome técnico do plugin é `sync-relay`, com hífen, para atender às exigências da validação estrita e da sincronização de catálogos pelo Claude.ai. A marca, as pastas e os manifestos do Codex continuam usando `sync_relay`.

<!-- s:quickstart -->
## Início rápido

```text
relay      a mensagem inteira: o modelo grava a passagem
/clear     só sem o mod (no Codex, /new). A sessão nova começa com a passagem
```

Depois de instalar o plugin, abra uma sessão como de costume. A sessão principal passa a delegar as tarefas. Quando o contexto crescer, envie `relay`. No Claude Code com o mod, a próxima sessão abre automaticamente assim que a passagem é gravada. No Claude Code sem o mod, envie em seguida `/clear`. No Codex, use `/new`. No Claude Code, o `/relay auto` automatiza todo o processo ao atingir o ponto de troca.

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

Qualquer outro argumento exibe as instruções de uso. Os comandos digitados não diferenciam maiúsculas de minúsculas e aceitam `/` no início. Exemplo de linha de estado: `sync-relay: auto desligado · 45k de 150k`. O primeiro número indica o crescimento do contexto em relação ao piso da sessão; o segundo, o ponto de troca, também em relação ao piso (ou `medindo`, `trocando…`). O botão fixo mostra `relay auto: ligado` / `desligado`. O modo da sessão é definido apenas por uma mensagem sua, nunca por uma chamada de ferramenta. O plugin não distingue um prompt agendado (`/loop`) de uma mensagem digitada por você.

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

No início da sessão, o plugin inclui no contexto uma tabela de delegação montada a partir da sua configuração (cinco camadas: consulta, avaliação técnica, implementação, depuração complexa e planejamento). O hook `PreToolUse` bloqueia ferramentas de trabalho na sessão principal interativa, mas libera subagentes e automação. Se o plugin não conseguir identificar a sessão, não bloqueia as ferramentas (falha aberta). O `relay` solicita ao modelo que grave uma passagem em Markdown na pasta de passagens. O `SessionStart` da próxima sessão carrega o arquivo uma única vez, em até 30 minutos. O Claude Code carrega a passagem após o `/clear` no mesmo processo ou aceita uma passagem do Codex na mesma pasta. O Codex carrega a passagem mais recente da mesma pasta. O arquivo aparece no início do contexto adicionado, que tem até 9.000 caracteres. O hook `Stop` (ou a linha de estado do mod) emite um aviso ao atingir o ponto de troca. A troca aguarda a conclusão dos subagentes pendentes ou em execução. Consulte as condições de carregamento, regras de privacidade e medições em [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuração

As duas CLIs usam o mesmo arquivo JSON. Por padrão, ele fica em `%APPDATA%\sync_relay\config.json` no Windows e em `~/.config/sync_relay/config.json` nos demais sistemas. Você pode alterar esse caminho com `SYNC_RELAY_CONFIG` ou `XDG_CONFIG_HOME`. Todas as chaves são opcionais. Exemplo de configuração só com lembretes e ponto de troca fixo em 150.000 tokens acima do piso da sessão:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

Cada repositório pode definir os comandos permitidos em `.claude/sync_relay.json`. Cada item deve conter um único comando simples, sem `|`, `;`, `&`, redirecionamento, crase, `$`, aspas, barra invertida nem curinga ([detalhes](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Chaves principais e valores padrão</summary>

| Chave | Valor padrão | O que faz |
|---|---|---|
| `mode` | `enforce` | `enforce` bloqueia ferramentas de trabalho na sessão principal; `remind` apenas emite lembretes; `off` desativa os dois. |
| `threshold_tokens` | estimado (no mínimo 150000) | Crescimento fixo que dispara a troca. Quando definido na configuração, tem prioridade sobre o valor aprendido. |
| `adaptive` | `true` | Estima o ponto de troca a partir das contagens numéricas das suas transcrições, apenas localmente. |
| `auto` | `false` | Inicia a sessão com a troca automática ligada (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` ou `es`. `auto` usa a chave `language` do Claude Code ou, na ausência dela, o idioma do sistema. |
| `recap` | `true` | `/clear` sem passagem (Claude Code) mostra as contagens e tarefas em aberto da sessão anterior. |
| `recap_context` | `false` | Inclui também esse resumo, identificado como histórico, no contexto da nova sessão. Com isso, o resumo chega ao provedor do modelo. |
| `read_commands` | lista inicial curta | Comandos que a sessão principal pode executar com a trava ativa (`git status`, `ls`, `cat` de arquivo pequeno...). Ajuste a lista conforme necessário. |

Todas as chaves, padrões e variáveis de ambiente: [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agentes

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agente | Recursos disponíveis | Verificação |
|---|---|---|
| Claude Code 2.1.323 ou superior | hooks (trava, tabela de delegação, passagem, aviso no `Stop` e resumo do `/clear`) e o mod: `/relay`, botão de troca automática e linha de estado | apenas testes de instalação e do mod no Windows em versões candidatas anteriores da 0.3.0; sem validação ao vivo do commit da release |
| Codex CLI 0.172.0 | os mesmos hooks, exceto `SessionEnd`, após aprovação em `/hooks`; envie `relay` como mensagem e depois `/new`; sem mod e sem resumo quando não há passagem | apenas testes de instalação e reprodução dos hooks no Windows em versões candidatas anteriores da 0.3.0; sem validação ao vivo na TUI; a suíte Linux não foi executada no commit da release |

As suítes de testes em Python e do mod passaram no Ubuntu 24.04.5 LTS sob WSL2 no commit anterior `81a6ef3`. Não houve verificação no Linux nativo (fora do WSL2) nem no macOS.

<!-- s:measurements -->
## Medições

Cada chamada de ferramenta passa por um hook em Python. No Git Bash, no Windows, a mediana foi de 196 ms com o atalho `python3` da Microsoft Store. Só a inicialização do interpretador levou 115,6 ms com esse atalho, contra 25,5 ms com o Python do python.org. Com o módulo de aprendizado ativo, o início da sessão levou 0,215 s e 0,242 s no percentil 90, em duas rodadas.

<details>
<summary>Tabela completa e condições</summary>

| Medida | Resultado |
|---|---|
| Custo do hook `PreToolUse`, 50 chamadas no Git Bash no Windows, `python3` = atalho da Microsoft Store | mediana de 196 ms (percentil 90 de 225 ms) |
| Apenas a inicialização do interpretador: atalho da Store em comparação com o Python do python.org | 115,6 ms contra 25,5 ms |
| Início de sessão com o módulo de aprendizado, 60 execuções reais do `SessionStart`, 300 transcrições sintéticas (319 MB) | percentil 90 de 0,215 s e 0,242 s (0.1.1: 0,150 s e 0,202 s) |
| O que o `/clear` mantém, `claude -p` 2.1.329 | apaga o `/goal`; mantém tarefas agendadas e trabalho em segundo plano |

</details>

<details>
<summary>Como o módulo de aprendizado estima o custo da troca de sessão</summary>

Uma nova sessão não começa do zero. Em 7 execuções do Claude Code 2.1.328 (`claude -p`, haiku e opus), quase todo o prefixo de cerca de 70.000 tokens veio do cache. Na primeira mensagem, foram gravados em cache entre 0 e cerca de 68.000 tokens. O módulo de aprendizado usa as proporções entre os preços publicados pelos provedores para estimar o custo e mede o piso e o custo de abertura na primeira resposta de cada sessão. Em incrementos de 10.000 tokens, o módulo busca o menor crescimento do contexto em que o percentil 25 da economia cobre o custo da troca (pelo menos 8 sessões devem atingir esse valor). Não medimos como esses tokens são contabilizados nas cotas de assinatura. Fórmula, preços e premissas: [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Limites

- A trava mantém o modelo focado na tarefa, mas não é um sandbox de segurança. Um subagente pode gravar qualquer arquivo, inclusive o que define o modo da sessão. Um prompt agendado (`/loop`) pode enviar `relay off`. Mais em [SECURITY.md](SECURITY.md).
- A trava depende de sinais que as CLIs não documentam (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, o `originator` e o `source` do Codex). Se uma atualização da CLI deixar de fornecer esses sinais, a trava fica desligada naquela sessão. Se o `agent_id` deixar de existir, os subagentes serão bloqueados: use `SYNC_RELAY_MODE=off` até a atualização do plugin.
- O resumo sem passagem está disponível apenas no Claude Code e dispõe de 0,9 s dos 1,5 s que o `SessionEnd` reserva para todos os hooks. Por isso, transcrições muito longas podem ficar sem resumo. Só aparecem tarefas no resumo quando a sessão tem as ferramentas de tarefa. Algumas sessões abrem sem elas; para ativá-las, configure o `~/.claude/settings.json` com `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- A passagem entra no contexto da nova sessão e chega ao provedor do modelo. O mesmo ocorre com o resumo quando `recap_context` está ligado. Uma passagem pode citar clientes ou projetos. Por padrão, ela fica no seu perfil de usuário, e o Codex pode ler a passagem do Claude Code na mesma pasta durante 30 minutos.
- O mod usa a API de mods do Claude Code, que ainda está em acesso antecipado e pode sofrer alterações.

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

Antes de abrir uma issue, consulte as existentes. Há formulários específicos nas [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose) para relatar bugs, sugerir melhorias ou fazer perguntas. Não aceitamos pull requests de colaboradores externos: um relato bem documentado ajuda mais do que um patch que não poderíamos integrar ([CONTRIBUTING.md](CONTRIBUTING.md)). Relate vulnerabilidades em particular, conforme o [SECURITY.md](SECURITY.md), nunca em uma issue pública. Agentes de programação que trabalham neste repositório devem ler o [AGENTS.md](AGENTS.md).

<!-- s:license -->
## Licença

MIT ou Apache-2.0, à sua escolha: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
