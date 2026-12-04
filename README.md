<div align="center">

<img src="docs/assets/logo.svg" alt="sync_relay logo" width="88" />

# sync_relay

English | [Português](README.pt-BR.md) | [Español](README.es.md)

**Agent orchestration that carries over to the next session.** The main session plans and delegates, subagents do the work, and when the context grows a handoff file carries the work into a fresh session, in Claude Code and Codex.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Latest release" /></a>
<a href="#license"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="License: MIT or Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Tested on Windows and on Linux under WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Made with Python 3.9 or later" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Network: no calls" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Claude Code plugin" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Codex plugin" />

**[Install](#install) · [Quickstart](#quickstart) · [Docs](#documentation) · [Website](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="A main Claude Code session tries to read a file and sync_relay denies it, so a subagent does the work; with the automatic switch on, the status line reaches the switch point, the band counts down 15 seconds, writes the handoff and opens a new session by itself; the new session shows the handoff summary, the counts of next steps and pending items, and the lock notice" width="880" />

</div>

<!-- s:why -->
## Why

A main session that does the work itself fills its context with file contents and command output, and every later turn reads all of it again. Auto-compaction summarizes it at a point you do not choose. `/clear` starts clean, but in Claude Code 2.1.329 we measured that it drops the active `/goal`, while scheduled tasks and background work keep running and the new session does not know about them.

sync_relay makes the main session an orchestrator. It keeps the plan and hands out the work: reading, searching, shell, writing, web and MCP calls are denied there, except a short list of reads you configure, and go to a subagent picked from a delegation table, which works in its own context and reports back. When the context grows anyway, one word, `relay`, writes the state of the work to a handoff file, and the next session starts with it when the [delivery rules](docs/how-it-works.md) are met, in Claude Code or Codex. The switch point is learned from your own history and lands before auto-compaction when the limit is known. The price: every tool call goes through a Python hook (median 196 ms on Windows with the Microsoft Store `python3` shortcut; 25.5 ms of interpreter time with Python from python.org), and the lock denies tools you sometimes want in the main session, so `/relay off` turns it off for one session ([details](docs/how-it-works.md)).

Similar projects: [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) splits work into tasks for specialized agents, [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) is an archived workflow policy project, [auto-handoff](https://github.com/obie/auto-handoff) writes a handoff when a session goes idle, and [Pass the Baton](https://github.com/not-modest/passthebaton) writes and tests handoff documents. sync_relay combines a delegation lock with a switch point learned from local history.

<!-- s:highlights -->
## Highlights

<table>
<tr>
<td width="50%" valign="top">

### The main session only orchestrates

Reads, searches, shell, writes, web and MCP calls are denied in the main interactive session, except a short list of reads you configure, and go to a subagent, following a delegation table you can edit. `claude -p` and `codex exec` are not blocked by default.

<img src="docs/assets/lock.png" alt="Claude Code main session: the sync_relay hook denies the Edit call, and the model hands the fix to a background subagent" width="100%" />

[How it works →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### One word to switch sessions

Type `relay`. The model writes a handoff of up to 8,000 characters, and the session that opens next, by the mod or with `/clear` (Codex: `/new`), starts with it when the [delivery rules](docs/how-it-works.md) are met. Claude Code and Codex pick up each other's handoff in the same folder for 30 minutes.

<img src="docs/assets/handoff.png" alt="After /relay, a new Claude Code session opens by itself and shows the handoff summary, the counts of next steps and pending items, and the lock notice" width="100%" />

[Docs →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### A recap you can read on your phone

New in 0.3.0. After `/clear`, the new session shows two or three short lines, one per section, because the Remote Control app prefixes every line. Without a handoff (Claude Code):

<img src="docs/assets/recap.png" alt="After /clear without a handoff, the new session shows the counts of the session that ended, the open tasks with the one in progress first, and the lock notice" width="100%" />

[Docs →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### A switch point learned from your history

The plugin reads token counts from your local transcripts and learns where switching pays off. The point is capped before auto-compaction: `floor + min(D, 0.8 x (C - floor))`. With the Claude Code mod, the band offers the switch at that point and, with auto mode on (`/relay auto`), makes it by itself.

<img src="docs/assets/banner.png" alt="The band past the switch point, with Switch session, Later and the auto button; the status line reads sync-relay: auto off · 9k of 5k, with a 5k test threshold" width="100%" />

[Docs →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Carries what `/clear` leaves behind

The handoff holds the `/goal` word for word, each scheduled task and each background command or agent still running. The switch waits for subagents still pending or running; **Switch anyway** skips the wait.

<img src="docs/assets/wait.png" alt="After /relay, the band waits for 1 agent to finish before writing the handoff, with a Cancel button, while the subagent still runs" width="100%" />

[Docs →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### No network calls

By default, handoffs stay in a folder under your user profile, outside the repository, and the plugin deletes its own files from the default folder after 7 days.

[Docs →](docs/how-it-works.md#privacy)

</td>
</tr>
</table>

<!-- s:install -->
## Install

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
<summary>From a local checkout instead</summary>

Clone the repository and run the commands from its root:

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

Needs Python 3.9 or newer as `python3` on your `PATH`. In Codex, review and approve the plugin hooks in `/hooks`; Codex skips them until you do. Upgrading from 0.2.1: follow the [migration steps](docs/faq.md#how-do-i-upgrade-from-021) first.

On Claude Code the technical name is the kebab-case `sync-relay`, which strict validation and the Claude.ai marketplace sync require. The brand, the folders and the Codex manifests stay `sync_relay`.

<!-- s:quickstart -->
## Quickstart

```text
relay      the whole message: the model writes the handoff
/clear     only without the mod (Codex: /new). The new session starts with the handoff
```

Install, then start a session as usual: the main session now delegates. When the context grows, send `relay`. On Claude Code with the mod, the new session opens by itself once the handoff is written; without the mod, and on Codex, follow it with `/clear` (Codex: `/new`). On Claude Code, `/relay auto` makes the whole switch by itself at the switch point.

<!-- s:commands -->
## Commands

```text
# Claude Code, through the mod
/relay              write the handoff and open the new session now
/relay auto         turn the automatic switch on or off (remembered between sessions)
/relay status       lock mode, auto, context, switch point, handoff folder
/relay learn        read your history now and learn the switch point
/relay button       show or hide the fixed button (the status line stays)
/relay off          lock off for this session only; also remind, on

# Typed as the whole message: Codex, and Claude Code without the mod
relay               write the handoff, then /clear (Codex: /new)
relay learn         the same as /relay learn
relay off           the same as /relay off; also relay remind, relay on
```

<details>
<summary>Status line, button and session mode</summary>

Any other argument prints the usage. Typed commands ignore case and accept a leading `/`. The status line reads like `sync-relay: auto off · 45k of 150k`: growth above the session floor, then the switch point above the floor (or `measuring`, `switching…`). The fixed button reads `relay auto: on` / `off`. Session mode comes only from your own message, never from a tool call; a scheduled prompt (`/loop`) cannot be told apart from one you typed.

</details>

<!-- s:how -->
## How it works

```mermaid
flowchart LR
    U["your request"] --> M["main session"]
    M -- "Agent, tasks, menu, small read" --> M
    M -- "read, search, shell, write, web, MCP" --> X["denied by PreToolUse"] --> S["subagent, from the delegation table"]
    M -- "relay, or the switch point" --> H["handoff file, up to 8,000 characters"]
    H -- "/clear or /new" --> N["new session: handoff + recap"]
    M -- "/clear without a handoff, Claude Code" --> R["recap: counts + open tasks"]
```

At session start the plugin injects a delegation table built from your config (five layers: look up, technical judgment, build, hard debugging, plan). On `PreToolUse` it denies work tools in the main interactive session; subagents and automation pass, and if the plugin cannot tell which session it is in, it does not block (fail open). `relay` asks the model for a Markdown handoff in the handoff folder; the `SessionStart` of the next session takes it once, within 30 minutes (Claude Code after `/clear` in the same process, or a Codex handoff for the same directory; Codex the newest one for the same directory), and puts it first in a context of at most 9,000 characters. The `Stop` hook (or the mod's status line) warns at the switch point; the switch waits for subagents still pending or running. Delivery rules, privacy and measurements: [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuration

One JSON file for both CLIs. By default it is `%APPDATA%\sync_relay\config.json` on Windows and `~/.config/sync_relay/config.json` elsewhere; `SYNC_RELAY_CONFIG` or `XDG_CONFIG_HOME` move it. Every key is optional. Reminders only, with a fixed switch at 150,000 tokens above the session floor:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

A repository can free its own commands in `.claude/sync_relay.json`. Each entry must be ONE simple command, with no `|`, `;`, `&`, redirection, backtick, `$`, quote, backslash or glob ([details](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Main keys and defaults</summary>

| Key | Default | What it does |
|---|---|---|
| `mode` | `enforce` | `enforce` blocks work tools in the main session, `remind` only reminds, `off` does neither. |
| `threshold_tokens` | learned (150000 until there is history) | Fixed growth that triggers the switch; written, it wins over the learned one. |
| `adaptive` | `true` | Learn the switch point from your own transcripts (numbers only, local). |
| `auto` | `false` | Start with the automatic switch on (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` or `es`. `auto` follows Claude Code's `language` setting, then the system. |
| `recap` | `true` | `/clear` without a handoff (Claude Code) shows counts and open tasks of the session that ended. |
| `recap_context` | `false` | Also puts that recap, marked as history, in the new session's context, which sends it to the model provider. |
| `read_commands` | a small seed | Commands the locked main session may run (`git status`, `ls`, `cat` of a small file...). A starting point: adjust it. |

All keys, defaults and environment variables: [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agents

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agent | What it gets | Checked |
|---|---|---|
| Claude Code 2.1.323 or newer | hooks (lock, delegation table, handoff, `Stop` warning, `/clear` recap) and the mod: `/relay`, the auto button, the status line | tests only: install and mod tests on Windows in earlier 0.3.0 candidates; no live validation of this release commit |
| Codex CLI 0.172.0 | the same hooks except `SessionEnd`, after approval in `/hooks`; `relay` typed as the message, then `/new`; no mod and no recap without a handoff | tests only: install and hook replay on Windows in earlier 0.3.0 candidates; no live TUI validation; Linux suite did not run on the release commit |

Python and mod suites passed on Ubuntu 24.04.5 LTS under WSL2 on the earlier commit `81a6ef3`. Native Linux outside WSL2 and macOS have not been verified.

<!-- s:measurements -->
## Measurements

Every tool call goes through a Python hook. Through Git Bash on Windows it took a median of 196 ms with the Microsoft Store `python3` shortcut, and the interpreter start alone took 115.6 ms with that shortcut against 25.5 ms with Python from python.org. Session start with the learner took 0.215 s and 0.242 s at the 90th percentile, in two runs.

<details>
<summary>Full table and conditions</summary>

| Measure | Result |
|---|---|
| `PreToolUse` hook cost, 50 calls through Git Bash on Windows, `python3` = Microsoft Store shortcut | median 196 ms (90th percentile 225 ms) |
| Interpreter start alone: Store shortcut vs Python from python.org | 115.6 ms vs 25.5 ms |
| Session start with the learner, 60 real `SessionStart` runs, 300 synthetic transcripts (319 MB) | 90th percentile 0.215 s and 0.242 s (0.1.1: 0.150 s and 0.202 s) |
| What `/clear` keeps, `claude -p` 2.1.329 | drops the `/goal`; keeps scheduled tasks and background work |

</details>

<details>
<summary>How the learner prices a switch</summary>

A new session does not start from zero: in 7 runs of Claude Code 2.1.328 (`claude -p`, haiku and opus) a prefix of about 70,000 tokens came mostly from cache, and between 0 and about 68,000 tokens were written to cache on the first message. The learner uses the providers' published price ratios as a cost proxy, measures the floor and the opening cost from each session's first response, and picks the smallest growth, in steps of 10,000, where the 25th percentile of savings covers the cost of switching (at least 8 sessions must reach it). How subscription quotas weight these tokens was not measured. Formula, prices and assumptions: [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Limits

- The lock keeps the model on task; it is not a sandbox. A subagent can write any file, including the session mode file, and a scheduled prompt (`/loop`) can send `relay off`. More in [SECURITY.md](SECURITY.md).
- The lock reads signals the CLIs do not document (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, the Codex `originator` and `source`). If a CLI update hides them, the lock is off for that session; if `agent_id` disappears, subagents would be denied: set `SYNC_RELAY_MODE=off` until the plugin is updated.
- The recap without a handoff is Claude Code only, and it gets 0.9 s of the 1.5 s that `SessionEnd` shares among all hooks, so a very long transcript can mean no recap. It lists tasks only when the session has the task tools; some sessions start without them, so turn them on in `~/.claude/settings.json` with `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- The handoff, and the recap with `recap_context` on, go into the new session's context and reach the model provider. A handoff may name clients or projects; by default it stays under your user profile, and a Claude Code handoff can be read by Codex in the same directory for 30 minutes.
- The mod uses the Claude Code mods API, which is in early access and can change.

<!-- s:docs -->
## Documentation

- [How it works](docs/how-it-works.md)
- [Configuration](docs/configuration.md)
- [FAQ](docs/faq.md)
- [Plugin README](plugins/sync_relay/README.md)
- [Changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)

<!-- s:contributing -->
## Contributing

Bugs, ideas and questions are welcome as [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose), with a form for each; search the existing ones first. Pull requests from outside are not accepted: a good report does more than a patch we could not merge ([CONTRIBUTING.md](CONTRIBUTING.md)). Vulnerabilities go privately through [SECURITY.md](SECURITY.md), never in a public issue. Coding agents working here: read [AGENTS.md](AGENTS.md).

<!-- s:license -->
## License

MIT or Apache-2.0, at your option: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
