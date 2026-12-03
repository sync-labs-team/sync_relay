# How it works

## The lock

On `PreToolUse`, the main interactive session is denied any tool that is not on the free list: the orchestration tools (`Agent`, `SendMessage`, `AskUserQuestion`, `ToolSearch`, `Skill`, the task tools, plan mode, and on Codex `spawn_agent`, `wait`, `send_input`, `update_plan` and similar). Add more with `allowed_tools`.

The lock lets a few things through by your own list: Bash commands that match `read_commands` (a seed of harmless reads, one simple command with no shell metacharacter, quote, backslash or glob, first word literal; `cat`, `head` and `tail` only on a regular file within the size limit), `Read` of a small file or with a small `limit`, and the commands of the repository's `.claude/sync_relay.json`. What it frees and how to change it: [configuration.md](configuration.md#what-the-lock-lets-through). The user can also turn the lock off, or to a reminder, for the open session alone (`/relay off`, `/relay remind`, `/relay on`, or the same words typed as the whole message): the mode is stored per Claude Code process (`CLAUDE_PID`) or Codex session id, survives `/clear`, and wins over `SYNC_RELAY_MODE` and the config.

What counts as the main interactive session:

- Claude Code: the process was not started by `claude -p` or the SDK (`CLAUDE_CODE_ENTRYPOINT` does not start with `sdk`), and the call carries no `agent_id`.
- Codex: the rollout header names an interactive originator (`codex-tui`, `codex_work_desktop` by default) and the session is not a subagent.

If the plugin cannot tell, it does not block: it prints one message per session and carries on (fail open). The lock keeps the model on task; it is not a sandbox.

