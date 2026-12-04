<div align="center">

<img src="docs/assets/logo.svg" alt="Logo de sync_relay" width="88" />

# sync_relay

[English](README.md) | [Português](README.pt-BR.md) | Español

**Orquestación de agentes con continuidad entre sesiones.** Tanto en Claude Code como en Codex, la sesión principal planifica y delega el trabajo en subagentes. Cuando el contexto crece, un archivo de relevo permite continuar el trabajo en una nueva sesión.

<a href="https://github.com/sync-labs-team/sync_relay/releases/latest"><img src="https://img.shields.io/github/v/release/sync-labs-team/sync_relay?style=flat&color=E84524&label=release" alt="Última versión" /></a>
<a href="#licencia"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat" alt="Licencia: MIT o Apache-2.0" /></a>
<img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux%20(WSL2)-4493F8?style=flat" alt="Probado en Windows y en Linux bajo WSL2" />
<br />
<img src="https://img.shields.io/badge/made%20with-Python%203.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Hecho con Python 3.9 o posterior" />
<img src="https://img.shields.io/badge/network-no%20calls-111111?style=flat" alt="Sin llamadas de red" />
<img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat&logo=claude&logoColor=white" alt="Plugin para Claude Code" />
<img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat" alt="Plugin para Codex" />

