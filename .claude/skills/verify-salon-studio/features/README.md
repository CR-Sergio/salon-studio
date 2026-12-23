# Mapa de verificación de Salón Studio

Fuente mantenida para verificar el comportamiento que ve el usuario en el portal. Lee este índice antes de manejar la app y usa el archivo de la función como receta.

## Condiciones de partida

- Instancia levantada con `bash .claude/skills/verify-salon-studio/verify.sh up` (web 3011, API 8011, broker 8014, base `salon_e2e` recién sembrada). `up` también abre el Chromium de control-salon, que sigue vivo hasta `verify.sh down`.
- `verify.sh doctor` y `cs doctor` salen con 0 antes de empezar.
- Nunca manejes una instancia que no levantó esta corrida (la de `npm run dev` en 3000 es de MrM).

## Cómo se maneja: control-salon

Todas las recetas manejan la app con el CLI `control-salon`, desde la raíz del repo en Git Bash. No uses el navegador integrado ni scripts de Playwright sueltos. Cada llamada de Bash es un shell nuevo, así que define el atajo al principio de cada una:

```bash
cs() { node .claude/skills/verify-salon-studio/control-salon.mjs "$@"; }
```

- **Sesión y página.** La pestaña, la URL y las cookies sobreviven de un comando al siguiente. `cs login mariana|carlos|admin2|host` llena el formulario de `/login`. `cs logout` borra las cookies, pero no es "Cerrar sesión". `cs goto <ruta>` y `cs url` sirven para navegar.
- **Selectores.** Se usan con `click`, `fill --value`, `check`, `select --value` y `upload --file`: `--role R --name N`, `--text T`, `--label L`, `--title T` o `--css C`, más `--exact`, `--last` o `--nth N` (base 0).
  - `--within "<aria-label>"` acota la búsqueda a `[aria-label="…"]` exacto. Una región que toma su nombre de un heading (`aria-labelledby`, como la de fotos de recintos) no se encuentra así: acótala con `--label` o con `--css`.
- **Selects nativos.** `cs select (selector) --value <texto visible o value>` elige la opción de un `<select>` e imprime el value elegido (`elegido: CONTACTED`).
- **Diálogos y archivos.** Las confirmaciones son un diálogo de la app (`role=alertdialog`) con el título como `aria-label`: `cs click --within "<título>" --role button --name <botón> --exact` ("Archivar lead" → Archivar, "Archivar insumo" → Archivar, "Quitar foto" → Quitar, "Liberar fecha" → "Liberar fecha", "Render con advertencias" → "Adjuntar de todos modos"). Ya no hay `confirm()` nativo: `--accept-dialog` falla a propósito. `cs upload (--label L | --css C) --file <ruta desde la raíz>` elige el archivo.
- **Leer la pantalla.** `cs wait-text "<texto>"` espera un texto visible, hasta 30 s (una `<option>` oculta no cuenta: para el valor de un select usa `cs snapshot`). `cs reload` recarga la página sin imprimir su URL. `cs snapshot [--within R] [--path f]` da el árbol ARIA, que muestra `[disabled]`, `[checked]` y los valores. `cs screenshot --path f` guarda una captura.
- **WhatsApp.**
  - `cs sim-send <tel> "<texto>"` escribe como el cliente e imprime las respuestas del bot. Cada opción sale como `[id · título]`. `cs sim-send <tel> --reply-id ID --reply-title T` contesta un botón o una fila de lista.
  - `cs sim-read <tel> [--last N]` imprime el modo y los últimos mensajes.
  - `cs open-link <tel> propuesta|anfitrion` abre sin sesión el último enlace firmado que recibió ese teléfono, y no lo imprime. Con `--keep` conserva la sesión.
- **API como un usuario.**
  - `cs api-get <ruta> --as <usuario>` y `cs api-post <ruta> --as <usuario> [--json '{…}'] [--method PATCH|PUT|DELETE]`. La ruta va sin `/api/v1`. Imprimen el estado y el JSON. Con `--expr "d => …"` imprimen solo ese valor y fallan si la respuesta no es 2xx.
  - Para buscar en una lista sin adivinar los campos, usa `--expr "d => (d.items ?? d).find(x => JSON.stringify(x).includes('<texto>')).id"`.
  - Para pasar un id al siguiente comando: `LID=$(cs api-get … --expr "…")`. Las variables no pasan a la siguiente llamada de Bash: repite la consulta o guárdalas en `.verify-run/`.
  - `--as` admite mariana, carlos, admin2, host y plataforma. `--as plataforma` (y `cs login plataforma`) pasan el TOTP con la clave de `.verify-run/platform.json`, que guarda [acceso.md](acceso.md); si el código de esa ventana de 30 s ya se usó, esperan a la siguiente.
  - `--open "d => d.url"` abre sin sesión la URL que trae la respuesta, en esta instancia y sin imprimirla (por ejemplo, el enlace del anfitrión que da `POST /leads/<id>/host-access/resend`).
- **Módulos.** `cs module <MODULO> on|off [--as usuario]` cambia los módulos del salón de ese usuario con el token del dueño (ver el orden de corrida).

