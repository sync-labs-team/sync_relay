import { atom, read, update } from 'claude-code'
import type { EngineInterface as Engine, Register, RenderElement, Timer } from 'claude-code'

import type { PassagemFase } from '../types'

const tokens = atom({ plugin: 'sync-relay', key: 'tokens' } as const, null)
// piso: menor contexto visto desde o session.start ou /clear (o que a sessao ja nasce carregando).
const piso = atom({ plugin: 'sync-relay', key: 'piso' } as const, null)
const adiado = atom({ plugin: 'sync-relay', key: 'adiado' } as const, null)
const fase = atom({ plugin: 'sync-relay', key: 'fase' } as const, 'ocioso' as PassagemFase)
// Modo automatico: ligado (persiste em $.store, chave 'auto'), sessao interativa e segundos que faltam na contagem.
const auto = atom({ plugin: 'sync-relay', key: 'auto' } as const, false)
// Apresentacao unica da primeira instalacao: vista (persiste em $.store, chave 'apresentado'). O padrao do auto e desligado.
const apresentado = atom({ plugin: 'sync-relay', key: 'apresentado' } as const, false)
// Botao fixo "relay auto" acima do campo (sem faixa): /relay button grava no $.store (chave 'botao') e vale em todas as
// sessoes; sem nada no store vale a chave `button` do config.json (true se faltar).
const botaoFixo = atom({ plugin: 'sync-relay', key: 'botao' } as const, true)
// ponto de auto-compactacao da CLI (C) e de onde veio; medido a cada turno (modelo, env e settings podem mudar).
const compact = atom({ plugin: 'sync-relay', key: 'compact' } as const, null)
const interativo = atom({ plugin: 'sync-relay', key: 'interativo' } as const, false)
const restante = atom({ plugin: 'sync-relay', key: 'restante' } as const, 0)
// A espera por agentes passou de 60 s: a faixa oferece "Trocar mesmo assim".
const demorou = atom({ plugin: 'sync-relay', key: 'demorou' } as const, false)
// O $.state e por sessao (id): depois do /clear a sessao nova nasce com os padroes. Ate o iniciar() dela, nada e desenhado.
const carregado = atom({ plugin: 'sync-relay', key: 'carregado' } as const, false)
// Recap do /clear para a tela: o Claude Code 2.1.333+ so desenha o systemMessage do SessionStart(clear) no ctrl+o (laudo 03/12/2026).
// O nucleo grava uma copia em <estado>/_tela-p<PID>.json; a faixa a mostra acima do prompt ate a proxima mensagem da pessoa.
const recapTela = atom({ plugin: 'sync-relay', key: 'recap' } as const, null as { ts: number; tela: string; gen: number } | null)

// D of the switch rule (tokens above the session baseline, capped at 80% of the way to compaction: see pontoDeTroca).
// Precedence (tests/vectors/paths.json, adaptive_cases): SYNC_RELAY_THRESHOLD (one session) > config `threshold_tokens`
// > the point the core learned from this person's transcripts (learned.json, `adaptive`, on by default, never below 150k) > this default.
export const LIMIAR_ACIMA = 150_000
const LIMIAR_MIN = 5_000
const LIMIAR_MAX = 900_000
const limiar = atom({ plugin: 'sync-relay', key: 'limiar' } as const, LIMIAR_ACIMA)
// De onde veio o D (env, config, learned, default) e o que o learned.json diz (n sessoes, custo medido da passagem).
const origemD = atom({ plugin: 'sync-relay', key: 'origemD' } as const, null as OrigemD | null)
// "Depois" (e Cancelar) esconde a faixa ate o contexto crescer mais isto.
const DE_NOVO = 50_000
// Aviso antes da troca automatica, em segundos.
export const CONTAGEM_S = 15
// Teto de espera em escrevendo (arquivo ainda nao gravado, agente vivo): estourou, e falha.
export const TETO_ESCRITA_MS = 10 * 60_000
// A handoff counts for the "opened" toast only if written in the last 30 min (the core's validity). The band never
// delivers it: the core SessionStart hook of the new session does, in both CLIs (one owner per delivery).
const VALIDADE_MS = 30 * 60_000
// O clique so conta a passagem gravada depois dele (uma velha no mesmo caminho nao serve).
let pedidoEm = 0
// A troca em andamento nasceu do modo automatico: cancelar ou falhar adia 50k em vez de repetir a cada turno.
let automatica = false
// Handles vivos. Estado do modulo: some no hot reload (every para; after termina), a fase confere antes de agir.
let contagem: Timer | null = null
// escrevendo: sondagem e /clear ja agendados (um de cada, para nao empilhar timers).
let sondando = false
let limpando = false
// Turno da principal em andamento (turn.start) e o que corria quando a passagem foi enviada: o fim desse turno
// ANTERIOR nao e o da passagem (ela entra na fila atras dele) e nao pode declarar falha.
let rodando: string | null = null
let anterior: string | null = null
const esperas = new Set<Timer>()
// Espera por agente vivo: passou disto, a faixa mostra "Trocar mesmo assim".
const DEMORA_MS = 60_000
// Espera em curso (uma contagem de 60 s por etapa), geracao para o timer velho nao agir e "Trocar mesmo assim" ja apertado.
let esperando = false
let geracao = 0
let forcado = false
// Toast "nao achei a pasta do usuario" ja mostrado nesta sessao.
let avisouSemPasta = false
// A sessao e interativa? Do modulo, porque o $.state zera no /clear e o motor nao dispara session.start nele.
let interativoModulo = false
// Toast "passagem aberta": decidido no session.end, mostrado so na sessao nova (no session.end o /clear redesenha a tela e o apaga).
let toastAbertaPendente = false

/** FNV-1a 32 bits over the UTF-8 bytes (a lone surrogate is '?', like Python's errors="replace"), 8 lowercase hex digits. */
function fnv1a(texto: string): string {
  let h = 0x811c9dc5
  const byte = (b: number) => {
    h = Math.imul(h ^ b, 0x01000193) >>> 0
  }
  for (const ch of texto) {
    const c = ch.codePointAt(0)!
    if (c >= 0xd800 && c <= 0xdfff) byte(0x3f)
    else if (c < 0x80) byte(c)
    else if (c < 0x800) (byte(0xc0 | (c >> 6)), byte(0x80 | (c & 63)))
    else if (c < 0x10000) (byte(0xe0 | (c >> 12)), byte(0x80 | ((c >> 6) & 63)), byte(0x80 | (c & 63)))
    else (byte(0xf0 | (c >> 18)), byte(0x80 | ((c >> 12) & 63)), byte(0x80 | ((c >> 6) & 63)), byte(0x80 | (c & 63)))
  }
  return h.toString(16).padStart(8, '0')
}

/** The path as it came; on Windows lowercase and '/' -> '\\'; no trailing separator (a root keeps it). */
function normalizarCwd(cwd: string, windows: boolean): string {
  let c = windows ? cwd.toLowerCase().replaceAll('/', '\\') : cwd
  const sep = windows ? '\\' : '/'
  while (c.length > 1 && c.endsWith(sep) && !(windows && /^[a-z]:\\$/.test(c))) c = c.slice(0, -1)
  return c
}

/**
 * Handoff file name base for a directory: <readable part>-<h8>. Repeats slug() of the core script: change both
 * (locked by tests/vectors/paths.json). `windows` picks the normalization, like os.name in the core.
 */
export function slug(cwd: string, windows: boolean): string {
  const c = normalizarCwd(cwd, windows)
  const legivel = c.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(-60).replace(/^-+/, '')
  return legivel ? `${legivel}-${fnv1a(c)}` : fnv1a(c)
}

/** File name of this session: <slug(cwd)>-<id[:8]>.md, same as the core script (one file per session). */
export function nomeArquivo(cwd: string, id: string, windows: boolean): string {
  return `${slug(cwd, windows)}${id ? '-' + id.slice(0, 8) : ''}.md`
}

export function deveAvisar(
  n: number | null,
  pisoEm: number | null,
  adiadoEm: number | null,
  f: PassagemFase,
  lim: number = LIMIAR_ACIMA,
  c: number | null = null,
): boolean {
  if (f !== 'ocioso' || n === null || pisoEm === null || n < pontoDeTroca(pisoEm, lim, c)) return false
  return adiadoEm === null || n >= adiadoEm + DE_NOVO
}

type Lang = 'en' | 'pt-BR' | 'es'
type Env = Record<string, string | undefined>

// ---- switch point (same rule as the core script: tests/vectors/paths.json locks both)
const JANELA_200K = 200_000
const JANELA_AUTO = 400_000 // shortcut: the "auto" window of 1M models in Claude Code 2.1.334 comes from a remote flag (300k-1M); read it from the mod (autoCompactThreshold) when measured
const FOLGA_COMPACTACAO = 33_000 // compaction fires at window - min(maxOutput, 20000) - 13000
const JANELA_MIN = 100_000 // CLAUDE_CODE_AUTO_COMPACT_WINDOW and autoCompactWindow: the doc's minimum
const MIN_1M: Record<string, [number, number]> = { opus: [4, 7], sonnet: [5, 0], haiku: [5, 5] } // first version with the 1M window by default
const FAMILIA = /(opus|sonnet|haiku)-(\d{1,2})(?:[-.](\d{1,2}))?(?![0-9])/ // a date suffix is not a minor

/** 1M window by default: `[1m]` suffix, Fable, Sonnet >= 5, Haiku >= 5.5, Opus >= 4.7. Unknown id: false (200K, conservative). */
export function janela1m(modelo: string | undefined): boolean {
  const m = (modelo ?? '').toLowerCase()
  if (m.includes('[1m]') || m.includes('fable')) return true
  const r = FAMILIA.exec(m)
  if (r === null) return false
  const [maior, menor] = MIN_1M[r[1]!]!
  const v = [Number(r[2]), Number(r[3] ?? 0)] as [number, number]
  return v[0] > maior || (v[0] === maior && v[1] >= menor)
}

/** Integer within the limits, or null. A string counts only when `texto` (env vars); never a boolean. */
function inteiro(v: unknown, min: number, max = Infinity, texto = true): number | null {
  const n = typeof v === 'string' ? (texto && /^\s*[0-9]{1,12}\s*$/.test(v) ? Number(v.trim()) : null) : typeof v === 'number' && Number.isFinite(v) ? Math.trunc(v) : null
  return n !== null && n >= min && n <= max ? n : null
}

/** Model id as /autocompact keys it: lower case, no [1m] suffix, no date suffix. */
const chaveModelo = (m: unknown): string | null => (typeof m === 'string' ? m.toLowerCase().replace('[1m]', '').replace(/-\d{8}$/, '') : null)

/** Window saved in settings.json: modelSettings.<model>.autoCompactWindow (number >= 100000, or "auto" = the model default), else the top-level autoCompactWindow; null when nothing usable. */
function janelaSettings(modelo: string | undefined, settings: unknown): number | 'auto' | null {
  if (settings === null || typeof settings !== 'object') return null
  const s = settings as Record<string, unknown>
  const chave = chaveModelo(modelo)
  const porModelo = s.modelSettings
  if (chave && porModelo !== null && typeof porModelo === 'object') {
    // the canonical key (no date suffix) wins over a dated one, whatever the order: like Claude Code (`if (h === e) { g = v; break }`)
    for (const [k, v] of Object.entries(porModelo).sort(([x], [y]) => Number(y === chave) - Number(x === chave))) {
      const a = v !== null && typeof v === 'object' && chaveModelo(k) === chave ? (v as Record<string, unknown>).autoCompactWindow : undefined
      if (a === 'auto') return 'auto'
      const n = inteiro(a, JANELA_MIN, Infinity, false)
      if (n !== null) return n
    }
  }
  return inteiro(s.autoCompactWindow, JANELA_MIN, Infinity, false)
}

/**
 * Claude Code's auto-compaction point C and where it came from (origem: env, settings, model; '+pct' when
 * CLAUDE_AUTOCOMPACT_PCT_OVERRIDE, 1 to 100, lowered it). C = window - 33000. Window: env CLAUDE_CODE_AUTO_COMPACT_WINDOW, else settings
 * modelSettings.<model>.autoCompactWindow ("auto" = the model default), else settings `autoCompactWindow`, else the model default:
 * 400000 on a 1M model (what /autocompact "auto" means; nothing saved is the same), 200000 otherwise (CLAUDE_CODE_DISABLE_1M_CONTEXT=1
 * forces 200K). With the pct override: C = min((window - 20000) x pct / 100, window - 33000). The window the API
 * reports (janelaApi) upgrades only a model id the table does not know (an alias such as "opus").
 */
export function compactacao(modelo: string | undefined, env: Env, settings: unknown, janelaApi?: number): { c: number; origem: string } {
  let w: number | 'auto' | null = inteiro(env.CLAUDE_CODE_AUTO_COMPACT_WINDOW, JANELA_MIN)
  let origem = 'env'
  if (w === null) {
    w = janelaSettings(modelo, settings)
    origem = 'settings'
  }
  if (w === null || w === 'auto') {
    const m = (modelo ?? '').toLowerCase()
    const conhecido = FAMILIA.test(m) || m.includes('fable') || m.includes('[1m]')
    const grande = env.CLAUDE_CODE_DISABLE_1M_CONTEXT !== '1' && (janela1m(modelo) || (!conhecido && (janelaApi ?? 0) >= 1_000_000))
    w = grande ? JANELA_AUTO : JANELA_200K
    origem = 'model'
  }
  const c = w - FOLGA_COMPACTACAO
  const pct = inteiro(env.CLAUDE_AUTOCOMPACT_PCT_OVERRIDE, 1, 100)
  return pct === null ? { c, origem } : { c: Math.min(Math.floor(((w - 20_000) * pct) / 100), c), origem: origem + '+pct' }
}

