<div align="center">

<img src="docs/assets/logo.svg" alt="sync_relay logo" width="88" />

# sync_relay

English | [Português](README.pt-BR.md) | [Español](README.es.md)

**Agent orchestration with session handoffs.** In Claude Code and Codex, the main session plans and delegates while subagents do the work. As context grows, a handoff file lets you resume that work in a fresh session.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Latest release" /></a>
<a href="#license"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="License: MIT or Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Tested on Windows and on Linux under WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Made with Python 3.9 or later" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Network: no calls" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Claude Code plugin" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Codex plugin" />

**[Install](#install) · [Quickstart](#quickstart) · [Docs](#documentation) · [Website](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="A main Claude Code session tries to read a file and sync_relay denies it, so a subagent does the work; with automatic switching enabled, the status line reaches the switch point, the banner counts down 15 seconds, and the handoff is written and a new session opens automatically; the new session shows the handoff summary, the counts of next steps and pending items, and the lock notice" width="880" />

</div>

<!-- s:why -->
## Why

When the main session does the work itself, its context fills up with file contents and command output. Each subsequent turn processes that context again. Auto-compaction summarizes it at a point you don't control. The alternative, `/clear`, starts a fresh session, but our measurements in Claude Code 2.1.329 showed that it drops the active `/goal` and leaves scheduled tasks and background work running without telling the new session about them.

sync_relay makes the main session responsible for planning and delegation. Reads, searches, shell commands, writes, web and MCP calls are blocked there, except for a small set of configurable read operations. The main session delegates these tasks using an editable delegation table; each subagent works in its own context and reports back.

When context grows, send `relay` to record the current state in a handoff file. In Claude Code or Codex, the next session starts with that handoff if the [delivery rules](docs/how-it-works.md) are met. The plugin learns the switch point from your session history and caps it below the auto-compaction threshold when that threshold is known.

The trade-off: every tool call goes through a Python hook (median 196 ms on Windows with the Microsoft Store `python3` shortcut; 25.5 ms of interpreter time with Python from python.org). The lock can also block tools you need in the main session, so `/relay off` disables it for that session ([details](docs/how-it-works.md)).

Similar projects: [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) splits work into tasks for specialized agents; [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) is an archived workflow policy project; [auto-handoff](https://github.com/obie/auto-handoff) writes a handoff when a session goes idle; and [Pass the Baton](https://github.com/not-modest/passthebaton) writes and tests handoff documents. sync_relay combines a delegation lock with a switch point learned from local history.

<!-- s:highlights -->
## Highlights

<table>
<tr>
<td width="50%" valign="top">

### The main session plans and delegates

The main interactive session delegates reads, searches, shell commands, writes, web and MCP calls to subagents using an editable delegation table. The lock blocks these operations in the main session except for a small set of configurable read operations. By default, it does not block `claude -p` or `codex exec`.

<img src="docs/assets/lock.png" alt="Claude Code main session: the sync_relay hook denies the Edit call, and the model hands the fix to a background subagent" width="100%" />

[How it works →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### One word to switch sessions

Type `relay`. The model writes a handoff up to 8,000 characters long. The next session, opened by the mod or with `/clear` (Codex: `/new`), starts with the handoff if the [delivery rules](docs/how-it-works.md) are met. Claude Code and Codex can pick up each other's handoffs for 30 minutes when working in the same folder.

<img src="docs/assets/handoff.png" alt="After /relay, a new Claude Code session opens automatically and shows the handoff summary, the counts of next steps and pending items, and the lock notice" width="100%" />

[Docs →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### A recap you can read on your phone

New in 0.3.0. After `/clear`, the new session displays a recap in two or three short lines, one per section, because the Remote Control app adds a prefix to every line. Example without a handoff (Claude Code):

<img src="docs/assets/recap.png" alt="After /clear without a handoff, the new session shows the previous session's counts, open tasks with the one in progress listed first, and the lock notice" width="100%" />

[Docs →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### A switch point learned from your history

The plugin reads token counts from your local transcripts to estimate when switching sessions pays off. Unless you explicitly set `threshold_tokens`, the plugin applies a minimum of 150,000 tokens of growth to the learned estimate. The switch point is capped below the auto-compaction threshold: `floor + min(D, 0.8 x (C - floor))`. The Claude Code mod displays a banner offering to switch at that point, or switches automatically when auto mode is enabled (`/relay auto`).

<img src="docs/assets/banner.png" alt="The banner after reaching the switch point, with Switch session, Later and the auto button; the status line reads sync-relay: auto off · 9k of 5k, with a 5k test threshold" width="100%" />

[Docs →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Preserve what `/clear` leaves behind

The handoff preserves the exact wording of the `/goal` and records each scheduled task and any background command or agent still running. Before switching, the plugin waits for pending or running subagents to finish; **Switch anyway** skips the wait.

<img src="docs/assets/wait.png" alt="After /relay, the banner shows that the plugin is waiting for 1 agent to finish before writing the handoff, with a Cancel button while the subagent is still running" width="100%" />

[Docs →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### No network calls

By default, the plugin stores handoffs under your user profile, outside the repository. It removes its own files from the default folder after 7 days.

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

Requires Python 3.9 or later, available as `python3` on your `PATH`. In Codex, review and approve the plugin hooks in `/hooks`; Codex skips them until you do. If you are upgrading from 0.2.1, follow the [migration steps](docs/faq.md#how-do-i-upgrade-from-021) first.

In Claude Code, the plugin identifier uses kebab case (`sync-relay`), as required by strict validation and Claude.ai marketplace synchronization. The project name, folder names and Codex manifests remain `sync_relay`.

<!-- s:quickstart -->
## Quickstart

```text
relay      the whole message: the model writes the handoff
/clear     only without the mod (Codex: /new). The new session starts with the handoff
```

After installation, start a session as usual. The main session now delegates work to subagents. When context grows, send `relay`. In Claude Code with the mod, the new session opens automatically once the handoff is written. In Claude Code without the mod, follow it with `/clear`; in Codex, use `/new`. In Claude Code, `/relay auto` automates the entire handoff and session switch when the context reaches the switch point.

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

Any other argument displays usage information. Typed commands are case-insensitive and accept an optional leading `/`. The status line, for example `sync-relay: auto off · 45k of 150k`, shows context growth above the session floor, followed by the switch point above that floor (or `measuring`, `switching…`). The fixed button shows `relay auto: on` / `off`. Session mode can be set only by a user message, never by a tool call; the plugin cannot distinguish scheduled prompts (`/loop`) from messages you type.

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

At session start, the plugin injects a delegation table based on your configuration (five layers: look up, technical judgment, build, hard debugging and plan). The `PreToolUse` hook blocks work tools in the main interactive session. It allows calls from subagents and automation. If the plugin cannot identify the session, it does not block (fail open).

The `relay` command asks the model to save a Markdown handoff in the handoff folder. The next session's `SessionStart` hook consumes it once, within 30 minutes, and places it first in the injected context, which is limited to 9,000 characters. Claude Code accepts a handoff after `/clear` in the same process, or one from Codex for the same directory. Codex accepts the newest handoff for the same directory.

The `Stop` hook (or the mod's status line) warns when the context reaches the switch point. The switch waits for pending or running subagents to finish. For delivery rules, privacy and measurements, see [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuration

Both CLIs use the same JSON configuration file. The default location is `%APPDATA%\sync_relay\config.json` on Windows and `~/.config/sync_relay/config.json` elsewhere; use `SYNC_RELAY_CONFIG` or `XDG_CONFIG_HOME` to change it. All keys are optional. For reminders only, with a fixed switch point of 150,000 tokens above the session floor:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

A repository can allow specific commands in `.claude/sync_relay.json`. Each entry must contain a single simple command, without `|`, `;`, `&`, redirection, backticks, `$`, quotes, backslashes or glob patterns ([details](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Main keys and defaults</summary>

| Key | Default | What it does |
|---|---|---|
| `mode` | `enforce` | `enforce` blocks work tools in the main session; `remind` issues reminders only; `off` does neither. |
| `threshold_tokens` | learned (at least 150000) | Fixed amount of context growth that triggers the switch; when set, it overrides the learned value. |
| `adaptive` | `true` | Learn the switch point from your own transcripts (only numerical data, processed locally). |
| `auto` | `false` | Enable automatic switching at session start (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` or `es`. `auto` follows Claude Code's `language` setting, falling back to the system language. |
| `recap` | `true` | After `/clear` without a handoff (Claude Code), show task counts and open tasks from the previous session. |
| `recap_context` | `false` | Also include that recap, marked as history, in the context sent to the model provider for the new session. |
| `read_commands` | a short default list | Commands the locked main session may run (such as `git status`, `ls` and `cat` on a small file). Customize this list as needed. |

For all keys, defaults and environment variables, see [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agents

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agent | What it gets | Validation |
|---|---|---|
| Claude Code 2.1.323 or newer | hooks (lock, delegation table, handoff, `Stop` warning, `/clear` recap) and the mod: `/relay`, the auto button, the status line | Tests only: installation and mod tests on Windows for earlier 0.3.0 release candidates; no live validation of this release commit |
| Codex CLI 0.172.0 | the same hooks except `SessionEnd`, after approval in `/hooks`; `relay` typed as the message, then `/new`; no mod and no recap without a handoff | Tests only: installation and hook replay on Windows for earlier 0.3.0 release candidates; no live TUI validation; the Linux suite did not run on this release commit |

The Python and mod test suites passed on Ubuntu 24.04.5 LTS under WSL2 at the earlier commit `81a6ef3`. Native Linux outside WSL2 and macOS have not been verified.

<!-- s:measurements -->
## Measurements

Every tool call goes through a Python hook. In Git Bash on Windows, that hook took a median of 196 ms with the Microsoft Store `python3` shortcut. Interpreter startup alone took 115.6 ms with the shortcut, compared with 25.5 ms with Python from python.org. Across two runs with the learner enabled, the 90th-percentile session startup times were 0.215 s and 0.242 s.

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
<summary>How the learner estimates switching costs and savings</summary>

A new session does not start with an empty context. In 7 runs of Claude Code 2.1.328 (`claude -p`, Haiku and Opus), a prefix of about 70,000 tokens came mostly from the cache, and between 0 and about 68,000 tokens were written to the cache on the first message.

The learner uses providers' published price ratios to approximate cost and measures the session floor and startup cost from each session's first response. It selects the smallest context growth, in increments of 10,000 tokens, at which the 25th percentile of savings covers the cost of switching. At least 8 sessions must reach that level. We did not measure how subscription quotas weight these tokens. For the formula, prices and assumptions, see [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Limits

- The lock is meant to keep the model on task, not to act as a sandbox. A subagent can write any file, including the session mode file, and a scheduled prompt (`/loop`) can send `relay off`. See [SECURITY.md](SECURITY.md).
- The lock relies on undocumented CLI signals (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, and Codex's `originator` and `source`). If a CLI update hides those signals, the lock is disabled for that session. If `agent_id` disappears, the lock would block subagents; set `SYNC_RELAY_MODE=off` until the plugin is updated.
- Only Claude Code supports recaps without a handoff. Recap generation is allotted 0.9 s of the 1.5 s that `SessionEnd` allocates to all hooks, so a very long transcript may prevent a recap. Tasks appear only if the session has the task tools; some sessions start without them. Enable them in `~/.claude/settings.json` with `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- The handoff, and the recap when `recap_context` is enabled, are included in the new session's context and sent to the model provider. A handoff may contain client or project names. By default, the file stays under your user profile. Codex can read a Claude Code handoff for the same directory within 30 minutes.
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

Report bugs, suggest improvements or ask questions through [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose) using the appropriate form, and search existing issues first. We do not accept external pull requests: a good report is more useful than a patch we cannot merge ([CONTRIBUTING.md](CONTRIBUTING.md)). Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md), never in a public issue. Coding agents working in this repository should read [AGENTS.md](AGENTS.md).

<!-- s:license -->
## License

Licensed under either MIT or Apache-2.0, at your option: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