Lo que imprime control-salon sale sin tokens ni enlaces firmados (`/propuesta/•••`) y queda en `.verify-run/evidencia/control-salon/transcript.log`. Las capturas también tapan los enlaces firmados. **Ese transcript es la evidencia del punto 4** (comando y salida).


## Convenciones

- Usuarios del seed (contraseña `salon2026`): Mariana (ADMIN), Carlos (SALES), el ADMIN de Hacienda Demo (`admin2`).
- Roles y nombres accesibles (ARIA) antes que `--css`. Usa `--css` solo donde la receta dice que el campo no tiene nombre.
- Lo que crees en la corrida lleva un sufijo único (`Prueba <hora>`); el siguiente `up` recrea la base.
- Teléfonos del simulador: uno nuevo por corrida (`814` + 7 dígitos), nunca `8112345678`.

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
| [plataforma.md](plataforma.md) | `/plataforma`, `/plataforma/empresas/<id>`, `/plataforma/ia`, `/plataforma/whatsapp` | Empresas y su configuración, Procesamiento IA, WhatsApp por salón (dueño con TOTP) |
| [invitados-b03.md](invitados-b03.md) | B03 `/eventos/<id>/invitados` | Importar el .xlsx todo o nada, errores por fila, enviar invitaciones |
| [rsvp-whatsapp.md](rsvp-whatsapp.md) | C02, C03 en `/simulador-whatsapp` | Invitación, RSVP en 2 toques, pase QR con ubicación, reparto de platillos, baja |
| [panel-b01.md](panel-b01.md) | B01 `/eventos/<id>` | Contadores de personas y platillos que cambian sin recargar |
| [dudas-c04.md](dudas-c04.md) | C04 en `/simulador-whatsapp` | Mesa sin LLM, datos del evento, nota de alergia, aislamiento del bot comercial |
| [cierre-a10.md](cierre-a10.md) | A10 `/eventos/<id>/cierre` | Asistencia, excedente, consumos extra, saldo y cierre |
| [encuesta-c05.md](encuesta-c05.md) | C05 en `/simulador-whatsapp` y A10 | Encuesta del día siguiente, promedios, comentario y borrado a 90 días |
| [croquis-b02.md](croquis-b02.md) | B02 `/eventos/<id>/croquis` | Mesas y elementos a escala, pasillos, cupo, asignar por grupo, guardado y conflicto |
| [recepcion-d01-d03.md](recepcion-d01-d03.md) | App de recepción (3012), B01 y A10 | Escanear sin red, entrar por partes, pase usado, entrada a mano, sincronizar |
| [cancelacion.md](cancelacion.md) | A10, A04 y A06 | Cálculo del reembolso, aviso, fecha libre y registro del reembolso |

## Orden de corrida recomendado

Algunas recetas dependen del estado. Con una sola instancia, córrelas así:
1. [propuesta-b04.md](propuesta-b04.md) → anfitrión (**antes** de abrir el simulador o de usar `cs sim-send`; ver la receta).
2. [acceso.md](acceso.md) y [plataforma.md](plataforma.md) (activan el TOTP del dueño). **No corras `cs module` antes:** activa el TOTP por API y la alta desde la web ya no se puede hacer.
3. Las de solo lectura o datos nuevos: dashboard, crm-kanban, reglas, catálogo, recintos.
4. [simulador-whatsapp.md](simulador-whatsapp.md), luego [ficha-lead.md](ficha-lead.md), [cotizador.md](cotizador.md), B04 y [ambientacion.md](ambientacion.md), que necesitan la ventana de 24 h abierta. **El guion C01 aparta Salón Gran Imperial el 20/03/2027, la misma fecha y recinto que `COT-0001`.** Si C01 corre antes, B04 de `COT-0001` dice "La fecha ya no está disponible…", A03 lo marca en la cotización y su anticipo no pasa ("La fecha está apartada para otro prospecto") hasta liberar el apartado en [calendario.md](calendario.md). Corre el cotizador antes de C01, o libera la fecha primero.
5. Sprint 11, en este orden y con los teléfonos de los fixtures (`815550…`), que no chocan con los demás: [invitados-b03.md](invitados-b03.md) hasta "Enviar", [panel-b01.md](panel-b01.md) pasos 1 y 2 (deja B01 abierto), [rsvp-whatsapp.md](rsvp-whatsapp.md), [panel-b01.md](panel-b01.md) desde el paso 4 y [dudas-c04.md](dudas-c04.md). Usan el evento futuro del seed (Lucía Canales & Andrés Clariond, 12/12/2026).
6. Sprint 11b: [cancelacion.md](cancelacion.md) (cancela el evento de Fernanda Garza), [cierre-a10.md](cierre-a10.md) y [encuesta-c05.md](encuesta-c05.md).
7. Fase 4: [croquis-b02.md](croquis-b02.md) y [recepcion-d01-d03.md](recepcion-d01-d03.md).
8. [calendario.md](calendario.md) al final (libera el apartado del guion C01).

## Fuera del alcance de esta instancia

- El ai-pipeline (GPU): fotos que llegan a READY, la prueba de conexión de IA y el render real. Ver los gotchas de recintos y plataforma.
- Meta Cloud API real (prueba de conexión de WhatsApp).
- Cámara, llavero y almacenamiento de un teléfono real: la app de recepción corre aquí en su versión web.

