# Mockups de Salón Studio con Stitch

Genera en Google Stitch las 23 pantallas del sistema, con prompts sacados de los documentos del proyecto (Definición Operativa v1 y Requerimientos Técnicos v5) y de las correcciones de diseño.

## Primera vez
1. Instala Node.js LTS desde https://nodejs.org (si no lo tienes).
2. Doble clic en **generar.bat**.
3. Pega tu API key de Stitch cuando te la pida. Se guarda en `.env` en esta carpeta; no compartas ese archivo.
4. Déjalo corriendo. Cada pantalla tarda de 2 a 10 minutos, así que todo puede tomar entre 1 y 2 horas.

Si se cierra o se corta, vuelve a darle doble clic: **retoma donde se quedó**.

## Resultado
- `mockups/<pantalla>/screen.png`: imagen de la pantalla.
- `mockups/<pantalla>/screen.html`: código HTML/Tailwind (sirve de base para el frontend).
- En stitch.withgoogle.com aparece el proyecto "Salón Studio – Sistema de Eventos".
- `estado.json` guarda los IDs de Stitch; no lo borres.

## Pantallas
| Bloque | Pantallas |
|---|---|
| A · Portal admin/ventas (escritorio) | A01 Dashboard, A02 CRM, A03 Ficha del lead, A04 Calendario, A05 Visualizador IA, A06 Cotizador, A07 Reglas, A08 Catálogo, A09 Recintos, A10 Cierre del evento, A11 Estados vacíos/error |
| B · Anfitrión | B01 Panel (móvil), B02 Croquis de mesas, B03 Invitados, B04 Propuesta y pago (móvil) |
| C · WhatsApp (móvil) | C01 Bot comercial, C02 RSVP, C03 Pase QR, C04 Bot de dudas, C05 Encuesta |
| D · Recepción (móvil) | D01 Escáner QR, D02 Resultado, D03 Lista de llegadas |

## Otros comandos (en una terminal dentro de esta carpeta)
- `generar.bat A05`: regenera solo esa pantalla (o un bloque: `generar.bat C`).
- `editar.bat`: aplica los cambios escritos en `ediciones.mjs` sobre las pantallas existentes.
- `generar.bat --descargar`: vuelve a bajar todas las imágenes y HTML.
- `generar.bat --probar`: solo verifica que la llave funcione.