/** Context (tokens) where the switch is due: floor + min(D, 0.8 x (C - floor)); without a usable C: floor + D. */
export function pontoDeTroca(piso: number, d: number, c: number | null): number {
  return c === null || c - piso <= 0 ? piso + d : piso + Math.min(d, Math.floor(((c - piso) * 8) / 10))
}

/** Default handoff folder (contract: tests/vectors/paths.json). null when there is no base to build it from. */
export function defaultHandoffDir(windows: boolean, env: Env, home: string | null): string | null {
  if (windows) {
    const base = env.LOCALAPPDATA || (home ? `${home}\\AppData\\Local` : '')
    return base ? `${base}\\sync_relay\\handoffs` : null
  }
  const base = env.XDG_STATE_HOME || (home ? `${home}/.local/state` : '')
  return base ? `${base}/sync_relay/handoffs` : null
}

/** Where the core keeps what it learned: the folder that holds the handoffs folder, then learned.json (tests/vectors/paths.json). */
export function arquivoAprendido(windows: boolean, env: Env, home: string | null): string | null {
  const pasta = defaultHandoffDir(windows, env, home)
  return pasta === null ? null : pasta.replace(/[\\/]handoffs$/, windows ? '\\learned.json' : '/learned.json')
}

/** The core's screen copy of the /clear recap (gravar_tela in the core): beside learned.json, `_tela-<key>.json`. */
export function arquivoTela(windows: boolean, env: Env, home: string | null, chave: string): string | null {
  return arquivoAprendido(windows, env, home)?.replace(/learned\.json$/, `_tela-${chave}.json`) ?? null
}

/**
 * The core's timestamp, session_id and sanitized recap lines, or null: not JSON, another version or no text field. `sid` is the session the
 * copy belongs to (null when the core wrote none): the caller shows it only in that session. Control characters other than the line break are dropped.
 */
export function copiaDoRecap(bruto: string): { ts: number; sid: string | null; tela: string } | null {
  try {
    const e = JSON.parse(bruto) as { v?: unknown; ts?: unknown; sid?: unknown; tela?: unknown } | null
    if (e?.v !== 1 || typeof e.ts !== 'number' || !Number.isFinite(e.ts) || typeof e.tela !== 'string') return null
    const tela = e.tela.replace(/[\u0000-\u0009\u000b-\u001f\u007f-\u009f]/g, '').slice(0, 4000).split('\n').slice(0, 12).join('\n').trim()
    return { ts: e.ts, sid: typeof e.sid === 'string' && e.sid !== '' ? e.sid : null, tela } // empty: that /clear had nothing to show
  } catch {
    return null
  }
}

/** The language the core resolved at the last SessionStart (gravar_lang in the core): beside learned.json, `_lang.json`. */
export function arquivoLang(windows: boolean, env: Env, home: string | null): string | null {
  return arquivoAprendido(windows, env, home)?.replace(/learned\.json$/, '_lang.json') ?? null
}

export type Aprendido = { d: number; n: number; fonte?: string; xpost?: number; nx?: number; xr?: number }
export type OrigemD = { origem: 'env' | 'config' | 'learned' | 'default'; adaptive: boolean; aprendido: Aprendido | null }
const D_MAX = 10_000_000 // integrity of learned.json only: the raw estimate retains its full range
const MIN_SESSOES = 8
const VERSAO_APRENDIDO = 2

/** The learned.json entry of this CLI if the file is valid (same rule as the core: tests/vectors/paths.json), else null. */
export function limiarAprendido(txt: string, cli = 'claude'): Aprendido | null {
  try {
    const j = JSON.parse(txt.replace(/^\uFEFF/, ''))
    const e = j !== null && typeof j === 'object' && !Array.isArray(j) && j.v === VERSAO_APRENDIDO ? j[cli] : null
    if (e === null || typeof e !== 'object' || Array.isArray(e)) return null
    if (!Number.isInteger(e.d) || e.d < 1 || e.d > D_MAX || !Number.isInteger(e.n) || e.n < MIN_SESSOES) return null
    const num = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? v : undefined)
    return { d: e.d, n: e.n, fonte: typeof e.fonte === 'string' ? e.fonte : undefined, xpost: num(e.xpost), nx: num(e.nx), xr: num(e.xr) }
  } catch {
    return null
  }
}

const APRENDIDO_VELHO_MS = 86_400_000 // shortcut: one day, a fixed age; make it the 'em' of the last history change when a re-read per turn is cheap

/** True when learned.json cannot serve the switch point: missing or broken, not version 2, no `em` (when the core wrote it, in seconds) or older than a day. */
export function aprendidoPrecisaRefazer(txt: string | null, agoraMs: number): boolean {
  if (txt === null) return true
  try {
    const j = JSON.parse(txt.replace(/^\uFEFF/, ''))
    return j === null || typeof j !== 'object' || j.v !== VERSAO_APRENDIDO || typeof j.em !== 'number' || !Number.isFinite(j.em) || agoraMs - j.em * 1000 > APRENDIDO_VELHO_MS
  } catch {
    return true
  }
}

/** D and where it came from: env (band, one session) > threshold_tokens written > learned entry (adaptive on, at least 150000) > 150000. */
export function escolherLimiar(envBand: number | null | undefined, escrito: number | undefined, aprendido: Aprendido | null, adaptive: boolean): { d: number; origem: OrigemD['origem'] } {
  if (envBand) return { d: envBand, origem: 'env' }
  if (escrito) return { d: escrito, origem: 'config' }
  if (adaptive && aprendido) return { d: Math.max(aprendido.d, LIMIAR_ACIMA), origem: 'learned' }
  return { d: LIMIAR_ACIMA, origem: 'default' }
}

/** Config file: SYNC_RELAY_CONFIG, else $XDG_CONFIG_HOME, else %APPDATA% (Windows), else ~/.config. */
export function configFile(windows: boolean, env: Env, home: string | null, pasta: 'sync_relay' | 'synclabs-relay' = 'sync_relay'): string | null {
  if (env.SYNC_RELAY_CONFIG) return env.SYNC_RELAY_CONFIG
  const sep = windows ? '\\' : '/'
  const base = env.XDG_CONFIG_HOME || (windows ? env.APPDATA : undefined) || (home ? `${home}${sep}.config` : '')
  return base ? `${base}${sep}${pasta}${sep}config.json` : null
}

/** Same parse as the core script: pt, pt-br, pt_BR, pt-* -> pt-BR; es, es-* -> es; en, en-*, en_* -> en (any case); else undefined. */
function langConhecido(v: string | undefined): Lang | undefined {
  const m = /^(pt|en|es)(?:[-_].*)?$/is.exec(v ?? '')
  return m ? ({ pt: 'pt-BR', es: 'es', en: 'en' } as const)[m[1]!.toLowerCase() as 'pt' | 'es' | 'en'] : undefined
}

/** Free language name (Claude Code's `language`, a system locale): the codes above, or a name with port / span|espa / engl in it. Same as the core. */
function langLivre(v: unknown): Lang | undefined {
  if (typeof v !== 'string') return undefined
  const s = v.trim().toLowerCase()
  const codigo = langConhecido(s)
  if (codigo) return codigo
  for (const [palavra, l] of [['port', 'pt-BR'], ['span', 'es'], ['espa', 'es'], ['engl', 'en']] as const) if (s.includes(palavra)) return l
  return undefined
}

/**
 * Language: SYNC_RELAY_LANG if it names one we know, then config `lang`, then Claude Code's `language` (raw string from
 * settings.json, see lerIdiomaClaude), then the system locale; anything unknown falls to the next step, the last is en.
 */
export function resolveLang(envLang: string | undefined, cfgLang: string | undefined, locale: string, claude?: string, core?: string): Lang {
  // `core`: what the core hook resolved (it reads the system locale; the runtime's Intl locale said "en" on a pt-BR Windows, proof 03/12/2026)
  return langConhecido(envLang) ?? langConhecido(cfgLang) ?? langLivre(claude) ?? langConhecido(core) ?? langLivre(locale) ?? 'en'
}

type Config = { lang?: string; threshold?: number; dir?: string; mode?: string; button?: boolean; auto?: boolean; adaptive?: boolean }
const MODOS = ['enforce', 'remind', 'off']

/**
 * handoff_dir, same rule as the core script (tests/vectors/paths.json): '~' at the start expands to home; Windows needs
 * a drive (C:\ or C:/) or UNC (\\srv\share), POSIX a '/'; no '..' segment (Windows strips trailing dots and spaces, so
 * '.. ' and '...' count). undefined = use the default folder.
 */
function pastaConfigurada(valor: string, windows: boolean, home: string | null): string | undefined {
  let d = valor
  if (d === '~' || d.startsWith('~/') || d.startsWith('~\\')) {
    if (!home) return undefined
    d = home + d.slice(1)
  }
  const ok = windows ? /^([A-Za-z]:[\\/]|\\\\[^\\/]+\\[^\\/])/.test(d) : d.startsWith('/')
  return ok && !/(^|[\\/])\.\.[. ]*([\\/]|$)/.test(d) ? d : undefined
}

/** Reads the config file (BOM stripped). Missing or invalid file or key: that key is ignored, never an error. */
export function parseConfig(txt: string, windows = false, home: string | null = null): Config {
  try {
    const o = JSON.parse(txt.replace(/^﻿/, ''))
    if (o === null || typeof o !== 'object' || Array.isArray(o)) return {}
    const c: Config = {}
    if (typeof o.lang === 'string') c.lang = o.lang
    if (typeof o.mode === 'string' && MODOS.includes(o.mode)) c.mode = o.mode
    if (typeof o.button === 'boolean') c.button = o.button
    if (typeof o.auto === 'boolean') c.auto = o.auto
    if (typeof o.adaptive === 'boolean') c.adaptive = o.adaptive
    // any positive whole number, like the core (the 5k-900k range is only for the env var; the cap before compaction still applies)
    if (Number.isInteger(o.threshold_tokens) && o.threshold_tokens > 0) c.threshold = o.threshold_tokens
    // an absolute path only: a relative one would write into whatever the cwd is (rule in pastaConfigurada)
    const dir = typeof o.handoff_dir === 'string' ? pastaConfigurada(o.handoff_dir, windows, home) : undefined
    if (dir) c.dir = dir
    return c
  } catch {
    return {}
  }
}

type Ambiente = { windows: boolean; env: Env; home: string | null; config: Config }

/**
 * Where things live, from env, session info and the config file. The real engine gives no configRoot, so when HOME or
 * USERPROFILE are missing the home comes from the transcript path (<home>/.claude/projects/...) or CLAUDE_PLUGIN_DATA.
 * shortcut: the config file is read on every call (a few hundred bytes); cache it if it ever shows in a profile.
 */