Code Mode (`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`): the `REPL` wrapper and `Poll` (waiting for its result) are on the free list. Each tool call inside it fires its own `PreToolUse` under the real tool name (`Read`, `Bash`, `Agent`...) and is judged like any other call, so `Read` is still denied and `Agent` still passes. Known limits: if the JavaScript of the REPL reads files or starts processes without calling a tool, that is outside the lock (the official documentation does not describe it); and because the plugin fails open, a hook failure in Code Mode means the inner call runs (Claude Code's default there, unless `onFailure` is `block`).

## The delegation table

When a main session starts, resumes, clears or compacts, the plugin injects a table of five layers (look up, technical judgment, build, hard debugging, plan), rendered from the config. The defaults are in [configuration.md](configuration.md). The table also asks subagents for a short report; a longer one (over `report_max_chars`) is sent back once by the `SubagentStop` hook. One more line tells the main session that Claude Code sends every Bash over about 180 s to the background, so it must wait for the end notice and return the final result, never only a partial one.

The `SubagentStop` hook also holds a subagent that tries to finish while a background shell or monitor task of the session is still running (`background_tasks` in the hook input; measured with `claude -p` 2.1.330, which lists the subagent itself as a `subagent` task and its `sleep` as a `shell` task, both `running`). It answers `block` with a reason asking it to wait for the end notice and then send the final report. It respects `stop_hook_active` and holds the same subagent at most twice. Subagents that run in parallel do not hold each other, and in `claude -p` it does nothing.

## The handoff

1. `relay` (the whole message; on Codex `/relay` is not a command) or `/relay` on Claude Code.
2. The hook tells the model to write the state to a Markdown file of at most 8,000 characters, in your language: your request, state, decisions, where everything is, what does not carry over by itself, numbered next steps, risks. On Claude Code the model writes it itself; on Codex it delegates the write to a subagent that inherits the context.
3. You start the new session: `/clear` in Claude Code, `/new` in Codex. On Claude Code with `/relay`, it does that for you.
4. The `SessionStart` hook of the new session puts the file in its context.

Delivery rules:

- Claude Code after `/clear`: the file named in the marker `_req-<PID>.txt` of this same process (`<PID>` is `CLAUDE_PID`), otherwise the one Codex wrote for the same directory. An empty marker means the switch was canceled and nothing is delivered. Without `CLAUDE_PID`, `/clear` delivers the only `<slug>-<8hex>.md` of the directory under 30 minutes old; with two or more, nothing.
- A new Claude Code window: only a Codex handoff for the same directory.
- Codex: the newest handoff for the same directory, including those written by Claude Code.
- A handoff older than 30 minutes is ignored. Each file is taken once (renamed to `*.usada.md`). If an error happens after a session took a file and before the text is printed, the file is renamed back and the marker is put back.
- The context a session start receives is at most 9,000 characters. The handoff goes in first and is never cut for anything else; the delegation table gets what is left.
- The handoff must have three sections with fixed titles (`## Current state`, `## Pending`, `## Next steps`; in pt-BR `## Estado atual`, `## Pendências`, `## Próximos passos`; in es `## Estado actual`, `## Pendientes`, `## Próximos pasos`). The session start that consumes a handoff (and only that one) shows the user a recap of 3 lines with the lock on (2 with it off; the Remote Control app prefixes every line of a hook message): the summary (the current state when there is no summary block), then the total count of next steps and pending items with a hint to continue, which is always shown, then the lock notice on a line of its own if enabled. A handoff where none of the three sections has content shows no recap; a section that is missing is just left out. What goes into the model's context does not change.

- Claude Code after `/clear` with no handoff delivered: the `SessionEnd` hook of the session that ends (`reason` `clear`) reads its transcript (last 512 KiB) and its task list, and writes up to 10 lines to `_clear-p<PID>.json` in the plugin's state folder; the `SessionStart(clear)` of the same process shows them once and deletes the file. Shown: a header line with the counts, then up to 5 open tasks of about 60 characters (in progress first, `+N` for the rest); the lock notice is a separate line; the `continue` hint joins the first line only with `"recap_context": true` and at least one open task; the last reply stays out of the screen and goes only to the model context. A file older than 75 seconds is ignored. `"recap": false` turns it all off. With `"recap_context": true` the same content, marked as history, also enters the context (4,000 characters at most), with a sentence asking the model to recreate the open tasks with `TaskCreate` only if you ask to continue (as a text list when the session has no task tool; see `CLAUDE_CODE_ENABLE_TODO_TOOLS` in the README). When a handoff is delivered, the handoff recap wins and the model is told to recreate its Next steps as tasks if its list is empty and not shared.

File names are `<readable part>-<h8>`, plus `-<first 8 characters of the session id>` on Claude Code. The readable part is the working directory in lowercase with every run of other characters turned into `-`, the last 60 characters. `h8` is the FNV-1a 32-bit hash of the UTF-8 bytes of the directory, so `my_app`, `my-app` and `My App` get different files.

- Codex jobs on Claude Code: the `SessionEnd` hook of the Codex plugin runs on every `/clear` and drops that session's jobs from its state; on Windows its `taskkill /PID` can fail under Git Bash and leave the job running orphaned, outside `/codex:status`. So the handoff request and the switch warning tell the model (and you) to run `/codex:status` first and collect (`/codex:result`) or cancel (`/codex:cancel`) each live job before `/clear`. Text only; sync_relay does not read the Codex plugin's state.

### Permission for the handoff write

On Claude Code, the plugin pre-approves one tool call: the `Write` of the session's own handoff file. All of these must hold: the main session; a valid `CLAUDE_PID` and a `_req-<PID>.txt` marker at most 10 minutes old; the path equals `<folder>/<name in the marker>`, with no `..` and no NTFS alternate stream; the folder is safe and the target is not a link; at most 8,000 characters. It applies in every mode. Your `deny` and `ask` rules still apply. Any other write follows the normal permission flow.

## The switch point

The switch is due when the context reaches:

```
floor + min(D, 0.8 x (C - floor))
```

- `D` is `threshold_tokens` if you wrote it, else the point learned from your own transcripts (`adaptive`, on by default; see below), else 150,000.
- `floor` is the token count of the session's first response. It is measured, not read from a file: it is everything the CLI loaded at the start (system prompt, tool definitions, MCP servers, skills, memory, and files such as CLAUDE.md and AGENTS.md).
- `C` is the CLI's auto-compaction point, which fires 33k before the window ends (the window minus 20k for the reply and 13k of margin). Claude Code: the window is `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, else `modelSettings.<model>.autoCompactWindow` in settings (what `/autocompact` saves; `"auto"` means the default below), else `autoCompactWindow` in settings, else the model's default: 400k on a 1M model (the `auto` of Claude Code 2.1.334; it is also what you get when `/autocompact` saved nothing, as after "Apply (all models)") and 200k on a 200K one (`CLAUDE_CODE_DISABLE_1M_CONTEXT` forces 200K). An explicit 1M, such as the one "Keep 1M" saves, is respected (`C` = 967k). `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` can lower it. The 400k of `auto` comes from a flag Claude Code serves remotely, so it may change; sync_relay assumes 400k until it can read the real point. Codex: `model_auto_compact_token_limit` in `config.toml`; absent means no ceiling and `D` applies alone.

With a floor of 30k: Claude on a 1M window (`auto`, `C` = 367k) switches at 180k; Claude on 200K (`C` = 167k) at 139.6k; Codex with a limit of 120k at 102k. `/relay status` shows the current number and where `C` came from. The `Stop` hook warns; the mod shows the same point in its status line and, with auto on, switches by itself.

## The safe switch

- The switch waits for a subagent that has not reported back. The mod does not start counting while an agent is alive, and the `Stop` warning waits for the turn the report brings. A background shell command does not hold it, since a server may never end.
- The handoff carries what `/clear` does not keep intact. Measured in `claude -p` 2.1.329: `/clear` drops an active `/goal`, keeps scheduled tasks (`CronList`) and keeps background work running, with its notices arriving in the new session. So the file holds the goal's condition word for word, each scheduled task (id, schedule, prompt, so the new session does not create it twice) and each background command or agent still running (id, what it does, output file).
- If the handoff comes back from a failed delivery, the marker comes back with it, so the next `/clear` still gets it.

## Does the switch pay off?

This section is an estimate from our measurements, with the caveats below.

Measured (Claude Code 2.1.328, `claude -p`, 7 runs, haiku and opus): a new session does not start from zero. A prefix of about 70,000 tokens (system prompt, tools, CLAUDE.md, memory) came mostly from cache, but irregularly: between 0 and about 68,000 tokens were written to cache on the first message. The write was 0 tokens in 2 of the 7 runs, about 31,000 in 2 and between 48,000 and 68,000 in the other 3. We did not find out why it varies.

The original calculation estimated break-even at about 10 turns with a warm cache and 27 with a cold cache when switching at 150,000 total context tokens. It assumed 0.1x cache reads, 2x one-hour cache writes and 5x output.

Since 0.3.0 the switch point is learned from your history. The learner uses published API price ratios as a cost proxy, in units of each model's base input price. We did not measure how subscription quotas weight these tokens.

- For each response after crossing `Y`, the learner caps the cut at the smaller of `Y` and the observed growth above the session's fixed floor, then subtracts the 3,000-token handoff. If the resulting cut is zero or negative, the response contributes zero savings. It removes cached tokens first on a hit or fresh tokens first on a miss, uses the observed average price of fresh input, and prices the remaining input at its resulting tier.
- Switching once costs `S(Y) = 2 kappa (P + Y) + 5 x 2,500 + E0 + X`. The model assumes two context reads and a 2,500-token handoff at 5x the base input rate. `kappa` is the mean marginal input rate across responses, `E0` is the measured opening cost beyond a cache read of the floor, `P` is the median floor, and `X` is the measured cost below.
- `D` is the smallest growth `Y` above the floor, in steps of 10,000, where the 25th percentile of total input savings after crossing covers `S(Y)`. The total includes responses from sessions that continued the work. At least 8 sessions must have reached `Y`. If no `Y` pays, there is no early point: with a known `C` only the guard before auto-compaction applies; with no `C` known (Codex without `model_auto_compact_token_limit`) there is no guard either, so the rule of 0.1.1 applies (`threshold_tokens` or 150,000) and `relay learn` says `learned: late, no compaction limit known -> default`. The learned point has no range of its own; the only cap is physical, `0.8 x (C - floor)`.
- When the pricing calculation changes, the learner rebuilds its cached statistics from available transcripts. Until it recomputes a threshold for a CLI, Relay uses the explicit setting or the default.
- The floor is always the tokens the API counted in a session's first response, never an estimate from files, in both CLIs: CLAUDE.md, AGENTS.md, MCP servers and skills are in it because the API counted them.
- Chains: a session that opens within 30 minutes after another of the same project (same folder) that had grown at least 50k counts as its continuation. It needs no marker, so it works on history that already exists. A restart without a handoff in the same situation counts too.
- `X`, the cost the old floor on the point protected against, is measured: for each such continuation with enough responses, the input tokens it paid in its first 5 responses after the opening one (entry price, plus cache writes at their price) minus 5 times its own later average. The median over your continuations is added to `S`. Read calls (`Read`, `Grep`, `Glob`) in those turns are counted and shown by `/relay status`, but not added, because the tokens they brought are already in `X`. Codex rollouts are measured on tokens only. With no continuation in the history yet, `X` is 0 and `/relay status` says that it is not counted.

The learner uses these price ratios (`preco_modelo` in the core).

- Anthropic ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)): cache write 1.25x (5 minutes) or 2x (1 hour), cache read 0.1x; on Claude Opus 5.5 and Sonnet 5.5 the read is 0.05x; on Fable 5.1 to 5.2 and Mythos 5.1 to 5.2 it is 0.025x. Haiku 5.5 over a 100,000-token prompt pays 5x on everything. Output is 5x the input price on Opus 5.5, Sonnet 5.5 and Haiku 5.5. An unknown model is read at 0.1x with no tier. Claude Code writes the 1-hour cache for the main conversation on a subscription and 5 minutes with an API key ([prompt caching](https://code.claude.com/docs/en/prompt-caching)); the transcript records which one each response used, so the learner does not need to know your plan.
- OpenAI charges 0.05x for cached input on GPT-6.2 Sol and Astra and GPT-6.1 Sol and Terra. GPT-6 Sol, Astra and Luna use 0.1x. All seven double input and cache rates above 272,000 input tokens. The API also charges 1.5x for output above that cutoff. The learner estimates input savings and uses its fixed handoff output assumption. When a Codex rollout records cache writes, the estimate uses the default 30-minute rate of 1.25x. The rollout's aggregate count cannot distinguish 12-hour writes, which cost 2.5x. [Pricing](https://developers.openai.com/api/docs/pricing) · [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching).

After a pricing model update, the learner rebuilds its old per-transcript aggregates from transcripts still within the retention window. Aggregates whose source transcript is gone expire from the calculation.

The learner also assumes a restart without a handoff costs the same as one with a handoff. The estimate excludes any effect of long contexts on answer quality.

Session start with the learner, measured on Windows: 60 `SessionStart` runs through the real hook against 300 synthetic transcripts (319 MB). The learner is not part of the hook: the hook answers, then starts a detached process (`learn-bg`) that reads the history, takes a lock file (`learn.lock`, in the learner folder) so only one runs, and gives up after 20 seconds (the rest is read by the next one). The 90th percentile was 0.215 s and 0.242 s in two runs, against 0.150 s and 0.202 s for 0.1.1 (at most 0.07 s above); the slowest start was 0.299 s. Reading inside the hook took up to 2.2 s for the first starts. Linux and macOS were not measured.

Hook cost, measured: 50 `PreToolUse` calls through Git Bash on Windows, with `python3` being the Microsoft Store shortcut, took a median of 196 ms each (90th percentile 225 ms). Measuring only the interpreter: 115.6 ms through the shortcut against 25.5 ms with Python from python.org. Other systems were not measured.

## Privacy

- No network calls, in any hook or script.
- The hooks read the transcript (Claude Code) or the rollout (Codex) of the current session, only for token counts, the model id (Claude Code) and, on Codex, `originator` and `source` in the first line. They never print or store the rest, with one exception: the recap of `/clear` described next (on by default, `"recap": false` turns it off).
- The recap of `/clear` (Claude Code, `"recap": true`) reads the transcript and task list of the session that ended, and keeps up to 10 lines of it (your last request, last reply and task subjects, each cut to 160 characters; up to 500 and 800 characters more when `recap_context` is on) in `_clear-p<PID>.json` in the plugin's private state folder (beside `learned.json`, never in `handoff_dir`) for about a second, until the next session start of the same process. If the process dies in between, the file stays until the weekly cleanup. The screen text goes where Claude Code shows the session, including a remote view, and into the new session's transcript, not to the model. The `SessionStart(clear)` also copies it to `_tela-p<PID>.json` in the same folder; the band reads that copy, shows it above the prompt until your next message (Claude Code 2.1.333 and later show the start message only under ctrl+o after `/clear`) and deletes it. With `"recap_context": true` the text goes to the model provider of the new session.
- The `/clear` hooks (Claude Code) leave one line each in `stats/clear.log` beside `learned.json` (never in `handoff_dir`): UTC time, event (`SessionEnd` or `SessionStart`), `CLAUDE_PID`, duration in milliseconds and the outcome (`gravou`, `mostrou`, `vazio`, `prazo` or `erro:<exception type>`). No conversation text. Each line is one append, so hooks running at the same instant both leave theirs; when the file passes 8 KiB it is cut back to the last 50 lines (a line appended during that cut can be lost). The `SessionEnd` hook writes nothing once its 0.9 s budget is spent, and a log that cannot be written never stops the hook (no temporary file is left behind). Delete the file to forget it.
- The learner (on by default, `"adaptive": false` turns it off) reads all your local transcripts but keeps only numbers: token counts and prices, counters, hashes (of the file name and message ids, and of the project folder: SHA-256 of a random per-machine salt and the folder name, 16 hexadecimal digits, kept in the `salt` file beside `learned.json`), timestamps (the start and end of each session, in seconds). No text, path, folder name or project name is stored, and nothing leaves your machine. It writes `learned.json` and the folder `stats` beside the handoffs folder (never in a configured `handoff_dir`); on macOS and Linux that folder is `0700`, and a link or junction is refused. Delete both to forget what it learned.
- The handoff file holds what the model wrote about your work, which may include client or project details. It stays in a folder under your own user profile, never in your repository. On macOS and Linux the plugin keeps the default folder at mode `0700`; a folder you set in `handoff_dir` keeps its permissions. The plugin refuses a folder that is a symlink or belongs to another user.
- Files older than 7 days are deleted when a session starts, only with names the plugin writes: `_req-N.txt`, `_detect-*.flag`, `_trace-<8hex>.md`, `_modo-*.txt`, `_repo-*.flag`, `_alias-*.flag`, `_sub-*.n`, `_clear-p*.json` and `_tela-p*.json` in any folder (the last two live in the state folder); the handoff `.md` files only in the default folder.
- The mod keeps a small trace file per session in the handoff folder (`_trace-<id8>.md`: events and timing, the last 200 lines, never the handoff text).

## Known limits

- The `/clear` recap is Claude Code only: Codex 0.172 gives a hook nothing that identifies the session that ended, and one process can host several sessions, so a recap could show another session's text. Only the handoff recap works there.
- `SessionEnd` has 1.5 seconds shared by all its hooks (a `timeout` in a plugin does not raise it). The plugin gives itself 0.9 s and writes nothing if it runs out, so a very long transcript or task list can mean no recap. A `/clear` path that does not start a session shows nothing; the file waits for the next start of that process.
- If both removing a consumed `/clear` recap file and replacing it by a tombstone fail, and the disk recovers within 75 seconds, the recap of one session can show in place of another's (same process and same user; nothing leaves the machine). Accepted.
- The recap reads the end of the transcript only: if the last reply is larger than 512 KiB (or the request is, when there are no tasks to show) or a task list passes 200 entries, the header says `(partial)`. The task file format is internal to Claude Code and read defensively.
- Local Codex installation and hook replay were verified on Windows in earlier 0.3.0 candidates. Earlier live QA showed the handoff summary in the first turn; display before the first prompt has not been verified. Full validation of this candidate in a live TUI session is pending. Codex runs plugin hooks only after you approve them in `/hooks`; unapproved hooks fail silently.
- The lock depends on signals the CLIs do not document (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, the Codex `originator` and `source`). A CLI update can change them. If the plugin cannot read the signal, the lock is off for that session; if `agent_id` disappears, subagents would be denied: set `SYNC_RELAY_MODE=off` until the plugin is updated.
- Claude Code handoffs in a directory can be read by Codex for 30 minutes.
- The background-task hold cannot tell whose task it is: `background_tasks` is scoped to the whole session, so a shell the main session started also holds a finishing subagent, at most twice. Whether the subagent then really waits for the notice and resumes was not measured in an interactive session.
- A command is checked as text, not run: a program that writes or deletes by itself is as safe as your list. The first word of every pattern is literal and the seed names only read commands, but a command you add (`docker *`) is yours.
- The lock keeps the model on course; it is not a sandbox. A subagent is free to write files, including the mode file (`_modo-*.txt`) and the repository file, and the lock cannot tell. A scheduled prompt (`/loop`, `CronCreate`, `ScheduleWakeup`) reaches `UserPromptSubmit` like a typed one, and the hook input does not say which is which, so `relay off` in a scheduled prompt turns the lock off (the hint on how is shown to you only, never to the model).
- `Read` with a `limit` up to `read_max_lines` reads any file, as a subagent would. Accepted.
- `SubagentStop` can hold a subagent for a task of the main session, at most twice. Accepted.
- A `handoff_dir` that passes the rule but cannot be used (a link or a junction) is not noticed by the mod: the script falls back to the default folder and the two look at different folders. Use a plain folder of your own.
- On Windows, a successful folder check by the Codex hook does not establish that the handoff writer can write there. If writing fails, the handoff is incomplete. Respect the access policy; Relay does not grant permissions on behalf of the writer. A fallback directory is not authorization to proceed.
- The mod uses the Claude Code mods API, which is in early access and can change. It sees agents only, not background shell commands; the handoff file carries those.
- Python and mod suites passed on Windows and Ubuntu 24.04.5 LTS under WSL2 on the earlier commit `81a6ef3`. This candidate still needs qualification; native Linux outside WSL2 and macOS have not been verified.
