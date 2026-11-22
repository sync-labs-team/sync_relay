# sync_relay

[English](README.md) | [Português](README.pt-BR.md) | Español

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Version 0.3.0](https://img.shields.io/badge/version-0.3.0-informational) ![CLI: Claude Code | Codex (untested)](https://img.shields.io/badge/CLI-Claude%20Code%20%7C%20Codex%20(sin%20probar)-lightgrey)

Mantiene la sesión principal solo en la orquestación, envía el trabajo a subagentes y pasa una sesión larga a una nueva, con un archivo de relevo, antes de que el contexto salga caro.

## Instalación

Claude Code:

```sh
claude plugin marketplace add sync-labs-team/plugins
claude plugin install sync-relay@sync-labs
```

Codex (sin probar en una sesión real, ver [CLI compatibles](#cli-compatibles)):

```sh
codex plugin marketplace add sync-labs-team/plugins
codex plugin add sync-relay@sync-labs
```

Necesita Python 3.9 o superior como `python3`. En Claude Code el mismo plugin también añade el comando `/relay`, un botón y una línea de estado. Actualización, desinstalación y problemas frecuentes: [docs/faq.md](docs/faq.md) (en inglés).

## Puntos clave

- La sesión principal solo orquesta: lectura, búsqueda, shell, escritura, web y MCP van a un subagente, según una tabla de delegación que puedes editar. `claude -p` y `codex exec` nunca se bloquean.
- Una palabra, `relay`, guarda el estado del trabajo en un archivo, y la siguiente sesión en la misma carpeta empieza con él. El archivo incluye tu `/goal`, las tareas programadas y el trabajo en segundo plano, que `/clear` borraría o dejaría suelto.
- El punto de cambio automático sigue la ventana del modelo: 180k tokens con una ventana de 1M de Claude, 166k con 200K, 102k con un límite de 120k de Codex (primera respuesta en 30k tokens). Regla: [docs/how-it-works.md](docs/how-it-works.md).
- El hook cuesta unos 196 ms por llamada en Windows con el atajo `python3` de la Microsoft Store, y unos 26 ms de intérprete con el Python de python.org.
- 0 llamadas de red. Todo queda en tu perfil de usuario. El texto del relevo está limitado a 9.000 caracteres.
- 120 pruebas de los hooks y del script, 189 del mod de Claude Code.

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
| `/relay button` | Muestra u oculta el botón fijo `sync_relay auto: on/off` (en español dice `activado/desactivado`; en pt-BR, `ligado/desligado`). Se recuerda entre sesiones. La línea de estado se queda. |
| `/relay status` | Modo del bloqueo y de dónde viene (esta sesión, `SYNC_RELAY_MODE`, archivo de configuración, valor por defecto), auto, contexto actual, punto de cambio y su origen, carpeta de relevos. |
| `/relay learn` | Lee tu historial ahora y aprende el punto de cambio (igual que enviar el mensaje `relay learn`, que también vale en Codex). |
| `/relay off` | Bloqueo y recordatorios desactivados SOLO en esta sesión. Sin reiniciar. |
| `/relay remind` | Solo el recordatorio en esta sesión; no se bloquea nada. |
| `/relay on` | El bloqueo de vuelta en esta sesión. |
| `relay` | El mensaje completo. Igual que `/relay`, y es la forma de hacerlo en Codex (luego `/new`) o en Claude Code sin el mod. |
| `relay off`, `relay remind`, `relay on` | El mensaje completo (mayúsculas no importan, vale un `/` al inicio). Igual que los tres comandos de arriba; es la forma sin el mod y en Codex. Viene de tu mensaje, nunca de una llamada a herramienta; un prompt programado (`/loop`) no se distingue de uno que escribes tú. |

Cualquier otro argumento muestra el uso. La línea de estado, junto a la tuya, se ve así: `sync-relay: auto off · 45k of 150k` (o `measuring`, `switching…`).

## CLI compatibles

| CLI | Estado |
|---|---|
| Claude Code 2.1.323 o superior | Probado en Windows, versiones 2.1.328 y 2.1.329. Hooks y mod. |
| Codex CLI 0.170.0 | Se instala, y el hook se ejecutó directamente, sin modelo. Sin probar en una sesión real. Solo los hooks (el mod se ignora). Aprueba los hooks en `/hooks`. |
| macOS y Linux | Sin probar. |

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
| `handoff_dir` | por usuario | Dónde se guardan los archivos de relevo. |
| `routing` | ver docs | Agente, modelo y esfuerzo por capa y por CLI. |
| `allow_reads` | `true` | `false` desactiva la excepción de lectura de abajo. |
| `read_commands` | una semilla pequeña | Patrones de comando que la sesión principal bloqueada puede ejecutar. Es un punto de partida: ajústalo a tu contexto. |

Para desactivar el bloqueo en una sesión, escribe `/relay off` (o solo `relay off`). Sin reiniciar.

La sesión principal también puede ejecutar algunos comandos inofensivos (`git status`, `ls`, `cat` de un archivo pequeño...) y hacer `Read` de un archivo pequeño. Esa lista es solo una semilla en `read_commands`: cámbiala, amplíala o vacíala con `[]`. Un repositorio puede sumar la suya con `.claude/sync_relay.json`. La única regla fija: el comando entero tiene que ser UN comando simple, sin `|`, `;`, `&`, redirección, comilla invertida, `$`, salto de línea, comillas, barra invertida ni comodín, y la primera palabra de un patrón es literal. `cat`, `head` y `tail` solo leen un archivo regular existente dentro del límite de tamaño. Detalles: [docs/configuration.md](docs/configuration.md) (en inglés).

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

## Contribuir

Los informes de errores, ideas y preguntas van por [issues](https://github.com/Sync-Labs-team/sync_relay/issues/new/choose). No se aceptan pull requests de fuera. Ver [CONTRIBUTING.md](CONTRIBUTING.md).

## Seguridad

Informa de las vulnerabilidades en privado, mediante los avisos de seguridad del repositorio: [SECURITY.md](SECURITY.md).

## Licencia

MIT o Apache-2.0, a tu elección: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE). Notas de versión: [CHANGELOG.md](CHANGELOG.md).