async function ambiente($: Engine): Promise<Ambiente> {
  const info = await $.session.info()
  const windows = info.platform === 'windows'
  // $.env.get needs a literal name at each call site (the engine lists the variables a module reads).
  const g = (v: string | undefined | Promise<string | undefined>): Promise<string | undefined> => Promise.resolve(v).then(x => x || undefined, () => undefined)
  const [LOCALAPPDATA, APPDATA, XDG_STATE_HOME, XDG_CONFIG_HOME, HOME, USERPROFILE, NOVO_CONFIG, NOVO_LANG, NOVO_MODE, CLAUDE_CONFIG_DIR, CLAUDE_CODE_AUTO_COMPACT_WINDOW, CLAUDE_CODE_DISABLE_1M_CONTEXT, CLAUDE_AUTOCOMPACT_PCT_OVERRIDE, VELHO_CONFIG, VELHO_LANG, VELHO_MODE] = await Promise.all([
    g($.env.get('LOCALAPPDATA')),
    g($.env.get('APPDATA')),
    g($.env.get('XDG_STATE_HOME')),
    g($.env.get('XDG_CONFIG_HOME')),
    g($.env.get('HOME')),
    g($.env.get('USERPROFILE')),
    g($.env.get('SYNC_RELAY_CONFIG')),
    g($.env.get('SYNC_RELAY_LANG')),
    g($.env.get('SYNC_RELAY_MODE')),
    g($.env.get('CLAUDE_CONFIG_DIR')),
    g($.env.get('CLAUDE_CODE_AUTO_COMPACT_WINDOW')),
    g($.env.get('CLAUDE_CODE_DISABLE_1M_CONTEXT')),
    g($.env.get('CLAUDE_AUTOCOMPACT_PCT_OVERRIDE')),
    g($.env.get('SYNCLABS_RELAY_CONFIG')),
    g($.env.get('SYNCLABS_RELAY_LANG')),
    g($.env.get('SYNCLABS_RELAY_MODE')),
  ])
  // the old name stands in only when the new one is not set (same rule as the core script)
  const SYNC_RELAY_CONFIG = NOVO_CONFIG ?? VELHO_CONFIG
  const SYNC_RELAY_LANG = NOVO_LANG ?? VELHO_LANG
  const SYNC_RELAY_MODE = NOVO_MODE ?? VELHO_MODE
  const env: Env = {
    LOCALAPPDATA, APPDATA, XDG_STATE_HOME, XDG_CONFIG_HOME, HOME, USERPROFILE, SYNC_RELAY_CONFIG, SYNC_RELAY_LANG,
    SYNC_RELAY_MODE, CLAUDE_CONFIG_DIR, CLAUDE_CODE_AUTO_COMPACT_WINDOW, CLAUDE_CODE_DISABLE_1M_CONTEXT, CLAUDE_AUTOCOMPACT_PCT_OVERRIDE,
  }
  const dados = await $.process.hookEnv().then(e => e.CLAUDE_PLUGIN_DATA, () => undefined)
  const from = (p: string | undefined, re: RegExp): string | null => re.exec(p ?? '')?.[1] ?? null
  const fromPath =
    from(info.transcriptPath, /^(.+?)[\\/]\.claude[\\/]projects[\\/]/i) ??
    from(dados, /^(.+?)[\\/]\.claude[\\/]plugins[\\/]/i) ??
    from(info.configRoot, /^(.+?)[\\/]\.claude[\\/]?$/i)
  const home = (windows ? env.USERPROFILE : env.HOME) || fromPath
  const homeConfig = windows && home !== null ? home.replaceAll('/', '\\') : home
  const arq = configFile(windows, env, homeConfig)
  let config: Config = {}
  if (arq !== null) {
    try {
      const texto = await $.fs.read(arq).catch(async erro => {
        const antigo = SYNC_RELAY_CONFIG ? null : configFile(windows, env, homeConfig, 'synclabs-relay')
        if (antigo === null) throw erro
        // stat sees the config entry even when its symlink target is missing.
        const ausente = await $.fs.stat(arq).then(stat => stat == null, falha => String(falha).endsWith(' failed: ENOENT'))
        if (!ausente) throw erro
        return $.fs.read(antigo)
      })
      config = parseConfig(String(texto), windows, homeConfig)
    } catch {
      // no config file: defaults
    }
  }
  return { windows, env, home, config }
}

/** The language code in the core's `_lang.json`, or undefined (no file, not JSON). */
async function lerIdiomaDoNucleo($: Engine, amb: Ambiente | null): Promise<string | undefined> {
  const arq = amb ? arquivoLang(amb.windows, amb.env, amb.home === null ? null : amb.windows ? amb.home.replaceAll('/', '\\') : amb.home) : null
  if (arq === null) return undefined
  try {
    const v = (JSON.parse(String(await $.fs.read(arq))) as { lang?: unknown } | null)?.lang
    return typeof v === 'string' ? v : undefined
  } catch {
    return undefined
  }
}

/**
 * Raw `language` of Claude Code (same rule as the core): the project's .claude/settings.local.json, then .claude/settings.json
 * in the cwd, then the user's settings.json (CLAUDE_CONFIG_DIR or ~/.claude); the first file that sets it wins. Unreadable: skipped.
 */
async function lerIdiomaClaude($: Engine, amb: Ambiente | null): Promise<string | undefined> {
  if (!amb) return undefined
  const sep = amb.windows ? '\\' : '/'
  const cwd = await Promise.resolve().then(() => $.session.cwd()).catch(() => undefined)
  const usuario = amb.env.CLAUDE_CONFIG_DIR || (amb.home === null ? null : `${amb.home}${sep}.claude`)
  const caminhos = [
    ...(cwd ? [`${cwd}${sep}.claude${sep}settings.local.json`, `${cwd}${sep}.claude${sep}settings.json`] : []),
    ...(usuario ? [`${usuario}${sep}settings.json`] : []),
  ]
  for (const c of caminhos) {
    try {
      const v = (JSON.parse(String(await $.fs.read(c)).replace(/^﻿/, '')) as { language?: unknown } | null)?.language
      if (typeof v === 'string' && v.trim()) return v
    } catch {
      // no file, or not JSON: next one
    }
  }
  return undefined
}

/**
 * Handoff folder: config `handoff_dir`, else the default (see defaultHandoffDir). null: no home, so no right place
 * (never a relative path or a root).
 */
async function pastaPassagens($: Engine): Promise<string | null> {
  const { windows, env, home, config } = await ambiente($)
  const dir = config.dir ?? defaultHandoffDir(windows, env, home === null ? null : windows ? home.replaceAll('/', '\\') : home)
  return dir === null ? null : dir.replaceAll('\\', '/')
}

/**
 * C of this session: model from $.session.model() (the main loop's model, as /model shows it; the API gives no other id), the
 * window from usage as a hint for an alias, env and settings.json of CLAUDE_CONFIG_DIR (or ~/.claude). Anything unreadable is ignored.
 */
async function lerCompactacao($: Engine, janela: number | undefined): Promise<{ c: number; origem: string }> {
  const amb = await ambiente($).catch((): Ambiente | null => null)
  const modelo = await Promise.resolve()
    .then(() => $.session.model())
    .catch(() => undefined)
  let settings: unknown = null
  if (amb) {
    const sep = amb.windows ? '\\' : '/'
    const dir = amb.env.CLAUDE_CONFIG_DIR || (amb.home === null ? null : `${amb.home}${sep}.claude`)
    if (dir) {
      try {
        settings = JSON.parse(String(await $.fs.read(`${dir}${sep}settings.json`)).replace(/^\uFEFF/, ''))
      } catch {
        // no settings file, or not JSON: the model decides
      }
    }
  }
  return compactacao(modelo || undefined, amb?.env ?? {}, settings, janela)
}


