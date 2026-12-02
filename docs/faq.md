# FAQ

## The hooks are slow on Windows. Why, and how do I fix it?

The hooks call `python3`. On Windows that name is often the Microsoft Store shortcut, which adds start-up time to every call. Measured: a median of 196 ms per `PreToolUse` call with the shortcut, and 115.6 ms against 25.5 ms for the interpreter alone with real Python from python.org. Install Python 3.9 or newer from python.org and make sure `python3` on the PATH resolves to it, not to the shortcut. Check with `python3 --version` and `where python3`. On Windows, Claude Code runs the hooks through Git Bash.

If there is no `python3` at all, the hooks fail on every event with a non-blocking error and the plugin does nothing. The CLI keeps working (the hooks fail open).

## Why is the command `/relay`?

`/relay` is a Claude Code command (part of the plugin's mod), named after the plugin so it does not clash with the commands you already have. On Codex, type the word `relay` as the whole message: it does the same (then `/clear` on Claude Code or `/new` on Codex).

## Does it work on Codex?

Local installation and hook replay were verified on Codex 0.172.0 on Windows in earlier 0.3.0 candidates. Earlier live QA showed the handoff summary in the first turn; display before the first prompt has not been verified. Full validation of this candidate in a live TUI session is pending. Open `/hooks` in the TUI to review and approve the plugin hooks. Codex skips them until you approve them.

## Can I install `sync_relay` from a local checkout?

From the checkout root, add the marketplace with `claude plugin marketplace add ./` or `codex plugin marketplace add .`, then install `sync-relay@sync-relay` in Claude Code (kebab-case, required by strict validation and Claude.ai marketplace sync) or `sync_relay@sync_relay` in Codex.

## How do I turn it off?

- One session, no restart: type `/relay off` (Claude Code with the mod), or the whole message `relay off` (any setup, Codex too). `relay remind` keeps only the reminder, `relay on` brings the lock back. It lasts for that open session only and survives `/clear`.
- One session, from outside: start the CLI with `SYNC_RELAY_MODE=off`.
- For good: `"mode": "off"` (or `"remind"`) in the config file.
- Remove it from the bundled marketplace with `claude plugin uninstall sync-relay@sync-relay` or `codex plugin remove sync_relay@sync_relay`.

It is one plugin now: a single uninstall removes the hooks and the mod.

## How do I upgrade from 0.2.1?

Version 0.3.0 changes some plugin IDs. Plan the switch between sessions so you can confirm which hooks are active before the next turn.

1. Back up the Relay config and handoff folder, the Claude settings for the installed scope, and the Codex profile's `config.toml` and `hooks.json` if present. Record the old selector, scope and version from `claude plugin list --json` or `codex plugin list --json`. Keep the old package available if you may need to roll back.
2. Disable or remove the old plugin from its recorded scope if its ID changes. If both old selectors are installed, handle both. In Claude Code, an existing `sync-relay@sync-relay` installation keeps its ID and can be updated in place. If you installed the earlier local build as `sync_relay@sync_relay` in Claude Code, uninstall it with `claude plugin uninstall sync_relay@sync_relay --keep-data` and reinstall as `sync-relay@sync-relay`. The removal commands below use the user scope for Claude. Add `--scope project` or `--scope local` when the listing shows that scope.

   | Old installation source | Exact old selector | Claude Code removal | Codex removal |
   |---|---|---|---|
   | Shared Sync Labs catalog | `sync-relay@sync-labs` | `claude plugin uninstall sync-relay@sync-labs --keep-data` | `codex plugin remove sync-relay@sync-labs` |
   | Bundled 0.2.1 catalog | `sync-relay@sync-relay` | `claude plugin uninstall sync-relay@sync-relay --keep-data` | `codex plugin remove sync-relay@sync-relay` |

   To keep the old installation available while disabled, use `claude plugin disable` with the exact old selector and scope. In Codex, set `enabled = false` in the corresponding `[plugins."sync-relay@sync-labs"]` or `[plugins."sync-relay@sync-relay"]` table in that profile's `config.toml`.
3. Choose one 0.3.0 selector per CLI. In Claude Code, use `sync-relay@sync-relay`. In Codex, use `sync_relay@sync_relay` for a local checkout or `sync_relay@sync-labs` only after the [shared catalog has been published and verified](../CHANGELOG.md#shared-catalog-release-order). See the [README install commands](../README.md#install).
4. In Codex, keep the standalone setup hook in place until you approve the new plugin hooks in `/hooks` in the target profile. After approval and before sending a prompt, exit the CLI. Remove only the four handlers in that profile's `hooks.json` that run `setup/ops/orquestrador.py codex` under `PreToolUse`, `UserPromptSubmit`, `SessionStart` and `Stop`. Keep RTK and other handlers. Restart and confirm that Relay shows one reminder and blocks a work tool once. If the new hook fails, disable the new plugin before restoring the backup and re-enabling the prior setup.

The config and handoff paths stay the same, including when the ID changes. Claude's saved `/relay auto` and `/relay button` settings may start from their defaults if the installation changes to a different ID.

## How do I upgrade from 0.1.x?

The two plugins became one in 0.2.0. Version 0.2.1 used the technical name `sync-relay`. Both changes required a reinstall. See the version-specific steps in the [changelog](../CHANGELOG.md). On older versions that used `/handoff`, `handoff` or `passagem`, use `relay` or `/relay` on Claude Code. The old `threshold`, `limiar`, `botao` and `padrao` subcommands are gone.

## A tool was denied in my main session. Is that a bug?

No. The main session only orchestrates, and the denial text says so. Ask the model to delegate, add the tool to `allowed_tools` if you want it always allowed, or turn the lock off for the session with `/relay off` (or `relay off`).

Harmless commands are let through by a list you control: `read_commands` in the config (a small seed, `git status`, `ls`, `cat` of a small file...), `read_max_kb` and `read_max_lines` for sizes, and `.claude/sync_relay.json` per repository (for example `{"allowed_commands": ["cargo xtask ci", "cargo xtask ci *"]}`). The seed is a starting point, not a rule: adjust it to your context. The fixed rules: the whole command is one simple command with no `|`, `;`, `&`, redirection, backtick, `$`, quote, backslash or glob; the first word of a pattern is literal; `cat`, `head` and `tail` only on an existing regular file within the size limit. Whatever does not fit goes through `/relay off` or `/relay remind`. See [configuration.md](configuration.md#what-the-lock-lets-through).

## Why did my subagent's result never come back?

Claude Code sends every Bash that runs over about 180 s to the background. A subagent that does not wait for the end notice finishes with nothing, and its result is lost. The plugin now tells the main session to wait for the notice and return the final result, and holds a subagent that tries to finish while a background shell or monitor task is running (at most twice, and never a second time in the same stop). Limits: the task list belongs to the whole session, so any running shell holds it, a subagent in `claude -p` is never held, and the plugin cannot make a command finish sooner. For a long job, give it to the subagent with the instruction to wait for the notice.

## Where do my handoffs live, and can I delete them?

In a folder under your user profile ([configuration.md](configuration.md) has the path). You can delete the files; the plugin removes its own old ones after 7 days. Nothing goes to your repository.

## How do I ask something or report a problem?

Open an issue with the form that fits. See [CONTRIBUTING.md](../CONTRIBUTING.md).

## Does it read my conversations to learn the switch point?

It reads your local transcripts, but only for numbers (token counts, message ids, timestamps, tool names) and keeps only numbers, in a folder next to the handoffs folder. It stores no text, path or project name. It keeps, per session, the start and end time in seconds, and a hash of the project folder name: SHA-256 of a random value generated once on your machine (the `salt` file beside `learned.json`, never sent anywhere) and the folder name, cut to 16 hexadecimal digits, only to group sessions of the same project. Without your salt nobody can check the hash against a list of folder names. Nothing leaves your machine. `"adaptive": false` turns it off; deleting the `stats` folder and `learned.json` makes it forget. Details: [how-it-works.md](how-it-works.md) and [configuration.md](configuration.md).
