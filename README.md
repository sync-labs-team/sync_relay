# sync_relay

English | [Português](README.pt-BR.md) | [Español](README.es.md)

![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue) ![Version 0.3.0](https://img.shields.io/badge/version-0.3.0-informational) ![CLI: Claude Code | Codex (validation pending)](https://img.shields.io/badge/CLI-Claude%20Code%20%7C%20Codex%20(validation%20pending)-lightgrey)

Keeps your main coding session on orchestration, sends the work to subagents, and moves a long session to a fresh one with a handoff file before the context gets expensive.

## Install

Run these commands from the root of this checkout.

Upgrading from 0.2.1? Follow the [migration steps](docs/faq.md#how-do-i-upgrade-from-021) first, especially if Codex already runs the standalone setup hook.

Claude Code:

```sh
claude plugin marketplace add ./
claude plugin install sync-relay@sync-relay
```

Codex (full live TUI validation of this candidate is pending, see [Supported CLIs](#supported-clis)):

```sh
codex plugin marketplace add .
codex plugin add sync_relay@sync_relay
```

Needs Python 3.9 or newer as `python3` on your PATH. Claude Code also gets the `/relay` command, a button and a status line. In Codex, review and approve the plugin hooks in `/hooks`.

On Claude Code the technical name is the kebab-case `sync-relay` (id `sync-relay@sync-relay`), which strict validation and Claude.ai marketplace sync require. The brand, the folders and the Codex manifests stay `sync_relay`. See the [FAQ](docs/faq.md) for removal and upgrades.

## Highlights

- The main session only orchestrates: reads, searches, shell, writes, web and MCP calls go to a subagent from a delegation table you can edit. `claude -p` and `codex exec` are never blocked.
- One word, `relay`, writes the state of the work to a file and the next session in the same directory starts with it. The file carries your `/goal`, scheduled tasks and background work, which `/clear` would otherwise drop or leave dangling.
- The plugin learns when to switch from local session history and caps that point before auto-compaction when the limit is known. The cost calculation and its assumptions are in [docs/how-it-works.md](docs/how-it-works.md).
- Hooks cost about 196 ms per call on Windows with the Microsoft Store `python3` shortcut, and about 26 ms of interpreter time with python.org Python.
- The plugin makes no network calls. It stores handoffs under your user profile and caps them at 9,000 characters. It removes its own handoff files in the default folder after seven days.
- `/clear` without a handoff (Claude Code): the screen shows a header with counts and up to 5 open tasks (the Remote Control app prefixes every line) of the session that ended. `"recap": false` turns it off; `"recap_context": true` also puts it, marked as history, in the new session's context, which sends it to the model provider. Codex has no such recap.

## Quickstart

1. Install the plugin (above) and start a session as usual. The main session now delegates.
2. When the context grows, type the word `relay` alone as the message (on Claude Code, `/relay` works too). The model writes the handoff.
3. Type `/clear` (Codex: `/new`). The new session starts with the handoff.

On Claude Code, `/relay` does steps 2 and 3 for you, and `/relay auto` does them by itself at the switch point.

## Commands

| Command | What it does |
|---|---|
| `/relay` | Writes the handoff and opens the new session now (Claude Code). |
| `/relay auto` | Turns the automatic switch on or off. Remembered between sessions. |
| `/relay button` | Shows or hides the fixed button `sync_relay auto: on` or `sync_relay auto: off` (pt-BR: `ligado/desligado`; es: `activado/desactivado`). Remembered between sessions. The status line stays. |
| `/relay status` | Lock mode and where it comes from (this session, `SYNC_RELAY_MODE`, config file, default), auto, current context, switch point and where it comes from, handoff folder. |
| `/relay learn` | Reads your history now and learns the switch point (the same as sending the message `relay learn`, which also works on Codex). |
| `/relay off` | Lock and reminders off for THIS session only. No restart. |
| `/relay remind` | Only the reminder for this session; nothing is blocked. |
| `/relay on` | The lock back on for this session. |
| `relay` | The whole message. Same as `/relay`, and the way to do it on Codex (then `/new`) or on Claude Code without the mod. |
| `relay off`, `relay remind`, `relay on` | The whole message (case ignored, a leading `/` allowed). Same as the three commands above; this is how to do it without the mod and on Codex. It comes from your own message, never from a tool call; a scheduled prompt (`/loop`) cannot be told apart from one you typed. |

Any other argument prints the usage. The status line next to your own reads like `sync_relay: auto off · 45k of 150k` (or `measuring`, `switching…`).

## Supported CLIs

| CLI | Status |
|---|---|
| Claude Code 2.1.323 or newer | Local installation and mod tests verified on Windows in earlier 0.3.0 candidates. |
| Codex CLI 0.172.0 | Local installation and hook replay verified on Windows in earlier 0.3.0 candidates. Full validation of this candidate in a live TUI session is pending. |
| Linux (Ubuntu 24.04.5 LTS under WSL2) | Python and mod suites passed on the earlier commit `81a6ef3`; this candidate still needs qualification. |
| Native Linux outside WSL2 and macOS | Not verified. |

In earlier live Codex QA, the recovered handoff summary appeared in the first turn. Display before the first prompt has not been verified.

## Configuration

One JSON file for both CLIs: `%APPDATA%\sync_relay\config.json` on Windows, `~/.config/sync_relay/config.json` elsewhere. Every key is optional. All keys, defaults and environment variables: [docs/configuration.md](docs/configuration.md).

For reminders with a fixed threshold of 150,000 tokens above the session floor, use `{"mode":"remind","threshold_tokens":150000}`.

| Key | Default | What it does |
|---|---|---|
| `mode` | `enforce` | `enforce` blocks work tools in the main session, `remind` only reminds, `off` does neither. |
| `threshold_tokens` | learned (150000 until there is history) | Fixed growth that triggers the switch; written, it wins over the learned one. |
| `adaptive` | `true` | Learn the growth that triggers the switch from your own transcripts (numbers only, local). `false` returns to the fixed rule. |
| `button` | `true` | Show the fixed button (Claude Code). |
| `auto` | `false` | Start with the automatic switch on (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` or `es`. With `auto` the language follows Claude Code's `language` setting, then the system. Order and details: [docs/configuration.md](docs/configuration.md). |
| `recap` | `true` | `/clear` without a handoff (Claude Code) shows counts and the open tasks of the session that ended. `false` reads and keeps nothing. |
| `recap_context` | `false` | Also puts that recap, marked as history, in the new session's context (it goes to the model provider). |
| `handoff_dir` | per user | Where the handoff files go. |
| `routing` | see docs | Agent, model and effort per layer and CLI. |
| `allow_reads` | `true` | `false` turns off the read exception below. |
| `read_commands` | a small seed | Command patterns the locked main session may run. A starting point, adjust it to your context. |

To turn the lock off for one session, type `/relay off` (or just `relay off`). No restart.

The main session may also run a few harmless commands (`git status`, `ls`, `cat` of a small file...) and `Read` a small file. That list is only a seed in `read_commands`; replace it, extend it, or empty it with `[]`. A repository can add its own with `.claude/sync_relay.json`. The one fixed rule: the whole command must be ONE simple command, with no `|`, `;`, `&`, redirection, backtick, `$`, line break, quote, backslash or glob, and the first word of a pattern is literal. `cat`, `head` and `tail` only read an existing regular file within the size limit. Details: [docs/configuration.md](docs/configuration.md).

### Task tools in Claude Code

Some Claude Code sessions start without the task tools (`TaskCreate`, `TaskUpdate`): for example, a normal terminal session on a newer model. The `/clear` recap lists the open tasks of the session that ended, and `continue` recreates them, so both need those tools. Turn them on in `~/.claude/settings.json` (inside the `env` block if you already have one) and start a new session:

```json
{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }
```

Without them the `/clear` recap without a handoff shows only your last request, and, only with `recap_context` on (off by default: the recap is then for the screen alone), the model writes the open steps as a text list instead of tasks. With the default, `continue` does not bring the steps back.

## How it works

```mermaid
flowchart LR
  A[Main session] -->|work tools denied| B[Subagent]
  A -->|relay| C[Handoff file]
  C -->|/clear or /new| D[New session]
```

1. `PreToolUse` denies work tools in the main interactive session. Subagents and automation pass.
2. At session start the plugin injects a delegation table built from your config.
3. `relay` asks the model for a Markdown handoff, written to a folder in your user profile.
4. At the switch point, the `Stop` hook (or the mod) tells you to switch. The next session in the same directory gets the file once.
5. The switch waits for subagents that have not reported yet.

Rules, privacy and measurements: [docs/how-it-works.md](docs/how-it-works.md).

## Related projects

- [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) breaks work into tasks and delegates them to specialized agents. [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) is an archived Claude Code workflow policy project.
- [auto-handoff](https://github.com/obie/auto-handoff) writes a handoff when a session has been idle. [Pass the Baton](https://github.com/not-modest/passthebaton) writes and tests handoff documents. sync_relay combines a delegation guard with a switch point learned from local session history. The linked measurements cover sync_relay.

## Contributing

Bug reports, ideas and questions go through [issues](https://github.com/Sync-Labs-team/sync_relay/issues/new/choose). Pull requests from outside are not accepted. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

Report vulnerabilities privately through the repository's security advisories: [SECURITY.md](SECURITY.md).

## License

MIT or Apache-2.0, at your option: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE). Release notes: [CHANGELOG.md](CHANGELOG.md).
