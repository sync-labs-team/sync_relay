<div align="center">

<img src="docs/assets/logo.svg" alt="Logo de sync_relay" width="88" />

# sync_relay

[English](README.md) | [Português](README.pt-BR.md) | Español

**Orquestación de agentes que pasa a la siguiente sesión.** La sesión principal planifica y delega, los subagentes ejecutan y, cuando el contexto crece, un archivo de relevo lleva el trabajo a una sesión nueva, en Claude Code y en Codex.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Última versión" /></a>
<a href="#licencia"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="Licencia: MIT o Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Probado en Windows y en Linux bajo WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Hecho con Python 3.9 o posterior" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Red: ninguna llamada" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Plugin para Claude Code" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Plugin para Codex" />

**[Instalación](#instalación) · [Inicio rápido](#inicio-rápido) · [Documentación](#documentación) · [Sitio web](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="Una sesión principal de Claude Code intenta leer un archivo y sync_relay lo deniega, así que un subagente hace el trabajo; con el cambio automático activado, la línea de estado llega al punto de cambio, la banda cuenta 15 segundos, guarda el relevo y abre sola una sesión nueva; la sesión nueva muestra el resumen del relevo, el conteo de próximos pasos y pendientes y el aviso del bloqueo" width="880" />

</div>

<!-- s:why -->
## Por qué usarlo

Una sesión principal que hace el trabajo por sí misma llena su contexto de contenido de archivos y salida de comandos, y cada turno siguiente vuelve a leerlo todo. La compactación automática lo resume en un punto que tú no eliges. `/clear` empieza de cero, pero medimos en Claude Code 2.1.329 que borra el `/goal` activo, mientras las tareas programadas y el trabajo en segundo plano siguen corriendo sin que la sesión nueva lo sepa.

sync_relay convierte la sesión principal en orquestadora. Guarda el plan y reparte el trabajo: lectura, búsqueda, shell, escritura, web y llamadas MCP se deniegan ahí, salvo una lista corta de lecturas que tú configuras, y van a un subagente elegido por una tabla de delegación, que trabaja en su propio contexto y devuelve un informe. Cuando el contexto crece de todos modos, una palabra, `relay`, guarda el estado del trabajo en un archivo de relevo, y la siguiente sesión empieza con él cuando se cumplen las [reglas de entrega](docs/how-it-works.md), en Claude Code o en Codex. El punto de cambio se aprende de tu propio historial y cae antes de la compactación automática cuando se conoce el límite. El precio: cada llamada a una herramienta pasa por un hook en Python (mediana de 196 ms en Windows con el atajo `python3` de la Microsoft Store; 25,5 ms de intérprete con el Python de python.org), y el bloqueo deniega herramientas que a veces quieres en la sesión principal, por eso `/relay off` lo apaga en una sesión ([detalles](docs/how-it-works.md)).

Proyectos parecidos: [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide el trabajo en tareas para agentes especializados, [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) es un proyecto archivado de reglas de flujo, [auto-handoff](https://github.com/obie/auto-handoff) guarda el relevo cuando la sesión queda inactiva y [Pass the Baton](https://github.com/not-modest/passthebaton) escribe y prueba documentos de relevo. sync_relay junta un bloqueo de delegación con un punto de cambio aprendido del historial local.

<!-- s:highlights -->
## Destacados

<table>
<tr>
<td width="50%" valign="top">

### La sesión principal solo orquesta

Lectura, búsqueda, shell, escritura, web y llamadas MCP se deniegan en la sesión principal interactiva, salvo una lista corta de lecturas que tú configuras, y van a un subagente, según una tabla de delegación que puedes editar. Por defecto, `claude -p` y `codex exec` no se bloquean.

<img src="docs/assets/lock.png" alt="Sesión principal de Claude Code: el hook de sync_relay deniega la llamada Edit, y el modelo pasa la corrección a un subagente en segundo plano" width="100%" />

[Cómo funciona →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### Una palabra para cambiar de sesión

Escribe `relay`. El modelo guarda un relevo de hasta 8.000 caracteres, y la sesión que se abre después, por el mod o con `/clear` (en Codex, `/new`), empieza con él cuando se cumplen las [reglas de entrega](docs/how-it-works.md). Claude Code y Codex toman el relevo del otro en la misma carpeta durante 30 minutos.

<img src="docs/assets/handoff.png" alt="Después de /relay, una sesión nueva de Claude Code se abre sola y muestra el resumen del relevo, los conteos de próximos pasos y pendientes y el aviso del bloqueo" width="100%" />

[Documentación →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Un resumen que se lee en el móvil

Nuevo en la 0.3.0. Después de `/clear`, la sesión nueva muestra dos o tres líneas cortas, una por sección, porque la app Remote Control pone un prefijo en cada línea. Sin relevo (Claude Code):

<img src="docs/assets/recap.png" alt="Después de /clear sin relevo, la sesión nueva muestra los conteos de la sesión que terminó, las tareas abiertas con la que está en curso primero y el aviso del bloqueo" width="100%" />

[Documentación →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### Punto de cambio aprendido de tu historial

El plugin lee conteos de tokens en tus transcripciones locales y aprende dónde compensa cambiar. El punto tiene un techo antes de la compactación automática: `piso + min(D, 0.8 x (C - piso))`. En Claude Code con el mod, la banda ofrece el cambio en ese punto y, con el modo automático activado (`/relay auto`), lo hace sola.

<img src="docs/assets/banner.png" alt="La banda pasado el punto de cambio, con Switch session, Later y el botón del auto; la línea de estado dice sync-relay: auto off · 9k of 5k, con un umbral de prueba de 5k" width="100%" />

[Documentación →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Lleva lo que `/clear` deja atrás

El relevo guarda el `/goal` palabra por palabra, cada tarea programada y cada comando o agente que sigue en segundo plano. El cambio espera a los subagentes aún pendientes o en ejecución; **Cambiar de todos modos** salta la espera.

<img src="docs/assets/wait.png" alt="Después de /relay, la banda espera a que 1 agente termine antes de guardar el relevo, con un botón Cancel, mientras el subagente sigue en ejecución" width="100%" />

[Documentación →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### Ninguna llamada de red

Por defecto, los relevos quedan en una carpeta de tu perfil de usuario, fuera del repositorio, y el plugin borra sus propios archivos de la carpeta predeterminada después de 7 días.

[Documentación →](docs/how-it-works.md#privacy)

</td>
</tr>
</table>

<!-- s:install -->
## Instalación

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
<summary>Por checkout local</summary>

Clona el repositorio y ejecuta los comandos en su raíz:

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

Requiere Python 3.9 o posterior como `python3` en el `PATH`. En Codex, revisa y aprueba los hooks del plugin en `/hooks`; hasta entonces Codex los ignora. Si vienes de la 0.2.1, sigue antes los [pasos de migración](docs/faq.md#how-do-i-upgrade-from-021).

En Claude Code el nombre técnico es `sync-relay`, con guion, que exigen la validación estricta y la sincronización de catálogos de Claude.ai. La marca, las carpetas y los manifiestos de Codex siguen siendo `sync_relay`.

<!-- s:quickstart -->
## Inicio rápido

```text
relay      el mensaje entero: el modelo guarda el relevo
/clear     solo sin el mod (en Codex, /new). La sesión nueva empieza con el relevo
```

Instala y abre una sesión como siempre: la sesión principal pasa a delegar. Cuando el contexto crezca, envía `relay`. En Claude Code con el mod, la sesión nueva se abre sola en cuanto se guarda el relevo; sin el mod, y en Codex, envía después `/clear` (en Codex, `/new`). En Claude Code, `/relay auto` hace todo el cambio solo en el punto de cambio.

<!-- s:commands -->
## Comandos

```text
# Claude Code, por el mod
/relay              guarda el relevo y abre la sesión nueva ahora
/relay auto         activa o desactiva el cambio automático (se recuerda entre sesiones)
/relay status       modo del bloqueo, auto, contexto, punto de cambio, carpeta de relevos
/relay learn        lee tu historial ahora y aprende el punto de cambio
/relay button       muestra u oculta el botón fijo (la línea de estado se queda)
/relay off          bloqueo apagado solo en esta sesión; también remind, on

# Escrito como el mensaje entero: Codex, y Claude Code sin el mod
relay               guarda el relevo; luego /clear (en Codex, /new)
relay learn         lo mismo que /relay learn
relay off           lo mismo que /relay off; también relay remind, relay on
```

<details>
<summary>Línea de estado, botón y modo de la sesión</summary>

Cualquier otro argumento muestra el uso. Los comandos escritos no distinguen mayúsculas y admiten `/` al inicio. La línea de estado se ve así: `sync-relay: auto desactivado · 45k de 150k`, el crecimiento sobre el piso de la sesión y luego el punto de cambio sobre el piso (o `midiendo`, `cambiando…`). El botón fijo muestra `relay auto: activado` / `desactivado`. El modo de la sesión sale solo de tu mensaje, nunca de una llamada a una herramienta; un prompt programado (`/loop`) no se distingue de uno escrito por ti.

</details>

<!-- s:how -->
## Cómo funciona

```mermaid
flowchart LR
    U["tu pedido"] --> M["sesión principal"]
    M -- "Agent, tareas, menú, lectura pequeña" --> M
    M -- "lectura, búsqueda, shell, escritura, web, MCP" --> X["denegada por PreToolUse"] --> S["subagente, según la tabla de delegación"]
    M -- "relay, o el punto de cambio" --> H["archivo de relevo, hasta 8.000 caracteres"]
    H -- "/clear o /new" --> N["sesión nueva: relevo + resumen"]
    M -- "/clear sin relevo, Claude Code" --> R["resumen: conteos + tareas abiertas"]
```

Al empezar la sesión, el plugin inyecta una tabla de delegación construida con tu configuración (cinco capas: consulta, juicio técnico, implementación, depuración difícil, plan). En `PreToolUse` deniega las herramientas de trabajo en la sesión principal interactiva; los subagentes y la automatización pasan, y si el plugin no logra saber en qué sesión está, no bloquea (falla abierto). `relay` le pide al modelo un relevo en Markdown en la carpeta de relevos; el `SessionStart` de la siguiente sesión lo toma una vez, en hasta 30 minutos (en Claude Code, después de `/clear` en el mismo proceso, o un relevo de Codex de la misma carpeta; en Codex, el más reciente de la misma carpeta), y lo pone primero en un contexto de como máximo 9.000 caracteres. El hook `Stop` (o la línea de estado del mod) avisa en el punto de cambio; el cambio espera a los subagentes aún pendientes o en ejecución. Reglas de entrega, privacidad y mediciones: [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuración

Un archivo JSON para las dos CLI. Por defecto está en `%APPDATA%\sync_relay\config.json` en Windows y en `~/.config/sync_relay/config.json` en los demás; `SYNC_RELAY_CONFIG` o `XDG_CONFIG_HOME` cambian el lugar. Todas las claves son opcionales. Solo recordatorios, con un cambio fijo en 150.000 tokens sobre el piso de la sesión:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

Un repositorio puede liberar sus propios comandos en `.claude/sync_relay.json`. Cada entrada tiene que ser UN comando simple, sin `|`, `;`, `&`, redirección, comilla invertida, `$`, comillas, barra invertida ni comodín ([detalles](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Claves principales y valores por defecto</summary>

| Clave | Por defecto | Qué hace |
|---|---|---|
| `mode` | `enforce` | `enforce` bloquea las herramientas de trabajo en la sesión principal, `remind` solo recuerda, `off` no hace ninguna de las dos cosas. |
| `threshold_tokens` | aprendido (150000 hasta que haya historial) | Crecimiento fijo que dispara el cambio; si lo escribes, gana al aprendido. |
| `adaptive` | `true` | Aprende el punto de cambio de tus transcripciones (solo números, local). |
| `auto` | `false` | Empezar con el cambio automático activado (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` o `es`. `auto` sigue el ajuste `language` de Claude Code y luego el sistema. |
| `recap` | `true` | `/clear` sin relevo (Claude Code) muestra conteos y tareas abiertas de la sesión que terminó. |
| `recap_context` | `false` | También pone ese resumen, marcado como historial, en el contexto de la sesión nueva, lo que lo envía al proveedor del modelo. |
| `read_commands` | una semilla pequeña | Comandos que la sesión principal bloqueada puede ejecutar (`git status`, `ls`, `cat` de un archivo pequeño...). Es un punto de partida: ajústalo. |

Todas las claves, valores por defecto y variables de entorno: [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agentes

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agente | Qué recibe | Comprobado |
|---|---|---|
| Claude Code 2.1.323 o posterior | hooks (bloqueo, tabla de delegación, relevo, aviso en `Stop`, resumen del `/clear`) y el mod: `/relay`, el botón auto, la línea de estado | solo pruebas: instalación y pruebas del mod en Windows en candidatos anteriores de la 0.3.0; sin validación en vivo del commit de la release |
| Codex CLI 0.172.0 | los mismos hooks salvo `SessionEnd`, después de aprobarlos en `/hooks`; `relay` escrito como mensaje, luego `/new`; sin mod y sin resumen cuando no hay relevo | solo pruebas: instalación y replay de los hooks en Windows en candidatos anteriores de la 0.3.0; sin validación en el TUI en vivo; la suite en Linux no corrió en el commit de la release |

Las suites de Python y del mod pasaron en Ubuntu 24.04.5 LTS bajo WSL2 en el commit anterior `81a6ef3`. Linux nativo fuera de WSL2 y macOS no se han verificado.

<!-- s:measurements -->
## Mediciones

Cada llamada a una herramienta pasa por un hook en Python. Por Git Bash en Windows, la mediana fue de 196 ms con el atajo `python3` de la Microsoft Store, y solo el arranque del intérprete tardó 115,6 ms con ese atajo frente a 25,5 ms con el Python de python.org. El inicio de sesión con el aprendiz tardó 0,215 s y 0,242 s en el percentil 90, en dos rondas.

<details>
<summary>Tabla completa y condiciones</summary>

| Medida | Resultado |
|---|---|
| Coste del hook `PreToolUse`, 50 llamadas por Git Bash en Windows, `python3` = atajo de la Microsoft Store | mediana de 196 ms (percentil 90 de 225 ms) |
| Solo el arranque del intérprete: atajo de la Store frente a Python de python.org | 115,6 ms frente a 25,5 ms |
| Inicio de sesión con el aprendiz, 60 ejecuciones reales de `SessionStart`, 300 transcripciones sintéticas (319 MB) | percentil 90 de 0,215 s y 0,242 s (0.1.1: 0,150 s y 0,202 s) |
| Qué conserva `/clear`, `claude -p` 2.1.329 | borra el `/goal`; conserva las tareas programadas y el trabajo en segundo plano |

</details>

<details>
<summary>Cómo calcula el aprendiz el precio de un cambio</summary>

Una sesión nueva no empieza de cero: en 7 ejecuciones de Claude Code 2.1.328 (`claude -p`, haiku y opus), un prefijo de unos 70.000 tokens salió casi todo de la caché, y entre 0 y unos 68.000 tokens se escribieron en caché en el primer mensaje. El aprendiz usa las razones de precio publicadas por los proveedores como aproximación del coste, mide el piso y el coste de apertura en la primera respuesta de cada sesión y elige el menor crecimiento, en pasos de 10.000, en el que el percentil 25 del ahorro cubre el coste del cambio (al menos 8 sesiones tienen que llegar). No medimos cómo pesan esos tokens las cuotas de suscripción. Fórmula, precios y supuestos: [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Límites

- El bloqueo mantiene al modelo en su tarea; no es un sandbox. Un subagente puede escribir cualquier archivo, incluido el archivo de modo de la sesión, y un prompt programado (`/loop`) puede enviar `relay off`. Más en [SECURITY.md](SECURITY.md).
- El bloqueo lee señales que las CLI no documentan (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, el `originator` y el `source` de Codex). Si una actualización de la CLI las oculta, el bloqueo queda apagado en esa sesión; si `agent_id` desaparece, los subagentes quedarían denegados: usa `SYNC_RELAY_MODE=off` hasta que se actualice el plugin.
- El resumen sin relevo es solo de Claude Code y tiene 0,9 s de los 1,5 s que `SessionEnd` reparte entre todos los hooks, así que una transcripción muy larga puede quedarse sin resumen. Solo lista tareas cuando la sesión tiene las herramientas de tareas; algunas sesiones empiezan sin ellas, así que actívalas en `~/.claude/settings.json` con `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- El relevo, y el resumen con `recap_context` activado, entran en el contexto de la sesión nueva y llegan al proveedor del modelo. Un relevo puede nombrar clientes o proyectos; por defecto queda en tu perfil de usuario, y Codex puede leer un relevo de Claude Code en la misma carpeta durante 30 minutos.
- El mod usa la API de mods de Claude Code, que está en acceso anticipado y puede cambiar.

<!-- s:docs -->
## Documentación

- [Cómo funciona](docs/how-it-works.md)
- [Configuración](docs/configuration.md)
- [Preguntas frecuentes](docs/faq.md)
- [README del plugin](plugins/sync_relay/README.md)
- [Changelog](CHANGELOG.md)
- [Política de seguridad](SECURITY.md)

<!-- s:contributing -->
## Cómo contribuir

Los bugs, ideas y preguntas son bienvenidos como [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose), con un formulario para cada uno; busca antes en las existentes. No se aceptan pull requests de fuera: un buen informe ayuda más que un parche que no podríamos fusionar ([CONTRIBUTING.md](CONTRIBUTING.md)). Las vulnerabilidades van en privado por [SECURITY.md](SECURITY.md), nunca en una issue pública. Agentes de código que trabajen aquí: lean [AGENTS.md](AGENTS.md).

<!-- s:license -->
## Licencia

MIT o Apache-2.0, a tu elección: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
