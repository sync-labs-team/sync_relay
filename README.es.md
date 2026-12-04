# sync_relay

[English](README.md) | [Português](README.pt-BR.md) | Español

![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue) ![Version 0.3.0](https://img.shields.io/badge/version-0.3.0-informational) ![CLI: Claude Code | Codex (validación pendiente)](https://img.shields.io/badge/CLI-Claude%20Code%20%7C%20Codex%20(validaci%C3%B3n%20pendiente)-lightgrey)

Mantiene la sesión principal solo en la orquestación, envía el trabajo a subagentes y pasa una sesión larga a una nueva, con un archivo de relevo, antes de que el contexto salga caro.

## Instalación

Ejecuta los comandos desde la raíz de este checkout.

Si vienes de la versión 0.2.1, sigue primero los [pasos de migración](docs/faq.md#how-do-i-upgrade-from-021), en especial si Codex ya ejecuta el hook independiente de setup.

Claude Code:

```sh
claude plugin marketplace add ./
claude plugin install sync-relay@sync-relay
```

Codex (falta validar este candidato por completo en una sesión real del TUI, ver [CLI compatibles](#cli-compatibles)):

```sh
codex plugin marketplace add .
codex plugin add sync_relay@sync_relay
```

Necesita Python 3.9 o superior como `python3` en el PATH. En Claude Code añade el comando `/relay`, un botón y una línea de estado. En Codex, revisa y aprueba los hooks en `/hooks`.

Claude Code acepta `sync_relay` desde un catálogo local. La advertencia del nombre hace fallar `claude plugin validate --strict`, y la sincronización de catálogos de Claude.ai exige guiones. Consulta el [FAQ](docs/faq.md) para actualizar o desinstalar el plugin.

## Puntos clave

- La sesión principal solo orquesta: lectura, búsqueda, shell, escritura, web y MCP van a un subagente, según una tabla de delegación que puedes editar. `claude -p` y `codex exec` nunca se bloquean.
- Una palabra, `relay`, guarda el estado del trabajo en un archivo, y la siguiente sesión en la misma carpeta empieza con él. El archivo incluye tu `/goal`, las tareas programadas y el trabajo en segundo plano, que `/clear` borraría o dejaría suelto.
- El plugin aprende el punto de cambio del historial local y lo limita antes de la compactación automática cuando conoce su umbral. El cálculo de costes y sus supuestos están en [docs/how-it-works.md](docs/how-it-works.md).
- El hook cuesta unos 196 ms por llamada en Windows con el atajo `python3` de la Microsoft Store, y unos 26 ms de intérprete con el Python de python.org.
- El plugin no hace llamadas de red. Los relevos quedan en tu perfil de usuario y tienen hasta 9.000 caracteres. El plugin borra sus propios relevos de la carpeta predeterminada después de siete días.
- `/clear` sin relevo (Claude Code): la pantalla muestra un encabezado con conteos y hasta 5 tareas abiertas (la app Remote Control pone un prefijo en cada línea) de la sesión que terminó. `"recap": false` lo apaga; `"recap_context": true` también lo pone, marcado como historial, en el contexto de la sesión nueva, lo que lo envía al proveedor del modelo. Codex no tiene este recap.

## Inicio rápido

1. Instala el plugin (arriba) y abre una sesión como siempre. La sesión principal pasa a delegar.
2. Cuando el contexto crezca, escribe la palabra `relay` sola como mensaje (en Claude Code, `/relay` también funciona). El modelo guarda el relevo.
3. Escribe `/clear` (en Codex, `/new`). La sesión nueva empieza con el relevo.

En Claude Code, `/relay` hace los pasos 2 y 3 por ti, y `/relay auto` los hace solo en el punto de cambio.

## Comandos

| Comando | Qué hace |
|---|---|
| `/relay` | Guarda el relevo y abre la sesión nueva ahora (Claude Code). |
| `/relay auto` | Activa o desactiva el cambio automático. Se recuerda entre sesiones. |
| `/relay button` | Muestra u oculta el botón fijo `sync_relay auto: activado` o `sync_relay auto: desactivado` (en: `on/off`; pt-BR: `ligado/desligado`). Se recuerda entre sesiones. La línea de estado se queda. |
| `/relay status` | Modo del bloqueo y de dónde viene (esta sesión, `SYNC_RELAY_MODE`, archivo de configuración, valor por defecto), auto, contexto actual, punto de cambio y su origen, carpeta de relevos. |
| `/relay learn` | Lee tu historial ahora y aprende el punto de cambio (igual que enviar el mensaje `relay learn`, que también vale en Codex). |
| `/relay off` | Bloqueo y recordatorios desactivados SOLO en esta sesión. Sin reiniciar. |
| `/relay remind` | Solo el recordatorio en esta sesión; no se bloquea nada. |
| `/relay on` | El bloqueo de vuelta en esta sesión. |
| `relay` | El mensaje completo. Igual que `/relay`, y es la forma de hacerlo en Codex (luego `/new`) o en Claude Code sin el mod. |
| `relay off`, `relay remind`, `relay on` | El mensaje completo (mayúsculas no importan, vale un `/` al inicio). Igual que los tres comandos de arriba; es la forma sin el mod y en Codex. Viene de tu mensaje, nunca de una llamada a herramienta; un prompt programado (`/loop`) no se distingue de uno que escribes tú. |

Cualquier otro argumento muestra el uso. La línea de estado, junto a la tuya, se ve así: `sync_relay: auto desactivado · 45k de 150k` (o `midiendo`, `cambiando…`).

## CLI compatibles

| CLI | Estado |
|---|---|
| Claude Code 2.1.323 o superior | Instalación local y pruebas del mod verificadas en Windows en candidatos anteriores de la 0.3.0. |
| Codex CLI 0.172.0 | Instalación local y replay de los hooks verificados en Windows en candidatos anteriores de la 0.3.0. Falta validar este candidato por completo en una sesión real del TUI. |
| Linux (Ubuntu 24.04.5 LTS en WSL2) | Las suites de Python y del mod pasaron en el commit anterior `81a6ef3`; este candidato aún requiere validación. |
| Linux nativo fuera de WSL2 y macOS | Sin verificar. |

En pruebas anteriores en vivo de Codex, el resumen del relevo recuperado apareció en el primer turno. No se ha verificado que aparezca antes del primer prompt.

## Configuración

Un archivo JSON para las dos CLI: `%APPDATA%\sync_relay\config.json` en Windows, `~/.config/sync_relay/config.json` en el resto. Todas las claves son opcionales. Todas las claves, valores por defecto y variables de entorno: [docs/configuration.md](docs/configuration.md) (en inglés).

| Clave | Por defecto | Qué hace |
|---|---|---|
| `mode` | `enforce` | `enforce` bloquea las herramientas de trabajo en la sesión principal, `remind` solo recuerda, `off` no hace ninguna de las dos cosas. |
| `threshold_tokens` | aprendido (150000 hasta haber historial) | Crecimiento fijo que dispara el cambio; si lo escribes, vale más que el aprendido. |
| `adaptive` | `true` | Aprende de tu propio historial el crecimiento que dispara el cambio (solo números, local). `false` vuelve a la regla fija. |
| `button` | `true` | Mostrar el botón fijo (Claude Code). |
| `auto` | `false` | Empezar con el cambio automático activado (Claude Code). |
| `lang` | `auto` | `auto`, `en`, `pt-BR` o `es`. Con `auto` el idioma sigue la clave `language` de Claude Code y después el sistema. Orden y detalles: [docs/configuration.md](docs/configuration.md). |
| `recap` | `true` | `/clear` sin relevo (Claude Code) muestra conteos y las tareas abiertas de la sesión que terminó. `false` no lee ni guarda nada. |
| `recap_context` | `false` | También pone ese recap, marcado como historial, en el contexto de la sesión nueva (va al proveedor del modelo). |
| `handoff_dir` | por usuario | Dónde se guardan los archivos de relevo. |
| `routing` | ver docs | Agente, modelo y esfuerzo por capa y por CLI. |
| `allow_reads` | `true` | `false` desactiva la excepción de lectura de abajo. |
| `read_commands` | una semilla pequeña | Patrones de comando que la sesión principal bloqueada puede ejecutar. Es un punto de partida: ajústalo a tu contexto. |

Para desactivar el bloqueo en una sesión, escribe `/relay off` (o solo `relay off`). Sin reiniciar.

La sesión principal también puede ejecutar algunos comandos inofensivos (`git status`, `ls`, `cat` de un archivo pequeño...) y hacer `Read` de un archivo pequeño. Esa lista es solo una semilla en `read_commands`: cámbiala, amplíala o vacíala con `[]`. Un repositorio puede sumar la suya con `.claude/sync_relay.json`. La única regla fija: el comando entero tiene que ser UN comando simple, sin `|`, `;`, `&`, redirección, comilla invertida, `$`, salto de línea, comillas, barra invertida ni comodín, y la primera palabra de un patrón es literal. `cat`, `head` y `tail` solo leen un archivo regular existente dentro del límite de tamaño. Detalles: [docs/configuration.md](docs/configuration.md) (en inglés).

### Herramientas de tareas en Claude Code

Algunas sesiones de Claude Code empiezan sin las herramientas de tareas (`TaskCreate`, `TaskUpdate`): por ejemplo, una sesión normal de terminal con un modelo más nuevo. El recap de `/clear` lista las tareas abiertas de la sesión que terminó, y `continuar` las recrea, así que los dos dependen de esas herramientas. Actívalas en `~/.claude/settings.json` (dentro del bloque `env`, si ya tienes uno) y abre una sesión nueva:

```json
{ "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" } }
```

Sin ellas el recap de `/clear` sin relevo muestra solo tu última petición, y, solo con `recap_context` activado (desactivado por defecto: el recap queda entonces solo en pantalla), el modelo escribe los pasos abiertos como una lista de texto en vez de tareas. Con el valor por defecto, `continuar` no recupera los pasos.

## Cómo funciona

```mermaid
flowchart LR
  A[Sesión principal] -->|herramientas de trabajo denegadas| B[Subagente]
  A -->|relay| C[Archivo de relevo]
  C -->|/clear o /new| D[Sesión nueva]
```

1. `PreToolUse` deniega las herramientas de trabajo en la sesión principal interactiva. Los subagentes y la automatización pasan.
2. Al empezar la sesión, el plugin inyecta una tabla de delegación construida con tu configuración.
3. `relay` le pide al modelo un relevo en Markdown, guardado en una carpeta de tu perfil de usuario.
4. En el punto de cambio, el hook `Stop` (o el mod) avisa de que toca cambiar. La siguiente sesión en la misma carpeta recibe el archivo una vez.
5. El cambio espera a los subagentes que aún no han informado.

Reglas, privacidad y mediciones: [docs/how-it-works.md](docs/how-it-works.md) (en inglés).

## Proyectos relacionados

- [Workflow Orchestration](https://github.com/barkain/claude-code-workflow-orchestration) divide el trabajo en tareas y las delega a agentes especializados. [claude-ctrl](https://github.com/juanandresgs/claude-ctrl) es un proyecto archivado de políticas de flujo de trabajo para Claude Code.
- [auto-handoff](https://github.com/obie/auto-handoff) guarda un relevo cuando una sesión queda inactiva. [Pass the Baton](https://github.com/not-modest/passthebaton) escribe y prueba documentos de relevo. sync_relay combina el bloqueo de delegación con un punto de cambio aprendido del historial local. Las mediciones enlazadas corresponden a sync_relay.

## Contribuir

Los informes de errores, ideas y preguntas van por [issues](https://github.com/Sync-Labs-team/sync_relay/issues/new/choose). No se aceptan pull requests de fuera. Ver [CONTRIBUTING.md](CONTRIBUTING.md).

## Seguridad

Informa de las vulnerabilidades en privado, mediante los avisos de seguridad del repositorio: [SECURITY.md](SECURITY.md).

## Licencia

MIT o Apache-2.0, a tu elección: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE). Notas de versión: [CHANGELOG.md](CHANGELOG.md).