// User-visible text. pt-BR is the original wording; a missing key falls back to en.
export const MSG = {
  en: {
    ready: 'Handoff saved. Type /clear to open the new session with it.',
    postponed: 'Switch postponed: you sent a message',
    submitFail: "Couldn't request the handoff; try again",
    notWritten: 'The handoff was not written; the session continues. Click again or type /relay.',
    noFolder: 'handoff: could not find the user folder',
    clearRefused: 'handoff: /clear refused ({0}); handoff at {1}',
    canceledAutoOff: 'Switch canceled and auto turned off. To turn it back on: /relay auto{0}',
    autoOn: 'Automatic switch on',
    autoOff: 'Automatic switch off',
    buttonShown: 'Button visible.',
    buttonHidden: 'Button hidden. To show it again: /relay button.',
    thisSession: ' (this session only (SYNC_RELAY_*))',
    canceledKeep: 'Switch canceled; the handoff stays at {0}',
    opened: 'Handoff saved; new session opened.',
    statusLine: 'auto {0} · {1}',
    statusProgress: '{0}k of {1}k',
    switching: 'switching…',
    measuring: 'measuring',
    cmdDescription: 'Writes this session\'s handoff and opens a new one with it. "/relay auto" turns the automatic switch on or off; "/relay status" shows the state; "/relay learn" learns the switch point from your history; "/relay button" hides or shows the button; "/relay off", "/relay remind" and "/relay on" set the lock for this session only.',
    usage: 'Usage: /relay (switch now), /relay auto (turn the automatic switch on or off), /relay status (show the state), /relay learn (learn the switch point from your history), /relay button (hide or show the button) or /relay off | remind | on (the lock, this session only).',
    status: 'Lock: {0} · auto: {1} · context: {2} · {3} · handoffs: {4} · button: {5}',
    modeOff: 'lock OFF for this session (no reminder either). /relay on brings it back.',
    modeRemind: 'reminder only for this session (nothing is blocked). /relay on brings the lock back.',
    modeOn: 'lock ON for this session.',
    modeFailed: 'could not save the mode for this session; nothing changed.',
    originSession: 'this session',
    originEnv: 'SYNC_RELAY_MODE',
    originConfig: 'config file',
    originDefault: 'default',
    aliasOld: '{0} still works, but goes away in 0.4.0. Use the SYNC_RELAY_* name instead.',
    buttonVisible: 'visible',
    buttonHiddenWord: 'hidden',
    statusSwitch: 'switch at {0}k = floor {1}k + {2}k ({5}compaction at {3}k: {4})',
    statusSwitchCapped: 'switch at {0}k = floor {1}k + {2}k ({5}80% of the way to compaction at {3}k: {4})',
    statusMeasuring: 'switch point: measuring (after the first reply)',
    origLearned: 'learned from {0} sessions',
    learnedFloor: 'learned {0}k; minimum D {1}k; override: threshold_tokens',
    origLate: 'learned from {0} sessions: switching never paid off in your history, so only the guard before compaction applies',
    origLearning: '150k default, still learning: no growth level has 8 sessions yet',
    origFixed: '150k fixed: "adaptive" is false',
    origConfig: 'threshold_tokens in the config',
    thresholdWins: 'threshold_tokens in the config ({0}k) sets the switch point, so the learned one does not apply: delete it from the config to use the learned value.',
    origBandEnv: 'SYNC_RELAY_THRESHOLD',
    learnedInfo: 'handoff cost: median excess fresh-input cost of +{0} base-price input token equivalents in the first five responses after opening, over {1} continuations (+{2} reads per continuation)',
    learnedInfoZero: 'handoff cost: no positive median excess fresh-input cost measured over {0} continuations (+{1} reads per continuation)',
    learnedInfoNone: 'handoff cost: no continuation with enough responses to measure; no extra cost counted',
    learnStarted: 'Reading your history: the result arrives as a message. /relay status shows the number.',
    statusTokens: '{0}k tokens',
    on: 'on',
    off: 'off',
    origEnv: 'CLAUDE_CODE_AUTO_COMPACT_WINDOW',
    origSettings: 'autoCompactWindow in settings.json',
    origModel: 'model default',
    origPct: ', lowered by CLAUDE_AUTOCOMPACT_PCT_OVERRIDE',
    alreadySaved: 'The handoff is already saved at {0}. Type /clear to open the new session with it.',
    alreadyWriting: 'Already writing the handoff.',
    alreadyWaiting: 'Already waiting for the agents to finish before writing the handoff.',
    started: 'Writing the handoff; the new session opens by itself when it is ready.',
    agentOne: 'agent',
    agentMany: 'agents',
    waitingFor: 'Waiting for {0} {1}…',
    forceSwitch: 'Switch anyway',
    cancel: 'Cancel',
    writing: 'Writing the handoff to open the new session...',
    counting: 'Automatic switch in {0} s · Cancel to stop',
    now: 'Now',
    waitingToWrite: 'Waiting for {0} {1} to write the handoff...',
    agentOneFinish: 'agent to finish',
    agentManyFinish: 'agents to finish',
    intro: 'The main session only delegates to subagents.',
    introHow: '/relay: switch session now, carrying what matters',
    introAuto: '/relay auto: switch on its own when context gets heavy',
    introStatus: '/relay status: shows where you are',
    gotIt: 'Got it',
    turnAutoOff: 'Turn auto off',
    turnAutoOn: 'Turn auto on',
    autoButtonOn: 'sync_relay auto: on',
    autoButtonOff: 'sync_relay auto: off',
    banner: 'Context at {0}k tokens (+{1}k above the start of the session): past the switch point.',
    switchSession: 'Switch session',
    later: 'Later',
  },
  'pt-BR': {
    ready: 'Passagem gravada. Digite /clear para abrir a sessão nova já com ela.',
    postponed: 'Troca adiada: você mandou uma mensagem',
    submitFail: 'Não consegui pedir a passagem; tente de novo',
    notWritten: 'A passagem não foi gravada; a sessão continua. Clique de novo ou digite /relay.',
    noFolder: 'passagem: não achei a pasta do usuário',
    clearRefused: 'passagem: /clear recusado ({0}); passagem em {1}',
    canceledAutoOff: 'Troca cancelada e automático desligado. Para religar: /relay auto{0}',
    autoOn: 'Troca automática ligada',
    autoOff: 'Troca automática desligada',
    buttonShown: 'Botão visível.',
    buttonHidden: 'Botão oculto. Para mostrar de novo: /relay button.',
    thisSession: ' (só nesta sessão (SYNC_RELAY_*))',
    canceledKeep: 'Troca cancelada; a passagem continua em {0}',
    opened: 'Passagem gravada; sessão nova aberta.',
    statusLine: 'auto {0} · {1}',
    statusProgress: '{0}k de {1}k',
    switching: 'trocando…',
    measuring: 'medindo',
    cmdDescription: 'Grava a passagem desta sessão e abre uma nova já com ela. "/relay auto" liga ou desliga a troca automática; "/relay status" mostra o estado; "/relay learn" aprende o ponto de troca do seu histórico; "/relay button" esconde ou mostra o botão; "/relay off", "/relay remind" e "/relay on" ajustam a trava só nesta sessão.',
    usage: 'Uso: /relay (troca agora), /relay auto (liga ou desliga a troca automática), /relay status (mostra o estado), /relay learn (aprende o ponto de troca do seu histórico), /relay button (esconde ou mostra o botão) ou /relay off | remind | on (a trava, só nesta sessão).',
    status: 'Trava: {0} · auto: {1} · contexto: {2} · {3} · passagens: {4} · botão: {5}',
    modeOff: 'trava DESLIGADA nesta sessão (sem lembrete também). /relay on religa.',
    modeRemind: 'só o lembrete nesta sessão (nada é bloqueado). /relay on traz a trava de volta.',
    modeOn: 'trava LIGADA nesta sessão.',
    modeFailed: 'não deu para gravar o modo desta sessão; nada mudou.',
    originSession: 'nesta sessão',
    originEnv: 'SYNC_RELAY_MODE',
    originConfig: 'arquivo de configuração',
    originDefault: 'padrão',
    aliasOld: '{0} ainda vale, mas sai na 0.4.0. Use o nome SYNC_RELAY_*.',
    buttonVisible: 'visível',
    buttonHiddenWord: 'oculto',
    statusSwitch: 'troca em {0}k = piso {1}k + {2}k ({5}compactação em {3}k: {4})',
    statusSwitchCapped: 'troca em {0}k = piso {1}k + {2}k ({5}80% do caminho até a compactação em {3}k: {4})',
    statusMeasuring: 'ponto de troca: medindo (depois da primeira resposta)',
    origLearned: 'aprendido de {0} sessões',
    learnedFloor: 'aprendido {0}k; D mínimo {1}k; ajuste: threshold_tokens',
    origLate: 'aprendido de {0} sessões: trocar nunca compensou no seu histórico, então vale só o limite antes da compactação',
    origLearning: 'padrão de 150k, ainda aprendendo: nenhum nível de crescimento tem 8 sessões',
    origFixed: 'fixo em 150k: "adaptive" é false',
    origConfig: 'threshold_tokens do config',
    thresholdWins: 'threshold_tokens no config ({0}k) define o ponto de troca, então o aprendido não vale: apague-o do config para usar o aprendido.',
    origBandEnv: 'SYNC_RELAY_THRESHOLD',
    learnedInfo: 'custo da passagem: mediana de +{0} tokens equivalentes ao preço-base de entrada no custo extra de entrada nova nas cinco primeiras respostas após a abertura, em {1} continuações (+{2} leituras por continuação)',
    learnedInfoZero: 'custo da passagem: nenhuma mediana positiva de custo extra de entrada nova medida em {0} continuações (+{1} leituras por continuação)',
    learnedInfoNone: 'custo da passagem: nenhuma continuação com respostas suficientes para medir; nenhum custo extra entra na conta',
    learnStarted: 'Lendo seu histórico: o resultado chega como mensagem. /relay status mostra o número.',
    statusTokens: '{0}k tokens',
    on: 'ligado',
    off: 'desligado',
    origEnv: 'CLAUDE_CODE_AUTO_COMPACT_WINDOW',
    origSettings: 'autoCompactWindow no settings.json',
    origModel: 'padrão do modelo',
    origPct: ', reduzido por CLAUDE_AUTOCOMPACT_PCT_OVERRIDE',
    alreadySaved: 'A passagem já está gravada em {0}. Digite /clear para abrir a sessão nova com ela.',
    alreadyWriting: 'Já estou gravando a passagem.',
    alreadyWaiting: 'Já estou aguardando os agentes terminarem para gravar a passagem.',
    started: 'Gravando a passagem; a sessão nova abre sozinha quando ela estiver pronta.',
    agentOne: 'agente',
    agentMany: 'agentes',
    waitingFor: 'Aguardando {0} {1}…',
    forceSwitch: 'Trocar mesmo assim',
    cancel: 'Cancelar',
    writing: 'Gravando a passagem para abrir a sessão nova...',
    counting: 'Troca automática em {0} s · Cancelar para parar',
    now: 'Agora',
    waitingToWrite: 'Aguardando {0} {1} para gravar a passagem...',
    agentOneFinish: 'agente terminar',
    agentManyFinish: 'agentes terminarem',
    intro: 'A sessão principal só delega para subagentes.',
    introHow: '/relay: troca de sessão agora, levando o que importa',
    introAuto: '/relay auto: troca sozinha quando o contexto pesar',
    introStatus: '/relay status: mostra onde você está',
    gotIt: 'Entendi',
    turnAutoOff: 'Desligar automático',
    turnAutoOn: 'Ligar automático',
    autoButtonOn: 'sync_relay auto: ligado',
    autoButtonOff: 'sync_relay auto: desligado',
    banner: 'Contexto em {0}k tokens (+{1}k acima do início da sessão): passou do ponto de troca.',
    switchSession: 'Trocar de sessão',
    later: 'Depois',
  },
  es: {
    ready: 'Relevo guardado. Escribe /clear para abrir la sesión nueva con él.',
    postponed: 'Cambio aplazado: enviaste un mensaje',
    submitFail: 'No pude pedir el relevo; inténtalo de nuevo',
    notWritten: 'El relevo no se guardó; la sesión continúa. Haz clic de nuevo o escribe /relay.',
    noFolder: 'relevo: no encontré la carpeta del usuario',
    clearRefused: 'relevo: /clear rechazado ({0}); relevo en {1}',
    canceledAutoOff: 'Cambio cancelado y automático desactivado. Para reactivarlo: /relay auto{0}',
    autoOn: 'Cambio automático activado',
    autoOff: 'Cambio automático desactivado',
    buttonShown: 'Botón visible.',
    buttonHidden: 'Botón oculto. Para mostrarlo de nuevo: /relay button.',
    thisSession: ' (solo en esta sesión (SYNC_RELAY_*))',
    canceledKeep: 'Cambio cancelado; el relevo sigue en {0}',
    opened: 'Relevo guardado; sesión nueva abierta.',
    statusLine: 'auto {0} · {1}',
    statusProgress: '{0}k de {1}k',
    switching: 'cambiando…',
    measuring: 'midiendo',
    cmdDescription: 'Guarda el relevo de esta sesión y abre una nueva con él. "/relay auto" activa o desactiva el cambio automático; "/relay status" muestra el estado; "/relay learn" aprende el punto de cambio de tu historial; "/relay button" oculta o muestra el botón; "/relay off", "/relay remind" y "/relay on" ajustan el bloqueo solo en esta sesión.',
    usage: 'Uso: /relay (cambiar ahora), /relay auto (activa o desactiva el cambio automático), /relay status (muestra el estado), /relay learn (aprende el punto de cambio de tu historial), /relay button (oculta o muestra el botón) o /relay off | remind | on (el bloqueo, solo en esta sesión).',
    status: 'Bloqueo: {0} · auto: {1} · contexto: {2} · {3} · relevos: {4} · botón: {5}',
    modeOff: 'bloqueo DESACTIVADO en esta sesión (sin recordatorio tampoco). /relay on lo reactiva.',
    modeRemind: 'solo el recordatorio en esta sesión (no se bloquea nada). /relay on devuelve el bloqueo.',
    modeOn: 'bloqueo ACTIVADO en esta sesión.',
    modeFailed: 'no se pudo guardar el modo de esta sesión; nada cambió.',
    originSession: 'esta sesión',
    originEnv: 'SYNC_RELAY_MODE',
    originConfig: 'archivo de configuración',
    originDefault: 'por defecto',
    aliasOld: '{0} aún vale, pero se va en la 0.4.0. Usa el nombre SYNC_RELAY_*.',
    buttonVisible: 'visible',
    buttonHiddenWord: 'oculto',
    statusSwitch: 'cambio en {0}k = base {1}k + {2}k ({5}compactación en {3}k: {4})',
    statusSwitchCapped: 'cambio en {0}k = base {1}k + {2}k ({5}80% del camino hasta la compactación en {3}k: {4})',
    statusMeasuring: 'punto de cambio: midiendo (después de la primera respuesta)',
    origLearned: 'aprendido de {0} sesiones',
    learnedFloor: 'aprendido {0}k; D mínimo {1}k; ajuste: threshold_tokens',
    origLate: 'aprendido de {0} sesiones: cambiar nunca valió la pena en tu historial, así que solo vale el límite antes de la compactación',
    origLearning: 'predeterminado de 150k, aún aprendiendo: ningún nivel de crecimiento tiene 8 sesiones',
    origFixed: 'fijo en 150k: "adaptive" es false',
    origConfig: 'threshold_tokens de la configuración',
    thresholdWins: 'threshold_tokens en la configuración ({0}k) define el punto de cambio, así que el aprendido no vale: bórralo de la configuración para usar el aprendido.',
    origBandEnv: 'SYNC_RELAY_THRESHOLD',
    learnedInfo: 'costo del relevo: mediana de +{0} tokens equivalentes al precio base de entrada en el costo extra de entrada nueva en las cinco primeras respuestas tras la apertura, en {1} continuaciones (+{2} lecturas por continuación)',
    learnedInfoZero: 'costo del relevo: ninguna mediana positiva de costo extra de entrada nueva medida en {0} continuaciones (+{1} lecturas por continuación)',
    learnedInfoNone: 'costo del relevo: ninguna continuación con suficientes respuestas para medir; no se cuenta ningún costo extra',
    learnStarted: 'Leyendo tu historial: el resultado llega como mensaje. /relay status muestra el número.',
    statusTokens: '{0}k tokens',
    on: 'activado',
    off: 'desactivado',
    origEnv: 'CLAUDE_CODE_AUTO_COMPACT_WINDOW',
    origSettings: 'autoCompactWindow en settings.json',
    origModel: 'predeterminado del modelo',
    origPct: ', reducido por CLAUDE_AUTOCOMPACT_PCT_OVERRIDE',
    alreadySaved: 'El relevo ya está guardado en {0}. Escribe /clear para abrir la sesión nueva con él.',
    alreadyWriting: 'Ya estoy guardando el relevo.',
    alreadyWaiting: 'Ya estoy esperando a que terminen los agentes para guardar el relevo.',
    started: 'Guardando el relevo; la sesión nueva se abre sola cuando esté listo.',
    agentOne: 'agente',
    agentMany: 'agentes',
    waitingFor: 'Esperando {0} {1}…',
    forceSwitch: 'Cambiar de todos modos',
    cancel: 'Cancelar',
    writing: 'Guardando el relevo para abrir la sesión nueva...',
    counting: 'Cambio automático en {0} s · Cancelar para detenerlo',
    now: 'Ahora',
    waitingToWrite: 'Esperando a que {0} {1} para guardar el relevo...',
    agentOneFinish: 'agente termine',
    agentManyFinish: 'agentes terminen',
    intro: 'La sesión principal solo delega en subagentes.',
    introHow: '/relay: cambia de sesión ahora, llevando lo importante',
    introAuto: '/relay auto: cambia sola cuando el contexto pese',
    introStatus: '/relay status: muestra dónde estás',
    gotIt: 'Entendido',
    turnAutoOff: 'Desactivar automático',
    turnAutoOn: 'Activar automático',
    autoButtonOn: 'sync_relay auto: activado',
    autoButtonOff: 'sync_relay auto: desactivado',
    banner: 'Contexto en {0}k tokens (+{1}k sobre el inicio de la sesión): pasó el punto de cambio.',
    switchSession: 'Cambiar de sesión',
    later: 'Después',
  },
} as const
type MsgKey = keyof (typeof MSG)['en']
// Language of the session, set when the state loads (iniciar). shortcut: a module variable, one process = one language.
let lang: Lang = 'en'
const tx = (k: MsgKey, ...a: (string | number)[]): string =>
  ((MSG[lang] as Record<string, string>)[k] ?? MSG.en[k]).replace(/\{(\d)\}/g, (_, i) => String(a[Number(i)] ?? ''))

/** Handoff folder (or null), cwd and session id, and the file of THIS session (same folder and name rule as the core script). */
async function contexto($: Engine): Promise<{ pasta: string | null; cwd: string; id: string; arq: string }> {
  const [pasta, cwd, id, info] = await Promise.all([pastaPassagens($), $.session.cwd(), $.session.id(), $.session.info()])
  return { pasta, cwd, id, arq: pasta === null ? '' : `${pasta}/${nomeArquivo(cwd, id, info.platform === 'windows')}` }
}

async function arquivo($: Engine): Promise<string> {
  return (await contexto($)).arq
}

// Trace: one line per event in <folder>/_trace-<id8>.md, metadata only (never the handoff text), last 200 lines.
// Diagnostics for the real engine; never breaks the band: every failure is swallowed. One queue: no interleaved reads/writes.
// The trace lines stay in Portuguese (internal diagnostics, not user-facing text).
const RASTRO_LINHAS = 200
const TOAST_ABERTA_MS = 10_000
let fila: Promise<void> = Promise.resolve()
function rastro($: Engine, msg: string | (() => Promise<string>)): void {
  const hora = new Date().toISOString()
  fila = fila.then(async () => {
    try {
      const [pasta, id, texto] = await Promise.all([
        pastaPassagens($),
        $.session.id(),
        typeof msg === 'string' ? msg : msg(),
      ])
      if (pasta === null) return // sem pasta do usuario: o rastro fica calado
      const arq = `${pasta}/_trace-${id.slice(0, 8)}.md`
      let antes = ''
      try {
        antes = String(await $.fs.read(arq))
      } catch {
        // arquivo ainda nao existe
      }
      const linhas = String(antes).split('\n').filter(l => l !== '')
      linhas.push(`${hora} ${texto}`)
      await $.fs.write(arq, linhas.slice(-RASTRO_LINHAS).join('\n') + '\n')
    } catch {
      // o rastro e so diagnostico
    }
  })
}

