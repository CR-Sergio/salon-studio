# Identidad visual · Salón Studio ("Haute Hospitality Atelier")

La base son los mockups de `mockups-stitch/mockups/`: de ahí salen la distribución y el contenido de cada pantalla. Los colores, la letra y las formas son los del **rediseño aprobado por MrM el 01/01/2027** (estilo minimal y elegante, con color y modo oscuro). **Estos tokens son los oficiales**; cada HTML de Stitch trae su propia paleta, que ya no se usa.

El rediseño entra por partes. La primera cambia los colores, la letra, el menú, la barra superior y el dashboard. Las demás pantallas ya toman los tokens nuevos y conservan su distribución.

## Colores
Los valores viven en `apps/web/app/globals.css` como variables CSS y `tailwind.config.ts` les pone nombre. En una pantalla se usa el nombre, nunca el hex: así cambia sola con el modo y con la marca de la empresa.

| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `background` | `#F5F6FE` | `#0C0F20` | Fondo general |
| `surface` | `#FFFFFF` | `#161A31` | Tarjetas |
| `surface-low` | `#EFF1FB` | `#1E2340` | Superficies secundarias, inputs |
| `surface-high` | `#E8EBF8` | `#2A3052` | Separadores, hover |
| `on-surface` | `#11142B` | `#EEF0FC` | Texto principal |
| `on-surface-variant` | `#585D7A` | `#A9AFCD` | Texto secundario |
| `outline` | `#D5D9EE` | `#343B62` | Bordes |
| `success` | `#12704A` (fondo `#DBF6EC`) | `#63D6A4` (fondo `#113A40`) | Estados OK |
| `error` | `#B3261E` (fondo `#FFEBEA`) | `#FF9D94` (fondo `#402031`) | Errores, vencidos |
| `rosa` | `#B3246B` (fondo `#FFE8F2`) | `#FF94C2` (fondo `#471E43`) | Boda |
| `violeta` | `#7231C4` (fondo `#F1E8FF`) | `#C7A1FF` (fondo `#362369`) | XV años |
| `cian` | `#0B6884` (fondo `#DBF3F9`) | `#67CDEA` (fondo `#113A59`) | Corporativo |
| `ambar` | `#8A5200` (fondo `#FDEFD6`) | `#FFC46B` (fondo `#3D302B`) | Aniversario, avisos y pagos por vencer |
| `whatsapp` | `#25D366` (texto `#0B2A17`) | igual | Solo en botones "Enviar por WhatsApp" |
| Recepción (siempre oscura) | fondo `#0E1420`, verde válido `#1F8A4C`, rojo inválido `#B3261E` | igual | App de puerta (D01-D03) |

El color de cada tipo de evento sale de `apps/web/lib/event-tone.ts`, para que sea el mismo en cada pantalla que se rediseñe.

### Marca
| Token | Salón Studio | Uso |
|---|---|---|
| `navy` | `#1E31B8` | Menú lateral (`menu`), opción elegida, estado "Confirmado" |
| `gold` | `#2036C7` | CTA principal, acentos, enlaces |
| `gold-soft` | `#C6CEFF` | Badges, estado "Apartado tentativo" |
| `gold-ink` | `#1B2CA0` | Texto sobre `gold-soft` |

Los nombres `navy` y `gold` vienen de la primera paleta; hoy significan "oscuro de la marca" y "principal de la marca".

**Por empresa (DEC 23/12/2026).** Estos cuatro son la marca: cada empresa puede tener los suyos y los de la tabla son los de Salón Studio, que se usan en `/login`, `/plataforma` y en toda empresa sin marca propia. El core-api corrige los colores que no cumplen contraste AA. Los demás tokens no cambian.

**La marca en modo oscuro.** `apps/web/lib/brand-dark.ts` calcula, de la paleta de la empresa, los tonos que cumplen AA sobre fondo oscuro. La empresa no elige nada aparte.

## Modo claro y oscuro
- Arranca con el modo del dispositivo. El botón de la barra superior lo cambia y el navegador recuerda la elección.
- La propuesta del cliente (`/propuesta/…`) y el teléfono del simulador de WhatsApp siempre van en claro.

## Tipografía
- **Hanken Grotesk** en todo. Los títulos de página y las cifras grandes van en peso 500 (`font-display`).
- Cuerpo 15 px, tarjetas 17 px semibold, etiquetas 13 px (mínimo absoluto).
- Íconos: **Material Symbols Outlined**.

## Forma
- Radio de 18 px en tarjetas y 12 px en botones e inputs; badges tipo píldora.
- Sombras muy sutiles; mucho espacio en blanco.
- Botones táctiles de 44 px mínimo en móvil. Contraste WCAG AA en los dos modos.

## Layout del portal (escritorio)
- Menú lateral fijo del color oscuro de la marca, de 260 px: logotipo "Salón Studio / Banquetería & Galas", botón "+ Nuevo Lead", secciones Operaciones (Dashboard, Eventos, CRM de Leads, Cotizador, Calendario, Ambientación IA) y Configuración (Reglas de Negocio, Catálogo de Decoración, Recintos). Al pie, tarjeta "Capacidad mensual".
- Barra superior: selector de recinto, buscador, "+ Nuevo lead", modo claro u oscuro, notificaciones, ayuda y usuario.

## Mapa de pantallas → fase del roadmap (SRS §6)
| Mockup | Módulo | Fase |
|---|---|---|
| A01 Dashboard, A02 CRM, A03 Ficha del lead, A06 Cotizador, A07 Reglas, A08 Catálogo | Core, CRM y cotizaciones | **1** |
| A04 Calendario | Agenda / disponibilidad | 1 (base) |
| A05 Visualizador IA, A09 Recintos (fotos base) | Ingesta visual y render | 2 |
| C01-C05, C01b, C02b (WhatsApp) | Bot dual-role | 3 |
| B02 Croquis, B03 Invitados, D01-D03 Recepción | Layout 2D y check-in QR | 4 |
| B01 Panel anfitrión, B04 Propuesta y pago, A10 Cierre, A11 Estados | Transversales (se construyen junto con su módulo) | 1-4 |
