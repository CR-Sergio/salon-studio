# Mapa de verificación de Salón Studio

Fuente mantenida para verificar el comportamiento que ve el usuario en el portal. Lee este índice antes de manejar la app y usa el archivo de la función como receta.

## Condiciones de partida

- Instancia levantada con `bash .claude/skills/verify-salon-studio/verify.sh up` (web 3011, API 8011, broker 8014, base `salon_e2e` recién sembrada).
- `verify.sh doctor` sale con 0 antes de empezar.
- Nunca manejes una instancia que no levantó esta corrida (la de `npm run dev` en 3000 es de MrM).

## Convenciones

- Entra por `/login` ("Correo electrónico", "Contraseña", botón "Entrar") con los usuarios del seed (contraseña `salon2026`): Mariana (ADMIN), Carlos (SALES).
- Roles y nombres accesibles (ARIA) antes que selectores CSS o posiciones.
- Comprobaciones por API: `POST http://127.0.0.1:8011/api/v1/auth/login` con el encabezado `X-Client-Type: native` devuelve `access_token` para `Authorization: Bearer`.
- Lo que crees en la corrida lleva un sufijo único (`Prueba <hora>`); el siguiente `up` recrea la base.

## Pruebas y omisiones

- Captura la acción y el estado que resulta, no solo la pantalla final, más una lectura por API del dato guardado.
- Anota con cada evidencia la función y la entrada usada.
- Si un camino no se puede alcanzar, repórtalo con el comando intentado y la condición que faltó; no lo des por verificado por otra entrada.

## Funciones

| Archivo | Pantalla | Qué cubre |
|---|---|---|
| [acceso.md](acceso.md) | `/login` | Login, cerrar sesión, TOTP y códigos de respaldo |
| [dashboard.md](dashboard.md) | A01 `/dashboard` | KPI, mes, próximos eventos y pagos |
| [crm-kanban.md](crm-kanban.md) | A02 `/crm` | Nuevo lead, mover etapas, filtros, recinto activo, próxima cita |
| [ficha-lead.md](ficha-lead.md) | A03 `/crm/<id>` | Expediente, citas, bitácora, archivar, conversación de WhatsApp, reenviar acceso del anfitrión |
| [calendario.md](calendario.md) | A04 `/calendario` | Apartados de 48 h, detalle del día, cotizar, liberar fecha |
| [cotizador.md](cotizador.md) | A06 `/cotizador/<id>` | Conceptos, enviar, aceptación, anticipo → WON, PDF y WhatsApp |
| [simulador-whatsapp.md](simulador-whatsapp.md) | `/simulador-whatsapp` | Bot comercial C01/C01b, RAG, pedir asesor |
| [propuesta-b04.md](propuesta-b04.md) | B04 `/propuesta/<token>` y `/anfitrion/acceso/<token>` | Ver y aceptar la propuesta sin sesión; acceso del anfitrión |
| [ambientacion.md](ambientacion.md) | A05 `/ambientacion` | Render (falso), adjuntar a cotización, enviar por WhatsApp |
| [reglas.md](reglas.md) | A07 `/reglas` | Pagos, cancelación, cupones, festivos, solo lectura para SALES |
| [catalogo.md](catalogo.md) | A08 `/catalogo` | Insumos: alta, SKU duplicado, disponible en cotizador, archivar |
| [recintos.md](recintos.md) | `/recintos` | Recintos con coordenadas y aforos; fotos por zona |
| [plataforma.md](plataforma.md) | `/plataforma`, `/plataforma/ia`, `/plataforma/whatsapp` | Salones y módulos, Procesamiento IA, WhatsApp por salón (dueño con TOTP) |

## Orden de corrida recomendado

Algunas recetas dependen del estado. Con una sola instancia, córrelas así:
1. [propuesta-b04.md](propuesta-b04.md) → anfitrión (**antes** de abrir el simulador; ver la receta).
2. [acceso.md](acceso.md) y [plataforma.md](plataforma.md) (activan el TOTP del dueño).
3. Las de solo lectura o datos nuevos: dashboard, crm-kanban, reglas, catálogo, recintos.
4. [simulador-whatsapp.md](simulador-whatsapp.md), luego [ficha-lead.md](ficha-lead.md), [cotizador.md](cotizador.md), B04 y [ambientacion.md](ambientacion.md), que necesitan la ventana de 24 h abierta.
5. [calendario.md](calendario.md) al final (libera el apartado del guion C01).

## Fuera del alcance de esta instancia

- El ai-pipeline (GPU): fotos que llegan a READY, la prueba de conexión de IA y el render real. Ver los gotchas de recintos y plataforma.
- Meta Cloud API real (prueba de conexión de WhatsApp).
- App móvil, invitados, croquis 2D y check-in QR: Fase 4, todavía no existen.
