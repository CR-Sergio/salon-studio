# Flujo de desarrollo

De la idea a la demo, en orden. Las reglas del producto y los comandos están en [`CLAUDE.md`](../CLAUDE.md); aquí solo va el recorrido.

| Paso | Qué se hace | Está listo cuando |
|---|---|---|
| 1. Pedido | Una función nueva sale del SRS, de la Definición Operativa o de una propuesta aprobada en [`DECISIONES.md`](DECISIONES.md). Un error se registra como issue de GitHub con pasos, esperado y actual | Se sabe qué documento o issue lo respalda. Si falta una decisión, queda como *pendiente* y se le pregunta a MrM |
| 2. Entorno | `bash scripts/setup.sh` la primera vez y cuando cambien las dependencias; solo repara lo que falte. En un hilo de claude.ai se empieza con `cd /home/user/salon-studio && bash scripts/session-start.sh` | `bash scripts/deps.sh status` no marca errores |
| 3. Rama | Una rama por tarea, desde `origin/main` al día (ver «Ramas») | La rama no mezcla tareas |
| 4. Cambio | Error: primero la prueba que falla y después el arreglo. Función: con sus pruebas y la referencia al documento (`# SRS §4 LEADS`). Antes de cada commit, `/pstack:deslop` y `/pstack:no-comments`. Commits pequeños en español | Las pruebas de lo que tocaste pasan |
| 5. Gate local | `bash scripts/check.sh`. Si tocaste una pantalla o una ruta, también la skill `verify-salon-studio` | `TODO EN VERDE` y se sabe dónde quedó la evidencia |
| 6. Revisión | `/pstack:thermos`. Si el cambio lo escribió un subagente, el agente `verifier` repite el gate en limpio. En zona roja (la lista está en `CLAUDE.md`), además, el agente `reviewer` | No queda ningún hallazgo confirmado sin resolver. Si la revisión cambió código, se repite el paso 5 |
| 7. PR | Contra `main`, con la plantilla de `.github/pull_request_template.md`. Cierra sus issues con `Closes #N` | CI en verde, con el recorrido en iPad si tocaste `apps/mobile` |
| 8. Integración | MrM revisa y une el PR con un *merge commit*. Un agente no une PRs por su cuenta | `main` vuelve a pasar CI |
| 9. Demo | En la PC de la demo: `git switch main && git pull && bash deploy/demo/up.sh`. Conserva los datos | El enlace de la demo muestra el cambio |

Producción todavía no tiene despliegue: lo que falta está en el [README, §9](../README.md#9-lo-que-falta-programar).

## Ramas

| Quién trabaja | Rama | Cómo llega a `main` |
|---|---|---|
| Un hilo de claude.ai | `claude/project-thread-<id>`, que asigna la plataforma | PR directo. Si el PR ya se unió, la siguiente tarea vuelve a salir de `origin/main` |
| Un subagente (`implementer`, `fixer`) | `agent/<id>-<slug>`, en su propio worktree | El hilo que lo lanzó revisa sus commits y los integra en su rama |
| Una persona | `agent/<slug>` | PR directo |

## Protección de `main`

GitHub no protege `main` por sí solo: se activa en [Settings → Rules → New branch ruleset](https://github.com/CR-Sergio/salon-studio/settings/rules/new?target=branch&enforcement=active), con la cuenta dueña del repositorio.

- Rama: la predeterminada (`main`).
- *Require a pull request before merging*, con 0 aprobaciones: GitHub no deja que alguien apruebe su propio PR.
- *Require status checks to pass*: `check fast (VM sin Docker)` y `check full (Docker)`. Si un job cambia de nombre en `ci.yml`, se cambia también aquí y en GitHub, o los PRs se quedan esperando. El del iPad no, porque solo corre cuando cambia `apps/mobile` y dejaría esperando a los demás PRs.
- *Block force pushes* y *Restrict deletions*.