**[Instalación](#instalación) · [Inicio rápido](#inicio-rápido) · [Documentación](#documentación) · [Sitio web](https://relay.synclabs.team)**

<img src="docs/assets/demo.svg" alt="Una sesión principal de Claude Code intenta leer un archivo, pero sync_relay bloquea la lectura y el trabajo se delega en un subagente; con el cambio automático activado, se alcanza el punto de cambio en la línea de estado, la barra de aviso muestra una cuenta regresiva de 15 segundos, se guarda el relevo y se abre automáticamente una sesión nueva, que muestra el resumen del relevo, cuántos próximos pasos y elementos pendientes hay, junto con el aviso de bloqueo" width="880" />

</div>

<!-- s:why -->
## Por qué usarlo

Cuando la sesión principal ejecuta directamente el trabajo, su contexto se llena con el contenido de archivos y la salida de comandos. Todo ese contenido se vuelve a leer en cada turno posterior. La compactación automática lo resume en un momento que tú no controlas. `/clear` permite empezar de cero, pero comprobamos en Claude Code 2.1.329 que elimina el `/goal` activo. Las tareas programadas y el trabajo en segundo plano siguen ejecutándose sin que la nueva sesión tenga constancia de ellos.

Con sync_relay, la sesión principal conserva el plan y coordina el reparto del trabajo. En ella se bloquean las lecturas, búsquedas, comandos de shell, escrituras y llamadas web o MCP, salvo una breve lista de lecturas que puedes configurar. El trabajo se delega en un subagente seleccionado según una tabla de delegación. El subagente trabaja en su propio contexto y devuelve un informe. Cuando el contexto crece a pesar de ello, basta con escribir `relay` para guardar el estado del trabajo en un archivo de relevo. Si se cumplen las [condiciones para cargar el relevo](docs/how-it-works.md), la siguiente sesión se inicia con ese archivo, tanto en Claude Code como en Codex. El punto de cambio se calcula a partir de tu historial y, si se conoce el límite, se sitúa antes de la compactación automática. Esta organización tiene un costo: cada llamada a una herramienta pasa por un hook en Python (mediana de 196 ms en Windows con el acceso directo `python3` de la Microsoft Store; 25,5 ms de arranque del intérprete de Python de python.org). Además, el bloqueo afecta a herramientas que a veces necesitas usar en la sesión principal. Por eso puedes desactivarlo solo en esa sesión con `/relay off` ([detalles](docs/how-it-works.md)).

Proyectos relacionados: [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide el trabajo en tareas para agentes especializados; [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) es un proyecto archivado de políticas de flujo de trabajo; [auto-handoff](https://github.com/obie/auto-handoff) guarda el relevo cuando la sesión queda inactiva; y [Pass the Baton](https://github.com/not-modest/passthebaton) genera y prueba documentos de relevo. sync_relay combina un bloqueo que obliga a delegar con un punto de cambio calculado a partir del historial local.

<!-- s:highlights -->
## Destacados

<table>
<tr>
<td width="50%" valign="top">

### La sesión principal planifica y delega las tareas

En la sesión principal interactiva se bloquean las lecturas, búsquedas, comandos de shell, escrituras y llamadas web o MCP, con excepción de una breve lista de lecturas que puedes configurar. Estas tareas se delegan en un subagente según una tabla de delegación editable. Por defecto, `claude -p` y `codex exec` no se bloquean.

<img src="docs/assets/lock.png" alt="Sesión principal de Claude Code: el hook de sync_relay deniega la llamada Edit, y el modelo pasa la corrección a un subagente en segundo plano" width="100%" />

[Cómo funciona →](docs/how-it-works.md#the-lock)

</td>
<td width="50%" valign="top">

### Una palabra para cambiar de sesión

Escribe `relay`. El modelo guarda un relevo de hasta 8.000 caracteres. La siguiente sesión, abierta mediante el mod o con `/clear` (en Codex, `/new`), carga ese relevo si se cumplen las [condiciones para cargar el relevo](docs/how-it-works.md). Claude Code y Codex pueden cargar el relevo del otro durante 30 minutos si trabajan en la misma carpeta.

<img src="docs/assets/handoff.png" alt="Después de /relay, se abre automáticamente una nueva sesión de Claude Code y muestra el resumen del relevo, cuántos próximos pasos y elementos pendientes hay, junto con el aviso de bloqueo" width="100%" />

[Documentación →](docs/how-it-works.md#the-handoff)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Un resumen fácil de leer en el teléfono

Desde la versión 0.3.0, después de `/clear` la nueva sesión muestra dos o tres líneas breves, una por sección, porque la aplicación Remote Control añade un prefijo a cada línea. Ejemplo sin relevo (Claude Code):

<img src="docs/assets/recap.png" alt="Después de /clear sin relevo, la nueva sesión muestra los recuentos de la sesión anterior, la lista de tareas abiertas, con la tarea en curso al principio y el aviso del bloqueo" width="100%" />

[Documentación →](docs/how-it-works.md#the-handoff)

</td>
<td width="50%" valign="top">

### Punto de cambio basado en tu historial

El plugin consulta la cantidad de tokens de tus transcripciones locales y determina en qué punto conviene cambiar de sesión. Si no especificas `threshold_tokens`, el plugin aplica un mínimo de 150.000 tokens de crecimiento al valor estimado. El punto de cambio se limita a un valor inferior al umbral de compactación automática: `piso + min(D, 0.8 x (C - piso))`. En Claude Code con el mod, la barra de aviso propone el cambio al llegar a ese punto y, si el modo automático está activado (`/relay auto`), cambia de sesión sin intervención del usuario.

<img src="docs/assets/banner.png" alt="Barra de aviso al superar el punto de cambio, con Switch session, Later y el botón de cambio automático; la línea de estado dice sync-relay: auto off · 9k of 5k, con un umbral de prueba de 5k" width="100%" />

[Documentación →](docs/how-it-works.md#the-switch-point)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Conserva lo que `/clear` deja atrás

El relevo conserva el `/goal` íntegro, todas las tareas programadas y cada comando o agente que continúa en ejecución en segundo plano. Antes de cambiar de sesión, se espera a los subagentes que aún están pendientes o en ejecución; **Cambiar de todos modos** permite omitir esa espera.

<img src="docs/assets/wait.png" alt="Después de /relay, la barra de aviso indica que espera a que termine 1 agente antes de guardar el relevo y ofrece el botón Cancel; el subagente sigue en ejecución" width="100%" />

[Documentación →](docs/how-it-works.md#the-safe-switch)

</td>
<td width="50%" valign="top">

### Sin llamadas de red

Por defecto, los relevos se guardan en una carpeta de tu perfil de usuario, fuera del repositorio. Transcurridos 7 días, el plugin elimina sus propios archivos de la carpeta predeterminada.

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
<summary>Desde una copia local del repositorio</summary>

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

Requiere Python 3.9 o posterior, disponible como `python3` en el `PATH`. En Codex, revisa y aprueba los hooks del plugin en `/hooks`; hasta entonces, Codex los ignora. Si estás actualizando desde la versión 0.2.1, sigue primero los [pasos de migración](docs/faq.md#how-do-i-upgrade-from-021).

En Claude Code, el nombre técnico es `sync-relay`, con guion, tal como exigen la validación estricta y la sincronización del catálogo de Claude.ai. El nombre del producto, las carpetas y los manifiestos de Codex conservan la forma `sync_relay`.

<!-- s:quickstart -->
## Inicio rápido

```text
relay      el mensaje entero: el modelo guarda el relevo
/clear     solo sin el mod (en Codex, /new). La sesión nueva empieza con el relevo
```

Instala el plugin y abre una sesión como siempre. A partir de ese momento, la sesión principal delega el trabajo. Cuando el contexto crezca, envía `relay`. En Claude Code con el mod, la nueva sesión se abre automáticamente en cuanto se guarda el relevo. Si usas Claude Code sin el mod, envía después `/clear`; en Codex, utiliza `/new`. En Claude Code, `/relay auto` automatiza todo el proceso al llegar al punto de cambio.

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

Si se usa cualquier otro argumento, se muestran las instrucciones de uso. Los comandos escritos como mensajes no distinguen entre mayúsculas y minúsculas y admiten `/` al inicio. La línea de estado, por ejemplo `sync-relay: auto desactivado · 45k de 150k`, indica cuánto ha crecido el contexto y cuál es el punto de cambio; ambos valores se expresan respecto al contexto inicial de la sesión (o se muestra `midiendo`, `cambiando…`). El botón fijo muestra `relay auto: activado` / `desactivado`. El modo de la sesión solo responde a tu mensaje, nunca a una llamada a una herramienta; no se puede distinguir un prompt programado (`/loop`) de uno escrito por ti.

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

Al iniciar la sesión, el plugin inyecta una tabla de delegación generada a partir de tu configuración (cinco niveles: consulta, criterio técnico, implementación, depuración compleja y planificación). En `PreToolUse` bloquea las herramientas de trabajo en la sesión principal interactiva, pero permite su uso en subagentes y procesos de automatización. Si no puede identificar la sesión, no bloquea las herramientas (fail-open). `relay` pide al modelo que guarde un archivo de relevo en Markdown en la carpeta de relevos. El hook `SessionStart` de la siguiente sesión lo carga una sola vez, dentro de un plazo de 30 minutos: en Claude Code, después de `/clear` en el mismo proceso o si se trata de un relevo de Codex de la misma carpeta; en Codex, se carga el relevo más reciente de la misma carpeta. El relevo se antepone al resto del contenido que se añade al contexto, de un máximo de 9.000 caracteres. El hook `Stop` (o la línea de estado del mod) avisa al llegar al punto de cambio. Antes de cambiar de sesión, se espera a los subagentes que aún estén pendientes o en ejecución. Condiciones para cargar el relevo, privacidad y mediciones: [docs/how-it-works.md](docs/how-it-works.md).

<!-- s:configuration -->
## Configuración

Ambas CLI utilizan un mismo archivo JSON. La ruta predeterminada es `%APPDATA%\sync_relay\config.json` en Windows y `~/.config/sync_relay/config.json` en los demás sistemas. Puedes cambiarla con `SYNC_RELAY_CONFIG` o `XDG_CONFIG_HOME`. Todas las claves son opcionales. Ejemplo en modo de solo recordatorio, con un punto de cambio fijo de 150.000 tokens por encima del contexto inicial de la sesión:

```json
{
  "mode": "remind",
  "threshold_tokens": 150000
}
```

Un repositorio puede autorizar sus propios comandos en `.claude/sync_relay.json`. Cada entrada debe contener un único comando simple, sin `|`, `;`, `&`, redirección, comilla invertida, `$`, comillas, barra invertida ni comodín ([detalles](docs/configuration.md#what-the-lock-lets-through)):

```json
{ "allowed_commands": ["cargo xtask ci", "cargo xtask ci *"] }
```

<details>
<summary>Claves principales y valores por defecto</summary>

| Clave | Por defecto | Qué hace |
|---|---|---|
| `mode` | `enforce` | `enforce` bloquea las herramientas de trabajo en la sesión principal, `remind` solo muestra recordatorios, `off` no hace ninguna de las dos cosas. |
| `threshold_tokens` | calculado a partir del historial (al menos 150000) | Incremento fijo del contexto que activa el cambio. Si lo especificas, tiene prioridad sobre el valor calculado. |
| `adaptive` | `true` | Calcula el punto de cambio a partir de tus transcripciones (solo datos numéricos, procesados localmente). |
| `auto` | `false` | Inicia la sesión con el cambio automático activado (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` o `es`. Con `auto`, se usa el ajuste `language` de Claude Code o, en su defecto, el del sistema. |
| `recap` | `true` | `/clear` sin relevo (Claude Code) muestra los recuentos y las tareas abiertas de la sesión anterior. |
| `recap_context` | `false` | También incorpora ese resumen al contexto de la nueva sesión, marcado como historial, por lo que llega al proveedor del modelo. |
| `read_commands` | una lista inicial breve | Comandos que se permiten en la sesión principal cuando el bloqueo está activo (`git status`, `ls`, `cat` de un archivo pequeño...). Puedes modificar esta lista inicial. |

Todas las claves, valores por defecto y variables de entorno: [docs/configuration.md](docs/configuration.md).

</details>

<!-- s:agents -->
## Agentes

<a href="https://docs.anthropic.com/en/docs/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=for-the-badge&logo=claude&logoColor=white" alt="Claude Code" /></a>
<a href="https://github.com/openai/codex"><img src="https://img.shields.io/badge/Codex-plugin-111111?style=for-the-badge" alt="Codex" /></a>

| Agente | Integración | Verificación |
|---|---|---|
| Claude Code 2.1.323 o posterior | hooks (bloqueo, tabla de delegación, relevo, aviso en `Stop`, resumen de `/clear`) y el mod: `/relay`, el botón de cambio automático y la línea de estado | solo pruebas: instalación y pruebas del mod en Windows con versiones candidatas anteriores de la 0.3.0; sin probar en una sesión real el commit de esta versión publicada |
| Codex CLI 0.172.0 | los mismos hooks salvo `SessionEnd`, después de aprobarlos en `/hooks`; `relay` escrito como mensaje, luego `/new`; sin mod y sin resumen cuando no hay relevo | solo pruebas: instalación y reproducción de los hooks en Windows con versiones candidatas anteriores de la 0.3.0; sin pruebas en sesiones reales de la TUI; no se ejecutó la suite de Linux en el commit de esta versión publicada |

Las suites de pruebas de Python y del mod se completaron correctamente en Ubuntu 24.04.5 LTS bajo WSL2 en el commit anterior `81a6ef3`. Linux nativo fuera de WSL2 y macOS no se han verificado.

<!-- s:measurements -->
## Mediciones

Cada llamada a una herramienta pasa por un hook en Python. En Git Bash para Windows, la mediana fue de 196 ms con el acceso directo `python3` de la Microsoft Store. Solo el arranque del intérprete tardó 115,6 ms con ese acceso directo, frente a 25,5 ms con Python de python.org. En dos series de mediciones, el inicio de sesión con el cálculo adaptativo del punto de cambio registró tiempos de 0,215 s y 0,242 s en el percentil 90.

<details>
<summary>Tabla completa y condiciones</summary>

| Medida | Resultado |
|---|---|
| Costo del hook `PreToolUse`, 50 llamadas desde Git Bash en Windows, `python3` = acceso directo de la Microsoft Store | mediana de 196 ms (percentil 90 de 225 ms) |
| Solo el arranque del intérprete: acceso directo de la Store frente a Python de python.org | 115,6 ms frente a 25,5 ms |
| Inicio de sesión con el cálculo adaptativo del punto de cambio, 60 ejecuciones reales de `SessionStart`, 300 transcripciones sintéticas (319 MB) | percentil 90 de 0,215 s y 0,242 s (0.1.1: 0,150 s y 0,202 s) |
| Qué conserva `/clear`, `claude -p` 2.1.329 | borra el `/goal`; conserva las tareas programadas y el trabajo en segundo plano |

</details>

<details>
<summary>Cómo se estima el costo de cambiar de sesión</summary>

Una sesión nueva no empieza de cero: en 7 ejecuciones de Claude Code 2.1.328 (`claude -p`, haiku y opus), un prefijo de unos 70.000 tokens procedía casi íntegramente de la caché. Al procesar el primer mensaje, se escribieron en caché entre 0 y unos 68.000 tokens. El cálculo adaptativo utiliza las proporciones entre las tarifas publicadas por los proveedores para estimar el costo. Mide el tamaño inicial del contexto y el costo de iniciar la sesión a partir de la primera respuesta de cada sesión. Luego, en incrementos de 10.000 tokens, identifica el menor incremento del contexto para el que el percentil 25 de los ahorros cubre el costo del cambio (al menos 8 sesiones deben alcanzar ese crecimiento). No medimos cómo se contabilizan esos tokens en las cuotas de suscripción. Fórmula, precios y supuestos: [docs/how-it-works.md](docs/how-it-works.md#does-the-switch-pay-off).

</details>

<!-- s:limits -->
## Límites

- El bloqueo sirve para que el modelo se limite a su función de coordinación; no es un sandbox. Un subagente puede escribir cualquier archivo, incluido el archivo de modo de la sesión, y un prompt programado (`/loop`) puede enviar `relay off`. Más en [SECURITY.md](SECURITY.md).
- El bloqueo depende de señales no documentadas por las CLI (`CLAUDE_CODE_ENTRYPOINT`, `agent_id`, el `originator` y el `source` de Codex). Si tras una actualización de la CLI esas señales dejan de estar disponibles, el bloqueo queda desactivado en esa sesión. Si desaparece `agent_id`, se bloquearía a los subagentes: usa `SYNC_RELAY_MODE=off` hasta que se actualice el plugin.
- El resumen sin relevo solo está disponible en Claude Code. Dispone de 0,9 s de los 1,5 s que `SessionEnd` comparte entre todos los hooks, por lo que es posible que no se genere el resumen de una transcripción muy larga. Solo se enumeran las tareas si la sesión dispone de las herramientas de gestión de tareas. Algunas sesiones se inician sin ellas; puedes activarlas en `~/.claude/settings.json` con `{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }`.
- El relevo y, si `recap_context` está activado, el resumen se incorporan al contexto de la nueva sesión y llegan al proveedor del modelo. Un relevo puede contener nombres de clientes o proyectos. Por defecto, se guarda en tu perfil de usuario; Codex puede leer un relevo de Claude Code durante 30 minutos si trabaja en la misma carpeta.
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

Puedes informar de errores, proponer ideas o plantear preguntas mediante las [issues](https://github.com/sync-labs-team/sync_relay/issues/new/choose). Hay un formulario para cada caso; consulta antes las issues existentes. No se aceptan pull requests externos: un buen informe es más útil que un parche que no podríamos integrar ([CONTRIBUTING.md](CONTRIBUTING.md)). Comunica las vulnerabilidades en privado según [SECURITY.md](SECURITY.md), nunca en una issue pública. Los agentes de programación que trabajen en este repositorio deben leer [AGENTS.md](AGENTS.md).

<!-- s:license -->
## Licencia

Puedes elegir entre las licencias MIT y Apache-2.0: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