// Vivo = pending ou running. Na API (AgentStatus): waiting = preso em trabalho de segundo plano que ele possui, em
// aprovacao de plano ou, em subagente de fundo, so numa chamada Agent; idle = entre turnos ate uma mensagem; completed/failed/killed = fim.
// waiting NAO segura a troca (4 agentes "waiting" fixos travavam a sessao bg): o /clear pode cortar o trabalho deles, risco aceito.
const LISTA_MS = 5000
let ultimoVivos = ''

// shortcut: agent.list sem resposta em 5 s conta como 1 agente vivo (nao envia, reconfere no tique); trocar por contagem real se a API ganhar timeout.
async function vivos($: Engine, motivo?: string): Promise<number> {
  // "Trocar mesmo assim" apertado: esta etapa nao espera mais ninguem.
  if (forcado) return 0
  let t: { cancel(): void } | undefined
  const limite = new Promise<number>(r => void (t = $.clock.after(LISTA_MS, () => r(1))))
  try {
    return await Promise.race([
      $.agent.list().then(l => {
        const n = l.filter(a => a.status === 'pending' || a.status === 'running').length
        if (motivo !== undefined) {
          const cont: Record<string, number> = {}
          for (const a of l) cont[a.status] = (cont[a.status] ?? 0) + 1
          const sig = `vivos=${n} status=${JSON.stringify(cont)}`
          // So quando muda: a sondagem de 2 s nao enche o arquivo.
          if (sig !== ultimoVivos) rastro($, `${sig} (${motivo})`)
          ultimoVivos = sig
        }
        return n
      }),
      limite,
    ])
  } finally {
    t?.cancel()
  }
}

/** Comeca a contar os 60 s da espera por agente (uma vez por etapa); passou, a faixa oferece "Trocar mesmo assim". */
function iniciarEspera($: Engine): void {
  if (esperando) return
  esperando = true
  const g = ++geracao
  depois($, DEMORA_MS, () => {
    if (g === geracao) void update($, demorou, () => true)
  })
}

/** A etapa de espera acabou (ou a troca voltou a ocioso): zera contagem, botao e "mesmo assim". */
async function zerarEspera($: Engine): Promise<void> {
  esperando = false
  forcado = false
  geracao += 1
  await update($, demorou, () => false)
}

/** "150k" ou "150000" -> tokens; null se nao for inteiro (k opcional) entre 5k e 900k. */
export function lerLimiar(txt: string): number | null {
  const m = /^(\d+)(k?)$/.exec(txt)
  if (m === null) return null
  const v = Number(m[1]) * (m[2] === 'k' ? 1000 : 1)
  return v >= LIMIAR_MIN && v <= LIMIAR_MAX ? v : null
}
const kt = (v: number): string => `${+(v / 1000).toFixed(1)}k`

// Override for this session only, for tests: SYNC_RELAY_THRESHOLD and SYNC_RELAY_AUTO (1/0) read by $.env.get at session.start. Com
// valor valido, auto e limiar valem no modulo (sobrevive ao /clear, mesmo processo) e NADA disso vai ao $.store, que e de todas
// as sessoes. Comando e botao mudam so este objeto.
let sobre: { auto?: boolean; limiar?: number } | null = null
// Old SYNCLABS_RELAY_* names seen at session.start: one toast each, after the language is known.
let velhos: string[] = []
// Aviso "so nesta sessao": so quando o env fixou o auto (o limiar sozinho nao impede o auto de ir ao store).
const soSessao = (): string => (sobre?.auto !== undefined ? tx('thisSession') : '')

async function lerSobrescrita($: Engine): Promise<void> {
  const [l0, a0, lv, av] = await Promise.all([$.env.get('SYNC_RELAY_THRESHOLD'), $.env.get('SYNC_RELAY_AUTO'), $.env.get('SYNCLABS_RELAY_THRESHOLD'), $.env.get('SYNCLABS_RELAY_AUTO')])
  const l = l0 || lv
  const a = a0 || av
  for (const [nome, v] of [['SYNCLABS_RELAY_THRESHOLD', lv], ['SYNCLABS_RELAY_AUTO', av]] as const) if (v) velhos.push(nome)
  const o: { auto?: boolean; limiar?: number } = {}
  const ruim: string[] = []
  if (l !== undefined && l !== '') {
    const v = lerLimiar(l.trim().toLowerCase())
    if (v === null) ruim.push(`SYNC_RELAY_THRESHOLD="${l}"`)
    else o.limiar = v
  }
  if (a !== undefined && a !== '') {
    if (a.trim() === '1' || a.trim() === '0') o.auto = a.trim() === '1'
    else ruim.push(`SYNC_RELAY_AUTO="${a}"`)
  }
  for (const r of ruim) rastro($, `sobrescrita env ignorada: ${r} invalido`)
  sobre = o.auto === undefined && o.limiar === undefined ? null : o
  if (sobre) rastro($, `sobrescrita env limiar=${sobre.limiar ?? '-'} auto=${sobre.auto === undefined ? '-' : sobre.auto ? 1 : 0}`)
}

/**
 * Key of this session's mode file (same rule as the core script): `p<pid>` (CLAUDE_PID of the hook env: the same across
 * /clear, one per process) or `s<session id, letters and digits, 24>`; null = no way to tell.
 */
async function chaveSessao($: Engine): Promise<string | null> {
  const pid = await $.process.hookEnv().then(e => e.CLAUDE_PID, () => undefined)
  if (/^[0-9]{1,10}$/.test(pid ?? '')) return `p${pid}`
  const id = (await $.session.id().catch(() => '')).replace(/[^A-Za-z0-9]/g, '').slice(0, 24)
  return id === '' ? null : `s${id}`
}

/** off | remind | enforce set by the user for this session (file <handoffs>/_modo-<key>.txt), or null. */
async function modoDaSessao($: Engine): Promise<string | null> {
  try {
    const [chave, pasta] = await Promise.all([chaveSessao($), pastaPassagens($)])
    if (chave === null || pasta === null) return null
    const v = String(await $.fs.read(`${pasta}/_modo-${chave}.txt`)).trim()
    return v === 'off' || v === 'remind' || v === 'enforce' ? v : null
  } catch {
    return null
  }
}

/** `/relay off|remind|on`: only the person gets here (a command, never a model tool call). Valid for this session only. */
async function definirModo($: Engine, arg: 'off' | 'remind' | 'on'): Promise<string> {
  try {
    const [chave, pasta] = await Promise.all([chaveSessao($), pastaPassagens($)])
    if (chave === null || pasta === null) return tx('modeFailed')
    await $.fs.write(`${pasta}/_modo-${chave}.txt`, arg === 'on' ? 'enforce' : arg)
    return tx(arg === 'off' ? 'modeOff' : arg === 'remind' ? 'modeRemind' : 'modeOn')
  } catch {
    return tx('modeFailed')
  }
}

/**
 * D of this session, from env, config and learned.json (read on every call: a few hundred bytes), kept in the limiar and origemD atoms.
 * A missing or unreadable learned.json is the default, never an error. shortcut: re-read at each turn and status; cache by mtime if it shows in a profile.
 */
async function atualizarLimiar($: Engine, dado?: Ambiente | null): Promise<number> {
  const amb = dado === undefined ? await ambiente($).catch((): Ambiente | null => null) : dado
  const adaptive = amb?.config.adaptive !== false
  let aprendido: Aprendido | null = null
  if (adaptive && amb !== null && sobre?.limiar === undefined && amb.config.threshold === undefined) {
    const arq = arquivoAprendido(amb.windows, amb.env, amb.home === null ? null : amb.windows ? amb.home.replaceAll('/', '\\') : amb.home)
    if (arq !== null) {
      try {
        aprendido = limiarAprendido(String(await $.fs.read(arq)))
      } catch {
        // no learned.json yet: the default
      }
    }
  }
  const { d, origem } = escolherLimiar(sobre?.limiar, amb?.config.threshold, aprendido, adaptive)
  await update($, limiar, () => d)
  await update($, origemD, () => ({ origem, adaptive, aprendido }))
  return d
}

/** The raw estimate is retained for diagnostics; only the selected learned D is raised to the default. */
function avisoMinimo(od: OrigemD | null): string {
  return od?.origem === 'learned' && od.aprendido && od.aprendido.d < LIMIAR_ACIMA
    ? tx('learnedFloor', Math.floor(od.aprendido.d / 1000), LIMIAR_ACIMA / 1000)
    : ''
}

/** Where D came from, in words, for `/relay status` ("learned from 23 sessions; "). Empty when nothing is known yet. */
function textoOrigem(od: OrigemD | null): string {
  if (od === null) return ''
  if (od.origem === 'env') return tx('origBandEnv') + '; '
  if (od.origem === 'config') return tx('origConfig') + '; '
  if (od.origem === 'learned' && od.aprendido) return tx(od.aprendido.fonte === 'tarde' ? 'origLate' : 'origLearned', od.aprendido.n) + '; '
  return tx(od.adaptive ? 'origLearning' : 'origFixed') + '; '
}

/** Text of `/relay status`: lock mode, auto, context, switch point (with its origin) and the handoff folder. */
async function textoStatus($: Engine): Promise<string> {
  const amb = await ambiente($).catch((): Ambiente | null => null)
  await atualizarLimiar($, amb)
  const [ligado, n, pi, lim, comp, botao, pasta, daSessao, od] = await Promise.all([
    read($, auto), read($, tokens), read($, piso), read($, limiar), read($, compact), read($, botaoFixo),
    pastaPassagens($).catch(() => null), modoDaSessao($), read($, origemD),
  ])
  const modoEnv = amb?.env.SYNC_RELAY_MODE
  const envValido = modoEnv && ['off', 'remind', 'enforce', 'force'].includes(modoEnv) ? modoEnv : undefined
  const modo = daSessao ?? envValido ?? amb?.config.mode ?? 'enforce'
  const origemModo = tx(daSessao ? 'originSession' : envValido ? 'originEnv' : amb?.config.mode ? 'originConfig' : 'originDefault')
  const k = (v: number): number => Math.round(v / 1000)
  let troca = tx('statusMeasuring')
  if (pi !== null) {
    const c = comp?.c ?? null
    const t = pontoDeTroca(pi, lim, c)
    const [base, pct] = (comp?.origem ?? 'model').split('+')
    const origem = tx(base === 'env' ? 'origEnv' : base === 'settings' ? 'origSettings' : 'origModel') + (pct ? tx('origPct') : '')
    troca = tx(c !== null && t - pi < lim ? 'statusSwitchCapped' : 'statusSwitch', k(t), k(pi), k(t - pi), c === null ? 0 : k(c), origem, textoOrigem(od))
  }
  const a = od?.origem === 'learned' ? od.aprendido : null
  const guardado = avisoMinimo(od)
  const medido = a === null ? '' : ` · ${(a.nx ?? 0) > 0 && a.xpost !== undefined
    ? a.xpost === 0 ? tx('learnedInfoZero', a.nx ?? 0, a.xr ?? 0) : tx('learnedInfo', a.xpost, a.nx ?? 0, a.xr ?? 0)
    : tx('learnedInfoNone')}`
  return tx('status', `${modo} (${origemModo})`, ligado ? tx('on') : tx('off'), n === null ? tx('measuring') : tx('statusTokens', k(n)), troca, pasta ?? '-', tx(botao ? 'buttonVisible' : 'buttonHiddenWord')) + (guardado ? ' · ' + guardado : '') + medido
}

/** Linha de status fixa ($.ui.status: uma por plugin, ao lado da statusLine do usuario): auto, quanto falta, ou trocando. */
async function indicar($: Engine): Promise<void> {
  if (!(await read($, interativo))) return
  const [f, ligado, n, pi, lim, comp, od] = await Promise.all([read($, fase), read($, auto), read($, tokens), read($, piso), read($, limiar), read($, compact), read($, origemD)])
  const guardado = f === 'ocioso' ? avisoMinimo(od) : ''
  // The status text always shows (also with the button hidden); first number: growth above the floor, second: distance to the switch point above the floor.
  $.ui.status(
    tx(
      'statusLine',
      ligado ? tx('on') : tx('off'),
      f !== 'ocioso'
        ? tx('switching')
        : n === null || pi === null
          ? tx('measuring')
          : tx('statusProgress', Math.round((n - pi) / 1000), kt(pontoDeTroca(pi, lim, comp?.c ?? null) - pi).slice(0, -1)),
    ) + (guardado ? ' · ' + guardado : ''),
  )
}

/** Troca a fase so se a atual for uma de `de` (null: qualquer) e deixa rastro. */
async function irPara($: Engine, de: PassagemFase[] | null, para: PassagemFase, motivo: string): Promise<void> {
  const antes = await read($, fase)
  await update($, fase, f => (de === null || de.includes(f) ? para : f))
  const agora = await read($, fase)
  if (agora !== antes) {
    rastro($, `fase ${antes} -> ${agora} (${motivo})`)
    await indicar($)
  }
}

let cancelando = false

function pararContagem(): void {
  contagem?.cancel()
  contagem = null
}

/** Cancela toda contagem e todo after pendente: nenhum timer sobra quando a fase sai deles. */
function cancelarTimers(): void {
  pararContagem()
  for (const t of esperas) t.cancel()
  esperas.clear()
  sondando = false
  limpando = false
}

