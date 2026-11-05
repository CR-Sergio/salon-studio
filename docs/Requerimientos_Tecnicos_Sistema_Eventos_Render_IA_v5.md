**DOCUMENTO DE ESPECIFICACIÓN DE REQUERIMIENTOS TÉCNICO-FUNCIONALES**

*Plataforma SaaS Multi-tenant con Motor de Ambientación Inmersiva con
IA, CRM, Cotizaciones y Gestión de Eventos*

| **Proyecto:**          | Sistema Global de Administración de Eventos, Visualizador IA 3D, CRM y Espacios (SaaS Multi-tenant)      |
|------------------------|----------------------------------------------------------------------------------------------------------|
| **Tipo de Documento:** | Especificación de Requerimientos de Software (SRS / Definición para Desarrolladores & Arquitectura)      |
| **Versión & Fecha:**   | v5.0 — Noviembre 2026 (Módulo Detallado de Ambientación Inmersiva, Renders IA y Selección de Decoración) |
| **Dirigido a:**        | Arquitectos de Software, Desarrolladores de IA/Visión Computacional, UI/UX & Equipos Comerciales         |

**1. Visión General del Sistema y Pilares Estratégicos**

El presente documento especifica la arquitectura y módulos del
ecosistema SaaS Multi-tenant para la gestión de eventos. En esta versión
v5.0 se profundiza minuciosamente en el \*\*Motor de Renderizado e
Inmersión Visual de Ambientación vía IA\*\*, permitiendo que el
usuario/cliente suba fotografías reales de las áreas del salón/jardín y
configure combinaciones detalladas de elementos decorativos para generar
simulaciones visuales fotorrealistas con alta fidelidad a la realidad.

**1.1 Pilares Arquitectónicos Principales**

- **Visualizador Inmersivo Fotorrealista vía IA (Spatial Composition
  Engine):** Permite la carga de fotos reales de recintos (áreas de
  mesas, entrada, pista de baile, jardín) y aplica técnicas de
  Estimación de Profundidad (Depth-Map), ControlNet y Difusión Estable
  para renderizar la ambientación seleccionada sin alterar la
  arquitectura real del espacio.

- **Configurador Granular de Decoración y Combinaciones:** Selección
  detallada por capas: mantelería, vajilla, cristalería, arreglos
  florales, servilletas, iluminación arquitectónica, pistas de baile y
  escenarios.

- **CRM y Agente IA Conversacional (Dual-Role):** Gestión de leads,
  cotizaciones automáticas, atención de dudas comerciales y soporte
  logístico a invitados por WhatsApp.

- **Motor de Reglas de Negocio & Cotizaciones:** Evaluación dinámica de
  aforos, recargos de temporada, políticas de anticipo y descuentos
  configurables por el salón.

- **Desacoplamiento Orientado a Microservicios:** Separación entre el
  Core API transaccional, el Broker de WhatsApp y el Pipeline de
  Inferencia de IA en GPUs dedicadas.

**2. Módulo de Ambientación Inmersiva, Decoración y Renderizado con IA**

**2.1 Ingesta de Fotos de Áreas Físicas del Recinto**

El sistema permite a administradores de salones, wedding planners y
clientes subir imágenes de alta resolución de distintos ángulos y zonas
físicas del lugar:

- **Zona de Mesas / Banquete:** Captura del área principal vacía o con
  distribución base para renderizar mantelería, vajilla y centros de
  mesa.

- **Pista de Baile y Escenario:** Carga de fotos de la zona central para
  probar tipos de pista (madera, charol, acrílico iluminado, vinil
  impreso) y estructuras de iluminación/pantallas.

- **Entrada / Recepción / Photo Booth:** Fotografías del área de
  bienvenida para proyectar arcos florales, letreros neón, arreglos de
  bienvenida y túneles de luz.

- **Jardines y Zonas Exteriores:** Fotos de áreas al aire libre para
  renderizar carpas, iluminación tipo serie/hada, sombrillas y salas
  lounge.

**2.2 Configurador Granular de Combinaciones Decorativas**

El portal web y la app móvil presentan un panel interactivo con vista
previa en tiempo real donde el usuario combina los insumos del catálogo
activo del proveedor de banquetes/decoración:

- **Mantelería y Textiles:** Mantel base (Liso, Velvet, Brocado,
  Lentejuela), Camino de mesa, Servilletas (Servilleta en tela con aro
  metálico/madera).

- **Sillería y Mobiliario:** Modelo de silla (Phoenix, Tiffany,
  Crossback, Ghost de Acrílico, Luis XVI), Sillas VIP y Salas Lounge.

- **Vajilla, Cristalería y Cubertería:** Plato base (Cristal con filo
  dorado, Cerámica artesanal, Mármol), Cubertería (Dorada, Negra mate,
  Plata) y Copas (Labradas, Filo de oro, Color tintado).

