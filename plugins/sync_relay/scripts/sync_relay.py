"""sync_relay core: one hook script for Claude Code and Codex (`python3 sync_relay.py claude|codex`).

The main interactive session only orchestrates; work goes to subagents. Standard library only, Python >= 3.9.

- PreToolUse: denies work tools in the main interactive session (mode `enforce`). Subagents (`agent_id`),
  automation (`claude -p`, `codex exec`) and orchestration tools pass. Also let through: Bash matching `read_commands` (ONE simple
  command, no shell metacharacter), small Read, and `allowed_commands` of <repo>/.claude/sync_relay.json (only loosens).
- UserPromptSubmit: short reminder per message; the word `relay` (whole message, `/` optional) asks for the handoff file.
  `relay off|remind|on` (whole message) sets the lock mode of THIS session (file `_modo-<key>.txt`, key = CLAUDE_PID or
  session id); precedence session > SYNC_RELAY_MODE > config. SYNCLABS_RELAY_* still work until 0.4.0 (one notice).
- SessionStart: routing table (from config) for the main session; delivers a pending handoff to a new session
  (`startup`/`clear`), the only one that does in both CLIs (the band mod only triggers the switch); deletes handoff
  files older than 7 days.
- Stop: warns at the switch point, floor + min(D, 0.8 x (C - floor)): C = the CLI's auto-compaction point (see compactacao);
  D = `threshold_tokens` if written, else the point learned from the person's own transcripts (`adaptive`, on by default;
  see "learned switch point"; minimum 150k when learned), else 150k; not while a subagent runs. SessionStart (main interactive session) learns a bit
  more of the history after it answers; the message `relay learn` or `python3 sync_relay.py learn` learns all of it.
- SubagentStop: asks once for a shorter report when it passes `report_max_chars`. Holds a subagent (block, at most 2x) while a
  shell or monitor background task still runs.

Config: see README (file `sync_relay/config.json`; env SYNC_RELAY_MODE / _LANG / _CONFIG win over it).
Any error: do nothing (fail open). Output is ASCII JSON: under a pipe the Windows stdout is cp1252.
"""
import glob
import hashlib
import json
import locale
import ntpath
import os
import posixpath
import re
import shutil
import stat
import statistics
import sys
import tempfile
import time
from unicodedata import category
from fnmatch import fnmatchcase
from datetime import datetime
from pathlib import Path

LIVRES = {
    # Claude Code
    "Agent", "Task", "SendMessage", "ListAgents", "AskUserQuestion", "TaskCreate", "TaskUpdate",
    "TaskList", "TaskGet", "TaskStop", "TaskOutput", "ToolSearch", "Skill", "Workflow",
    "ReadNotifications", "ScheduleWakeup", "SendUserFile", "PushNotification", "EnterPlanMode",
    "ExitPlanMode", "CronCreate", "CronList", "CronDelete", "EndConversation", "TodoWrite",
    "SendUserMessage", "TeamCreate", "SendFeedback",  # SendFeedback drafts a local report, sends nothing
    "REPL",  # Code Mode wrapper: each inner tools.X() call fires its own PreToolUse with the real name, still judged
    "Poll",  # Code Mode: waits for the result of the REPL or of a background agent
    # Codex
    "spawn_agent", "wait_agent", "wait", "send_input", "send_message", "followup_task", "list_agents",
    "multi_agent_v1wait_agent", "multi_agent_v1send_input",
    "collaborationspawn_agent", "collaborationwait_agent",
    "collaborationsend_message", "collaborationlist_agents", "collaborationfollowup_task",
    "collaborationinterrupt_agent", "multi_agent_v1close_agent", "multi_agent_v1resume_agent",
    "interrupt_agent", "close_agent", "resume_agent", "update_plan", "request_user_input",
    "request_user_input_async",
}
# Codex session control, not work: read or create the goal, talk to the user (update_goal is judged below). Codex only:
# the hook knows the CLI, so a Claude tool with one of these names stays denied
LIVRES_CODEX = {"collaborationsend_input", "get_goal", "create_goal", "send_message_to_user_async"}
CAMADAS = ("lookup", "judgment", "build", "hard", "plan")


def _camada(claude, codex):
    return {"claude": dict(claude), "codex": dict(codex)}


PADRAO = {
    "mode": "enforce",
    "lang": "auto",
    "threshold_tokens": 150000,  # optional in the file: absent = this value (written = it wins over the learned one)
    "adaptive": True,  # learn the switch point from the person's own transcripts; false = the fixed rule of v0.1.1
    "button": True,  # read by the band only (fixed button above the prompt); here so the shared file stays valid
    "stop_warning": True,
    "recap": True,  # /clear without a handoff (Claude Code): shows the last request, last reply and tasks of the session that ended; false = nothing is read or kept
    "recap_context": False,  # also puts that recap, marked as history, in the new session's context (it goes to the model provider)
    "report_max_chars": 4000,
    "handoff_dir": "",
    "allowed_tools": [],
    "allow_reads": True,  # false turns off read_commands and the Read exception (not the repo file)
    # The seed of the lock's read exception: a starting point, not a rule hidden in the code. Whole command, token by token:
    # `*` as a token = one word (the last token = one or more words), inside a token = any characters; `!x` = deny when
    # any argument matches x. The FIRST word of a pattern is always literal. Replace or empty it in the config; the fixed
    # part is the shell-structure check, the first-word rule and the file check of cat/head/tail.
    "read_commands": ["git status", "git status *", "git log", "git log *", "git diff --stat", "git diff --stat *",
                      "git diff --name-only", "git diff --name-only *", "git branch", "git branch --show-current", "ls", "ls *", "pwd",
                      "cat *", "head *", "tail *", "git --version",
                      "!-o", "!--ou*", "!-f*", "!-F*", "!-[!-]*f*", "!-[!-]*F*", "!--follow*"],
    "read_max_kb": 64,  # cat/head/tail/Read of a file over this are not read exceptions
    "read_max_lines": 200,  # Read with `limit` up to this is allowed whatever the file size
    "codex_interactive_originators": ["codex-tui", "codex_work_desktop"],  # measured in real rollouts
    "routing": {  # model None = do not pass a model, the subagent inherits the session's
        "lookup": _camada({"agent": "Explore", "model": "haiku", "effort": "low"},
                          {"agent": "explorer", "model": None, "effort": "low"}),
        "judgment": _camada({"agent": "general-purpose", "model": "sonnet", "effort": "medium"},
                            {"agent": "explorer", "model": None, "effort": "medium"}),
        "build": _camada({"agent": "general-purpose", "model": "sonnet", "effort": "medium"},
                         {"agent": "worker", "model": None, "effort": "medium"}),
        "hard": _camada({"agent": "general-purpose", "model": "opus", "effort": "high"},
                        {"agent": "worker", "model": None, "effort": "high"}),
        "plan": _camada({"agent": "general-purpose", "model": "opus", "effort": "xhigh"},
                        {"agent": "worker", "model": None, "effort": "high"}),
    },
}
MODOS = ("enforce", "remind", "off")
EVENTOS = {"PreToolUse", "UserPromptSubmit", "SessionStart", "SessionEnd", "Stop", "SubagentStop"}
PALAVRAS_HANDOFF = {"relay"}
INICIO_HANDOFF = {"startup", "clear"}  # fork, resume and compact never consume a handoff
VIDA_ARQUIVO = 7 * 86400
# slug() is [a-z0-9-] and never starts with '-': names have no separator and no other dot
NOME_DO_PLUGIN = re.compile(r"[a-z0-9-]+(\.usada)?\.md")  # only in the default folder
# underscore files: the plugin's own, cleaned in ANY folder (a configured one may hold the user's notes, never these)
NOME_SUBLINHADO = re.compile(r"_req-[0-9]+\.txt|_detect-[^/\\]+\.flag|_stop-[A-Za-z0-9]+\.flag|_trace-[0-9a-f]{8}\.md"
                             r"|_modo-[ps][A-Za-z0-9]+\.txt|_repo-[ps][A-Za-z0-9]+-[0-9a-f]{8}\.flag|_alias-[ps][A-Za-z0-9]+\.flag|_sub-[A-Za-z0-9_-]{1,64}\.n|_(?:clear-p[0-9]{1,10}|tela-p[0-9]{1,10}(?:-[A-Za-z0-9_-]{1,128})?)\.json(?:\.[0-9]{1,10}\.tmp|\.lido)?")
ALIAS_ANTIGOS = ("MODE", "LANG", "CONFIG")  # SYNCLABS_RELAY_<X> worked before 0.2.0; out in 0.4.0
MODOS_SESSAO = {"off": "off", "remind": "remind", "on": "enforce"}  # what the user types -> what is stored
MAX_BLOCOS_SUB = 2  # a subagent is held at most this many times for a background task
# fixed rule of the read exception: ONE simple command, no quote, escape, expansion or glob, so the split on spaces is exact
NAO_E_COMANDO_SIMPLES = re.compile(r"[|;&<>`$()\r\n'\"\\~*?\[\]{}]")
FIM_DE_TAREFA = {"completed", "failed", "killed", "cancelled", "stopped"}
VALIDADE_PERMISSAO = 10 * 60  # the marker is fresh only while the handoff it asked for is being written
VALIDADE_HANDOFF = 30 * 60  # asked and switched right away; older belongs to another conversation
LIMITE_CONTEXTO = 9000  # hooks doc: additionalContext over 10,000 chars becomes a file path + 2,000-char preview
MAX_HANDOFF = 8000
MAX_HANDOFF_SUMMARY = 1200
SUMMARY_START = "<!-- sync-relay-summary -->"
SUMMARY_END = "<!-- /sync-relay-summary -->"
JANELA_200K = 200000
JANELA_AUTO = 400000  # shortcut: the "auto" window of 1M models in Claude Code 2.1.334 comes from a remote flag (300k-1M); read it from the mod (autoCompactThreshold) when measured
FOLGA_COMPACTACAO = 33000  # compaction fires at window - min(maxOutput, 20000) - 13000
JANELA_MIN = 100000  # CLAUDE_CODE_AUTO_COMPACT_WINDOW and autoCompactWindow: the doc's minimum
MIN_1M = {"opus": (4, 7), "sonnet": (5, 0), "haiku": (5, 5)}  # first version with the 1M window by default
# recap of the session a /clear ended (SessionEnd writes it, the next SessionStart of the same process shows it)
HARNESS = re.compile(r"\s*<(?:task-notification|command-(?:name|message|args)|local-command-[a-z]+|bash-(?:input|stdout|stderr)|system-reminder)\b")
ID_LISTA = re.compile(r"[A-Za-z0-9_-]{1,64}")
ID_TELA = re.compile(r"[A-Za-z0-9_-]{1,128}")  # session_id in the name of the screen copy: it comes from outside
ARQ_TAREFA = re.compile(r"[0-9]{1,6}\.json")
CTX_LIMPA = re.compile("</?previous-session>|[\ud800-\udfff]")
JANELA_RECAP = 512 * 1024
MAX_TAREFA = 64 * 1024
MAX_ENTRADAS = 200
MAX_TAREFAS_CTX = 20  # tasks listed in the recap context: the first 10 by id plus those they wait for
FOLGA_MARCA = 500  # room left in MAX_RECAP_CONTEXTO for the untrusted-history mark and the tags, in any language
MAX_RECAP_CONTEXTO = 4000
MAX_RECAP_ARQ = 64 * 1024
PRAZO_RECAP = 0.9  # seconds: the SessionEnd budget is 1.5 s of wall time shared by all its hooks, minus ~0.2 s of Python start-up, with slack
VALIDADE_RECAP = 75  # seconds: SessionStart:clear began 0.4-1.1 s after the /clear in 7 real cases; 75 covers the 60 s cap a user may set; older = no recap


# ---------- config ----------
def _join(nt):
    return (ntpath if nt else posixpath).join


def caminho_config(env, home, nt):
    if env.get("SYNC_RELAY_CONFIG"):
        return env["SYNC_RELAY_CONFIG"]
    j = _join(nt)
    base = env.get("XDG_CONFIG_HOME") or (env.get("APPDATA") if nt else None) or j(home, ".config")
    return j(base, "sync_relay", "config.json")


def _str_ou_none(v):
    return v is None or isinstance(v, str)


def mesclar(user):
    """Defaults + user config, key by key (routing: layer by layer). Wrong types and unknown keys are ignored."""
    c = json.loads(json.dumps(PADRAO))
    if not isinstance(user, dict):
        return c
    for k, v in user.items():
        if k == "routing" and isinstance(v, dict):
            for camada, por_cli in v.items():
                for cli, r in (por_cli.items() if camada in CAMADAS and isinstance(por_cli, dict) else ()):
                    if cli in c["routing"][camada] and isinstance(r, dict):
                        for campo, val in r.items():
                            if campo in ("agent", "effort") and isinstance(val, str) and val:
                                c["routing"][camada][cli][campo] = val
                            elif campo == "model" and _str_ou_none(val):
                                c["routing"][camada][cli][campo] = val or None
        elif k in PADRAO and k != "routing" and type(v) is type(PADRAO[k]):
            if k == "mode" and v not in MODOS:
                continue
            if k in ("threshold_tokens", "read_max_kb", "read_max_lines") and v <= 0:
                continue
            if k in ("allowed_tools", "codex_interactive_originators", "read_commands") and not all(isinstance(x, str) for x in v):
                continue
            c[k] = v
            if k == "threshold_tokens":
                c["threshold_escrito"] = True  # not part of PADRAO: written in the file, so it beats the learned point
    return c


def migrar_config(env, home, nt):
    """Copy the pre-0.2.0 config without replacing the destination. Return the legacy path on failure."""
    novo = caminho_config(env, home, nt)
    if env.get("SYNC_RELAY_CONFIG") or os.path.exists(novo):
        return
    m = ntpath if nt else posixpath
    antigo = m.join(m.dirname(m.dirname(novo)), "synclabs-relay", "config.json")
    try:
        if os.path.isfile(antigo):
            pasta = os.path.dirname(novo)
            os.makedirs(pasta, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=pasta, prefix=".config-") as tmp:
                copia = os.path.join(tmp, "config.json")
                shutil.copyfile(antigo, copia)
                # Windows rename refuses to replace; POSIX needs a hard link for that guarantee.
                publicar = os.rename if os.name == "nt" else os.link
                publicar(copia, novo)
    except OSError:
        return antigo


def ler_config(env, home, nt):
    antiga = migrar_config(env, home, nt)
    nova = caminho_config(env, home, nt)
    try:
        try:
            arquivo = open(nova, encoding="utf-8-sig")  # drops a BOM
        except FileNotFoundError:
            if antiga is None:
                raise
            arquivo = open(nova if os.path.lexists(nova) else antiga, encoding="utf-8-sig")
        with arquivo as f:
            return mesclar(json.load(f))
    except (OSError, ValueError, RecursionError):  # deeply nested JSON: default config, lock stays on
        return mesclar(None)