function depois($: Engine, ms: number, fn: () => void): void {
  const t = $.clock.after(ms, () => {
    esperas.delete(t)
    fn()
  })
  esperas.add(t)
}

async function cancelarMarcador($: Engine): Promise<void> {
  try {
    const [pid, pasta] = await Promise.all([$.process.hookEnv().then(e => e.CLAUDE_PID, () => undefined), pastaPassagens($)])
    if (pasta !== null && /^[0-9]{1,10}$/.test(pid ?? '')) await $.fs.write(`${pasta}/_req-${pid}.txt`, '')
  } catch {
    // sem marcador vazio a troca ainda e cancelada na faixa; so o /clear digitado depois pode entregar
  }
}

/** Volta a ocioso cancelando timers; adiarEm poe o "Depois" (so sobe a faixa 50k tokens depois). */
async function ocioso($: Engine, adiarEm?: number | null, motivo = 'voltou a ocioso'): Promise<void> {
  cancelarTimers()
  automatica = false
  // Cancelou: a passagem ja gravada nao vale mais para um /clear digitado depois. Sem delete no fs, o marcador do
  // nucleo (_req-<CLAUDE_PID>.txt) e gravado vazio: vazio = cancelado, o nucleo nao entrega.
  const pedido = pedidoEm
  pedidoEm = 0
  if (pedido !== 0) await cancelarMarcador($)
  await zerarEspera($)
  await irPara($, null, 'ocioso', motivo)
  if (adiarEm !== undefined && adiarEm !== null) await update($, adiado, () => adiarEm)
}

/** A pessoa mandou mensagem no meio da troca: cancela (e, no modo automatico, adia como o Depois). */
async function mensagemDaPessoa($: Engine): Promise<void> {
  const n = await read($, tokens)
  await ocioso($, automatica ? n : undefined, 'mensagem da pessoa')
  $.ui.toast(tx('postponed'))
}

// Confere de novo a cada 2 s alem do fim de turno: o status do agente pode atualizar depois do evento.
const ESPERA_MS = 2000
// Voo unico: um so envio de "relay" por troca (botao, Agora, /relay ou fim da contagem), de comecar a avancar.
let enviando = false

/** So envia se a fase ainda e a esperada (a troca atomica de fase sobrevive a mensagem ou Cancelar durante o await). */
async function enviar($: Engine, esperada: PassagemFase): Promise<void> {
  const agora = await $.clock.now()
  await irPara($, [esperada], 'escrevendo', 'pedido enviado')
  if ((await read($, fase)) !== 'escrevendo') return
  await zerarEspera($)
  pedidoEm = agora
  anterior = rodando
  // The core UserPromptSubmit hook swaps "relay" for the instructions and the file path.
  try {
    await $.prompt.submit({ text: 'relay', asUser: true })
  } catch {
    if ((await read($, fase)) !== 'escrevendo') return
    await ocioso($, automatica ? await read($, tokens) : undefined, 'submit recusado')
    $.ui.toast(tx('submitFail'))
  }
}

/** Na fase aguardando: sem agente vivo, pede a passagem; com, volta a conferir. */
async function avancar($: Engine): Promise<void> {
  if (enviando || (await read($, fase)) !== 'aguardando') return
  if ((await vivos($, 'aguardando')) > 0) {
    depois($, ESPERA_MS, () => void avancar($))
    return
  }
  if ((await read($, fase)) !== 'aguardando') return
  enviando = true
  try {
    await enviar($, 'aguardando')
  } finally {
    enviando = false
  }
}

/** /clear so sem agente vivo: o /clear pode cortar o que roda em segundo plano (nao documentado, tratado como risco). */
async function limpar($: Engine): Promise<void> {
  if ((await read($, fase)) !== 'escrevendo') return
  if ((await vivos($, 'antes do /clear')) > 0) {
    iniciarEspera($)
    depois($, ESPERA_MS, () => void limpar($))
    return
  }
  if ((await read($, fase)) !== 'escrevendo') return
  // /clear fora do turno: dentro do gancho que o turno espera o engine recusa o comando.
  // command.run espera a sessao ficar livre (api: "queued and run once the session is idle"): sem agendar no turn.complete.
  rastro($, 'clear: chamando command.run')
  try {
    await $.command.run({ command: 'clear' })
    rastro($, 'clear: ok (command.run voltou)')
  } catch (err) {
    rastro($, `clear: recusado (${String(err)})`)
    if ((await read($, fase)) !== 'escrevendo') return
    // Recusado (ex.: sessao de segundo plano): a passagem esta gravada; a pessoa digita /clear e o fluxo segue no session.end.
    cancelarTimers()
    automatica = false
    await irPara($, null, 'pronta', '/clear recusado')
    $.ui.log(tx('clearRefused', String(err), await arquivo($)))
    $.ui.toast(tx('ready'))
  }
}

/**
 * Fase escrevendo: arquivo gravado -> /clear; nao gravado mas com agente vivo (a passagem pode estar sendo
 * escrita em segundo plano) -> espera, ate o teto; so um turno da principal sem arquivo e sem agente vivo, ou o
 * teto, declara falha (no modo automatico, adia 50k).
 */
async function conferir($: Engine, principal: boolean): Promise<void> {
  if ((await read($, fase)) !== 'escrevendo') return
  const arq = await arquivo($)
  const gravada = (await $.fs.exists(arq)) && (await $.fs.stat(arq)).mtimeMs >= pedidoEm - 1000
  if (gravada) {
    if (!limpando) {
      limpando = true
      depois($, 300, () => void limpar($))
    }
    return
  }
  const estourou = (await $.clock.now()) - pedidoEm >= TETO_ESCRITA_MS
  if (!estourou && (!principal || (await vivos($)) > 0)) {
    if (!sondando) {
      sondando = true
      depois($, ESPERA_MS, () => {
        sondando = false
        void conferir($, false)
      })
    }
    return
  }
  if ((await read($, fase)) !== 'escrevendo') return
  await ocioso($, automatica ? await read($, tokens) : undefined, 'passagem nao gravada')
  $.ui.toast(tx('notWritten'))
}

/** Da fase ocioso ou contando para a troca: envia ja ou espera os agentes vivos. */
async function comecar($: Engine): Promise<void> {
  if (enviando) return
  // Sem a pasta do usuario a passagem nao tem onde nascer: nao troca, avisa uma vez por sessao.
  if ((await pastaPassagens($)) === null) {
    if (!avisouSemPasta) $.ui.toast(tx('noFolder'))
    avisouSemPasta = true
    return await ocioso($, automatica ? await read($, tokens) : undefined, 'sem pasta do usuario')
  }
  enviando = true
  try {
    const antes = await read($, fase)
    if (antes !== 'ocioso' && antes !== 'contando') return
    const n = await vivos($, `inicio da troca (${antes})`)
    // Cancelar ou mensagem durante o agent.list mudou a fase: nao envia nem aguarda.
    if ((await read($, fase)) !== antes) return
    if (n === 0) return await enviar($, antes)
    await irPara($, [antes], 'aguardando', 'agente vivo')
    if ((await read($, fase)) === 'aguardando') iniciarEspera($)
  } finally {
    enviando = false
  }
  void avancar($)
}

/** Como enviar(), sem o envio: a mensagem digitada ja e o pedido. Vale em ocioso, contando e aguardando. */
async function comecarDigitada($: Engine): Promise<void> {
  const agora = await $.clock.now()
  pararContagem()
  await irPara($, ['ocioso', 'contando', 'aguardando'], 'escrevendo', 'passagem digitada')
  await zerarEspera($)
  pedidoEm = agora
  anterior = rodando
}

async function trocar($: Engine): Promise<void> {
  if ((await read($, fase)) !== 'ocioso') return
  return comecar($)
}

/** "Trocar mesmo assim": a etapa de espera (enviar ou /clear) segue sem esperar os agentes. */
async function forcar($: Engine): Promise<void> {
  const f = await read($, fase)
  if (f !== 'aguardando' && f !== 'escrevendo') return
  rastro($, `trocar mesmo assim (fase ${f})`)
  forcado = true
  cancelarTimers()
  if (f === 'aguardando') return avancar($)
  return limpar($)
}

/** Botao Agora: encerra a contagem e troca pelo mesmo fluxo. */
async function agora($: Engine): Promise<void> {
  if ((await read($, fase)) !== 'contando') return
  pararContagem()
  return comecar($)
}

/**
 * Cancelar a contagem (0.6.12): para a troca, adia 50k tokens como o Depois e DESLIGA o automatico (store; com a sobrescrita
 * SYNC_RELAY_*, so a sessao). Mensagem da pessoa na contagem continua so adiando. Sem API documentada de tecla, o Esc nao existe.
 */
async function cancelarContagem($: Engine): Promise<void> {
  // read() e assincrono: so uma chamada passa daqui (duplo clique), a flag e sincrona.
  if (cancelando) return
  cancelando = true
  try {
    await cancelarUmaVez($)
  } finally {
    cancelando = false
  }
}

async function cancelarUmaVez($: Engine): Promise<void> {
  if ((await read($, fase)) !== 'contando') return
  const n = await read($, tokens)
  // 0.6.13: para a contagem e sai de 'contando' ANTES de qualquer await lento (store): 2o clique e o tique veem a fase ocioso.
  await ocioso($, n, 'cancelou a contagem')
  await guardarAuto($, false)
  rastro($, 'auto ligado -> desligado (botao)')
  $.ui.toast(tx('canceledAutoOff', soSessao()))
  await indicar($)
}

async function tique($: Engine): Promise<void> {
  if (contagem === null) return
  if ((await read($, fase)) !== 'contando') return pararContagem()
  const faltam = (await read($, restante)) - 1
  if (faltam > 0) return void (await update($, restante, () => faltam))
  pararContagem()
  await comecar($)
}

async function iniciarContagem($: Engine): Promise<void> {
  automatica = true
  await update($, restante, () => CONTAGEM_S)
  await irPara($, null, 'contando', 'modo automatico')
  pararContagem()
  contagem = $.clock.every(1000, () => void tique($))
}

/** Grava o auto no atomo e no store (com a sobrescrita SYNC_RELAY_*, so na sessao). */
async function guardarAuto($: Engine, valor: boolean): Promise<void> {
  await update($, auto, () => valor)
  if (sobre?.auto !== undefined) sobre.auto = valor
  else await $.store.set('auto', valor)
}

/**
 * The core hook of the CLI answers the message `relay learn` (reads the history, no model turn); the band cannot run Python itself.
 * The host refuses a submit made inside a command.run hook (it would wait on the turn the hook holds): a timer sends it after.
 */
function pedirAprendizado($: Engine): void {
  depois($, 100, () => {
    void $.prompt.submit({ text: 'relay learn', asUser: true }).catch(() => undefined) // refused: the person can type relay learn
  })
}

/**
 * "Calculate on activation": with the learned point in use (`adaptive` not false) and learned.json missing, old or in the old version,
 * asks the core to learn now. Returns the warning when threshold_tokens in the config is the one that rules (the learned point would not apply); '' otherwise.
 */
async function calcularAoAtivar($: Engine): Promise<string> {
  const amb = await ambiente($).catch((): Ambiente | null => null)
  if (amb === null || amb.config.adaptive === false) return ''
  const arq = arquivoAprendido(amb.windows, amb.env, amb.home === null ? null : amb.windows ? amb.home.replaceAll('/', '\\') : amb.home)
  if (arq !== null) {
    const txt = await Promise.resolve()
      .then(async () => String(await $.fs.read(arq)))
      .catch(() => null)
    if (aprendidoPrecisaRefazer(txt, await $.clock.now())) pedirAprendizado($)
  }
  // the env override of this session (SYNC_RELAY_THRESHOLD) sits above the config: then threshold_tokens does not rule
  return amb.config.threshold === undefined || sobre?.limiar !== undefined ? '' : tx('thresholdWins', Math.round(amb.config.threshold / 1000))
}

/** origem vai para o rastro: no motor real o auto ja mudou sem se saber por onde (botao, comando ou apresentacao). */
async function alternarAuto($: Engine, origem: string): Promise<{ novo: boolean; aviso: string }> {
  const novo = !(await read($, auto))
  await guardarAuto($, novo)
  rastro($, `auto ${novo ? 'desligado -> ligado' : 'ligado -> desligado'} (${origem})`)
  // Desligou no meio da contagem: ela nao vale mais (nao adia: so deixou de ser automatica).
  if (!novo && (await read($, fase)) === 'contando') await ocioso($, undefined, 'auto desligado')
  const aviso = novo ? await calcularAoAtivar($) : ''
  $.ui.toast(`${novo ? tx('autoOn') : tx('autoOff')}${soSessao()}${aviso ? ' ' + aviso : ''}`)
  await indicar($)
  return { novo, aviso }
}

/** Esconde ou mostra o botao fixo e lembra a escolha no store (vale em todas as sessoes; o config.json so define o comeco). */
async function alternarBotao($: Engine, origem: string): Promise<string> {
  const novo = !(await read($, botaoFixo))
  await update($, botaoFixo, () => novo)
  await $.store.set('botao', novo)
  rastro($, `botao ${novo ? 'oculto -> visivel' : 'visivel -> oculto'} (${origem})`)
  const msg = novo ? tx('buttonShown') : tx('buttonHidden')
  $.ui.toast(msg)
  return msg
}

