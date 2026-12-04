# Changelog

## Unreleased

- Guard the learned switch point at 150,000 tokens of growth to avoid premature handoffs in long-running sessions (issue #2). Previously learned estimates are guarded too; `threshold_tokens`, the mod's session override and the auto-compaction cap retain their precedence. Keep the raw estimate for diagnostics and explain the guard in status, the status line and learn output. Distinguish a measured zero continuation-cost proxy from a missing sample.

## 0.3.0 (2026-12-04)

Adjusted to the new autocompact of Claude Code (2.1.334)
- The compaction point `C` is the window minus 33k, which also corrects the 200K models (167k, not 200k). The window is `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, else `modelSettings.<model>.autoCompactWindow` (what `/autocompact` saves; `"auto"` is the default), else `autoCompactWindow`, else 400k on a 1M model (the `auto` window; nothing saved, as after "Apply (all models)", is the same) or 200k. An explicit 1M ("Keep 1M") is respected. The old assumption of 967k made the automatic switch land after the compaction.
- Turning auto on (and a manual `/relay`) now runs the `relay learn` path when `adaptive` is on and `learned.json` is missing, older than a day or in the old version 1, and says when `threshold_tokens` in the config is the one that rules.
- The handoff request for Claude no longer tells the model to wait for a subagent that has not reported (the band already waits); the model used to end the turn without writing and the switch ended in "handoff not written". The sentence stays in the Codex text.
- Handoff recap: the handoff request now asks for three sections with fixed titles (Current state, Pending, Next steps; in pt-BR and es too), and the session start that consumes a handoff, on Claude Code (`/clear`) and Codex (`/new`), shows the user a 3-line screen: the summary (or the Current state when there is no summary block), a line with the real totals of next steps and pending items (a zero count is omitted) plus the `continue` hint, and the lock notice. Not shown on a normal start or when none of the three sections has content.
- `/clear` recap without a handoff (Claude Code): the screen shows 2 lines: counts (singular/plural per language), then the in-progress task first and up to 5 open tasks with `+N` for the rest; a `continue` hint joins the counts only when `recap_context` is on and a task is open (the safety notice and the last reply go to the model only, when `recap_context` is on), built by a new `SessionEnd(clear)` hook and shown once by the next `SessionStart`. Config `recap` (default `true`) and `recap_context` (default `false`: also put it, as untrusted history, in the new session's context, which sends it to the model provider). When a handoff is delivered, the model is also asked to recreate its Next steps as tasks if its list is empty and not shared. Codex gets no such recap (its hooks cannot identify the session that ended).
- Codex goals: the lock on the main session lets `update_goal` through when its arguments are exactly `{"status": "complete"}`, `"blocked"` or `"paused"` (any other key, text instead of an object or another tool name stays denied), and frees `get_goal`, `create_goal`, `send_message_to_user_async` and `collaborationsend_input`. Denying `complete` kept the goal active, so the runtime re-prompted the model about 25 times a minute.
- `/clear` recap on the screen (Claude Code 2.1.333 and later draw the `SessionStart(clear)` message only under ctrl+o): the core also writes the same lines to `_tela-p<PID>-<session_id>.json` in the state folder (one file per session, so two quick `/clear`s do not overwrite each other) and the band shows its own session's copy above the prompt until your next message, then deletes the file. Copies of other sessions are left alone until they are 60 seconds old. The band does not draw it on the phone (Remote Control already shows the message) and the model never sees it.
- Sessions without task tools (Claude Code 2.1.335 offers no `TaskCreate`/`TaskUpdate` in a normal terminal session on newer models unless `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`): the README shows how to turn them on in `~/.claude/settings.json`, and the sentences that ask the model to recreate tasks now say to write a text list when the tool does not exist.
- `/clear` diagnostic log (Claude Code): `SessionEnd(clear)` and `SessionStart(clear)` each write one line to `stats/clear.log` (UTC time, event, `CLAUDE_PID`, milliseconds, outcome `gravou`/`mostrou`/`vazio`/`prazo`/`erro:<type>`), one append per line (concurrent hooks both log), cut back to the last 50 lines when the file passes 8 KiB, nothing written after the SessionEnd deadline, no temporary file left on a failure, no conversation text; a write failure never breaks the hook. It lets a failed recap be measured and the `CLAUDE_PID` of the two events be compared.
- `lang` is `auto` by default (the key missing counts as `auto`): an explicit `en`, `pt-BR` or `es` wins; otherwise the `language` setting of Claude Code (`.claude/settings.local.json`, `.claude/settings.json`, `~/.claude/settings.json`; a name starting with `pt` or `portug` is pt-BR), then `LC_ALL`/`LC_MESSAGES`/`LANG` or the system locale (on Windows the system locale decides alone when it exists: `pt` is pt-BR, `es` is es, any other is `en` even with `LANG=pt_BR`, since `LANG` there usually comes from Git Bash; the variables count only when the locale is empty), then `en`. Codex has no `language` key and skips that step. A config that already says `"lang": "en"` keeps English: set it to `auto` (or remove the line) to follow the language you use.
- Codex jobs before `/clear` (Claude Code): the handoff request (item 5) and the Stop warning now say to run `/codex:status` and collect (`/codex:result`) or cancel (`/codex:cancel`) live Codex jobs first. The Codex plugin's `SessionEnd` hook runs on every `/clear` and, on Windows with Git Bash, its `taskkill /PID` fails and leaves the job orphaned. Text only, in en, pt-BR and es.
- Session-start lock notice on the user's screen cut to one short line (`relay on: the main session only orchestrates · /relay off disables`); the repo file notice shows only the count of freed commands and the ignored-pattern notice only the count (en, pt-BR, es).
- The Stop warning about the switch point is shown once per session (marker `_stop-<session>.flag` in the handoff folder, cleaned like the other markers), not at every turn.

The brand is `sync_relay`. On Claude Code the technical name of the plugin and of the bundled marketplace is the kebab-case `sync-relay` (install the local checkout as `sync-relay@sync-relay`), because strict validation and Claude.ai marketplace sync require it; the Codex manifests keep `sync_relay` (`sync_relay@sync_relay`).

Upgrading from 0.2.1 requires replacing the old `sync-relay@sync-labs` or `sync-relay@sync-relay` installation. See the [migration and Codex cutover steps](docs/faq.md#how-do-i-upgrade-from-021).

Legacy config migration publishes a complete copy only when the new path is free. On POSIX filesystems without hard-link support, or when copying fails for another reason, the core reads `synclabs-relay/config.json` for that invocation if the new file is absent. It retries on later reads. Remove the legacy file only after confirming that `sync_relay/config.json` contains the copied settings.

Switch point learned per person
- `D` (growth above the floor where switching pays) is learned from your own transcripts, per CLI, instead of the fixed 150,000. It is the smallest growth, in steps of 10,000, where 3 of 4 sessions that reached it (25th percentile) still made enough responses to pay for the switch. There is no minimum or maximum of its own: the only cap is the one before auto-compaction, `0.8 x (C - floor)`.
- The cost of a switch is measured, not assumed: the floor and the opening cost come from each session's first response (any CLI, never from files), the savings from your cache hit and miss rate, and the cost of the first turns after a handoff from the sessions that continued another one (tokens in the first 5 responses against that session's own rhythm). Prices come from the providers' pages (checked 20 Nov 2026), in `docs/how-it-works.md`.
- It learns from history that already exists: a little at each session start, in a detached background process started after the hook answered (one at a time, 20 seconds at most each; the session start does not wait for it) and all at once with `relay learn` (a message, works in both CLIs), `/relay learn` (Claude Code) or `python3 sync_relay.py learn [claude|codex]`.
- `adaptive` (default `true`) in the config; `false` returns to the 0.1.1 rule and nothing is read or written. Precedence: `SYNC_RELAY_THRESHOLD` > `threshold_tokens` written > learned > 150,000. Without enough history (8 sessions at some growth level) the rule of 0.1.1 applies.
- `/relay status` shows where the point came from (for example `learned from 23 sessions`) and the measured handoff cost, or that there is none to measure yet. The `Stop` warning says `learned from N sessions`.
- Privacy: only numbers, hashes and timestamps are kept, in `learned.json` and `stats/` beside the handoffs folder; nothing leaves the machine; delete both to forget. The project hash is SHA-256 (16 hex digits) of a random local salt and the folder name, so a list of folder names cannot confirm a project.
- Codex without `model_auto_compact_token_limit`: when switching never paid off there is no guard to wait for, so the 0.1.1 rule applies (`relay learn` says so).
- One ranking (mtime of the transcript) decides what is read and what is kept, so a transcript already read is not read again, even with more than 300 in 90 days. `relay learn` and `learn` take the learner lock (5 seconds at most inside the hook); a learner deletes only its own lock; `*.tmp` older than 10 minutes are cleaned; a Codex rollout without a valid first line is ignored.
- Session start cost, measured with 300 synthetic transcripts (319 MB) and 60 real hook runs: the 90th percentile is 0.04 to 0.07 s above 0.1.1 (0.215 and 0.242 s against 0.150 and 0.202 s), also while it is still learning. Reading the history in the hook itself took up to 2.2 s.
- Experimental: the learned switch point can fall low (down to 40k) and switch coordinator sessions too early. Known issue [#2](https://github.com/sync-labs-team/sync_relay/issues/2), "Learned switch point can fall to 40k and cut coordinator sessions too early". To turn it off and use a fixed point, set `"adaptive": false` in the config (the point is then `threshold_tokens` or 150,000), or write `threshold_tokens`, which wins over the learned point.

Language follows the CLI, Spanish, and an intro that teaches
- Language order is now: `SYNC_RELAY_LANG`, `lang` in the config (`auto` or an unknown value is skipped), the `language` setting of Claude Code, then the system. `language` is read from `.claude/settings.local.json`, `.claude/settings.json` (project) and `settings.json` of `CLAUDE_CONFIG_DIR` or `~/.claude`, in Claude Code's own order; its value is a free name (`portuguese`, `Português`, `pt-BR`, `español`, `english`...) and an unknown one falls to the system. Codex has no such key and skips the step. Core and mod share the cases in `tests/vectors/paths.json`.
- Spanish (`es`) in the core messages (`messages/es.json`) and in the mod (the word for a handoff is `relevo`); the system locale `es*` or `Spanish_*` now picks it too.
- The first-install intro of the mod is four short lines: `The main session only delegates to subagents.`, then `/relay`, `/relay auto` and `/relay status` in one sentence each (English, Portuguese and Spanish). It still shows once, with `Got it` / `Entendi` / `Entendido` and the auto switch button (`Turn auto on` or `Turn auto off`).

On the earlier commit `81a6ef3`, Windows and Ubuntu 24.04.5 LTS (WSL2) each recorded 215 Python tests passed, one skipped, and 221 mod tests passed. Full Windows and WSL2 suite counts are not established for the subsequent commit `8fba0d8`; the Linux suite did not run on the release commit. Native Linux outside WSL2 and macOS have not been verified.

The handoff prompt asks for relevant non-secret technical IDs in the detail, outside the visible summary. Earlier live Codex QA showed the summary in the first turn; its display before the first prompt remains unverified.

### Shared catalog release order

1. After release approval, publish the verified source commit in `Sync-Labs-team/sync_relay`. Confirm that the full release commit SHA resolves in the source remote and that the Claude Code manifest (`sync-relay`) and the Codex manifest (`sync_relay`) at that commit declare version 0.3.0.
2. Pin the `sync_relay` entry's Git-backed `source.sha` to that exact full commit SHA in both shared `sync-labs` catalog manifests. Test the pinned catalog in clean Codex and Claude Code profiles. Confirm that `sync-relay@sync-labs` (Claude Code) and `sync_relay@sync-labs` (Codex) install the same package as the verified release commit. [Codex marketplace sources](https://developers.openai.com/plugins/build/plugins#build-a-local-plugin-marketplace) · [Claude Code marketplace sources](https://code.claude.com/docs/en/plugin-marketplaces#choose-a-plugin-source)
3. Publish the pinned catalog after approval, and check that the published catalog resolves to the same verified SHA. For 0.3.0 the shared catalog `sync-labs-team/plugins` pins the release commit `4257c1c` (catalog commits `551ec2b` and `38819d2`): Claude Code `sync-relay@sync-labs`, Codex `sync_relay@sync-labs`. Checked on 2026-12-04 in isolated clean profiles: Claude Code 2.1.336 installed `sync-relay@sync-labs` 0.3.0 and codex-cli 0.172.0 installed `sync_relay@sync-labs` 0.3.0 from the published catalog, both at `4257c1c` and identical to that commit file by file.

## 0.2.1

Fixes asked for by someone who used it (a session that ran a repository's CI)
- Lock mode per session, no restart. `/relay off`, `/relay remind` and `/relay on` (the mod) or, without the mod and on Codex, the whole message `relay off`, `relay remind` or `relay on` (case ignored, a leading `/` allowed). Only the user types it (a scheduled prompt cannot be told apart, see SECURITY.md). It lasts for the open session: stored in a file named `_modo-<key>.txt` in the handoff folder, keyed by `CLAUDE_PID` on Claude Code (the id changes on `/clear`, the process does not) and by the session id on Codex, and it survives `/clear`. Precedence: session mode, then `SYNC_RELAY_MODE`, then the config. A hint on how to do it is shown to the user at session start, never to the model. `/relay status` shows where the mode comes from.
- Reads on the main session are let through by a list you control. New config keys: `allow_reads` (default `true`), `read_commands` (patterns of the whole command; the seed is explicit commands only: `git status`, `git log`, `git diff --stat`, `git diff --name-only`, `git branch`, `git --version`, `ls`, `pwd`, `cat`, `head`, `tail`, with vetoes for flags that write a file or never end), `read_max_kb` (64) and `read_max_lines` (200). The seed is a starting point: replace, extend or empty it. The fixed rules: the command must be ONE simple command, with no `|`, `;`, `&`, `<`, `>`, backtick, `$`, parentheses, line break, quote, backslash, `~` or glob character (so a veto cannot be hidden by quoting); the FIRST word of every pattern is literal (a wildcard there is ignored, with a notice); `cat`, `head` and `tail` only on an existing regular file of at most `read_max_kb` (device, folder, missing path refused; `head -c N` above the limit refused). `Read` is let through for a file up to `read_max_kb` or with a `limit` up to `read_max_lines`. MCP tools stay on `allowed_tools` only (for example `mcp__plugin_syncgate_syncgate__syncgate_status`).
- Per repository: `.claude/sync_relay.json` in the working directory or a parent up to the git root, `{"allowed_commands": ["cargo xtask ci", "cargo xtask ci *"]}`. Same patterns, same structural rule. It only loosens, a broken file is ignored, and you are told what it frees at session start (and again if the working directory moves to another repository with another file).
- Security review fixes: the seed no longer has `* status` / `* --version` (they ran `rm status`, `bash status`...); a new process reusing a PID no longer inherits `relay off` (`SessionStart` `startup` deletes the old mode file); the hint on how to turn the lock off goes only to the user (`systemMessage`), no longer to the model. Documented limits: the lock is not a sandbox (a subagent can write the mode file), a scheduled prompt cannot be told apart from a typed one in `UserPromptSubmit`, `Read` with a small `limit` reads any file, `SubagentStop` holds a subagent at most twice.
- A subagent no longer vanishes while a background task runs. `SubagentStop` reads `background_tasks`: with a `shell` or `monitor` task still running it answers `block` and asks the subagent to wait for the end notice and send the final report (respects `stop_hook_active`, at most 2 holds per subagent). The delegation table has one more line about commands over about 180 s going to the background. Documented limit in docs/faq.md.
- Technical name in kebab-case. The `name` of the plugin (both `plugin.json`) and of the marketplace (both catalogs) was `sync-relay` in 0.2.1 (from 0.3.0 only the Claude Code ones are: the Codex manifest and catalog use `sync_relay`, see the top entry and the [FAQ](docs/faq.md)), so `claude plugin validate --strict` passes clean and the claude.ai marketplace sync can validate it. It is published in the Sync Labs catalog, `sync-labs` (repository `Sync-Labs-team/plugins`): `claude plugin marketplace add sync-labs-team/plugins` and `claude plugin install sync-relay@sync-labs`, or `codex plugin marketplace add sync-labs-team/plugins` and `codex plugin add sync-relay@sync-labs` (the 0.2.1 ids; from 0.3.0 the Codex id is `sync_relay@sync_relay` for a local checkout, and `sync_relay@sync-labs` only after the shared catalog is published). Unchanged: the product name and brand `sync_relay` (texts, messages, the button label), the repository `Sync-Labs-team/sync_relay`, the `SYNC_RELAY_*` variables, the `sync_relay` config and handoff folders and `scripts/sync_relay.py`. Claude Code draws `sync-relay:` in front of the status line now. What the mod stores per plugin name (the remembered `/relay auto` and `/relay button`) may start from the defaults once.
- `SYNCLABS_RELAY_MODE`, `_LANG`, `_CONFIG`, `_THRESHOLD` and `_AUTO` work again when the `SYNC_RELAY_*` name is not set, with one notice per session that they go away in 0.4.0. (0.2.0 said the old names were not read; that broke anyone who had set them.)

Tests: 129 for the hooks and script, 189 for the mod.

Upgrading from 0.2.0 (the technical name changed, so it is a reinstall; restart the CLI after):
1. Claude Code: `claude plugin uninstall sync_relay@sync_relay`, `claude plugin marketplace remove sync_relay`, `claude plugin marketplace add sync-labs-team/plugins`, `claude plugin install sync-relay@sync-labs`.
2. Codex: `codex plugin remove sync_relay@sync_relay`, `codex plugin marketplace remove sync_relay`, `codex plugin marketplace add sync-labs-team/plugins`, `codex plugin add sync-relay@sync-labs` (approve the hooks again in `/hooks`).
3. Your config and handoff folders are the same. The remembered `/relay auto` and `/relay button` may start from the defaults once.

If you want the old behavior of denying every Bash and Read, set `"allow_reads": false`.

## 0.2.0

Rename and one plugin (breaking)
- The product is now `sync_relay` (lowercase, with an underscore) everywhere: plugin, marketplace, script (`scripts/sync_relay.py`), environment variables, config and handoff folders, visible texts (`sync_relay: ...` in messages, the button `sync_relay auto: on/off`, pt-BR `ligado/desligado`) and the repository URL, `https://github.com/Sync-Labs-team/sync_relay`.
- The core and the band are one plugin now. On Claude Code it carries the hooks and the mod (`/relay`, the button, the status line); Codex ignores the mod. There is no `-band` plugin and no dependency between plugins.
- `claude plugin validate` accepts the name but warns that it is not kebab-case, so `--strict` no longer passes clean, and the claude.ai marketplace sync does not accept the name. Installing from the GitHub marketplace in the CLIs is not affected.
- Environment variables: `SYNCLABS_RELAY_MODE`, `_LANG`, `_CONFIG` became `SYNC_RELAY_MODE`, `SYNC_RELAY_LANG`, `SYNC_RELAY_CONFIG`; `SYNCLABS_RELAY_BAND_AUTO` and `_BAND_THRESHOLD` became `SYNC_RELAY_AUTO` and `SYNC_RELAY_THRESHOLD`. The old names are not read.
- Folders: config in `%APPDATA%\sync_relay\config.json` (macOS and Linux: `$XDG_CONFIG_HOME/sync_relay/config.json`, or `~/.config/sync_relay/`), handoffs in `%LOCALAPPDATA%\sync_relay\handoffs` (`$XDG_STATE_HOME/sync_relay/handoffs`, or `~/.local/state/sync_relay/handoffs`). On first use, if the new config does not exist and the old `synclabs-relay` one does, it is copied (the old one is left in place). Old handoffs are not moved.

Tests: 90 for the hooks and script, 182 for the mod.

Upgrading from 0.1.x
1. Remove the old plugins: `claude plugin uninstall synclabs-relay-band@synclabs-relay`, then `claude plugin uninstall synclabs-relay@synclabs-relay`, then `claude plugin marketplace remove synclabs-relay`. On Codex: `codex plugin remove synclabs-relay@synclabs-relay` and `codex plugin marketplace remove synclabs-relay`.
2. Install the new one: `claude plugin marketplace add Sync-Labs-team/sync_relay` and `claude plugin install sync_relay@sync_relay` (Codex: `codex plugin marketplace add Sync-Labs-team/sync_relay`, `codex plugin add sync_relay@sync_relay`; approve the hooks again in `/hooks`). Restart the CLI.
3. Rename any `SYNCLABS_RELAY_*` variable you set to the `SYNC_RELAY_*` name above.
4. The plugin attempts to copy your config on first use. Remove the old `synclabs-relay/config.json` only after confirming the copy in `sync_relay/config.json`. Old handoffs stay in their original folder. The remembered `/relay auto` and `/relay button` choices are stored per plugin name and may start from the defaults again.


## 0.1.2

Fixes after publishing 0.1.1
- The band's status line no longer repeats the product name in its text (`auto off · 45k of 150k`, `measuring`, `switching…`). Claude Code already puts the plugin name in front of a mod's status line, so 0.1.1 showed `synclabs-relay-band: Sync_Relay · auto off · …`.
- `SendFeedback` is allowed in the main session. It only drafts a report on your machine and sends nothing. The other coordination tools (`ListAgents`, `TaskStop`, `PushNotification`, the `Cron*` tools, `ScheduleWakeup`, plan mode, `AskUserQuestion`, `ToolSearch`, `Skill`, `SendMessage`, `Agent`, `Task*`, `TodoWrite`) were already allowed. `Monitor` (runs a command), `WebFetch`, `WebSearch` and `Artifact` stay locked.
- Docs: `/relay` is a command of the band; typing `relay` as the whole message works with or without the band.

Tests: 87 for the core, 182 for the band.

Upgrading from 0.1.1
- Update both plugins (`claude plugin marketplace update synclabs-relay`, then `claude plugin update synclabs-relay` and `claude plugin update synclabs-relay-band@synclabs-relay`), then restart Claude Code. Nothing is stored under a new key in this release.
- If you only run the core, `relay` (no slash) is the way to switch; `/relay` exists only with the band installed.

## 0.1.1

Safe switch
- The core waits for a subagent that has not reported back before asking for the handoff, and the `Stop` warning waits too (it reads `background_tasks`).
- The handoff carries what `/clear` does not keep: the `/goal` (word for word), scheduled tasks (id, schedule, prompt, from `CronList`) and background commands or agents still running. Measured in `claude -p` 2.1.329: `/clear` drops the goal, keeps scheduled tasks and keeps background work running.
- When a handoff is given back after a failed delivery, its marker comes back with it.
- The band does not start its countdown while an agent is alive.

Switch point and commands
- The switch point is `floor + min(D, 0.8 x (C - floor))`: `D` is `threshold_tokens` (150,000 by default), `floor` the tokens of the session's first response (measured: everything the CLI loaded at the start, not a file), `C` the CLI's auto-compaction point (Claude Code: `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `autoCompactWindow`, then the model's window; Codex: `model_auto_compact_token_limit`). Examples with a floor of 30k: Claude 1M, 180k; Claude 200K, 166k; Codex with a limit of 120k, 102k.
- The band command is `/relay` (`auto`, `button`, `status`); any other argument prints the usage. Typing `relay` as the whole message does the same as `/relay`.
- New status line next to the statusLine: `Sync_Relay · auto off · 45k of 150k` (also `measuring`, `switching…`), and a fixed button `Sync_Relay auto: on/off`. `/relay button` hides only the button. `/relay button` and `/relay auto` are remembered between sessions. `/relay status` also shows whether the button is visible or hidden. New config keys `button` (default `true`) and `auto` (optional; without it auto starts off); they only count while the band's store has no value.

Code Mode
- Code Mode: the `REPL` wrapper and `Poll` (which waits for its result or a background agent's) are allowed in the main session; calls inside it are still checked by name.

Docs
- README in English, Portuguese (pt-BR) and Spanish; `docs/` with configuration, how it works and FAQ; `CONTRIBUTING.md`, `AGENTS.md` and issue forms. Contributions are by issue only.

Tests: 86 for the core, 182 for the band.

Upgrading from 0.1.0
- `/handoff`, `handoff` and `passagem` stop working. Use `relay` (with the band installed, `/relay` too).
- The `threshold`, `limiar` and `botao` subcommands are gone. Set `threshold_tokens` and `button` in the config file.
- A threshold you stored with the old command in the band's state is ignored. Set `threshold_tokens` in the config file if you want one.
- The switch point now depends on the model's window, so it can differ from the old fixed growth. `/relay status` shows it and where it comes from.
- There is a new status line.

## 0.1.0

First release. Both plugins are at 0.1.0.

Core (`synclabs-relay`, Claude Code and Codex)
- Lock: `PreToolUse` denies work tools in the main interactive session; subagents and automation (`claude -p`, `codex exec`) pass. Modes `enforce` (default), `remind`, `off`.
- Delegation table injected at `SessionStart`, built from the config (`routing`), with a report-size request and a `SubagentStop` hook that asks once for a shorter report.
- Handoff: the word `handoff` (or `passagem`, with or without `/`) asks the model to write the state of the work to a file; the next session in the same directory, in either CLI, receives it. The core is the only part that delivers it. Files live in a per-user folder, are taken once and expire after 30 minutes for delivery.
- Claude Code delivery: the marker `_req-<PID>.txt` holds the file name `<slug>-<8hex>.md`; an empty marker means canceled and delivers nothing. Without `CLAUDE_PID`, `/clear` delivers the only `<slug>-<8hex>.md` under 30 minutes old, and nothing when there are two or more. A handoff taken and then hit by an error before printing is renamed back.
- File names: `<readable part>-<h8>` (the last 60 characters of the lowercase path, then the FNV-1a 32-bit hash of the normalized directory), so directories like `my_app` and `my-app` never share a handoff. Claude Code adds `-<8 characters of the session id>`.
- The routing table is cut to fit what the handoff leaves under 9,000 characters; the handoff is never cut for it.
- `handoff_dir` follows one rule in the core and the band: `~` expands, Windows needs a drive or a network path, macOS and Linux a leading `/`, no `..` segment. `lang` is read the same way in both (case-insensitive, `pt`, `pt-*`, `en`, `en-*`).
- On macOS and Linux the default handoff folder is set to `0700` when the plugin uses it; a folder you configure in `handoff_dir` keeps its permissions. A folder of another user is refused.
- The Codex hook command reads `PLUGIN_ROOT` and falls back to `CLAUDE_PLUGIN_ROOT`.
- Cleanup after 7 days: `_req-N.txt`, `_detect-*.flag` and `_trace-<8hex>.md` in any folder; the handoff `.md` files (and `.usada.md`) only in the default folder, so a folder you configured never loses a note of yours.
- Permission: on Claude Code the core pre-approves only the `Write` of the session's own handoff file (main session, valid `CLAUDE_PID`, marker at most 10 minutes old, exact path, safe folder, target not a link, at most 8,000 characters), in every mode. `deny` and `ask` rules still apply.
- Context warning at `Stop`, when the context grew `threshold_tokens` over the session start.
- Config in one JSON file, English and pt-BR messages, no network calls.

Band (`synclabs-relay-band`, Claude Code only, optional)
- Banner and button that trigger the switch, an automatic mode (off by default) with a 15 s countdown, and the `/handoff` command (`auto`, `button`, `threshold`). The button sends `handoff` to the prompt and depends on the core for writing and delivery. Cancel empties the marker and withdraws the request. The success toast is "Handoff saved; new session opened.", which does not claim delivery.

Changed from the earlier local setup
- `/passagem` no longer exists as a command. Typing the word `passagem` still works, with or without `/`. The command is now `/handoff`, registered by the band.

Tests: 76 for the core, 161 for the band.

Codex support is untested in 0.1.0
- The plugin installs on Codex 0.170.0 and its hook command was run directly, without a model, and denied a tool as expected. It was not tested in a real Codex session: that the lock and the context warning work after you approve the hooks in `/hooks`, and that `handoff` followed by `/new` delivers the file, has not been seen. Tests are planned for the next version.

Install
- Installing from the GitHub repository was confirmed at publication, on Claude Code 2.1.329 and Codex 0.170.0. Installing from a local clone was run too.