def aliasar(env):
    """(env, names used): a SYNCLABS_RELAY_<X> stands in for SYNC_RELAY_<X> only when the new one is not set.
    shortcut: runs on every call; remove with the aliases in 0.4.0."""
    novo, usados = dict(env), []
    for x in ALIAS_ANTIGOS:
        if env.get("SYNCLABS_RELAY_" + x):
            usados.append("SYNCLABS_RELAY_" + x)
            if not env.get("SYNC_RELAY_" + x):
                novo["SYNC_RELAY_" + x] = env["SYNCLABS_RELAY_" + x]
    return novo, usados


def modo(cfg, env, sessao=None):
    """Session mode (typed by the user) > SYNC_RELAY_MODE > config. `on` in a session keeps `force` if the env asked for it."""
    m = env.get("SYNC_RELAY_MODE")
    m = m if m in ("off", "remind", "enforce", "force") else None
    if sessao:
        return "force" if sessao == "enforce" and m == "force" else sessao
    return m or cfg["mode"]


def pasta_configurada(valor, env, home, nt):
    """The configured handoff_dir if valid, else None. One rule, repeated by the band (tests/vectors/paths.json):
    '~' at the start expands to home; Windows needs a drive (C:\\ or C:/) or UNC (\\\\srv\\share), POSIX a '/';
    no '..' segment (Windows strips trailing dots and spaces, so '.. ' and '...' count). No isabs: it changed in 3.13."""
    d = valor
    if d == "~" or d[:2] in ("~/", "~\\"):
        d = (env.get("USERPROFILE" if nt else "HOME") or home) + d[1:]
    ok = re.match(r"[A-Za-z]:[\\/]|\\\\[^\\/]+\\[^\\/]", d) if nt else d.startswith("/")
    if ok and not any(re.fullmatch(r"\.\.[. ]*", p) for p in re.split(r"[\\/]", d)):
        return d
    return None


def handoff_dir(cfg, env, home, nt):
    if cfg.get("handoff_dir"):
        d = pasta_configurada(cfg["handoff_dir"], env, home, nt)
        if d:
            return d  # anything else falls to the default folder
    j = _join(nt)
    if nt:
        return j(env.get("LOCALAPPDATA") or j(home, "AppData", "Local"), "sync_relay", "handoffs")
    return j(env.get("XDG_STATE_HOME") or j(home, ".local", "state"), "sync_relay", "handoffs")


# ---------- i18n ----------
def lang_conhecido(v):
    """pt, pt-br, pt_BR, pt-* -> pt-BR; es, es-*, es_* -> es; en, en-*, en_* -> en (any case); anything else None. The band repeats this."""
    m = re.fullmatch(r"(pt|en|es)(?:[-_].*)?", v.lower(), re.S) if isinstance(v, str) else None
    return None if not m else {"pt": "pt-BR", "es": "es", "en": "en"}[m.group(1)]


def lang_livre(v):
    """A free language name (Claude Code's `language`, a system locale): the codes above, or a name that has port / span|espa / engl in it
    ("Português", "español", "English (US)"); anything else None. The band repeats this."""
    if not isinstance(v, str):
        return None
    s = v.strip().lower()
    if lang_conhecido(s):
        return lang_conhecido(s)
    for palavra, lang in (("port", "pt-BR"), ("span", "es"), ("espa", "es"), ("engl", "en")):
        if palavra in s:
            return lang
    return None