/** Fecha a apresentacao unica; alternar=true tambem inverte o automatico (liga quem esta desligado, desliga quem esta ligado). */
async function apresentar($: Engine, alternar: boolean): Promise<void> {
  if (alternar) await alternarAuto($, 'apresentacao')
  if (!sobre) await $.store.set('apresentado', true)
  rastro($, `apresentacao fechada (${alternar ? 'alternar' : 'entendi'})`)
  await update($, apresentado, () => true)
}

const MAX_PISOS = 50
const LIMITE_LEITURA = 4_194_304 // $.fs.read do motor real recusa arquivo acima de 4 MiB (provado 19/11/2026)
type PisoSalvo = { piso: number; em: number }

/** Pisos por sessao no $.store (chave 'pisos'): o transcript de sessao grande passa de 4 MiB e nao da para le-lo. */
async function lerPisos($: Engine): Promise<Record<string, PisoSalvo>> {
  const v = await $.store.get('pisos').catch(() => undefined)
  return v !== null && typeof v === 'object' ? (v as Record<string, PisoSalvo>) : {}
}

/** Grava o piso desta sessao se for o 1o ou se baixou; acima de MAX_PISOS entradas, descarta as de menor `em`. */
async function guardarPiso($: Engine, id: string, piso: number): Promise<void> {
  try {
    const pisos = await lerPisos($)
    if (typeof pisos[id]?.piso === 'number' && pisos[id].piso <= piso) return
    pisos[id] = { piso, em: await $.clock.now() }
    const ids = Object.keys(pisos).sort((a, b) => (pisos[a]?.em ?? 0) - (pisos[b]?.em ?? 0))
    for (const velho of ids.slice(0, Math.max(0, ids.length - MAX_PISOS))) delete pisos[velho]
    await $.store.set('pisos', pisos)
  } catch (err) {
    rastro($, `piso nao guardado no store (${err instanceof Error ? err.message : String(err)})`)
  }
}

async function esquecerPiso($: Engine, ids: string[]): Promise<void> {
  try {
    const pisos = await lerPisos($)
    const tem = ids.filter(i => i in pisos)
    if (tem.length === 0) return
    for (const i of tem) delete pisos[i]
    await $.store.set('pisos', pisos)
  } catch {
    // sem store, a sessao nova mede pela reserva
  }
}

/**
 * Piso medido no 1o turno depois de session.start/reload: o 1o usage de assistente do transcript DEPOIS do ultimo /clear ou
 * compactacao (o contexto com que a sessao nasceu), nunca acima de n. Le o arquivo uma vez; sem caminho, leitura ou usage: n.
 * shortcut: le o transcript inteiro (centenas de MB numa sessao enorme), trocar por leitura de trecho se pesar.
 */
async function pisoDoTranscript($: Engine, n: number): Promise<number> {
  try {
    const caminho = (await $.session.info()).transcriptPath
    if (!caminho) throw new Error('sem transcriptPath')
    const tam = await $.fs.stat(caminho).then(st => st.size, () => undefined)
    if (tam !== undefined && tam > LIMITE_LEITURA) throw new Error(`transcript com ${tam} bytes, acima do limite de leitura de 4 MiB`)
    let achado: number | null = null
    for (const l of String(await $.fs.read(caminho)).split('\n')) {
      const limite = l.includes('compact_boundary') || l.includes('command-name>/clear')
      if (!limite && (achado !== null || !l.includes('"usage"'))) continue
      let o: any
      try {
        o = JSON.parse(l)
      } catch {
        continue
      }
      const c = o?.message?.content
      if (o?.type === 'system' ? o.subtype === 'compact_boundary' : o?.type === 'user' && typeof c === 'string' && c.startsWith('<command-name>/clear</command-name>')) achado = null
      else if (achado === null && o?.type === 'assistant' && o.isSidechain !== true) {
        const u = o.message?.usage
        const t = (u?.input_tokens ?? 0) + (u?.cache_creation_input_tokens ?? 0) + (u?.cache_read_input_tokens ?? 0)
        if (t > 0) achado = t
      }
    }
    if (achado === null) throw new Error('nenhum usage de assistente')
    return Math.min(achado, n)
  } catch (err) {
    rastro($, `piso do transcript indisponivel (${err instanceof Error ? err.message : String(err)}); piso=${n}`)
    return n
  }
}

type Via = 'session.start' | 'clear-timer' | 'turno' | 'comando'
// O ultimo carregamento nao leu o store: o proximo turno ou comando tenta de novo (o estado ja desenhado segue valendo).
let carregouEmFalha = false

/**
 * Estado de sessao: o $.state zera no /clear (sem session.start), entao session.start e o timer do session.end clear chamam
 * isto com sessao NOVA (piso e fase de partida). Turno e comando so completam o que falta (hot reload numa sessao aberta):
 * o interativo, o piso e a fase que a sessao ja tem ficam. Store ilegivel: padroes (ou SYNC_RELAY_*), sem lancar.
 */
async function iniciar($: Engine, via: Via, ehInterativo = interativoModulo): Promise<void> {
  let falha: string | null = null
  const lerStore = async (k: string): Promise<unknown> => {
    try {
      return await $.store.get(k)
    } catch (err) {
      falha ??= err instanceof Error ? err.message : String(err)
      return undefined
    }
  }
  if (via === 'session.start' || via === 'clear-timer') {
    await update($, piso, () => null)
    await update($, fase, () => 'ocioso')
  }
  // Interativo nunca cai de true para false fora do session.start: o modulo recem-recarregado nao sabe, a sessao sabe.
  const ligadoInterativo = via === 'session.start' ? ehInterativo : (await read($, interativo)) || interativoModulo
  interativoModulo = ligadoInterativo
  await update($, interativo, () => ligadoInterativo)
  // Language, threshold (D), auto and the button: env (auto) > value the command saved in the store > config.json > default.
  const amb = await ambiente($).catch((): Ambiente | null => null)
  const doStore = async (k: string): Promise<boolean | undefined> => {
    const v = await lerStore(k)
    return typeof v === 'boolean' ? v : undefined
  }
  const guardado = sobre?.auto ?? (await doStore('auto')) ?? amb?.config.auto ?? false
  await update($, auto, () => guardado)
  // Store ilegivel: sem apresentacao de primeira instalacao (ela gravaria no store que nao responde).
  const visto = (await lerStore('apresentado')) === true || falha !== null
  await update($, apresentado, () => visto)
  const botaoGuardado = (await doStore('botao')) ?? amb?.config.button ?? true
  await update($, botaoFixo, () => botaoGuardado)
  lang = resolveLang(amb?.env.SYNC_RELAY_LANG, amb?.config.lang, Intl.DateTimeFormat().resolvedOptions().locale, await lerIdiomaClaude($, amb ?? null), await lerIdiomaDoNucleo($, amb))
  const limite = await atualizarLimiar($, amb)
  await update($, carregado, () => true)
  carregouEmFalha = falha !== null
  if (falha !== null) rastro($, `carregar falhou: ${falha}; usando padroes`)
  rastro($, async () => `carregado via=${via} id=${(await $.session.id().catch(() => '')).slice(0, 8)} auto=${guardado} limiar=${limite} interativo=${ligadoInterativo}`)
  await indicar($)
}

/** Sessao sem estado (depois do /clear ou do hot reload): carrega antes de usar auto, limiar ou fase. Nunca lanca. */
async function carregar($: Engine, via: Via): Promise<void> {
  try {
    if ((await read($, carregado)) && !carregouEmFalha) return
    await iniciar($, via)
  } catch (err) {
    rastro($, `carregar falhou: ${err instanceof Error ? err.message : String(err)}; usando padroes`)
    await update($, carregado, () => true).catch(() => undefined)
  }
}

// /clear em curso: quando o session.end rodou (ms) e a geracao da busca do recap (a mensagem da pessoa e o /clear seguinte a encerram).
let recapGeracao = 0
// A copia pode chegar enquanto o motor ainda esta zerando $.state; guarda-a no modulo ate o timer carregar a sessao.
let recapClear: { gen: number; copia: { ts: number; tela: string; gen: number } | null } | null = null
let recapOcupado = false // somente uma reivindicacao de .lido por vez, inclusive entre /clears
const RECAP_PASSO_MS = 200
const RECAP_TENTATIVAS = 50 // ~10 s: o SessionStart(clear) do nucleo pode terminar depois do timer do id novo

const RECAP_MAX_BYTES = 65_536 // a copia do nucleo tem ~4 mil caracteres; acima disso nao e dele

const ID_TELA = /^[A-Za-z0-9_-]{1,128}$/ // o mesmo do nucleo (ID_TELA): o session_id entra no nome do arquivo
const TELA_ALHEIA_MS = 60_000 // copia de outra sessao so e apagada acima disso: pode ser de uma sessao que o mod ainda nao viu

/** Apaga `_tela-<chave>-*` (e `.lido`) de OUTRA sessao com mais de 60 s (data do arquivo; sem ela, o ts gravado na copia). Nunca lanca. */
async function limparTelasAlheias($: Engine, arq: string, chave: string, id: string): Promise<void> {
  try {
    const i = Math.max(arq.lastIndexOf('/'), arq.lastIndexOf(String.fromCharCode(92)))
    const pasta = arq.slice(0, i)
    const sep = arq[i]
    const agora = await $.clock.now()
    const proprios = [`_tela-${chave}-${id}.json`, `_tela-${chave}-${id}.json.lido`]
    for (const { name: nome } of await $.fs.list(pasta)) {
      if (!nome.startsWith(`_tela-${chave}-`) || proprios.includes(nome)) continue
      const caminho = `${pasta}${sep}${nome}`
      try {
        let em = (await $.fs.stat(caminho)).mtimeMs
        if (!Number.isFinite(em)) em = (copiaDoRecap(String(await $.fs.read(caminho)))?.ts ?? agora / 1000) * 1000
        if (agora - em > TELA_ALHEIA_MS) await $.fs.remove(caminho)
      } catch {
        // some entre a listagem e a leitura
      }
    }
  } catch {
    // sem listagem: fica para a limpeza semanal do nucleo
  }
}

/**
 * Reivindica a copia do recap DESTA sessao que o nucleo grava no SessionStart(clear), um arquivo por session_id
 * (`_tela-p<PID>-<sid>.json`; fs.rename atomico para `.lido`: so o que o mod leu e apagado), mostra na faixa e apaga o `.lido`.
 * Continua a busca ate o prazo. Nao toca no arquivo de outra sessao; no primeiro passo apaga os alheios com mais de 60 s. Nunca lanca.
 */
function buscarRecap($: Engine, gen: number, tentativa = 0): void {
  $.clock.after(RECAP_PASSO_MS, async () => {
    if (gen !== recapGeracao) return
    const continuar = () => {
      if (gen === recapGeracao && tentativa < RECAP_TENTATIVAS) buscarRecap($, gen, tentativa + 1)
    }
    try {
      const [amb, chave, id] = await Promise.all([ambiente($), chaveSessao($), $.session.id()])
      const home = amb.home === null ? null : amb.windows ? amb.home.replaceAll('/', '\\') : amb.home
      const ok = chave?.startsWith('p') && ID_TELA.test(id)
      const arq = ok ? arquivoTela(amb.windows, amb.env, home, `${chave}-${id}`) : null
      if (arq === null || !chave || gen !== recapGeracao) return
      if (tentativa === 0) await limparTelasAlheias($, arq, chave, id)
      if (recapOcupado) return continuar()
      const lido = `${arq}.lido`
      recapOcupado = true
      try {
        await $.fs.rename(arq, lido)
        try {
          if ((await $.fs.stat(lido)).size <= RECAP_MAX_BYTES) {
            const bruto = String(await $.fs.read(lido))
            // O rename pode ter esperado um /clear seguinte: so vale se o id ainda e o da copia.
            while (recapClear !== null) {
              const clear = recapClear
              const atual = await $.session.id()
              if (clear !== recapClear) continue
              const copia = copiaDoRecap(bruto)
              if (copia !== null && copia.sid === atual) {
                clear.copia = { ts: copia.ts, tela: copia.tela, gen: clear.gen }
                await update($, recapTela, anterior => clear === recapClear ? clear.copia : anterior)
                rastro($, `recap na faixa (${copia.tela.split('\n').length} linhas)`)
              }
              if (clear === recapClear) break
            }
          }
        } finally {
          await $.fs.remove(lido).catch(() => undefined)
        }
      } catch {
        // ainda nao gravado, ilegivel ou sem recap
      } finally {
        recapOcupado = false
      }
      continuar() // a copia pode chegar depois: segue ate o prazo
    } catch {
      // sem recap na tela; o systemMessage segue no ctrl+o
    }
  })
}

/**
 * Depois do /clear (motor 2.1.329, provado 20/11/2026): o session.end inteiro roda com o id antigo e o que ele grava no $.state
 * fica na sessao antiga; nao ha session.start. Um timer ja roda com o id novo (~80 ms): espera o id mudar (ate ~2 s) e carrega.
 */