- **Diseño Floral y Centros de Mesa:** Estilo (Altos con base de
  herrería, Bajos cilíndricos, Guías de eucalipto), Tipo de flor (Rosas,
  Orquídeas, Hortensias) y Paleta de color (Pastel, Otoñal, Blanco
  puro).

- **Iluminación y Efectos de Ambiente:** Luz arquitectónica (Warm White,
  Amber, RGB), Chandeliers de cristal colgantes, Techo de luces LED tipo
  'cielo estrellado' y humo denso para el vals.

**2.3 Pipeline Técnico de Procesamiento y Renderizado de IA**

Para lograr un acercamiento fotorrealista que respete la perspectiva y
geometría del salón real, el microservicio de IA (\`Python FastAPI +
ControlNet + Stable Diffusion XL\`) ejecuta las siguientes etapas:

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>📌 PIPELINE DE RENDERIZADO VISUAL IA (SPATIAL
COMPOSITION)<br />
</strong>PIPELINE DE GENERACIÓN VISUAL FOTORREALISTA:<br />
<br />
1. Ingesta &amp; Estimación de Profundidad (Depth-Map Generation):<br />
El modelo de IA analiza la foto del salón vacía y genera un mapa de
profundidad 3D (Z-Buffer) para identificar piso, paredes, columnas,
ventanas y techo sin alterar las dimensiones estructurales del
salón.<br />
<br />
2. Segmentación Semántica de Áreas (Grounding DINO / SAM):<br />
La IA aísla automáticamente las mesas vacías o zonas de piso donde se
colocarán los elementos decorativos.<br />
<br />
3. Recuperación de Texturas del Catálogo (Embedding Match):<br />
Se extraen las imágenes y parches de textura de los insumos
seleccionados en el catálogo (ej. mantel velvet azul + plato
dorado).<br />
<br />
4. Inpainting Condicional &amp; Composición (ControlNet Depth +
IP-Adapter):<br />
La IA proyecta la decoración seleccionada sobre la foto real respetando
la perspectiva geométrica, el punto de fuga, las sombras proyectadas por
las luces del recinto y los reflejos en cristalería.<br />
<br />
5. Post-Procesamiento Super-Resolución (Upscaling 4K):<br />
La imagen renderizada se escala a alta definición (2K/4K) para su
visualización interactiva en la App Móvil o exportación en la cotización
PDF.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

**2.4 Matriz de Flujo de Interacción UI/UX del Cliente**

| **Paso de la UI**             | **Acción del Usuario / Cliente**                                                                 | **Respuesta del Sistema / Proceso de IA**                                                                       |
|-------------------------------|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| 1\. Selección del Recinto     | Selecciona el área del salón (ej. 'Jardín Principal' o 'Salón Gran Imperial').                   | Carga las fotos pre-procesadas de las zonas físicas del recinto cargadas por el administrador.                  |
| 2\. Personalización de Paleta | Escoge combinaciones de color y textura (ej. Mantel Velvet Azul + Servilleta Oro + Silla Ghost). | Actualiza la matriz de insumos en el estado de la aplicación y calcula el impacto en la cotización comercial.   |
| 3\. Generación del Render     | Presiona el botón 'Visualizar Ambientación Real con IA'.                                         | Encola la petición en el microservicio GPU. El pipeline de ControlNet procesa la imagen en ~2.5 a 4.0 segundos. |
| 4\. Comparativa Antes/Después | Desliza un slider interactivo 'Foto Real Vacía' vs 'Render IA con Decoración'.                   | Permite guardar la combinación elegida, adjuntarla a la cotización formal en PDF o enviarla por WhatsApp.       |

**3. Módulo CRM de Leads y Agentes Conversacionales de IA**

Se integra la gestión de prospectos (pipeline Kanban) con el bot de
WhatsApp con dos modos de operación: atención comercial de leads y
soporte logístico a invitados en tiempo real durante el evento.

**4. Modelo de Datos Relacional (Esquema v5.0)**

Se incorporan las tablas \`LOCATION_PHOTOS\`, \`DECORATION_CATALOG\` y
\`AI_RENDER_CACHE\` para soportar la ambientación visual.

<table>
<colgroup>
<col style="width: 25%" />
<col style="width: 25%" />
<col style="width: 25%" />
<col style="width: 25%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Entidad</strong></th>
<th><strong>Claves (PK/FK)</strong></th>
<th><strong>Atributos Principales</strong></th>
<th><strong>Descripción / Regla de Negocio</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>LOCATION_PHOTOS</td>
<td>PK: id<br />
FK: location_id</td>
<td>area_type (MESAS/ENTRADA/PISTA), raw_photo_url, depth_map_url</td>
<td>Fotografías base de recintos físicos con mapas de profundidad.</td>
</tr>
<tr class="even">
<td>DECORATION_CATALOG</td>
<td>PK: id<br />
FK: tenant_id</td>
<td>category, item_name, texture_sample_url, unit_price</td>
<td>Insumos decorativos (manteles, vajilla, floral, iluminación).</td>
</tr>
<tr class="odd">
<td>AI_RENDER_CACHE</td>
<td>PK: id<br />
FK: quotation_id</td>
<td>selected_items_json, rendered_image_url, generation_time_ms</td>
<td>Caché de renders generados para evitar re-procesamiento en GPU.</td>
</tr>
<tr class="even">
<td>LEADS</td>
<td>PK: id<br />
FK: tenant_id</td>
<td>first_name, phone, stage (NEW/QUALIFIED/WON), budget</td>
<td>Prospectos comerciales en el CRM.</td>
</tr>
<tr class="odd">
<td>QUOTATIONS</td>
<td>PK: id<br />
FK: lead_id</td>
<td>quote_number, subtotal, discount_amount, total, status</td>
<td>Cotizaciones vinculadas con combinación decorativa adjunta.</td>
</tr>
<tr class="even">
<td>EVENTS</td>
<td>PK: id<br />
FK: quotation_id</td>
<td>title, event_type, event_date, max_capacity</td>
<td>Evento confirmado con layout y ambientación aprobada.</td>
</tr>
<tr class="odd">
<td>LOCATIONS</td>
<td>PK: id</td>
<td>name, address, geo_coordinates (PostGIS)</td>
<td>Salones y recintos administrados.</td>
</tr>
<tr class="even">
<td>GUESTS</td>
<td>PK: id<br />
FK: event_id</td>
<td>first_name, phone, rsvp_status, selected_menu, table_id</td>
<td>Invitados para confirmación WhatsApp y asignación de mesa.</td>
</tr>
<tr class="odd">
<td>INVITATIONS</td>
<td>PK: id<br />
FK: guest_id</td>
<td>qr_code_hash, whatsapp_msg_id, sent_at, confirmed_at</td>
<td>Pases digitales de acceso con código QR.</td>
</tr>
<tr class="even">
<td>BUSINESS_RULES</td>
<td>PK: id<br />
FK: tenant_id</td>
<td>deposit_percentage, cancellation_policy_json</td>
<td>Parámetros operativos y reglas financieras.</td>
</tr>
</tbody>
</table>

**5. Especificación de Endpoints API (OpenAPI 3.0 / Swagger)**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>openapi: 3.0.3<br />
info:<br />
title: Event, AI Visual Rendering &amp; CRM API<br />
version: 5.0.0<br />
paths:<br />
/api/v1/locations/{id}/photos:<br />
post:<br />
summary: Sube foto del área del salón y genera mapas de profundidad
(Depth-Map)<br />
/api/v1/ai/render-decoration:<br />
post:<br />
summary: Genera render fotorrealista de ambientación combinando foto del
salón e insumos decorativos<br />
requestBody:<br />
content:<br />
application/json:<br />
schema:<br />
type: object<br />
properties:<br />
location_photo_id: { type: string, format: uuid }<br />
selected_decoration_ids: { type: array, items: { type: string } }<br />
lighting_preset: { type: string, enum: [WARM, AMBER, RGB_PARTY,
NATURAL_DAY] }<br />
/api/v1/crm/leads:<br />
post:<br />
summary: Captura nuevo lead vinculando preferencias de ambientación y
presupuesto<br />
/api/v1/webhooks/whatsapp:<br />
post:<br />
summary: Receptor unificado WhatsApp (Muestra renders a leads + soporte
RSVP invitados)</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

**6. Plan de Entregables y Roadmap de Desarrollo Actualizado**

**🚀 Fase 1: Core Transaccional, CRM & Cotizaciones (Sprints 1 - 4)  
** Multi-tenant, CRM de Leads (Kanban), catálogo de banquetes/servicios
y cotizador PDF.

**🚀 Fase 2: Motor de Ingesta Visual & Renderizado IA (Sprints 5 - 8)  
** Carga de fotos de áreas del salón, generación de Depth-Maps, pipeline
ControlNet + SDXL y renderizado fotorrealista de combinaciones
decorativas.

**🚀 Fase 3: Motor WhatsApp & Bot IA Conversacional Dual-Role (Sprints
9 - 11)  
** Integración Meta Cloud API, envío de renders por WhatsApp, atención
RAG de dudas de leads y soporte a invitados.

**🚀 Fase 4: Diseñador 2D Layout Mapper & Check-in QR (Sprints 12 -
14)  
** Lienzo Konva.js en web, distribución métrica de mesas y escáner QR en
app móvil.