def idioma_do_claude(cli, cwd, env, home):
    """Raw `language` of Claude Code: .claude/settings.local.json, then .claude/settings.json in the cwd, then the user's
    settings.json (CLAUDE_CONFIG_DIR or ~/.claude): Claude Code's own precedence, the first file that sets it wins. Codex has no such key."""
    if cli != "claude":
        return None
    pastas = [os.path.join(cwd, ".claude") if isinstance(cwd, str) and cwd else None]
    arquivos = [(pastas[0], "settings.local.json"), (pastas[0], "settings.json"),
                (env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"), "settings.json")]
    for pasta, nome in arquivos:
        j = _json_dict(os.path.join(pasta, nome)) if pasta else None
        if j and isinstance(j.get("language"), str) and j["language"].strip():
            return j["language"]
    return None


def _locale_nativo():
    """The Windows user locale name ("pt-BR") straight from kernel32, no subprocess; "" when it cannot be asked."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(85)
        return buf.value if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85) else ""
    except Exception:
        return ""


def _locale_do_sistema(getlocale, nt):
    """The system locale as a lower-case string ("" when there is none)."""
    try:
        loc = (getlocale()[0] or "")
    except (ValueError, TypeError):
        loc = ""
    if not loc and nt:  # getlocale came back empty: ask Windows directly
        loc = _locale_nativo()
    return loc.lower()


def escolher_lang(cfg_lang, env, getlocale=locale.getlocale, claude=None, nt=None):
    """env SYNC_RELAY_LANG, then config `lang` (unknown or auto: skipped), then Claude Code's `language` (raw string), then the machine:
    on Windows the system locale alone when it exists (pt is pt-BR, es is es, anything else en; LANG there is usually the Git Bash/MSYS
    one, so LC_ALL/LC_MESSAGES/LANG count only when the locale is empty); elsewhere those variables first, then the locale."""
    nt = os.name == "nt" if nt is None else nt
    for v in (env.get("SYNC_RELAY_LANG"), cfg_lang):
        if lang_conhecido(v):
            return lang_conhecido(v)
    if lang_livre(claude):  # an unknown name: the system decides
        return lang_livre(claude)
    sistema = _locale_do_sistema(getlocale, nt)
    if nt and sistema:
        return lang_livre(sistema) or "en"
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):  # POSIX precedence; the first one set wins
        if env.get(k):
            return lang_livre(env[k]) or "en"
    return lang_livre(sistema) or "en"


def _carregar(nome):
    try:
        with open(Path(__file__).resolve().parent.parent / "messages" / (nome + ".json"), encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def mensagem(lang_msgs, en_msgs, chave):
    """Key missing in the chosen language falls back to English."""
    return lang_msgs.get(chave) or en_msgs.get(chave) or ""


def fmt(texto, **kw):
    try:
        return texto.format(**kw)
    except (KeyError, IndexError, ValueError):
        return texto


class Textos:
    def __init__(self, lang):
        self.en = _carregar("en")
        self.lang = self.en if lang == "en" else _carregar(lang)

    def __call__(self, chave, **kw):
        return fmt(mensagem(self.lang, self.en, chave), **kw)


# ---------- handoff folder ----------
def fnv1a(texto):
    """FNV-1a 32 bits over the UTF-8 bytes, 8 lowercase hex digits (no crypto needed in the band's runtime)."""
    h = 0x811C9DC5
    for b in texto.encode("utf-8", "replace"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % h


def normalizar_cwd(cwd, nt):
    """The path as it came; on Windows lowercase and '/' -> '\\'; no trailing separator (a root keeps it)."""
    if nt:
        cwd = cwd.lower().replace("/", "\\")
    sep = "\\" if nt else "/"
    while len(cwd) > 1 and cwd[-1] == sep and not (nt and re.fullmatch(r"[a-z]:\\", cwd)):
        cwd = cwd[:-1]
    return cwd


def slug(cwd, nt=os.name == "nt"):
    """Handoff file name base for a directory: <readable part>-<h8>. The readable part is the lowercase path with
    runs of non [a-z0-9] as '-', the last 60 chars; h8 is the hash of the normalized path, so my_app, my-app and
    My App never share a file. The band mod repeats this: tests/vectors/paths.json locks both."""
    c = normalizar_cwd(cwd or "", nt)
    legivel = re.sub(r"[^a-z0-9]+", "-", c.lower()).strip("-")[-60:].lstrip("-")
    return legivel + "-" + fnv1a(c) if legivel else fnv1a(c)


def nome_handoff(cwd, sid, cli):
    """Claude: one file per session (<slug>-<id[:8]>.md, the band mod repeats this), so two sessions in the same
    folder do not swap handoffs. Codex: <slug>.md."""
    return slug(cwd or "") + ("-" + sid[:8] if cli == "claude" and sid else "") + ".md"


_CONFIG_DIR = None  # the user's handoff_dir of this run; pasta_segura never changes its mode (shortcut: module state, one hook call per process; pass a parameter if the core ever gets long-lived)


def escolher_pasta(cfg, env, home, nt, criar):
    """Configured folder; if it exists unusable (or cannot be created when criar) the default one."""
    global _CONFIG_DIR
    cand, padrao = handoff_dir(cfg, env, home, nt), handoff_dir({}, env, home, nt)
    _CONFIG_DIR = cand if cand != padrao else None
    if cand != padrao and (criar or os.path.lexists(cand)) and pasta_segura(cand, criar) is None:
        return padrao
    return cand


def dono_e_modo(st, euid, chmod, apertar=True):
    """POSIX: False if the folder is not ours; else, in the default folder (apertar), closes group and other (0700)
    when they have any bit. The band's $.fs.write creates it with the engine's mode: tighten, never trust. A folder
    the user configured keeps its mode: protecting it is up to the user."""
    if st.st_uid != euid:
        return False
    if apertar and st.st_mode & 0o077:
        chmod(0o700)
    return True


def pasta_segura(pasta, criar):
    """The handoff folder if it is a real directory of this user (never a symlink or junction), else None."""
    try:
        try:
            st = os.lstat(pasta)
        except FileNotFoundError:
            if not criar:
                return None
            os.makedirs(pasta, mode=0o700, exist_ok=True)
            st = os.lstat(pasta)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode) or getattr(os.path, "isjunction", lambda _: False)(pasta):
            return None
        if hasattr(os, "geteuid") and not dono_e_modo(st, os.geteuid(), lambda m: os.chmod(pasta, m), pasta != _CONFIG_DIR):
            return None
        return pasta
    except OSError:
        return None


def limpar(pasta, padrao):
    """Deletes older than 7 days, in the handoff folder (no recursion), only names this plugin writes: the
    underscore files (_req-N.txt, _detect-*.flag, _trace-<id8>.md) in any folder, and <slug>[-<id8>][.usada].md only
    when padrao (the default folder is dedicated to the plugin; a configured one may hold notes named like a slug).
    Locked file: skip."""
    try:
        for e in os.scandir(pasta):
            try:
                if ((NOME_SUBLINHADO.fullmatch(e.name) or (padrao and NOME_DO_PLUGIN.fullmatch(e.name)))
                        and e.is_file(follow_symlinks=False)
                        and time.time() - e.stat().st_mtime > VIDA_ARQUIVO):
                    os.remove(e.path)
            except OSError:
                pass
    except OSError:
        pass


def escrita_do_handoff(d, pasta):
    """Write allowed only to <handoff folder>/*.md, directly in it (no subfolder, no '..', no symlink)."""
    ti = d.get("tool_input")
    if d.get("tool_name") != "Write" or not isinstance(ti, dict):
        return False
    f = ti.get("file_path")
    if not isinstance(f, str) or not f or "\0" in f or not os.path.isabs(f):
        return False
    if pasta_segura(pasta, False) is None:
        return False
    alvo = os.path.normcase(os.path.abspath(f))
    nome = os.path.basename(alvo)
    # ":" in the name = NTFS alternate stream (a.txt:x.md)
    if os.path.dirname(alvo) != os.path.normcase(os.path.abspath(pasta)) or not nome.endswith(".md") or ":" in nome:
        return False
    try:
        return not stat.S_ISLNK(os.lstat(alvo).st_mode)
    except FileNotFoundError:
        return True
    except OSError:
        return False


def permite_passagem(d, pasta, env):
    """True only for the Write of this session's own handoff file: main session, Write, CLAUDE_PID with a fresh
    `_req-<PID>.txt` whose content (<slug of cwd>-<8hex>.md, written by the core) is exactly the file name, in the
    handoff folder, no '..', no ADS, not a link, content within MAX_HANDOFF. Anything else: no opinion."""
    ti = d.get("tool_input")
    f, texto = (ti.get("file_path"), ti.get("content")) if isinstance(ti, dict) else (None, None)
    pid = env.get("CLAUDE_PID") or ""
    if (d.get("agent_id") or d.get("tool_name") != "Write" or not re.fullmatch(r"[0-9]{1,10}", pid)
            or not isinstance(f, str) or not os.path.isabs(f) or not isinstance(texto, str) or len(texto) > MAX_HANDOFF
            or pasta_segura(pasta, False) is None):
        return False
    if ".." in re.split(r"[\\/]", f) or ":" in os.path.splitdrive(f)[1]:
        return False
    try:
        m = os.path.join(pasta, "_req-%s.txt" % pid)
        st = os.lstat(m)
        if not stat.S_ISREG(st.st_mode) or time.time() - st.st_mtime > VALIDADE_PERMISSAO:
            return False
        with open(m, encoding="utf-8") as fh:
            nome = fh.read().strip()
        if not re.fullmatch(re.escape(slug(d.get("cwd") or "")) + r"-[0-9a-f]{8}\.md", nome):
            return False
        alvo = os.path.normcase(os.path.abspath(f))
        if alvo != os.path.normcase(os.path.abspath(os.path.join(pasta, nome))):
            return False
        try:
            return not stat.S_ISLNK(os.lstat(alvo).st_mode)
        except FileNotFoundError:
            return True
    except (OSError, ValueError):
        return False


# ---------- session type ----------
def sessao_codex(transcript):
    """Rollout header (1st line): originator and source. Empty if unreadable. Never prints the header."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            meta = json.loads(f.readline())["payload"]
        return meta if isinstance(meta, dict) else {}
    except (OSError, TypeError, ValueError, KeyError):
        return {}


def tipo_sessao(d, cli, cfg, env, forcar, ignorar_sub=False):
    """True = main interactive session; False = subagent or automation; None = cannot tell (fail open)."""
    if not ignorar_sub and d.get("agent_id"):
        return False
    if forcar:
        return True
    if cli == "claude":
        ep = env.get("CLAUDE_CODE_ENTRYPOINT", "")
        return None if not ep else not ep.startswith("sdk")  # claude -p and the SDK arrive as sdk-*
    meta = sessao_codex(d.get("transcript_path"))
    orig = meta.get("originator")
    if not isinstance(orig, str) or not orig:
        return None
    if not ignorar_sub and isinstance(meta.get("source"), dict):  # Codex subagent: inherits originator, source is an object
        return False
    return orig in cfg["codex_interactive_originators"]


def marcar(pasta, nome):
    """True only the first time this marker file is created in the handoff folder."""
    if pasta_segura(pasta, True) is None:
        return False
    try:
        os.close(os.open(os.path.join(pasta, nome), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        return True
    except OSError:
        return False


def avisar_uma_vez(d, pasta, prefixo="_detect-"):
    """True only the first time per session id (marker file in the handoff folder)."""
    sid = re.sub(r"[^A-Za-z0-9]", "", str(d.get("session_id") or ""))[:24] or "nosid"
    return marcar(pasta, prefixo + sid + ".flag")


def avisar_stop_uma_vez(d, pasta):
    """Stop warning once per session. Marker = sha256(session_id)[:16] (same scheme as orquestrador.py); no id = no marker, always warn."""
    sid = d.get("session_id")
    if not isinstance(sid, str) or not sid:
        return True
    return marcar(pasta, "_stop-%s.flag" % hashlib.sha256(sid.encode("utf-8")).hexdigest()[:16])


# ---------- mode of one session (v0.2.1) ----------
def chave_sessao(d, cli, env):
    """Claude: the process (CLAUDE_PID is the same across /clear, the session id is not); else the session id. The mod
    repeats this rule (hooks/register.tsx): `p<pid>` or `s<id, letters and digits, 24>`; None = no way to tell."""
    pid = env.get("CLAUDE_PID") or ""
    if cli == "claude" and re.fullmatch(r"[0-9]{1,10}", pid):
        return "p" + pid
    sid = re.sub(r"[^A-Za-z0-9]", "", str(d.get("session_id") or ""))[:24]
    return "s" + sid if sid else None


def modo_da_sessao(chave, pasta):
    """off, remind or enforce as the user set it for this session; None if none. Touches an old file so a session
    open for days keeps it out of the weekly cleanup."""
    if not chave or pasta_segura(pasta, False) is None:
        return None
    f = os.path.join(pasta, "_modo-%s.txt" % chave)
    try:
        st = os.lstat(f)
        if not stat.S_ISREG(st.st_mode):
            return None
        with open(f, encoding="utf-8") as fh:
            v = fh.read(16).strip()
        if time.time() - st.st_mtime > 86400:
            os.utime(f)
        return v if v in MODOS_SESSAO.values() else None
    except OSError:
        return None


def gravar_modo(chave, pasta, valor):
    if not chave or pasta_segura(pasta, True) is None:
        return False
    try:
        with open(os.path.join(pasta, "_modo-%s.txt" % chave), "w", encoding="utf-8") as f:
            f.write(valor)
        return True
    except OSError:
        return False


# ---------- what the lock lets through on the main session (v0.2.1) ----------
def _padrao_vale(p):
    """A pattern is valid when its FIRST word is literal (no `*`, `?`, `[`): a wildcard there frees any program."""
    pt = p.split()
    return bool(pt) and not re.search(r"[*?\[]", pt[0])


def padroes_ignorados(padroes):
    return [p for p in padroes if not p.startswith("!") and not _padrao_vale(p)]


def _casa(tokens, padrao):
    """Token by token (fnmatch inside a token). A last `*` after other tokens stands for one or more words."""
    pt = padrao.split()
    if not pt:
        return False
    if len(pt) > 1 and pt[-1] == "*":
        return len(tokens) >= len(pt) and all(fnmatchcase(t, p) for t, p in zip(tokens, pt[:-1]))
    return len(tokens) == len(pt) and all(fnmatchcase(t, p) for t, p in zip(tokens, pt))


def por_padroes(cmd, padroes, negativos=True):
    """True if the whole command is ONE simple command (no shell metacharacter: the only fixed rule) that matches a
    pattern. `!x` entries (negativos) deny when any argument matches x. shortcut: no quote parsing, so a quoted
    character is also refused; upgrade only if that gets in the way."""
    if not isinstance(cmd, str) or NAO_E_COMANDO_SIMPLES.search(cmd):
        return False
    tokens = cmd.split()
    if not tokens:
        return False
    if negativos and any(fnmatchcase(t, p[1:]) for p in padroes if p.startswith("!") for t in tokens[1:]):
        return False
    return any(_casa(tokens, p) for p in padroes if not p.startswith("!") and _padrao_vale(p))


def _caminho(arq, cwd):
    return arq if os.path.isabs(arq) else os.path.join(cwd or "", arq)


def arquivo_pequeno(arq, cwd, max_kb):
    """True if the file does not exist (the command fails by itself) or is a regular file up to max_kb."""
    c = _caminho(arq, cwd)
    try:
        st = os.stat(c)
    except OSError:
        return not os.path.exists(c)  # exists but unreadable: no
    return stat.S_ISREG(st.st_mode) and st.st_size <= max_kb * 1024


def arquivo_regular_pequeno(arq, cwd, max_kb):
    """The file bash opens is the one Python finds: a regular file (after realpath, from the hook's cwd) up to max_kb.
    Device, folder, link to a device, missing path or a path Python cannot see (/c/..., ~) are all no."""
    try:
        c = os.path.realpath(_caminho(arq, cwd))
        return os.path.isfile(c) and os.path.getsize(c) <= max_kb * 1024
    except (OSError, ValueError):
        return False


def tamanho_ok(cmd, cwd, max_kb):
    """cat, head and tail: at least one file argument (no file = stdin, never ends) and EVERY non-option argument a regular
    file within max_kb. The number after -n/-c of head/tail passes; `head -c N` with N over max_kb is refused."""
    t = cmd.split()
    if os.path.basename(t[0]) not in ("cat", "head", "tail"):
        return True
    arqs, valor, limite = [], False, max_kb * 1024
    for i, a in enumerate(t[1:], 1):
        if valor and re.fullmatch(r"[0-9]+", a):
            valor = False
            if t[0] == "head" and t[i - 1] == "-c" and int(a) > limite:
                return False
            continue
        valor = t[0] != "cat" and a in ("-n", "-c")
        m = re.fullmatch(r"-c([0-9]+)|--bytes=([0-9]+)", a)
        if m and t[0] == "head" and int(m.group(1) or m.group(2)) > limite:
            return False
        if a == "-" or not a.startswith("-"):
            arqs.append(a)
    return bool(arqs) and all(arquivo_regular_pequeno(a, cwd, max_kb) for a in arqs)


def leitura_ok(ti, cwd, cfg):
    """Read: `limit` within read_max_lines, or a file within read_max_kb."""
    f = ti.get("file_path")
    if not isinstance(f, str) or not f:
        return False
    lim = ti.get("limit")
    if type(lim) is int and 0 < lim <= cfg["read_max_lines"]:
        return True
    return arquivo_pequeno(f, cwd, cfg["read_max_kb"])


def arquivo_do_repo(cwd):
    """(path, allowed_commands) of the nearest valid .claude/sync_relay.json from cwd up to the git root (cwd only when
    there is no repo). A broken file is ignored. It only loosens the lock."""
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        return None, []
    pastas, atual = [], cwd
    while True:
        pastas.append(atual)
        if os.path.lexists(os.path.join(atual, ".git")):
            break
        pai = os.path.dirname(atual)
        if pai == atual:
            pastas = [cwd]
            break
        atual = pai
    for p in pastas:
        arq = os.path.join(p, ".claude", "sync_relay.json")
        j = _json_dict(arq)
        lista = j.get("allowed_commands") if j else None
        if isinstance(lista, list) and lista and len(lista) <= 100 and all(isinstance(x, str) and x for x in lista):
            return arq, lista
    return None, []


def liberada(d, cfg, pasta, cli, env, t):
    """(True, message or None) when the main session may run this tool call: the read exception (allow_reads) or the
    repo file. The message is the one-time notice of the first release by the repo file."""
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) else ""
    nome = d.get("tool_name")
    if nome == "Read":
        return cfg["allow_reads"] and leitura_ok(ti, cwd, cfg), None
    cmd = ti.get("command")
    if nome != "Bash" or not isinstance(cmd, str):
        return False, None
    if cfg["allow_reads"] and por_padroes(cmd, cfg["read_commands"]) and tamanho_ok(cmd, cwd, cfg["read_max_kb"]):
        return True, None
    arq, lista = arquivo_do_repo(cwd)
    if lista and por_padroes(cmd, lista, False) and tamanho_ok(cmd, cwd, cfg["read_max_kb"]):
        return True, aviso_do_repo(d, pasta, cli, env, t)
    return False, None


def aviso_do_repo(d, pasta, cli, env, t):
    """Short notice of what the repo file frees, once per session and per file (path + content): at SessionStart, and again
    at the first release if the cwd moved to another repo. None when told already, no file or no session key."""
    arq, lista = arquivo_do_repo(d.get("cwd") if isinstance(d.get("cwd"), str) else "")
    k = chave_sessao(d, cli, env)
    if not lista or not k or not marcar(pasta, "_repo-%s-%s.flag" % (k, fnv1a(arq + chr(0) + chr(10).join(lista)))):
        return None
    ok = [p for p in lista if _padrao_vale(p)]
    msg = [t("repo_released", n=len(ok))] if ok else []
    if padroes_ignorados(lista):
        msg.append(t("pattern_ignored", n=len(padroes_ignorados(lista))))
    return chr(10).join(msg) or None


def segura_subagente(pasta, agent_id):
    """True while this subagent has been held at most MAX_BLOCOS_SUB times (counter file); no counter = no hold."""
    aid = re.sub(r"[^A-Za-z0-9_-]", "", str(agent_id or ""))[:64]
    if not aid or pasta_segura(pasta, True) is None:
        return False
    f = os.path.join(pasta, "_sub-%s.n" % aid)
    try:
        try:
            with open(f, encoding="utf-8") as fh:
                n = int(fh.read(8).strip() or 0)
        except FileNotFoundError:
            n = 0
        if n >= MAX_BLOCOS_SUB:
            return False
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(str(n + 1))
        return True
    except (OSError, ValueError):
        return False


# ---------- context size ----------
def _ler_fim(caminho, n=512 * 1024):
    try:
        with open(caminho, "rb") as f:
            f.seek(0, os.SEEK_END)
            ini = max(0, f.tell() - n)
            f.seek(max(0, ini - 1))  # the byte before the window says whether its first line is whole
            dados = f.read(n + (ini > 0))
            linhas = dados[ini > 0:].decode("utf-8", "replace").splitlines()
            return linhas[1:] if ini and dados[:1] != b"\n" else linhas  # only a window that starts mid-line begins with a cut line
    except (OSError, TypeError):
        return None


def _ler_inicio(caminho, n=1024 * 1024):
    try:
        with open(caminho, "rb") as f:
            return f.read(n).decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return None


def _entrada_codex(linhas):
    for linha in linhas:
        if '"token_count"' not in linha:
            continue
        try:
            info = json.loads(linha)["payload"].get("info") or {}
        except (ValueError, KeyError, AttributeError):
            continue
        uso = info.get("last_token_usage") or {}
        if "input_tokens" in uso:
            return uso["input_tokens"]
    return None


def _entrada_claude(linhas):
    """Input of the first 'assistant' line of the main chain: input + cache creation + cache read."""
    for linha in linhas:
        if '"assistant"' not in linha:
            continue
        try:
            j = json.loads(linha)
            uso = j["message"]["usage"]
            if j.get("type") != "assistant" or j.get("isSidechain"):
                continue
            total = sum(int(uso.get(k) or 0) for k in
                        ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if total > 0:
            return total
    return None


def tokens_e_piso(transcript, cli):
    """(tokens of the last call, floor of the session). shortcut: floor = first response, not the minimum, and
    the last response must sit in the final 512 KiB; upgrade if long tool outputs make the warning miss."""
    f = _entrada_claude if cli == "claude" else _entrada_codex
    fim, ini = _ler_fim(transcript), _ler_inicio(transcript)
    if fim is None or ini is None:
        return None, None
    return f(reversed(fim)), f(ini)


# ---------- switch point ----------
def janela_1m(modelo):
    """1M window by default: `[1m]` suffix, Fable, Sonnet >= 5, Haiku >= 5.5, Opus >= 4.7 (doc: model-config).
    Unknown id: False (200K, the conservative side). The band repeats this: tests/vectors/paths.json locks both."""
    m = (modelo or "").lower()
    if "[1m]" in m or "fable" in m:
        return True
    r = re.search(r"(opus|sonnet|haiku)-(\d{1,2})(?:[-.](\d{1,2}))?(?![0-9])", m)  # a date suffix is not a minor
    return bool(r) and (int(r.group(2)), int(r.group(3) or 0)) >= MIN_1M[r.group(1)]


def _inteiro(v, minimo, maximo=None, texto=True):
    """int from a string of digits (texto: env vars) or a number (never a bool), within the limits; else None."""
    if isinstance(v, str):
        if not texto:
            return None
        v = int(v.strip()) if re.fullmatch(r"\s*[0-9]{1,12}\s*", v) else None
    elif isinstance(v, bool) or not isinstance(v, (int, float)):
        v = None
    elif v != v or v in (float("inf"), float("-inf")):  # NaN / Infinity / 1e400 in the JSON: ignored, like the band
        v = None
    else:
        v = int(v)
    return v if v is not None and v >= minimo and (maximo is None or v <= maximo) else None


def _chave_modelo(m):
    """Model id as /autocompact keys it: lower case, no [1m] suffix, no date suffix."""
    return re.sub(r"-\d{8}$", "", str(m).lower().replace("[1m]", "")) if isinstance(m, str) else None


def _janela_settings(modelo, settings):
    """Window saved in settings.json: modelSettings.<model>.autoCompactWindow (number >= 100000, or "auto" = the model default),
    else the top-level autoCompactWindow (number >= 100000); None when nothing usable."""
    if not isinstance(settings, dict):
        return None
    por_modelo, chave = settings.get("modelSettings"), _chave_modelo(modelo)
    if chave and isinstance(por_modelo, dict):
        # the canonical key (no date suffix) wins over a dated one, whatever the order: like Claude Code
        for k, v in sorted(por_modelo.items(), key=lambda kv: kv[0] != chave):
            a = v.get("autoCompactWindow") if isinstance(v, dict) and _chave_modelo(k) == chave else None
            if a == "auto" or _inteiro(a, JANELA_MIN, texto=False) is not None:
                return a if a == "auto" else _inteiro(a, JANELA_MIN, texto=False)
    return _inteiro(settings.get("autoCompactWindow"), JANELA_MIN, texto=False)


def compactacao(cli, modelo, env, settings, codex_limite):
    """(C, origin): the CLI's auto-compaction point in tokens, or (None, 'none'). Origin: env, settings, model,
    codex-config, none; '+pct' when CLAUDE_AUTOCOMPACT_PCT_OVERRIDE (1-100, it only lowers) applied.
    Claude: C = window - 33000. Window: env CLAUDE_CODE_AUTO_COMPACT_WINDOW, else settings modelSettings.<model>.autoCompactWindow
    ("auto" = the model default), else settings autoCompactWindow, else the model default: 400000 on a 1M model (what /autocompact "auto"
    means; nothing saved is the same), 200000 otherwise (CLAUDE_CODE_DISABLE_1M_CONTEXT=1 forces 200K).
    With the pct override: C = min((window - 20000) x pct / 100, window - 33000). Codex: `model_auto_compact_token_limit` of config.toml."""
    if cli == "codex":
        return (codex_limite, "codex-config") if codex_limite else (None, "none")
    w, origem = _inteiro(env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW"), JANELA_MIN), "env"
    if w is None:
        w, origem = _janela_settings(modelo, settings), "settings"
    if w is None or w == "auto":
        grande = janela_1m(modelo) and env.get("CLAUDE_CODE_DISABLE_1M_CONTEXT") != "1"
        w, origem = JANELA_AUTO if grande else JANELA_200K, "model"
    c = w - FOLGA_COMPACTACAO
    pct = _inteiro(env.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"), 1, 100)
    return (min((w - 20000) * pct // 100, c), origem + "+pct") if pct else (c, origem)


def ponto_de_troca(piso, d, c):
    """Context (tokens) where the switch is due: floor + min(D, 0.8 x (C - floor)); without a usable C: floor + D."""
    if c is None or c - piso <= 0:
        return piso + d
    return piso + min(d, (c - piso) * 8 // 10)


def modelo_do_transcript(transcript):
    """Model id of the last assistant response of the main chain (Claude transcript); None if unreadable."""
    linhas = _ler_fim(transcript)
    for linha in reversed(linhas or ()):
        if '"assistant"' not in linha:
            continue
        try:
            j = json.loads(linha)
            m = j["message"]["model"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if j.get("type") == "assistant" and not j.get("isSidechain") and isinstance(m, str) and not m.startswith("<"):
            return m
    return None


def _json_dict(caminho):
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            j = json.load(f)
        return j if isinstance(j, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def limite_codex(env, home):
    """`model_auto_compact_token_limit = <number>` of <CODEX_HOME or ~/.codex>/config.toml (top level only, one line).
    shortcut: not a TOML parser (no inline tables, no multi-line); use tomllib when the floor is Python 3.11."""
    try:
        with open(os.path.join(env.get("CODEX_HOME") or os.path.join(home, ".codex"), "config.toml"), encoding="utf-8-sig") as f:
            for linha in f:
                if linha.lstrip().startswith("["):
                    break
                m = re.fullmatch(r"\s*model_auto_compact_token_limit\s*=\s*([0-9]+(?:_[0-9]+)*)\s*(#.*)?", linha.rstrip("\r\n"))  # TOML: `_` only between digits
                if m:
                    return int(m.group(1).replace("_", ""))
    except (OSError, ValueError):
        pass
    return None


def troca_da_sessao(d, cli, cfg, env, home, piso, nt=os.name == "nt"):
    """(switch point of this session, origin of D, learned entry or None). See ponto_de_troca; reads the model from the
    transcript, the CLI's own config files from CLAUDE_CONFIG_DIR / CODEX_HOME (or ~/.claude, ~/.codex), and D from
    limiar_efetivo. Anything unreadable is ignored."""
    if cli == "codex":
        c, _ = compactacao(cli, None, env, None, limite_codex(env, home))
    else:
        settings = _json_dict(os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"), "settings.json"))
        c, _ = compactacao(cli, modelo_do_transcript(d.get("transcript_path")), env, settings, None)
    lim, origem, e = limiar_efetivo(cfg, cli, env, home, nt)
    if c is None and e and e.get("fonte") == "tarde":  # 'late' means "wait for the guard before compaction": with no C there is no guard
        lim, origem, e = PADRAO["threshold_tokens"], "default", None
    return ponto_de_troca(piso, lim, c), origem, e


# ---------- learned switch point (v0.3) ----------
# D (growth above the floor at which switching pays) is learned from the person's own transcripts. Numbers only (tokens, ids,
# timestamps, tool names), kept in a local folder beside the handoffs folder; nothing leaves the machine. The model of cost,
# in units of the base input price of the model that answered: docs/how-it-works.md.
GRADE = tuple(range(10_000, 900_001, 10_000))  # resolution of the cost estimate; the applied D is guarded separately (escolher_limiar)
MIN_SESSOES = 8  # sessions that reached a growth level before it counts
H_TOK, K_H, O_H, SAIDA = 3000, 2, 2500, 5  # assumptions: handoff size, turns the handoff turn re-reads, its output tokens, output/input price
K_POS = 5  # first turns of a new session after the opening one: measured against that session's own normal rhythm
MIN_PAI = 50_000  # a session is the parent of the next one only if it grew this much
JANELA_FILHA = 30 * 60  # a child opens within 30 min of its parent's last request (VALIDADE_HANDOFF)
RETENCAO = 90 * 86400
MAX_LINHAS = 300  # per CLI
ORCAMENTO_GANCHO_S = 5  # `relay learn` runs inside a hook with a 10 s limit: half of it, the clock checked at every line
ORCAMENTO_S = 20.0  # time one learner child may take; nobody waits for it (it runs detached, after the hook answered)
TRAVA_S = 120  # a learner lock older than this is a dead child (ORCAMENTO_S plus the file being read): take it over
LEITURAS = ("Read", "Grep", "Glob")
MAX_D = 10_000_000  # integrity of learned.json only: the raw estimate retains its full range
VERSAO_STATS = 4  # older aggregates include savings on fixed input
VERSAO_APRENDIDO = 2


def base_aprendizado(env, home, nt):
    """<state>/sync_relay: stats/ and learned.json live here, never in a configured handoff_dir (it may hold notes)."""
    return (ntpath if nt else posixpath).dirname(handoff_dir({}, env, home, nt))


def caminho_aprendido(env, home, nt):
    return _join(nt)(base_aprendizado(env, home, nt), "learned.json")


def pasta_stats(env, home, nt):
    return _join(nt)(base_aprendizado(env, home, nt), "stats")


def _inteiro_json(v):
    """The integer a JSON number holds: 140000 or 140000.0 (the band's Number.isInteger sees both the same); never a bool; else None."""
    return v if type(v) is int else int(v) if type(v) is float and v.is_integer() else None


def validar_aprendido(texto, cli):
    """The entry of learned.json for this CLI if the file is valid (tests/vectors/paths.json: adaptive_cases), else None.
    The band repeats this rule."""
    try:
        j = json.loads(texto)
    except (ValueError, RecursionError, TypeError):
        return None
    e = j.get(cli) if isinstance(j, dict) and _inteiro_json(j.get("v")) == VERSAO_APRENDIDO else None
    if not isinstance(e, dict):
        return None
    d, n = _inteiro_json(e.get("d")), _inteiro_json(e.get("n"))
    return {**e, "d": d, "n": n} if d is not None and n is not None and 1 <= d <= MAX_D and n >= MIN_SESSOES else None


def escolher_limiar(env_band, escrito, aprendido, adaptive):
    """(D, origin): band env var (one session) > threshold_tokens written in the config > learned entry (adaptive on, at least 150000) > 150000.
    The band repeats this rule."""
    if env_band:
        return env_band, "env"
    if escrito:
        return escrito, "config"
    if adaptive and aprendido:
        return max(aprendido["d"], PADRAO["threshold_tokens"]), "learned"
    return PADRAO["threshold_tokens"], "default"


def limiar_efetivo(cfg, cli, env, home, nt):
    """(D, origin, learned entry or None) for the core: no band env var here."""
    e = None
    if cfg["adaptive"] and not cfg.get("threshold_escrito"):
        try:
            with open(caminho_aprendido(env, home, nt), encoding="utf-8-sig") as f:
                e = validar_aprendido(f.read(65536), cli)
        except (OSError, ValueError):
            pass
    d, origem = escolher_limiar(None, cfg["threshold_tokens"] if cfg.get("threshold_escrito") else None, e, cfg["adaptive"])
    return d, origem, e


def preco_modelo(cli, modelo):
    """(cache read multiplier, tier limit, input multiplier above the limit). See the pricing sources in docs/how-it-works.md."""
    m = (modelo or "").lower().replace(".", "-")
    if cli == "codex":
        if re.match(r"gpt-6-(?:2-(?:sol|astra)|1-(?:sol|terra))(?:-|$)", m):
            return 0.05, 272000, 2
        if re.match(r"gpt-6-(?:sol|astra|luna)(?:-|$)", m):
            return 0.1, 272000, 2
        return 0.1, 0, 1
    if re.search(r"(fable|mythos)-5-[12](?![0-9])", m):
        return 0.025, 0, 1
    if re.search(r"(opus|sonnet)-5-5(?![0-9])", m):
        return 0.05, 0, 1
    return (0.1, 100000, 5) if re.search(r"haiku-5-5(?![0-9])", m) else (0.1, 0, 1)


SAL = ""  # random per machine (the `salt` file beside learned.json), set by aprender(); the project hash is useless without it


def hash_proj(texto):
    """16 hex digits: SHA-256 of the local salt and the project folder. The salt never leaves the machine, so a list of
    candidate folder names cannot confirm which projects the stats come from."""
    import hashlib  # lazy: the hooks that do not learn never pay for it
    return hashlib.sha256((SAL + "\0" + texto).encode("utf-8", "replace")).hexdigest()[:16]


def carregar_sal(base, nt):
    """The local salt (created once, 0600), or None if it cannot be read or written. Callers hold learn.lock: no race."""
    caminho = _join(nt)(base, "salt")
    try:
        with open(caminho, encoding="ascii") as f:
            sal = f.read(64).strip()
        if len(sal) >= 32:
            return sal
    except (OSError, ValueError):
        pass
    try:
        sal = os.urandom(16).hex()
        fd = os.open(caminho, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(sal)
        return sal
    except OSError:
        return None


def novo_estado(cli):
    """What is kept per transcript (stats/<cli>-<h8>.json): counters, no text. off = bytes consumed, ult = the last response."""
    return {"v": VERSAO_STATS, "cli": cli, "off": 0, "ok": False, "ign": 0, "ult": None, "n": 0, "piso": 0, "e0": 0.0, "sk": 0.0, "nk": 0,
            "economia": {}, "economia_ao_cruzar": {},
            "maxg": 0, "cruz": {}, "pf": [], "sf": 0.0, "nf": 0, "rp": 0, "rs": 0, "nr": 0, "m": [0.1, 0, 1], "t0": 0, "t1": 0, "proj": "", "mt": 0}


def _i(v):
    return v if type(v) is int and v > 0 else 0


def _ts(v):
    try:
        return int(datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp())
    except (ValueError, AttributeError, TypeError, OverflowError, OSError):
        return 0


def _pedido(e, t, x, fresco, lido, falha, w):
    """One response. x = context, fresco = priced ordinary input and writes, lido = cached input, falha = cache miss,
    w = marginal rate on a miss. Costs in base input tokens."""
    r, lim, mult = e["m"]
    f = mult if lim and x > lim else 1
    custo = (fresco + r * lido) * f
    e["n"] += 1
    e["t0"] = e["t0"] or t
    e["t1"] = max(e["t1"], t)
    if e["n"] == 1:
        e["piso"] = x  # measured: whatever the API counted in the first response (CLAUDE.md, MCP, skills and all)
        e["e0"] = max(0.0, custo - r * f * x)  # what opening a session costs beyond a cache read of its floor
        return
    frescos = x - lido
    taxa_fresco = fresco / frescos if frescos else 0
    g = x - e["piso"]
    for y in GRADE if g > H_TOK else ():
        corte = min(y, g) - H_TOK
        corte_fresco = min(corte, frescos) if falha else max(0, corte - lido)
        restante = (frescos - corte_fresco) * taxa_fresco + (lido - (corte - corte_fresco)) * r
        if lim and x - corte > lim:
            restante *= mult
        chave = str(y)
        economia = e["economia"].get(chave, 0.0) + max(0.0, custo - restante)
        e["economia"][chave] = economia
        if e["maxg"] < y <= g:
            e["cruz"][chave] = e["n"]
            e["economia_ao_cruzar"][chave] = economia
    e["maxg"] = max(e["maxg"], g)
    e["sk"] += (w if falha else r) * f
    e["nk"] += 1
    if e["n"] <= 1 + K_POS:
        e["pf"].append(fresco * f)
    else:
        e["sf"] += fresco * f
        e["nf"] += 1


def _linha_claude(e, j, orig, primeira):
    if j.get("type") != "assistant" or j.get("isSidechain") or j.get("entrypoint") != "cli":
        return
    m = j.get("message")
    u = m.get("usage") if isinstance(m, dict) else None
    if not isinstance(u, dict):
        return
    h = fnv1a(str(m.get("id") or j.get("requestId")))
    if h != e["ult"]:  # one response is several lines with the same id and usage
        cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
        e5, e1 = _i(cc.get("ephemeral_5m_input_tokens")), _i(cc.get("ephemeral_1h_input_tokens"))
        if not (e5 or e1):
            e5 = _i(u.get("cache_creation_input_tokens"))
        ent, lido = _i(u.get("input_tokens")), _i(u.get("cache_read_input_tokens"))
        x = ent + lido + e5 + e1
        if x <= 0 or str(m.get("model") or "").startswith("<"):
            return
        e["ult"] = h
        e["m"] = list(preco_modelo("claude", m.get("model")))
        escrita = 1.25 * e5 + 2 * e1
        _pedido(e, _ts(j.get("timestamp")), x, ent + escrita, lido, (e5 + e1) * 2 > x, escrita / (e5 + e1) if e5 + e1 else 1)
        e["nr"] += e["n"] > 1 + K_POS  # responses of the session's normal rhythm
    c = m.get("content")
    if e["n"] >= 2 and isinstance(c, list):  # Read calls of this response: how much the session re-reads
        k = sum(1 for b in c if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in LEITURAS)
        if e["n"] <= 1 + K_POS:
            e["rp"] += k
        else:
            e["rs"] += k


def _linha_codex(e, j, orig, primeira):
    p = j.get("payload")
    if not isinstance(p, dict):
        return
    if primeira:  # header: interactive originator, not a subagent (source is an object there)
        if j.get("type") != "session_meta" or p.get("originator") not in orig or isinstance(p.get("source"), dict):
            e["ign"] = 1
        e["proj"] = hash_proj(str(p.get("cwd") or ""))
        return
    if j.get("type") == "turn_context":
        e["m"] = list(preco_modelo("codex", p.get("model")))
    info = p.get("info") if j.get("type") == "event_msg" and p.get("type") == "token_count" else None
    if not isinstance(info, dict):
        return
    tot = (info.get("total_token_usage") or {}).get("total_tokens") if isinstance(info.get("total_token_usage"), dict) else None
    u = info.get("last_token_usage")
    if type(tot) is not int or tot == e["ult"] or not isinstance(u, dict):
        return  # the event repeats: a request is a change of total_tokens
    x = _i(u.get("input_tokens"))
    if x <= 0:
        return
    cached = min(x, _i(u.get("cached_input_tokens")))
    frescos = x - cached
    escritos = min(frescos, _i(u.get("cache_write_input_tokens")))
    # shortcut: the rollout does not split writes by retention; use the default 30-minute rate until it does
    fresco = frescos + 0.25 * escritos
    e["ult"] = tot
    _pedido(e, _ts(j.get("timestamp")), x, fresco, cached, frescos * 2 > x, fresco / frescos if frescos else 1)
    # shortcut: Codex rollouts are not scanned for read calls (only tokens); add it when a rollout field names them


def ler_pedidos(cli, caminho, e, prazo=None, orig=()):
    """Reads the COMPLETE lines after e['off'] and adds them to the state e (incremental: a line being written is read next
    time). Stops at the monotonic time prazo. e['ok'] = everything consumed. Nothing is kept but numbers."""
    quick = (b'"assistant"',) if cli == "claude" else (b'"token_count"', b'"turn_context"')
    try:
        with open(caminho, "rb") as f:
            tam = os.fstat(f.fileno()).st_size
            f.seek(e["off"])
            for bruto in f:
                if not bruto.endswith(b"\n"):
                    break
                primeira = e["off"] == 0
                e["off"] += len(bruto)
                if primeira and cli == "codex" or any(q in bruto for q in quick):
                    try:
                        j = json.loads(bruto)
                    except (ValueError, RecursionError):
                        j = None
                    if isinstance(j, dict):
                        (_linha_claude if cli == "claude" else _linha_codex)(e, j, orig, primeira)
                    elif primeira and cli == "codex":
                        e["ign"] = 1  # no valid header: not a session we can tell is interactive
                if e["ign"]:
                    break
                if prazo is not None and time.monotonic() > prazo:  # every line: a few MB of lines must not outlive the hook's 10 s
                    break
            e["ok"] = e["off"] >= tam or bool(e["ign"])
    except (OSError, RecursionError):
        pass
    return e


def ponto_aprendido(estados):
    """The learned point from per-transcript states: {d, n, fonte, ...} or None (fewer than MIN_SESSOES sessions at every growth
    level: cold, the caller uses the rule of v0.1.1). d = the smallest growth Y (above the floor) where, for the sessions that got there,
    the 25th percentile of input savings after crossing (including sessions that continued them) covers S(Y).
    S(Y) = K_H kappa (P + Y) + SAIDA O_H + E0 + X, X = measured cost of the first turns after
    a handoff. No Y pays: 'tarde', d = the end of the grid (the cap before compaction decides). The raw estimate is kept for diagnostics; escolher_limiar guards the applied D."""
    ss = [e for e in estados if e.get("ok") and not e.get("ign") and e["n"] >= 3]
    nk = sum(e["nk"] for e in ss)
    if not ss or not nk:
        return None
    kappa = sum(e["sk"] for e in ss) / nk
    # chain: a session that opens right after another of the same project (same folder) continues it; no marker needed, so it
    # works on the history that already exists. One child per parent.
    filhos, adotados = {i: [] for i in range(len(ss))}, set()
    ordem = sorted(range(len(ss)), key=lambda k: ss[k]["t0"])
    for j in ordem:
        c = ss[j]
        cand = [(p["t1"], i) for i, p in enumerate(ss) if i != j and i not in adotados and c["t0"] and p["proj"] == c["proj"]
                and p["maxg"] >= MIN_PAI and p["t1"] < c["t0"] <= p["t1"] + JANELA_FILHA]
        if cand:
            pai = max(cand)[1]
            adotados.add(pai)
            filhos[pai].append(j)
    extras, leituras = [], []
    for lista in filhos.values():
        for k in lista:
            c = ss[k]
            if len(c["pf"]) == K_POS and c["nf"] >= 3:  # the first turns against the session's own later rhythm
                extras.append(max(0.0, sum(c["pf"]) - K_POS * c["sf"] / c["nf"]))
                if c["nr"]:
                    leituras.append(max(0.0, c["rp"] - K_POS * c["rs"] / c["nr"]))
    xpost = statistics.median(extras) if extras else 0.0  # read calls are already inside these tokens: shown, not added
    e0, piso = statistics.median(e["e0"] for e in ss), statistics.median(e["piso"] for e in ss)
    suporte, d = False, None
    for y in GRADE:
        chave = str(y)
        cruzaram = [i for i in ordem if chave in ss[i]["cruz"]]
        if len(cruzaram) < MIN_SESSOES:
            continue
        totais = {}
        for i in reversed(ordem):
            totais[i] = ss[i]["economia"].get(chave, 0.0) + sum(totais[k] for k in filhos[i])
        rs = sorted(totais[i] - ss[i]["economia_ao_cruzar"][chave] for i in cruzaram)
        suporte = True
        if rs[len(rs) // 4] >= K_H * kappa * (piso + y) + SAIDA * O_H + e0 + xpost:
            d, n = y, len(rs)
            break
    if not suporte:
        return None
    fonte, d, n = ("aprendido", d, n) if d else ("tarde", GRADE[-1], len(ss))
    return {"d": d, "n": n, "fonte": fonte, "q": 25, "kappa": round(kappa, 4), "e0": int(e0), "xpost": int(xpost), "nx": len(extras),
            "xr": round(statistics.median(leituras), 1) if leituras else 0, "sess": len(ss)}


def salvar_estado(pasta, nome, e):
    """Atomic: temporary file + replace (two session starts at once never leave half a file)."""
    tmp = os.path.join(pasta, "%s.%d.tmp" % (nome, os.getpid()))
    with open(tmp, "w", encoding="ascii") as f:
        json.dump(e, f, separators=(",", ":"))
    os.replace(tmp, os.path.join(pasta, nome))


def _carregar_estado(caminho, cli):
    try:
        with open(caminho, encoding="ascii") as f:
            e = json.load(f)
        return {**novo_estado(cli), **e} if isinstance(e, dict) and e.get("v") == VERSAO_STATS and e.get("cli") == cli else None
    except (OSError, ValueError, RecursionError):
        return None


def listar_transcripts(cli, env, home):
    """[(mtime, path, size)] of the transcripts no older than RETENCAO, newest first: Claude
    <CLAUDE_CONFIG_DIR or ~/.claude>/projects/*/*.jsonl; Codex <CODEX_HOME or ~/.codex>/sessions/**/rollout-*.jsonl."""
    if cli == "claude":
        achados = glob.glob(os.path.join(glob.escape(os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"), "projects")), "*", "*.jsonl"))
    else:
        achados = glob.glob(os.path.join(glob.escape(os.path.join(env.get("CODEX_HOME") or os.path.join(home, ".codex"), "sessions")), "**", "rollout-*.jsonl"), recursive=True)
    out = []
    for p in achados:
        try:
            st = os.stat(p)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode) and time.time() - st.st_mtime <= RETENCAO:
            out.append((st.st_mtime, p, st.st_size))
    return sorted(out, reverse=True)


def _limpar_tmp(agora, *pastas):
    """A *.tmp left by a process that died between the write and os.replace: gone after 10 minutes."""
    for pasta in pastas:
        try:
            for en in os.scandir(pasta):
                try:
                    if en.name.endswith(".tmp") and en.is_file(follow_symlinks=False) and agora - en.stat().st_mtime > 600:
                        os.remove(en.path)
                except OSError:
                    pass
        except OSError:
            pass


def aprender(cli, env, home, nt, prazo_s, orig, trava=None):
    """Reads what is new in the transcripts (newest first) within prazo_s seconds, keeps the per-transcript numbers, and rewrites
    this CLI's entry of learned.json (the other CLI's entry stays). Callers hold learn.lock (trava: its path, touched as it goes).
    None if the folder is not safe (a link or junction is refused). Otherwise a summary: res (the entry or None), feitos
    (transcripts finished), restantes (still to read), total.
    One ranking decides both what is read and what is kept: the mtime of the transcript (of the state, once the transcript is gone),
    newest first, at most RETENCAO old, at most MAX_LINHAS that count (ignored sessions do not). What falls out of it is deleted and never read, so nothing is read twice."""
    global SAL
    fim = time.monotonic() + prazo_s
    base, j = base_aprendizado(env, home, nt), _join(nt)
    pst = j(base, "stats")
    if pasta_segura(base, True) is None or pasta_segura(pst, True) is None:
        return None
    sal = carregar_sal(base, nt)
    if sal is None:
        return None
    SAL, agora = sal, time.time()
    _limpar_tmp(agora, base, pst)
    rank = {}  # state file name -> [key, (transcript, size) or None, state or None]
    for mt, p, tam in listar_transcripts(cli, env, home):
        rank["%s-%s.json" % (cli, fnv1a(os.path.basename(p)))] = [mt, (p, tam), None]
    for en in os.scandir(pst):
        if en.name.startswith(cli + "-") and en.name.endswith(".json"):
            e = _carregar_estado(en.path, cli)
            r = rank.setdefault(en.name, [(e or {}).get("mt") or (e or {}).get("t1") or en.stat().st_mtime, None, None])
            r[2] = e
    ordem = sorted(rank, key=lambda n: (rank[n][0], n), reverse=True)
    vivos = [n for n in ordem if (rank[n][1] or rank[n][2]) and agora - rank[n][0] <= RETENCAO]  # a corrupt state of a gone transcript is dropped
    for n in set(rank) - set(vivos):
        try:
            os.remove(j(pst, n))
        except OSError:
            pass
    feitos = restantes = 0
    contados = 0  # MAX_LINHAS counts sessions that count; ignored ones (exec, subagents: ~99% of Codex history) are one-line states
    for n in list(vivos):
        if rank[n][2] and rank[n][2]["ign"] and rank[n][1] and rank[n][2]["off"] <= rank[n][1][1]:
            continue
        if contados >= MAX_LINHAS:
            vivos.remove(n)
            try:
                os.remove(j(pst, n))
            except OSError:
                pass
            continue
        contados += 1
        if rank[n][1] is None:
            continue  # the CLI already deleted this transcript: its numbers still count until they expire
        p, tam = rank[n][1]
        e = rank[n][2] or novo_estado(cli)
        if e["off"] > tam:  # the file shrank: another one
            e = novo_estado(cli)
        if e["ign"] or (e["ok"] and e["off"] >= tam):
            continue
        if time.monotonic() > fim:
            restantes += 1
            continue
        if cli == "claude":
            e["proj"] = hash_proj(os.path.basename(os.path.dirname(p)))
        e["mt"] = int(rank[n][0])
        ler_pedidos(cli, p, e, fim, orig)
        salvar_estado(pst, n, e)
        rank[n][2] = e
        contados -= bool(e["ign"])
        if e["ok"]:
            feitos += 1
        else:
            restantes += 1
        if trava:
            try:
                os.utime(trava)  # alive: another start must not take the lock over
            except OSError:
                pass
    res = ponto_aprendido([rank[n][2] for n in vivos if rank[n][2] is not None])
    arq = j(base, "learned.json")
    atual = _json_dict(arq) or {}
    if _inteiro_json(atual.get("v")) != VERSAO_APRENDIDO:
        atual = {}
    novo = {"v": VERSAO_APRENDIDO, "em": int(agora),
            **{k: v for k, v in atual.items() if k in ("claude", "codex") and k != cli and isinstance(v, dict)}}
    if res:
        novo[cli] = res
    tmp = "%s.%d.tmp" % (arq, os.getpid())
    with open(tmp, "w", encoding="ascii") as f:
        json.dump(novo, f, separators=(",", ":"))
    os.replace(tmp, arq)
    return {"res": res, "feitos": feitos, "restantes": restantes, "total": sum(1 for n in vivos if rank[n][1])}


def aprender_com_trava(cli, env, home, nt, prazo_s, orig):
    """aprender() holding learn.lock, like the background child: `relay learn` and `learn` never rewrite learned.json at the same time
    as it. {"ocupado": True} if another learner holds the lock; None if the folder is unusable."""
    nonce = nova_nonce()
    trava = pegar_trava(env, home, nt, nonce)
    if not trava:
        return None if pasta_segura(base_aprendizado(env, home, nt), True) is None else {"ocupado": True}
    try:
        return aprender(cli, env, home, nt, prazo_s, orig, trava)
    finally:
        soltar_trava(trava, nonce)


def resumo_aprendizado(cfg, cli, env, home, nt, t):
    """Text of the `relay learn` message: what was learned, from how many sessions, and what is left of the history."""
    if not cfg["adaptive"]:
        return t("learn_off")
    r = aprender_com_trava(cli, env, home, nt, ORCAMENTO_GANCHO_S, cfg["codex_interactive_originators"]) or {}
    if r.get("ocupado"):
        return t("learn_busy")
    res = r.get("res")
    if not res:
        txt = t("learn_cold")
    elif res["fonte"] == "tarde":
        sem_limite = cli == "codex" and not limite_codex(env, home)  # no C: troca_da_sessao falls back to the default D
        txt = t("learn_late_no_limit" if sem_limite else "learn_late", n=res["n"])
    else:
        txt = t("learn_done", d=res["d"] // 1000, n=res["n"])
        if res["d"] < PADRAO["threshold_tokens"]:
            txt += " " + t("learn_floor", d=res["d"] // 1000, minimum=PADRAO["threshold_tokens"] // 1000) + "."
        if res["nx"] == 0:
            txt += " " + t("learn_cost_none")
        elif res["xpost"] == 0:
            txt += " " + t("learn_cost_zero", nx=res["nx"])
        else:
            txt += " " + t("learn_cost", x=res["xpost"], nx=res["nx"])
    return txt + (" " + t("learn_partial", left=r["restantes"]) if r.get("restantes") else "")


def aprender_no_terminal(args, env, home, nt):
    """`python sync_relay.py learn [claude|codex]`: reads all the history (no budget) and prints numbers only."""
    cfg = ler_config(env, home, nt)
    for cli in [a for a in args if a in ("claude", "codex")] or ["claude", "codex"]:
        if not cfg["adaptive"]:
            sys.stdout.write("%s: adaptive=off\n" % cli)
            continue
        r = aprender_com_trava(cli, env, home, nt, 3600, cfg["codex_interactive_originators"])
        res = (r or {}).get("res")
        if r and r.get("ocupado"):
            sys.stdout.write("%s: busy\n" % cli)
        elif not r:
            sys.stdout.write("%s: folder=unusable\n" % cli)
        elif not res:
            sys.stdout.write("%s: source=cold transcripts=%d left=%d\n" % (cli, r["total"], r["restantes"]))
        else:
            sys.stdout.write("%s: d=%d n=%d source=%s kappa=%s e0=%d xpost=%d handoffs=%d sessions=%d transcripts=%d left=%d guarded_d=%d\n" % (
                cli, res["d"], res["n"], "learned" if res["fonte"] == "aprendido" else "late", res["kappa"], res["e0"], res["xpost"],
                res["nx"], res["sess"], r["total"], r["restantes"], max(res["d"], PADRAO["threshold_tokens"])))
    sys.stdout.flush()


def nova_nonce():
    return "%d-%s" % (os.getpid(), os.urandom(6).hex())


def pegar_trava(env, home, nt, nonce=""):
    """learn.lock in the learner's folder, holding the owner's nonce: one learner at a time. Its path if taken, None if one is
    running (or the folder is unsafe). shortcut: taking over an old lock is not atomic (two starts in the same instant could both
    run; the writes are atomic, so the cost is one wasted read); upgrade with an O_EXCL takeover file if it is ever seen."""
    base = base_aprendizado(env, home, nt)
    if pasta_segura(base, True) is None:
        return None
    caminho = _join(nt)(base, "learn.lock")
    for _ in range(2):
        try:
            fd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                os.write(fd, nonce.encode("ascii", "replace"))
            finally:
                os.close(fd)
            return caminho
        except FileExistsError:
            try:
                if time.time() - os.stat(caminho).st_mtime <= TRAVA_S:
                    return None
                os.remove(caminho)  # the child died without releasing it
            except OSError:
                return None
        except OSError:
            return None
    return None


def soltar_trava(caminho, nonce=""):
    """Deletes the lock only if it is still this owner's (an old lock may have been taken over by another learner)."""
    try:
        with open(caminho, encoding="ascii", errors="replace") as f:
            dono = f.read(128)
        if dono == nonce:
            os.remove(caminho)
    except OSError:
        pass


def aprender_em_segundo_plano(cli, env, home, nt, nonce=""):
    """The detached child (`learn-bg <cli> <nonce>`): learns within ORCAMENTO_S, releases the lock the parent took (if still its), never raises."""
    trava = _join(nt)(base_aprendizado(env, home, nt), "learn.lock")
    try:
        cfg = ler_config(env, home, nt)
        if cfg["adaptive"]:
            aprender(cli, env, home, nt, ORCAMENTO_S, cfg["codex_interactive_originators"], trava)
    except Exception:
        pass
    finally:
        soltar_trava(trava, nonce)


def aprender_no_inicio(d, cli, env, home, nt):
    """After the SessionStart answer is written: start the learner as a detached child (the CLI waits for this process, not for the
    child), one at a time. Only the main interactive session (not claude -p, a subagent or automation), not after a compaction,
    never with adaptive off."""
    if d.get("hook_event_name") != "SessionStart" or d.get("source") == "compact":
        return
    cfg = ler_config(env, home, nt)
    if not (cfg["adaptive"] and tipo_sessao(d, cli, cfg, env, modo(cfg, env) == "force") is True):
        return
    nonce = nova_nonce()
    trava = pegar_trava(env, home, nt, nonce)
    if not trava:
        return
    try:
        import subprocess  # lazy: the hooks that do not learn never pay for it
        nulo = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        extra = {"creationflags": 0x00000008 | 0x00000200} if nt else {"start_new_session": True}  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "learn-bg", cli, nonce], env=env, cwd=home, **nulo, **extra)
    except Exception:
        soltar_trava(trava, nonce)


# ---------- output ----------
def tabela(cfg, t, cli):
    claude = cli == "claude"
    rot = ("subagent_type", "model", "effort") if claude else ("agent_type", "model", "reasoning_effort")
    linhas = []
    for camada in CAMADAS:
        r = cfg["routing"][camada][cli]
        partes = ["%s=%s" % (rot[0], r["agent"])]
        if r.get("model"):
            partes.append("%s=%s" % (rot[1], r["model"]))
        partes.append("%s=%s" % (rot[2], r["effort"]))
        linhas.append(t("tier_" + camada, spec=", ".join(partes)))
    if claude:
        linhas.append(t("long_command"))
    texto = t("routing_header", tool="Agent" if claude else "spawn_agent", tiers="\n".join(linhas),
              max=cfg["report_max_chars"])
    if cfg["report_max_chars"] <= 0:  # the last line is the report-size contract
        texto = texto.rsplit("\n", 1)[0]
    return texto


def marcador(pasta, env):
    """Marker of the handoff this Claude process asked for. CLAUDE_PID is the same across /clear and differs between
    processes (measured, Claude Code 2.1.329), so the session after /clear finds its own handoff, never another
    session's in the same folder. shortcut: a reused pid within 30 min could pick an old request; upgrade if seen."""
    pid = env.get("CLAUDE_PID") or ""
    return os.path.join(pasta, "_req-%s.txt" % pid) if re.fullmatch(r"[0-9]{1,10}", pid) else None


def handoff_pendente(d, cli, pasta, env):
    """(text, used-file, file, marker) of the handoff this new session takes, already claimed, or None.
    Claude /clear: the file this same process asked for, else the Codex one of the cwd (<slug>.md). Claude startup:
    the Codex one. Codex: the newest of the cwd, Claude's per-session files included (switching CLI).
    The claim is an atomic rename BEFORE anything is printed: two sessions starting together never get the same one."""
    if d.get("source") not in INICIO_HANDOFF or pasta_segura(pasta, False) is None:
        return None
    base = slug(d.get("cwd") or "")
    proprio = None
    clear_claude = cli == "claude" and d.get("source") == "clear"
    m = marcador(pasta, env) if clear_claude else None
    marca = None  # (marker, content, mtime_ns): given back with the file, or the next /clear finds no request
    if m:  # an empty marker = the band canceled the switch: nothing is delivered by PID
        try:
            with open(m, encoding="utf-8") as f:
                proprio = f.read().strip()
            marca = (m, proprio, os.stat(m).st_mtime_ns)
            os.remove(m)
        except OSError:
            pass
    propria = re.compile(re.escape(base) + r"-[0-9a-f]{8}\.md")
    achados, soltos = [], []
    try:
        for e in os.scandir(pasta):
            if proprio and e.name == proprio and propria.fullmatch(e.name):
                prio = 1
            elif e.name == base + ".md" or (cli == "codex" and re.fullmatch(re.escape(base) + r"-[0-9a-f]{8}\.md", e.name)):
                prio = 0
            else:
                continue
            st = e.stat(follow_symlinks=False)
            if stat.S_ISREG(st.st_mode) and time.time() - st.st_mtime <= VALIDADE_HANDOFF:
                achados.append((prio, st.st_mtime, e.path))
        # no CLAUDE_PID: the one fresh per-session file of this cwd, if it is the only one (two = ambiguous)
        if clear_claude and not re.fullmatch(r"[0-9]{1,10}", env.get("CLAUDE_PID") or ""):
            for e in os.scandir(pasta):
                st = e.stat(follow_symlinks=False)
                if propria.fullmatch(e.name) and stat.S_ISREG(st.st_mode) and time.time() - st.st_mtime <= VALIDADE_HANDOFF:
                    soltos.append((1, st.st_mtime, e.path))
            if len(soltos) == 1:
                achados.append(soltos[0])
    except OSError:
        return None
    for _, _, arq in sorted(achados, reverse=True):
        usada = os.path.join(pasta, "%s-%d.usada.md" % (os.path.basename(arq)[:-3], time.time_ns()))
        try:
            os.rename(arq, usada)  # the claim: whoever renames first owns the delivery
        except OSError:
            continue
        try:
            with open(usada, encoding="utf-8", errors="replace") as f:
                return f.read(), usada, arq, marca
        except Exception:
            desfazer(usada, arq, marca)
            return None
    return None


def desfazer(usada, arq, marca=None):
    """Gives a claimed handoff back (it was not delivered), and the marker that named it, with its age, so the next
    /clear of this process still finds it. Never overwrites a newer handoff or marker."""
    try:
        if not os.path.lexists(arq):
            os.rename(usada, arq)
    except OSError:
        pass
    if marca:
        try:
            with open(marca[0], "x", encoding="utf-8") as f:
                f.write(marca[1])
            os.utime(marca[0], ns=(marca[2], marca[2]))
        except OSError:
            pass


def _u16(texto):
    """Length in UTF-16 units: how Claude counts the 10,000-char limit. Cutting at an even byte offset and
    dropping a dangling half never splits a surrogate pair."""
    return len(texto.encode("utf-16-le", "surrogatepass")) // 2


def _cortar(texto, n):
    """First n UTF-16 units of the text, never splitting a surrogate pair."""
    return texto.encode("utf-16-le")[:2 * max(0, n)].decode("utf-16-le", "ignore")


def _com_aviso(saida, aviso):
    return {**(saida or {}), **(aviso or {})} or None


def resumo_da_passagem(texto):
    """Read only the explicit leading summary. Leave older handoffs and technical detail in context."""
    texto = texto.removeprefix("\ufeff")
    if not texto.startswith(SUMMARY_START + "\n"):
        return ""
    resumo, fim, detalhe = texto[len(SUMMARY_START) + 1:].partition("\n" + SUMMARY_END)
    if not fim or (detalhe and not detalhe.startswith("\n")):
        return ""
    # the writer may add blank lines, a "## Title" and **bold** labels: they are dropped before the size check (proof 03/12/2026)
    resumo = "\n".join(RECAP_NEGRITO.sub(r"\1", x.strip()) for x in resumo.splitlines() if x.strip() and not RECAP_TITULO.match(x))
    if _u16(resumo) > MAX_HANDOFF_SUMMARY or resumo.count("\n") >= 10:  # 10 non-empty lines at most
        return ""
    if any(c != "\n" and category(c) in ("Cc", "Cf", "Zl", "Zp") for c in resumo):
        return ""
    # The writer labels IDs in the detail. Mask duplicated code-shaped tokens only in the visible copy.
    def ocultar_codigo(m):
        codigo = m[1]
        if any(c.isdigit() for c in codigo) and f"`{codigo}`" in detalhe:
            return "…"
        return m[0]

    return re.sub(r"(?<![\w-])`?([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)`?(?![\w-])", ocultar_codigo, resumo)


RECAP_SECOES = {"estado": ("estado atual", "current state", "estado actual"),
                "pend": ("pendências", "pending", "pendientes"),
                "prox": ("próximos passos", "next steps", "próximos pasos")}
RECAP_ESTADO = re.compile(r"(?:estado|current state|state)\b")  # "## Estado", "## State": writers drop the "atual"
RECAP_MAX = {"estado": 2}  # state lines shown; the to-do and pending lists are only counted (total)
RECAP_ITEM = re.compile(r"^ {0,3}(?:[-*+]|[0-9]{1,3}[.)])[ \t]+(?:\[[ xX]\][ \t]+)?(.+)$")
RECAP_TITULO = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
RECAP_CERCA = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# Bold only when it is clearly a label: starts with a letter or digit, no * / \ or backtick inside, not glued to a path.
# Anything else (a glob like **/*.py) keeps its **: a visible mark is fine, corrupting technical text is not.
RECAP_NEGRITO = re.compile(r"(?<![\w*/\\])\*\*([^\W_](?:[^*/\\`]*[^\s*/\\`])?)\*\*")


def _linha_visivel(v, n=160):
    """The line cut to n characters (n=None: not cut), or None if it holds a terminal control, bidi/format, line separator or lone surrogate."""
    if any(category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs") for c in v):
        return None
    return v if n is None or len(v) <= n else v[:n - 1] + "\u2026"


MAX_RESUMO_TELA = 280  # UTF-16 units of the summary shown on the screen (without the label)


def _resumo_tela(v, n=MAX_RESUMO_TELA):
    """The summary as shown: U+00A0 after "#N" (the line wraps by word, "#5" must not end a row), cut at a word end with an ellipsis."""
    v = re.sub(r"(#[0-9]+) ", "\\1\u00a0", v)
    if _u16(v) <= n:
        return v
    # a "#N"+NBSP+word unit longer than the limit, alone, gets the hard cut: the number stays, the word is dropped (decided, not a defect)
    c = _cortar(v, n - 1)
    if v[len(c):len(c) + 1] != " ":
        c = c.rpartition(" ")[0] or _recuar_grupo(v, c)  # an ordinary space only: the NBSP after "#N" is not a cut point
    return c.rstrip() + "\u2026"


def _dentro_de_grupo(antes, proximo):
    """True when a cut between the text `antes` and the character `proximo` would split a visible unit (emoji sequence, flag, letter + accent)."""
    o = ord(proximo)
    if (category(proximo) in ("Mn", "Me") or o == 0x200D or 0xFE00 <= o <= 0xFE0F or 0xE0100 <= o <= 0xE01EF
            or 0x1F3FB <= o <= 0x1F3FF or 0xE0020 <= o <= 0xE007F or antes[-1:] == "\u200d"):
        return True
    if not 0x1F1E6 <= o <= 0x1F1FF:
        return False
    ri = len(antes) - len(antes.rstrip("".join(chr(x) for x in range(0x1F1E6, 0x1F200))))  # regional indicators pair up from the left
    return ri % 2 == 1


def _recuar_grupo(v, c):
    """Hard cut of a word longer than the limit: back off while the boundary falls inside a grapheme-like group.
    shortcut: approximates grapheme clusters (combining marks, ZWJ, variation selectors, skin tones, tags, flags);
    switch to a real UAX #29 implementation if the standard library or a dependency ever offers one."""
    while c and len(c) < len(v) and _dentro_de_grupo(c, v[len(c)]):
        c = c[:-1]
    return c


def recap_da_passagem(texto, t):
    """Short visible recap from the three handoff sections (what the session is, to do, pending); "" when there is none.
    Never raises: the SessionStart must not break because of it."""
    try:
        secoes, atual, cerca, primeira = {}, None, None, None
        for linha in texto.removeprefix("\ufeff").splitlines():
            c = RECAP_CERCA.match(linha)
            if cerca:  # inside a fenced code block: nothing is a title or an item
                # CommonMark: the closing fence is the same character, at least as long, with nothing but spaces after it
                if c and c[1][0] == cerca[0] and len(c[1]) >= len(cerca) and not c[2].strip(" \t"):  # markdown spaces only, not NBSP
                    cerca = None
                continue
            if c and not (c[1][0] == "`" and "`" in c[2]):  # a backtick info string holds no backtick: that is inline code
                cerca = c[1]
                continue
            m = RECAP_TITULO.match(linha)
            if m:
                nome = m[1].strip().rstrip(":").strip().lower()
                atual = next((k for k, v in RECAP_SECOES.items() if (nome in v or (k == "estado" and RECAP_ESTADO.match(nome))) and k not in secoes), None)
                if atual:
                    secoes[atual] = []
            elif atual and linha.strip():
                secoes[atual].append(linha)
            if not m and primeira is None and linha.strip() and not linha.lstrip().startswith("<!--"):
                primeira = linha  # no state section: this line stands for it (the handoff recap always has its lines)

        def itens(chave):
            fora = []
            for linha in secoes.get(chave, []):
                m = RECAP_ITEM.match(linha)
                if chave == "estado" or m:
                    v = (m[1] if m else linha).strip()
                    v = RECAP_NEGRITO.sub(r"\1", v)  # only **paired** bold; a loose ** (2**3) stays
                    v = _linha_visivel(v, None)  # validated here, cut once at the end (_resumo_tela)
                    if v is None:
                        continue  # terminal control or bidi: never shown
                    fora.append(v)
            return fora

        estado, prox, pend = itens("estado"), itens("prox"), itens("pend")
        # one logical line per section: the Remote Control app puts "<hook> says:" before EVERY line of a systemMessage
        if not estado and primeira:
            v = _linha_visivel(RECAP_NEGRITO.sub(r"\1", re.sub(r"^\s*(?:[-*+]|[0-9]{1,3}[.)])\s+", "", primeira.strip())), None)
            estado = [v] if v else []
        linhas = [t("handoff_summary_title") + ": " + _resumo_tela(" ".join(estado[:RECAP_MAX["estado"]]))] if estado else []
        cont = ([t("recap_count_todo", n=len(prox))] if prox else []) + (
            [t("recap_count_pending_one" if len(pend) == 1 else "recap_count_pending_many", n=len(pend))] if pend else [])
        if estado or prox or pend:
            linhas.append(" · ".join(cont + [t("recap_resume")]))
        return "\n".join(linhas)
    except Exception:
        return ""


def _textos(e):
    """The text blocks of a transcript record."""
    m = e.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return [c]
    return [b["text"] for b in c if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)] if isinstance(c, list) else []


def _e_pedido(texto):
    """A real request of the user: not the harness's own records, not the relay commands."""
    n = " ".join(texto.lower().split()).lstrip("/")
    return bool(n) and not HARNESS.match(texto) and n not in PALAVRAS_HANDOFF and n != "relay learn" and not (n[:6] == "relay " and n[6:] in MODOS_SESSAO)


def _apagar(base, nome):
    """Deletes a recap file; when that fails, replaces it atomically by an empty record (a tombstone: no screen text, so it is
    read as "no recap"). True when the old content cannot be read any more."""
    try:
        # shortcut: if remove and the tombstone swap both fail and the disk recovers within 75 s, session A's recap can show in B's place (same process and user, nothing leaves the machine), revisit if the recap ever crosses users
        os.remove(os.path.join(base, nome))
        return True
    except FileNotFoundError:
        return True
    except OSError:
        pass
    try:
        salvar_estado(base, nome, {"v": 1, "ts": 0, "sid": "", "tela": "", "dados": "", "recriar": False})
        return True
    except OSError:
        return False


def recap_no_fim(d, cfg, env, home, nt, t, chave, prazo=None):
    """SessionEnd(clear) of Claude Code: reads the transcript and the task list of the session that ENDS (session_id and
    transcript_path come in the hook input) and keeps only the finished text in `_clear-<key>.json` in the private state folder;
    the SessionStart(clear) of the same process shows it once. `prazo` is the monotonic deadline, counted from the hook's entry.
    Prints nothing (the output of this event is dropped). Returns the outcome for the clear log: gravou, vazio, prazo or erro:<Type>. Never raises."""
    try:
        if not (chave or "").startswith("p"):
            return "vazio"
        if prazo is None:
            prazo = time.monotonic() + PRAZO_RECAP
        base = base_aprendizado(env, home, nt)
        if pasta_segura(base, cfg["recap"]) is None:
            return "vazio"
        nome = "_clear-%s.json" % chave
        _apagar(base, nome)  # no recap of an older /clear survives a SessionEnd that stops below: the file goes or becomes a tombstone
        if not cfg["recap"]:
            return "vazio"
        sid, tp = d.get("session_id"), d.get("transcript_path")
        pedido = resposta = None
        cortado = False
        if isinstance(tp, str) and tp and os.path.isabs(tp):  # the path comes from the CLI itself: no link or folder check
            fim = _ler_fim(tp, JANELA_RECAP) or []
            for linha in reversed(fim):
                if time.monotonic() > prazo:
                    return "prazo"
                if pedido is not None and resposta is not None:
                    break
                if '"user"' not in linha and '"assistant"' not in linha:
                    continue
                try:
                    e = json.loads(linha)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(e, dict) or e.get("isSidechain"):
                    continue
                if e.get("type") == "assistant" and resposta is None:
                    blocos = [x for x in _textos(e) if x.strip()]
                    resposta = blocos[-1] if blocos else None
                elif e.get("type") == "user" and pedido is None and not e.get("isMeta"):
                    texto = " ".join(_textos(e))
                    pedido = texto if _e_pedido(texto) else None
            if time.monotonic() > prazo:
                return "prazo"
            try:
                cortado = os.path.getsize(tp) > JANELA_RECAP
            except OSError:
                pass
        tarefas, parciais = [], False
        if not env.get("CLAUDE_CODE_TASK_LIST_ID") and isinstance(sid, str) and ID_LISTA.fullmatch(sid):
            n = 0
            try:
                for e in os.scandir(os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"), "tasks", sid)):
                    if time.monotonic() > prazo:
                        return "prazo"
                    n += 1
                    if n > MAX_ENTRADAS:
                        parciais = True
                        break
                    if not ARQ_TAREFA.fullmatch(e.name) or not e.is_file() or e.stat().st_size > MAX_TAREFA:
                        continue
                    try:
                        with open(e.path, "rb") as f:
                            x = json.loads(f.read(MAX_TAREFA).decode("utf-8", "replace"))
                    except (OSError, ValueError, RecursionError):
                        continue
                    if isinstance(x, dict) and isinstance(x.get("subject"), str) and x.get("status") in ("pending", "in_progress", "completed"):
                        bloq = x.get("blockedBy")
                        tarefas.append((int(e.name[:-5]), x["status"], x["subject"],
                                        [int(b) for b in bloq if isinstance(b, str) and re.fullmatch(r"[0-9]{1,6}", b)] if isinstance(bloq, list) else []))
            except OSError:
                pass
        abertas = sorted((x for x in tarefas if x[1] != "completed"), key=lambda x: (x[1] != "in_progress", x[0]))
        feitas = len(tarefas) - len(abertas)
        # SCREEN: the tasks come from their folder; the request is shown only without tasks, the reply never. So the screen lost something
        # only when the task list overflowed or, with no tasks, the request is missing.
        # shortcut: a missing request in a cut window may only be "commands only" (nothing real before the window): it still reads as partial, improve if the transcript scan learns to tell a command-only tail from a lost request
        parcial = parciais or (cortado and not tarefas and pedido is None)
        # MODEL CONTEXT (recap_context only): request or reply that fell out of the window, or tasks cut, is incomplete
        ctx_parcial = parciais or (cortado and (pedido is None or resposta is None))

        def linha(v):
            return _linha_visivel(" ".join(v.split()))

        def curto(v):  # one piece of a screen line: 60 units and an ellipsis
            return v if _u16(v) <= 60 else _cortar(v, 59).rstrip() + "…"  # a cut that lands on a space leaves no gap before the ellipsis

        # what the USER sees: 2 lines (header, open tasks), because the Remote Control app prefixes every line. The warning and the last reply go to the model only.
        cab = [t("recap_previous") + (" " + t("recap_partial") if parcial else "")]
        if tarefas:
            cab += ([t("recap_done_one" if feitas == 1 else "recap_done_many", n=feitas)] if feitas else []) + (
                [t("recap_open_one" if len(abertas) == 1 else "recap_open_many", n=len(abertas))] if abertas else [])
        if cfg["recap_context"] and abertas:  # nothing open: nothing to resume
            cab.append(t("recap_resume"))
        # a title that cannot be shown (control/ZWJ) is skipped before the 5-task cut, so it neither takes a slot nor hides in the +N
        visiveis = [(i, st, v) for i, st, sub, _ in abertas for v in [linha(sub)] if v]
        # U+00A0 after "#N": the line wraps by word and "#5" must not be left alone at the end of a row
        corpo = ["#%d\u00a0%s%s" % (i, curto(v), " [%s]" % t("recap_task_in_progress") if st == "in_progress" else "") for i, st, v in visiveis[:5]]
        if len(visiveis) > 5:
            corpo.append(t("recap_more", n=len(visiveis) - 5))
        if not tarefas and pedido and linha(pedido):
            corpo.append("%s: %s" % (t("recap_last_request"), curto(linha(pedido))))
        if not corpo and not resposta and not tarefas:
            return "vazio"
        tela = "\n".join([" · ".join(cab)] + ([" · ".join(corpo)] if corpo else []))
        dados, recriar = "", False
        if cfg["recap_context"]:  # only the data: the "untrusted history" mark is added at the SessionStart that shows it
            def lim(v, n):
                return _cortar(CTX_LIMPA.sub("", " ".join(v.split())), n)

            linhas = ([t("recap_partial")] if ctx_parcial else []) + ([t("recap_last_request") + ": " + lim(pedido, 500)] if pedido else []) + ([t("recap_last_reply") + ": " + lim(resposta, 800)] if resposta else [])
            if feitas:
                linhas.append(t("recap_done_one" if feitas == 1 else "recap_done_many", n=feitas))
            ids = {x[0] for x in abertas}
            por_id = sorted(abertas, key=lambda x: x[0])
            mostradas = por_id[:10]
            while len(mostradas) < MAX_TAREFAS_CTX:  # a task that another one waits for comes along, or the links are not asked for
                faltam = {b for x in mostradas for b in x[3]} & ids - {x[0] for x in mostradas}
                if not faltam:
                    break
                mostradas = (mostradas + [x for x in por_id if x[0] in faltam])[:MAX_TAREFAS_CTX]  # never past the cap: a closure that does not fit stays incomplete
            completo = not ({b for x in mostradas for b in x[3]} & ids - {x[0] for x in mostradas})
            usado = _u16("\n".join(linhas)) + 1
            for i, status, subject, bloq in sorted(mostradas, key=lambda x: x[0]):
                bloq = [b for b in bloq if b in ids]
                v = "#%d [%s] %s%s" % (i, status, lim(subject, 160), " (blocked by %s)" % ", ".join("#%d" % b for b in bloq) if bloq else "")
                usado += _u16(v) + 1
                if usado > MAX_RECAP_CONTEXTO - FOLGA_MARCA:
                    completo = False
                    break
                linhas.append(v)
            dados, recriar = "\n".join(linhas), bool(abertas) and completo
        if time.monotonic() > prazo:
            return "prazo"
        salvar_estado(base, nome, {"v": 1, "ts": time.time(), "sid": sid[:64] if isinstance(sid, str) else "", "tela": tela,
                                   "dados": dados, "recriar": recriar})
        return "gravou"
    except Exception as e:
        return "erro:" + type(e).__name__


MAX_LOG_CLEAR = 50  # lines kept in stats/clear.log once it is trimmed
LIMITE_LOG_CLEAR = 8192  # bytes: past this the file is cut back to the last MAX_LOG_CLEAR lines


def registrar_clear(base, evento, pid, t0, resultado, prazo=None):
    """One line per /clear hook in <state>/stats/clear.log (UTC time, event, CLAUDE_PID, ms since the hook began, outcome). One append,
    so two hooks at the same instant both leave their line; the file is cut back to the last MAX_LOG_CLEAR lines when it passes
    LIMITE_LOG_CLEAR bytes. Past `prazo` (a time.monotonic value) nothing is written. No conversation text. Never raises.
    shortcut: the trim rewrites the file, a line appended during that instant can be lost, when it matters trim under a lock."""
    tmp = None
    try:
        if prazo is not None and time.monotonic() >= prazo:
            return
        pasta = pasta_segura(os.path.join(base, "stats"), True)
        if pasta is None or (prazo is not None and time.monotonic() >= prazo):
            return
        arq = os.path.join(pasta, "clear.log")
        res = re.sub(r"[^A-Za-z0-9_:-]", "?", str(resultado))[:60]
        pid = pid if re.fullmatch(r"[0-9]{1,10}", pid or "") else "-"
        nova = "%s %s pid=%s ms=%d %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), evento, pid,
                                            max(0, round((time.monotonic() - t0) * 1000)), res)
        if prazo is not None and time.monotonic() >= prazo:
            return
        with open(arq, "ab") as f:
            f.write(nova.encode("ascii"))
        if os.path.getsize(arq) > LIMITE_LOG_CLEAR and (prazo is None or time.monotonic() < prazo):
            with open(arq, "rb") as f:
                ultimas = f.read().decode("ascii", "replace").splitlines()[-MAX_LOG_CLEAR:]
            tmp = "%s.%d.tmp" % (arq, os.getpid())
            with open(tmp, "w", encoding="ascii") as f:
                f.write("\n".join(ultimas) + "\n")
            os.replace(tmp, arq)
            tmp = None
    except Exception:
        pass
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def recap_guardado(chave, env, home, nt, ler=True):
    """{tela, dados, recriar} left by the SessionEnd(clear) of this process, or None. One use: the file is deleted (or turned into
    a tombstone) whatever it holds. With `ler` False (recap off) it is only deleted, never read. Never raises."""
    try:
        if not (chave or "").startswith("p"):
            return None
        base = base_aprendizado(env, home, nt)
        if pasta_segura(base, False) is None:
            return None
        nome = "_clear-%s.json" % chave
        arq = os.path.join(base, nome)
        st = os.lstat(arq)
        if not stat.S_ISREG(st.st_mode):
            return None
        if not ler:
            _apagar(base, nome)
            return None
        with open(arq, "rb") as f:
            bruto = f.read(MAX_RECAP_ARQ)
        if not _apagar(base, nome) or st.st_size > MAX_RECAP_ARQ:
            return None
        e = json.loads(bruto.decode("utf-8"))
        ts, tela, dados, rec = e["ts"], e["tela"], e["dados"], e["recriar"]
        if (isinstance(ts, bool) or not isinstance(ts, (int, float)) or not 0 <= time.time() - ts <= VALIDADE_RECAP
                or not isinstance(tela, str) or not tela or tela.count("\n") >= 10 or len(tela) > 4000
                or not isinstance(dados, str) or _u16(dados) > MAX_RECAP_CONTEXTO or not isinstance(rec, bool)
                or any(category(c) in ("Cf", "Zl", "Zp", "Cs") or (category(c) == "Cc" and c != "\n") for c in tela)):
            return None
        return {"tela": tela, "dados": dados, "recriar": rec}
    except Exception:
        return None


def gravar_tela(chave, env, home, nt, tela, sid=None):
    """Screen copy of the /clear recap for the mod: Claude Code 2.1.333+ draws the SessionStart(clear) systemMessage only under ctrl+o,
    so the band (hooks/register.tsx) reads `_tela-p<PID>-<sid>.json` in the state folder, shows it above the prompt and deletes it.
    `sid` is the session_id of the NEW session, one file per session: the band reads only its own, whatever order the hooks finish.
    A sid outside ID_TELA (it comes from outside, and goes into a file name) writes nothing. Never raises."""
    try:
        base = base_aprendizado(env, home, nt)
        if (chave or "").startswith("p") and isinstance(sid, str) and ID_TELA.fullmatch(sid) and pasta_segura(base, True) is not None:
            salvar_estado(base, "_tela-%s-%s.json" % (chave, sid), {"v": 1, "ts": time.time(), "sid": sid, "tela": tela})
    except Exception:
        pass


def gravar_lang(lang, env, home, nt):
    """The language this hook resolved, for the mod (hooks/register.tsx), which cannot ask Windows for the system locale: `_lang.json` in the
    state folder, rewritten only when it changes. shortcut: one file for every session (the last SessionStart wins), key it by CLAUDE_PID if two
    sessions of different languages ever matter. Never raises."""
    try:
        base = base_aprendizado(env, home, nt)
        if pasta_segura(base, True) is None:
            return
        novo = {"v": 1, "lang": lang}
        try:
            with open(os.path.join(base, "_lang.json"), encoding="ascii") as f:
                if json.load(f) == novo:
                    return
        except (OSError, ValueError):
            pass
        salvar_estado(base, "_lang.json", novo)
    except Exception:
        pass


def _lista_vazia(sid, env, home):
    """True when the task folder of the new session has no task file (a loaded list means the tasks are already there).
    A folder with more than MAX_ENTRADAS entries is not scanned further: unknown counts as not empty."""
    if not (isinstance(sid, str) and ID_LISTA.fullmatch(sid)):
        return False
    try:
        with os.scandir(os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"), "tasks", sid)) as it:
            for n, e in enumerate(it, 1):
                if n > MAX_ENTRADAS or ARQ_TAREFA.fullmatch(e.name):
                    return False
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def contexto_do_recap(dados, t):
    """What the model gets from the saved data: the mark of untrusted history is built here, never read from the disk."""
    cabeca, cauda = t("recap_injected") + "\n<previous-session>\n", "\n</previous-session>"
    return cabeca + _cortar(CTX_LIMPA.sub("", dados), MAX_RECAP_CONTEXTO - _u16(cabeca) - _u16(cauda)) + cauda


def contexto(evento, texto):
    return {"hookSpecificOutput": {"hookEventName": evento, "additionalContext": texto}}


def processar(d, cli, env, home, nt):
    """(hook output or None, (used-file, file, marker) to give back if the output cannot be written, or None)."""
    t0 = time.monotonic()  # the SessionEnd recap budget counts from here, before the config and the folders are read
    evento = d.get("hook_event_name")
    if evento not in EVENTOS:
        return None, None
    env, antigos = aliasar(env)
    cfg = ler_config(env, home, nt)
    texto = " ".join(d["prompt"].lower().split()).lstrip("/") if evento == "UserPromptSubmit" and isinstance(d.get("prompt"), str) else ""
    pedido = texto in PALAVRAS_HANDOFF
    troca = texto[:6] == "relay " and texto[6:] in MODOS_SESSAO  # `relay off|remind|on`, the whole message
    # SessionStart creates too: it must resolve the folder exactly as the request did, or the handoff is never found
    pasta = escolher_pasta(cfg, env, home, nt, pedido or troca or evento == "SessionStart")
    chave = chave_sessao(d, cli, env)
    if evento == "SessionStart" and d.get("source") == "startup" and chave and pasta_segura(pasta, False):
        # a new process may reuse the PID of an old one: nothing of the old session carries over (the mode, the repo notices)
        for e in os.scandir(pasta):
            if e.name == "_modo-%s.txt" % chave or (e.name.startswith("_repo-%s-" % chave) and NOME_SUBLINHADO.fullmatch(e.name)):
                try:
                    os.remove(e.path)
                except OSError:
                    pass
    m = modo(cfg, env, modo_da_sessao(chave, pasta))
    if evento == "SessionStart":
        base = base_aprendizado(env, home, nt)  # the recap files live here, never in a configured handoff_dir
        if pasta_segura(base, False):
            limpar(base, False)
        if pasta_segura(pasta, False):
            limpar(pasta, pasta == handoff_dir({}, env, home, nt))
    # the handoff Write is allowed in any mode: it only reaches this session's own handoff file
    if evento == "PreToolUse" and cli == "claude" and permite_passagem(d, pasta, env):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                       "permissionDecisionReason": "sync_relay: this session's own handoff file"}}, None
    tipo = tipo_sessao(d, cli, cfg, env, m == "force", ignorar_sub=evento == "SubagentStop")
    if tipo is False:
        return None, None
    lang = escolher_lang(cfg["lang"], env, claude=idioma_do_claude(cli, d.get("cwd"), env, home))
    t = Textos(lang)
    if cli == "claude" and evento == "SessionStart":
        gravar_lang(lang, env, home, nt)
    if evento == "SessionEnd":
        if cli == "claude" and tipo is True and d.get("reason") == "clear":
            res = recap_no_fim(d, cfg, env, home, nt, t, chave, t0 + PRAZO_RECAP)
            registrar_clear(base_aprendizado(env, home, nt), "SessionEnd", env.get("CLAUDE_PID"), t0, res, t0 + PRAZO_RECAP)
        return None, None
    if texto == "relay learn":  # the explicit command is also available when host detection is inconclusive
        r = resumo_aprendizado(cfg, cli, env, home, nt, t).replace("sync_relay: ", "sync_relay learn: ", 1)
        # block+reason answers without a model turn; suppressOriginalPrompt drops the "Original prompt:" tail in Claude.
        return {"decision": "block", "reason": r, **({"suppressOriginalPrompt": True} if cli == "claude" else {})}, None
    aviso = None
    if tipo is None:  # self-check: say it once, never deny; the handoff still works, only the lock stays out
        if m != "off" and avisar_uma_vez(d, pasta):
            aviso = {"systemMessage": t("detect_failed")}
        if evento not in ("UserPromptSubmit", "SessionStart"):
            return aviso, None
        trava = lembra = False
    else:
        trava = m in ("enforce", "force")
        lembra = m != "off"
    if troca and tipo is not False:  # only the user's own message gets here: a hook input, never a model tool call
        ok = gravar_modo(chave, pasta, MODOS_SESSAO[texto[6:]])
        return {"systemMessage": t("mode_" + texto[6:] if ok else "mode_failed"),
                "hookSpecificOutput": {"hookEventName": evento, "additionalContext": t("mode_ack")}}, None
    if antigos and evento in ("UserPromptSubmit", "SessionStart") and marcar(pasta, "_alias-%s.flag" % (chave or "nosid")):
        aviso = {"systemMessage": chr(10).join(x for x in ((aviso or {}).get("systemMessage"), t("alias_warn", names=", ".join(antigos))) if x)}
    if evento == "PreToolUse":
        nome = d.get("tool_name")
        if not trava or (isinstance(nome, str) and (nome in LIVRES or (cli == "codex" and nome in LIVRES_CODEX) or nome in cfg["allowed_tools"])):
            return None, None
        ti = d.get("tool_input")  # update_goal: only {"status": complete|blocked|paused}, nothing else in the object; denying
        # "complete" left the goal active and the runtime re-prompted ~25 times a minute (laudo 02/12/2026)
        if (cli == "codex" and nome == "update_goal" and isinstance(ti, dict) and list(ti) == ["status"]
                and ti["status"] in ("complete", "blocked", "paused")):
            return None, None
        if cli == "claude" and escrita_do_handoff(d, pasta):
            return None, None
        livre, nota = liberada(d, cfg, pasta, cli, env, t)
        if livre:
            return ({"systemMessage": nota} if nota else None), None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": t("denied")}}, None
    if evento == "UserPromptSubmit":
        partes = []
        if pedido and pasta_segura(pasta, True):
            arq = os.path.join(pasta, nome_handoff(d.get("cwd"), d.get("session_id"), cli))
            m = marcador(pasta, env) if cli == "claude" else None
            if m:
                try:
                    with open(m, "w", encoding="utf-8") as f:
                        f.write(os.path.basename(arq))
                except OSError:
                    pass  # no marker: the /clear falls back to the Codex file only
            summary = t("handoff_summary_request", start=SUMMARY_START, end=SUMMARY_END, max=MAX_HANDOFF_SUMMARY)
            partes.append(t("handoff_request", file=arq, max=MAX_HANDOFF, how=t("handoff_how_" + cli), summary=summary))
        elif pedido:  # no usable folder: say so instead of silence
            aviso = {**(aviso or {}), "systemMessage": t("handoff_dir_unusable")}
        if lembra:
            partes.append(t("reminder"))
        return _com_aviso(contexto(evento, "\n\n".join(partes)) if partes else None, aviso), None
    if evento == "SessionStart":
        menu = ""
        if lembra:
            menu = t("decision_menu_codex") if cli == "codex" else t("decision_menu", tool="AskUserQuestion")
        pend = handoff_pendente(d, cli, pasta, env)
        mover = pend[1:] if pend else None
        guardado = recap_guardado(chave, env, home, nt, cfg["recap"]) if cli == "claude" else None  # consumed by any source, shown only on /clear
        try:
            bloco, cortado, fallback, pre, resumo, recap = "", False, "", "", "", ""
            if pend:
                texto, usada, _, _ = pend
                resumo = resumo_da_passagem(texto)
                recap = recap_da_passagem(texto, t)
                if resumo and recap.startswith(t("handoff_summary_title") + ": "):  # the summary already is the state: keep only the counts line
                    recap = recap.partition("\n")[2]
                if resumo and not recap:  # summary block alone: the screen still has 3 lines with the lock on (summary, count line, lock)
                    recap = t("recap_resume")
                if not resumo and texto.strip():
                    fallback = t("handoff_summary_fallback", max=MAX_HANDOFF_SUMMARY)
                if cli == "codex" or not env.get("CLAUDE_CODE_TASK_LIST_ID"):  # a shared list is not recreated
                    pre = t("handoff_tasks", tool="TaskCreate" if cli == "claude" else "update_plan")
                bloco = t("handoff_injected", file=usada) + texto
                cortado = _u16(bloco) > LIMITE_CONTEXTO
                if cortado:  # one full path leaves more room for the preview
                    bloco = t("handoff_cut", file=usada).lstrip("\n")
            elif guardado and d.get("source") == "clear" and cfg["recap"]:
                recap = guardado["tela"]
                if cfg["recap_context"] and guardado["dados"]:
                    bloco = contexto_do_recap(guardado["dados"], t)
                    if guardado["recriar"] and not env.get("CLAUDE_CODE_TASK_LIST_ID") and _lista_vazia(d.get("session_id"), env, home):
                        bloco += "\n" + t("recap_recreate")
            sobra = LIMITE_CONTEXTO - _u16(bloco)
            if sobra < 0:
                raise ValueError("Handoff reference exceeds the context limit")
            custo_menu = _u16(menu) + 2 if menu else 0
            if custo_menu > sobra:
                menu, custo_menu = "", 0
            sobra -= custo_menu
            custo_fallback = _u16(fallback) + 2 if fallback else 0
            if custo_fallback > sobra:
                fallback, custo_fallback = "", 0
            sobra -= custo_fallback
            custo_pre = _u16(pre) + 2 if pre else 0  # the least important: it goes first when there is no room
            if custo_pre > sobra:
                pre, custo_pre = "", 0
            sobra -= custo_pre
            if cortado:
                previa = _cortar(texto, sobra - 2)
                if previa:
                    bloco = previa + "\n\n" + bloco
                    sobra -= _u16(previa) + 2
            try:
                tab = tabela(cfg, t, cli) if lembra else ""
                tab.encode("utf-8")  # a malformed config string must not reach the host or break the handoff
                sobra -= 2 if bloco else 0
                if _u16(tab) > sobra:
                    corte = t("routing_cut")
                    n = sobra - _u16(corte) - 1
                    tab = (_cortar(tab, n).rpartition("\n")[0] + "\n" + corte).lstrip("\n") if n >= 0 else ""
            except UnicodeError:
                tab = ""
            partes = [x for x in (menu, tab, fallback, pre, bloco) if x]
            if trava:  # for the USER only (systemMessage): the model is never told how to turn the lock off
                ign = padroes_ignorados(cfg["read_commands"]) if cfg["allow_reads"] else []
                extra = [t("lock_hint")] + ([t("pattern_ignored", n=len(ign))] if ign else [])
                extra.append(aviso_do_repo(d, pasta, cli, env, t))
                aviso = {"systemMessage": chr(10).join(x for x in [(aviso or {}).get("systemMessage")] + extra if x)}
            if cli == "claude" and d.get("source") == "clear":
                registrar_clear(base_aprendizado(env, home, nt), "SessionStart", env.get("CLAUDE_PID"), t0, "mostrou" if resumo or recap else "vazio")
            if resumo or recap:
                if resumo:  # one line: the Remote Control app prefixes each line
                    resumo = t("handoff_summary_title") + ": " + _resumo_tela(" · ".join(re.sub(r"^\s*[-*]\s+", "", x).strip() for x in resumo.splitlines() if x.strip()))
                aviso = {**(aviso or {}), "systemMessage": "\n".join(x for x in (resumo, recap, (aviso or {}).get("systemMessage")) if x)}
            if cli == "claude" and d.get("source") == "clear":  # every /clear writes its copy (empty if nothing shows) with its own session_id: the band shows only the one of its session
                gravar_tela(chave, env, home, nt, (aviso or {}).get("systemMessage") or "", d.get("session_id"))
            return _com_aviso(contexto(evento, "\n\n".join(partes)) if partes else None, aviso), mover
        except Exception as e:  # claimed but nothing will be printed: give it back, fail open
            if cli == "claude" and d.get("source") == "clear":
                registrar_clear(base_aprendizado(env, home, nt), "SessionStart", env.get("CLAUDE_PID"), t0, "erro:" + type(e).__name__)
            if mover:
                desfazer(*mover)
            return None, None
    # a subagent still running (Claude Stop input `background_tasks`): its report would land in the new session out of
    # context, so warn at the turn that brings it; shells never hold the warning (a server may never end)
    tarefas = d.get("background_tasks") if isinstance(d.get("background_tasks"), list) else []
    sub_vivo = any(isinstance(x, dict) and x.get("type") == "subagent" for x in tarefas)
    if evento == "Stop" and not d.get("stop_hook_active") and not sub_vivo and (cli != "claude" or cfg["stop_warning"]):
        n, piso = tokens_e_piso(d.get("transcript_path"), cli)
        if n and piso is not None:
            troca, origem, aprendido = troca_da_sessao(d, cli, cfg, env, home, piso, nt)
            if n >= troca and avisar_stop_uma_vez(d, pasta):  # once per session: later Stops were silent noise
                origin = t("origin_learned", n=aprendido["n"]) if origem == "learned" else ""
                if origem == "learned" and aprendido["d"] < PADRAO["threshold_tokens"]:
                    origin += "; " + t("learn_floor", d=aprendido["d"] // 1000, minimum=PADRAO["threshold_tokens"] // 1000)
                return {"systemMessage": t("stop_warning", total=n // 1000, extra=(n - piso) // 1000, limit=troca // 1000,
                                           origin=origin)}, None
    if evento == "SubagentStop" and lembra and not d.get("stop_hook_active"):
        # Claude Code sends every Bash over ~180 s to the background; the subagent would end and its result never come back
        tarefas = d.get("background_tasks") if isinstance(d.get("background_tasks"), list) else []
        vivas = [x for x in tarefas if isinstance(x, dict) and x.get("type") in ("shell", "monitor") and x.get("status") not in FIM_DE_TAREFA]
        if vivas and segura_subagente(pasta, d.get("agent_id")):
            return {"decision": "block", "reason": t("sub_wait", n=len(vivas))}, None
    if evento == "SubagentStop" and trava and not d.get("stop_hook_active"):
        msg = d.get("last_assistant_message")
        limite = cfg["report_max_chars"]
        if limite > 0 and isinstance(msg, str) and len(msg) > limite:
            return {"decision": "block", "reason": t("report_too_long", max=limite)}, None
    return None, None


def main():
    env, _ = aliasar(os.environ)
    if len(sys.argv) > 1 and sys.argv[1] == "learn":
        return aprender_no_terminal(sys.argv[2:], env, str(Path.home()), os.name == "nt")
    if len(sys.argv) > 2 and sys.argv[1] == "learn-bg":
        return aprender_em_segundo_plano(sys.argv[2], env, str(Path.home()), os.name == "nt", sys.argv[3] if len(sys.argv) > 3 else "")
    cli = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("claude", "codex") else "claude"
    try:  # a hook never takes the session down
        # utf-8-sig: Windows PowerShell 5.1 pipes stdin with a BOM when $OutputEncoding is UTF-8
        d = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace") or "{}")
        if not isinstance(d, dict):
            return
        saida, devolver = processar(d, cli, os.environ, str(Path.home()), os.name == "nt")
    except Exception:
        return
    try:
        if saida:
            sys.stdout.write(json.dumps(saida))  # ASCII on purpose
            sys.stdout.flush()
    except Exception:
        if devolver:  # claimed but not delivered: give it back for the next session
            desfazer(*devolver)
    try:  # the answer is out: now learn a little more of the history; any error is dropped
        aprender_no_inicio(d, cli, env, str(Path.home()), os.name == "nt")
    except Exception:
        pass


if __name__ == "__main__":
    main()