function recarregar($: Engine, antigo: string, gen: number, tentativa = 0): void {
  $.clock.after(20, async () => {
    try {
      const id = await $.session.id().catch(() => antigo)
      if (id === antigo && tentativa < 100) return recarregar($, antigo, gen, tentativa + 1)
      await carregar($, 'clear-timer')
      if (recapClear?.gen === gen && recapClear.copia !== null) {
        await update($, recapTela, anterior => recapClear?.gen === gen ? recapClear.copia : anterior)
      }
      buscarRecap($, gen) // a geracao do session.end: mensagem durante o recarregar a invalida
      if (toastAbertaPendente) {
        toastAbertaPendente = false
        $.ui.toast(tx('opened'), { timeoutMs: TOAST_ABERTA_MS }) // the 4 s default vanished before it could be read (proof 22/11/2026)
        rastro($, `toast sessao nova aberta (${TOAST_ABERTA_MS / 1000} s)`)
      }
    } catch {
      // carregar nao lanca; o catch cobre o resto (rejeicao nao tratada derrubaria o timer)
    }
  })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    avisouSemPasta = false
    await lerSobrescrita($)
    await iniciar($, 'session.start', e.isInteractive)
    for (const nome of velhos.splice(0)) $.ui.toast(tx('aliasOld', nome))
    await $.command.register({ name: 'relay', description: tx('cmdDescription') })
    rastro($, async () => `session.start id=${await $.session.id()} interativo=${e.isInteractive}`)
    return next(e)
  })

  on('command.run', { command: 'relay' }, async ($, e) => {
    await carregar($, 'comando')
    const arg = e.args.trim().toLowerCase()
    if (arg === 'auto') {
      const { novo, aviso } = await alternarAuto($, 'comando')
      return { text: `${novo ? tx('autoOn') : tx('autoOff')}.${soSessao()}${aviso ? ' ' + aviso : ''}` }
    }
    if (arg === 'button') return { text: await alternarBotao($, 'comando') }
    if (arg === 'status') return { text: await textoStatus($) }
    if (arg === 'off' || arg === 'remind' || arg === 'on') return { text: await definirModo($, arg) }
    if (arg === 'learn') {
      pedirAprendizado($)
      return { text: tx('learnStarted') }
    }
    if (arg !== '') return { text: tx('usage') }
    const f = await read($, fase)
    if (f === 'pronta') return { text: tx('alreadySaved', await arquivo($)) }
    if (f === 'escrevendo') return { text: tx('alreadyWriting') }
    if (f === 'aguardando') return { text: tx('alreadyWaiting') }
    const aviso = await calcularAoAtivar($)
    void (f === 'contando' ? agora($) : trocar($))
    return { text: tx('started') + (aviso ? ' ' + aviso : '') }
  })

  // Only the person's message (origin composer) cancels; the band's own "relay" does not pass through this hook.
  // The band never adds context: the core SessionStart hook delivers the handoff to the new session.
  on('prompt.submit', async ($, e, next) => {
    if (e.origin.kind === 'composer') {
      recapGeracao += 1 // a busca que ainda espera o arquivo nao mostra mais nada
      recapClear = null
      if (await read($, recapTela)) await update($, recapTela, () => null)
    }
    const f = await read($, fase)
    // "relay" typed: the message itself carries the instructions (core hook), so this only marks the start.
    if (e.origin.kind === 'composer' && !e.command && e.text.trim().toLowerCase().replace(/^\//, '') === 'relay') {
      if (f === 'ocioso' || f === 'contando' || f === 'aguardando') await comecarDigitada($)
      return next(e)
    }
    if (f === 'pronta' && e.origin.kind === 'composer' && !e.command) {
      await ocioso($, undefined, 'mensagem na fase pronta')
      $.ui.toast(tx('canceledKeep', await arquivo($)))
    } else if (f !== 'ocioso' && e.origin.kind === 'composer' && !e.command) await mensagemDaPessoa($)
    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    const r = await next(e)
    if (e.agentId === undefined) rodando = r.turnId
    return r
  })

  on('turn.complete', async ($, e, next) => {
    const r = await next(e)
    if (e.agentId === undefined && e.turnId === rodando) rodando = null
    if (e.agentId) {
      await avancar($)
      await conferir($, false)
      return r
    }
    // Estado zerado sem session.start (/clear) e ainda nao recarregado: carrega antes de medir.
    await carregar($, 'turno')
    const { context } = await $.session.usage()
    const n = context.tokens ?? null
    await update($, tokens, () => n)
    const comp = await lerCompactacao($, context.window)
    await update($, compact, () => comp)
    await atualizarLimiar($).catch(() => undefined)
    if (n !== null) {
      const id = await $.session.id().catch(() => '') // sem id nao ha piso guardado: so a reserva
      let real = n
      if ((await read($, piso)) === null) {
        // Ordem: piso guardado desta sessao, reserva (transcript, ate 4 MiB), n.
        const salvo = id === '' ? undefined : (await lerPisos($))[id]?.piso
        real = Math.min(typeof salvo === 'number' ? salvo : await pisoDoTranscript($, n), n)
      }
      await update($, piso, p => (p === null ? real : Math.min(p, n)))
      if (id !== '') await guardarPiso($, id, (await read($, piso)) ?? n)
    }
    await indicar($)
    rastro($, async () => `turno n=${n} piso=${await read($, piso)} interativo=${await read($, interativo)} auto=${await read($, auto)} limiar=${await read($, limiar)} compact=${comp.c}/${comp.origem}`)
    await avancar($)
    const f = await read($, fase)
    if (f !== 'escrevendo') {
      // Contagem sem timer vivo (hot reload no meio): nao serve mais.
      if (f === 'contando' && contagem === null) await ocioso($, undefined, 'contagem sem timer')
      else if (f === 'ocioso' && (await read($, auto)) && (await read($, interativo))) {
        // Agente vivo: o auto nem comeca (o /clear nao para o agente, mas o aviso dele cairia na sessao nova sem contexto);
        // a faixa segue avisando e o turno do aviso do fim dele confere de novo.
        if (deveAvisar(n, await read($, piso), await read($, adiado), 'ocioso', await read($, limiar), comp.c) && (await vivos($, 'auto')) === 0)
          await iniciarContagem($)
      }
      return r
    }

    const doAnterior = anterior !== null && e.turnId === anterior
    if (doAnterior) anterior = null
    await conferir($, !doAnterior)
    return r
  })

  // Compactou: o numero velho some ate o proximo turno; compactacao vetada (skip) nao muda nada.
  on('session.compact', async ($, e, next) => {
    const r = await next(e)
    if (r.skip === undefined) {
      await update($, tokens, () => null)
      await update($, adiado, () => null)
      await indicar($)
      // A contagem nao faz mais sentido; a passagem ja pedida (escrevendo) segue.
      const f = await read($, fase)
      if (f === 'contando' || (f === 'aguardando' && automatica)) await ocioso($, undefined, 'compactou')
    }
    return r
  })

  on('session.end', async ($, e, next) => {
    cancelarTimers()
    if (e.reason === 'clear') {
      // Passagem DESTA sessao (arquivo com o id dela) gravada depois do pedido: so decide o toast. Quem entrega e o
      // gancho SessionStart do nucleo na sessao nova (ele renomeia o arquivo; por isso a conferencia vem antes do next).
      const genClear = ++recapGeracao // invalida a busca anterior antes de qualquer await
      const desde = $.clock.now()
      recapClear = { gen: genClear, copia: null }
      const [{ arq, id: antes }, agora, f, eraInterativa] = await Promise.all([contexto($), desde, read($, fase), read($, interativo)])
      // O estado da sessao nova nasce vazio: o modulo leva o interativo desta (um hot reload o deixara em false).
      interativoModulo ||= eraInterativa
      const veioDaPassagem =
        arq !== '' &&
        (f === 'escrevendo' || f === 'pronta') &&
        (await $.fs.exists(arq)) && (await $.fs.stat(arq)).mtimeMs >= Math.max(pedidoEm - 1000, agora - VALIDADE_MS)
      const pedido = pedidoEm
      const r = await next(e)
      // O id pode ou nao mudar no /clear: apaga o piso do antigo e do atual, a sessao nova mede do zero.
      const novo = await $.session.id().catch(() => e.sessionId)
      await esquecerPiso($, [e.sessionId, antes, novo])
      rastro(
        $,
        `session.end reason=${e.reason} evento=${e.sessionId} antes=${antes} depois=${novo} fase=${f} pedidoEm=${pedido} veio=${veioDaPassagem} budgetRestanteMs=${next.budget.remainingMs}`,
      )
      pedidoEm = 0
      await ocioso($, undefined, 'session.end clear')
      await update($, tokens, () => null)
      await update($, piso, () => null)
      await update($, adiado, () => null)
      recarregar($, antes, genClear)
      toastAbertaPendente = veioDaPassagem
      return r
    }
    rastro($, `session.end reason=${e.reason} evento=${e.sessionId}`)
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const [n, pi, a, f, ligado, falta, lento, lim, visto, botaoVisivel, pronto, comp] = await Promise.all([
      read($, tokens),
      read($, piso),
      read($, adiado),
      read($, fase),
      read($, auto),
      read($, restante),
      read($, demorou),
      read($, limiar),
      read($, apresentado),
      read($, botaoFixo),
      read($, carregado),
      read($, compact),
    ])
    // Estado da sessao ainda nos padroes (logo depois do /clear): sem apresentacao nem botao a partir de valor errado.
    if (e.props.hasSurvey || !pronto) return next(e)
    const { Box, Button, Text } = $.ui.resolve(e)
    if (f === 'pronta') return <Text color="yellow">{tx('ready')}</Text>
    if (lento && (f === 'aguardando' || f === 'escrevendo')) {
      const v = await vivos($)
      return (
        <Box flexDirection="column">
          <Text color="yellow">{tx('waitingFor', v, v === 1 ? tx('agentOne') : tx('agentMany'))}</Text>
          <Box>
            <Button key="forcar" label={tx('forceSwitch')} onPress={() => forcar($)} />
            <Text> </Text>
            <Button key="cancelar" label={tx('cancel')} onPress={async () => ocioso($, automatica ? await read($, tokens) : undefined, 'cancelou a espera')} />
          </Box>
        </Box>
      )
    }
    if (f === 'escrevendo') return <Text dimColor>{tx('writing')}</Text>
    if (f === 'contando' && contagem !== null) {
      return (
        <Box flexDirection="column">
          <Text color="yellow">{tx('counting', falta)}</Text>
          <Box>
            <Button key="agora" label={tx('now')} onPress={() => agora($)} />
            <Text> </Text>
            <Button key="cancelar" label={tx('cancel')} onPress={() => cancelarContagem($)} />
          </Box>
        </Box>
      )
    }
    if (f === 'aguardando') {
      const v = await vivos($)
      return (
        <Box flexDirection="column">
          <Text dimColor>{tx('waitingToWrite', v, v === 1 ? tx('agentOneFinish') : tx('agentManyFinish'))}</Text>
          <Box>
            <Button
              key="cancelar"
              label={tx('cancel')}
              onPress={async () => ocioso($, automatica ? await read($, tokens) : undefined, 'cancelou a espera')}
            />
          </Box>
        </Box>
      )
    }
    if (n === null || pi === null || !deveAvisar(n, pi, a, f, lim, comp?.c ?? null)) {
      // Recap do /clear: so existe entre o /clear e a primeira mensagem, com a faixa ociosa. O celular ja recebe o systemMessage.
      const copia = e.surface === 'mobile' ? null : await read($, recapTela)
      const recap = copia && copia.gen === recapClear?.gen ? copia.tela : null
      const comRecap = (corpo: RenderElement): RenderElement =>
        !recap ? corpo : (
          <Box flexDirection="column">
            {recap.split('\n').map((l, i) => (
              <Text key={`recap${i}`}>{l}</Text>
            ))}
            {corpo}
          </Box>
        )
      if (!visto) {
        const resto = await next(e)
        return comRecap(
          <Box flexDirection="column">
            <Text color="cyan">{tx('intro')}</Text>
            <Text>{tx('introHow')}</Text>
            <Text>{tx('introAuto')}</Text>
            <Text>{tx('introStatus')}</Text>
            <Box>
              <Button key="entendi" label={tx('gotIt')} onPress={() => void apresentar($, false)} />
              <Text> </Text>
              <Button key="alternar" label={ligado ? tx('turnAutoOff') : tx('turnAutoOn')} onPress={() => void apresentar($, true)} />
            </Box>
            {resto}
          </Box>,
        )
      }
      // Sem faixa: so o interruptor do auto, sempre visivel. O que vier depois na cadeia (next) segue na mesma linha.
      const resto = await next(e)
      if (!botaoVisivel) return comRecap(resto)
      return comRecap(
        <Box>
          <Button key="auto" label={`relay auto: ${tx(ligado ? 'on' : 'off')}`} onPress={() => void alternarAuto($, 'botao')} />
          {resto}
        </Box>,
      )
    }

    return (
      <Box flexDirection="column">
        <Text color="yellow">{tx('banner', Math.round(n / 1000), Math.round((n - pi) / 1000))}</Text>
        <Box>
          <Button key="trocar" label={tx('switchSession')} onPress={() => trocar($)} />
          <Text> </Text>
          <Button key="depois" label={tx('later')} onPress={() => update($, adiado, () => n)} />
          <Text> </Text>
          <Button key="auto" label={ligado ? tx('autoButtonOn') : tx('autoButtonOff')} onPress={() => void alternarAuto($, 'botao')} />
        </Box>
      </Box>
    )
  })
}
