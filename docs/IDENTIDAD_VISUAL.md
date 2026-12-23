# Identidad visual · Salón Studio ("Haute Hospitality Atelier")

La base son los mockups de `mockups-stitch/mockups/`. Cada HTML de Stitch trae su propia paleta con pequeñas variaciones; **estos tokens son los oficiales** y los que se ponen en `tailwind.config`.

## Colores
| Token | Hex | Uso |
|---|---|---|
| `background` | `#F9F9F6` | Fondo general |
| `surface` | `#FFFFFF` | Tarjetas |
| `surface-low` | `#F4F4F1` | Superficies secundarias, inputs |
| `surface-high` | `#E8E8E5` | Separadores, hover |
| `on-surface` | `#1A1C1B` | Texto principal |
| `on-surface-variant` | `#44474C` | Texto secundario |
| `outline` | `#C5C6CC` | Bordes |
| `navy` | `#121C2A` | Menú lateral, botón secundario oscuro, estado "Confirmado" |
| `gold` | `#7B5811` | CTA principal, acentos, ítem activo |
| `gold-soft` | `#FDCD7C` | Badges (texto `#78550E`), estado "Apartado tentativo" |
| `success` | `#1E7A4C` | Estados OK (fondo `#E3F4EA`) |
| `error` | `#BA1A1A` | Errores, vencidos (fondo `#FFDAD6`) |
| `whatsapp` | `#25D366` | Solo en botones "Enviar por WhatsApp" |
| Recepción (modo oscuro) | fondo `#0E1420`, verde válido `#1F8A4C`, rojo inválido `#B3261E` | App de puerta (D01-D03) |

**Por empresa (DEC 23/12/2026).** `navy`, `gold`, `gold-soft` y el texto sobre `gold-soft` son variables CSS: cada empresa puede tener los suyos y estos valores son los de Salón Studio, que se usan en `/login`, `/plataforma` y en toda empresa sin marca propia. El core-api corrige los colores que no cumplen contraste AA. Los demás tokens no cambian.

## Tipografía
- **Playfair Display** (600): solo para el título de cada página y las cifras grandes de resumen.
- **Plus Jakarta Sans**: todo lo demás. Cuerpo 14 px, tarjetas 16 px semibold, etiquetas 12 px (mínimo absoluto).
- Íconos: **Material Symbols Outlined**.

## Forma
- Radio de 12 px en tarjetas y 8 px en botones e inputs; badges tipo píldora.
- Sombras muy sutiles; mucho espacio en blanco.
- Botones táctiles de 44 px mínimo en móvil. Contraste WCAG AA.

## Layout del portal (escritorio)
- Menú lateral fijo **azul noche** de 260 px: logotipo "SALÓN STUDIO / BANQUETERÍA & GALAS", botón dorado "+ Nuevo Lead", secciones OPERACIONES (Dashboard, Eventos, CRM de Leads, Cotizador, Calendario, Ambientación IA) y CONFIGURACIÓN (Reglas de Negocio, Catálogo de Decoración, Recintos). Al pie, tarjeta "Capacidad mensual".
- Barra superior: selector de recinto, buscador, "+ Nuevo lead", notificaciones, ayuda y usuario.

## Mapa de pantallas → fase del roadmap (SRS §6)
| Mockup | Módulo | Fase |
|---|---|---|
| A01 Dashboard, A02 CRM, A03 Ficha del lead, A06 Cotizador, A07 Reglas, A08 Catálogo | Core, CRM y cotizaciones | **1** |
| A04 Calendario | Agenda / disponibilidad | 1 (base) |
| A05 Visualizador IA, A09 Recintos (fotos base) | Ingesta visual y render | 2 |
| C01-C05, C01b, C02b (WhatsApp) | Bot dual-role | 3 |
| B02 Croquis, B03 Invitados, D01-D03 Recepción | Layout 2D y check-in QR | 4 |
| B01 Panel anfitrión, B04 Propuesta y pago, A10 Cierre, A11 Estados | Transversales (se construyen junto con su módulo) | 1-4 |
