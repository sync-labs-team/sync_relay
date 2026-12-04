# sync_relay

One plugin for Claude Code and Codex: keeps the main session delegating, hands a session over to a fresh one, and warns at the switch point. On Claude Code it also adds the `/relay` command, a fixed button `sync_relay auto: on` or `sync_relay auto: off` (pt-BR: `ligado/desligado`; es: `activado/desactivado`) and a status line (`sync_relay: auto off · 45k of 150k`). Codex ignores that part (the mod).

Run the install commands from the repository root.

If you already use 0.2.1, follow the [migration steps](../../docs/faq.md#how-do-i-upgrade-from-021) before installing.

```sh
claude plugin marketplace add ./
claude plugin install sync-relay@sync-relay
```

Codex (full live TUI validation of this candidate is pending):

```sh
codex plugin marketplace add .
codex plugin add sync_relay@sync_relay
```

Needs Python 3.9 or newer as `python3`. Codex runs the hooks only after you approve them with `/hooks`.

| Command (Claude Code) | What it does |
|---|---|
| `relay` (the whole message) | Writes the handoff; then `/clear` (Codex: `/new`). |
| `/relay` | Writes the handoff and opens the new session now. |
| `/relay auto` | Turns the automatic switch on or off. Remembered between sessions. |
| `/relay button` | Shows or hides the button. Remembered between sessions. The status line stays. |
| `/relay status` | Lock mode and its origin, auto, context, switch point and its origin, handoff folder. |
| `/relay off`, `/relay remind`, `/relay on` | The lock for THIS session only, no restart. Without the mod, and on Codex, type the whole message `relay off`, `relay remind` or `relay on`. |
| `/relay learn` | Reads your whole local history now and recalculates the switch point. Without the button, type `relay learn`. |

The config key `adaptive` (default `true`) learns the switch point from your own history. The learned growth threshold is at least 150,000; an explicit `threshold_tokens` can be lower, and the compaction cap still applies. `false` goes back to the fixed rule (`threshold_tokens` or 150,000).

The mod uses the Claude Code mods API (early access, can change). With it active, set `"stop_warning": false` in the config so you do not get two warnings.

On Claude Code the plugin pre-approves one `Write`: the session's own handoff file, under strict conditions. Your `deny` and `ask` rules still apply.

On Claude Code the technical name is the kebab-case `sync-relay` (id `sync-relay@sync-relay`), which strict validation and Claude.ai marketplace sync require. The brand, the folders and the Codex manifests stay `sync_relay`.

Everything else is in the [repository README](../../README.md) ([pt-BR](../../README.pt-BR.md), [es](../../README.es.md)) and in [docs/](../../docs).
