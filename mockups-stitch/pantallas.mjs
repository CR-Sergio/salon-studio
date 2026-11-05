// Prompts de todas las pantallas de Salón Studio.
// Fuente: "Definicion_Operativa_Procesos_Journeys_Eventos_v1" + "Requerimientos_Tecnicos_Sistema_Eventos_Render_IA_v5"
// + correcciones de las revisiones de diseño.
// Para cambiar una pantalla: edita su prompt y bórrala de estado.json (o usa ediciones.mjs).

export const SISTEMA_VISUAL = `
SISTEMA VISUAL "Haute Hospitality Atelier" (mantenerlo idéntico en todas las pantallas):
- Producto: "Salón Studio", SaaS para salones de eventos en México (bodas, XV años, corporativos). Interfaz 100% en español de México, moneda MXN, fechas DD/MM/AAAA entre noviembre 2026 y diciembre 2027.
- Colores: fondo #F9F9F6, tarjetas #FFFFFF, superficies #F4F4F1, texto #1A1C1B, texto secundario #44474C, azul noche #121C2A (navegación activa y botones secundarios oscuros), dorado #7B5811 (CTA principal y acentos), badge dorado claro #FDCD7C con texto #78550E, error #BA1A1A.
- Tipografía: Playfair Display SOLO para el título de cada página; Plus Jakarta Sans para todo lo demás (tarjetas 16px semibold, cuerpo 14px, etiquetas 12px mínimo). Ningún texto menor a 12px. Ningún dato clave truncado con "…".
- Tarjetas con radio 12px, sombra muy sutil, mucho espacio en blanco. Íconos de línea consistentes. Contraste WCAG AA. Botones táctiles de 44px mínimo en móvil.
- NUNCA mencionar 3D, 360°, LiDAR, malla PBR, "física exacta", DPI, vectores ni datos técnicos inventados: el sistema trabaja con fotos 2D reales y texturas del catálogo.
`;

const LAYOUT_ADMIN = `
LAYOUT DE ESCRITORIO 1440px (idéntico en todas las pantallas del portal):
- Menú lateral fijo de 260px: logotipo de texto "Salón Studio" con subtítulo "BANQUETERÍA & GALAS". Sección OPERACIONES: Dashboard, CRM de Leads (badge "IA activo"), Cotizador, Calendario, Ambientación IA. Sección CONFIGURACIÓN: Reglas de Negocio, Catálogo de Decoración, Recintos. Al pie: tarjeta "Capacidad del mes 84% · 6 fechas disponibles".
- Barra superior: selector de recinto "Salón Gran Imperial / Jardín Principal", buscador "Buscar novios, empresa o folio…", botón dorado "+ Nuevo lead", campana de notificaciones, foto y nombre "Mariana Garza · Gerencia General".
`;

const LAYOUT_CLIENTE = `
LAYOUT PORTAL DEL ANFITRIÓN (escritorio 1440px): barra superior con logotipo "Salón Studio", nombre del evento "Boda Camila & Andrés · 20/03/2027 · Salón Gran Imperial", pestañas: Mi evento, Croquis de mesas, Invitados, Propuesta y pagos. Avatar del anfitrión a la derecha. Mismo sistema visual, tono más cálido y amigable.
`;

const WHATSAPP = `
Mockup de una conversación de WhatsApp en un teléfono (390px de ancho), con la interfaz real de WhatsApp (burbujas, hora, palomitas, fondo de chat). La cuenta es "Salón Gran Imperial" con insignia de empresa verificada. Los mensajes de la empresa usan botones interactivos de WhatsApp (botones de respuesta rápida y listas), no links sueltos. Las tarjetas/imágenes que envía el bot usan el sistema visual de Salón Studio.
`;

const MOVIL_RECEPCION = `
App móvil para el personal de recepción el día del evento (390px de ancho). Uso con una mano, de noche, en la puerta del salón: botones grandes, texto grande, alto contraste. Barra superior: "Boda Camila & Andrés · Puerta principal" e indicador "Sin conexión · lista descargada (220 invitados)".
`;

export const PANTALLAS = [
  // ───────────────────────── BLOQUE A · PORTAL ADMIN / VENTAS ─────────────────────────
  {
    id: "A01-dashboard",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Dashboard general (Dashboard activo en el menú).
- Encabezado: "Buenos días, Mariana." y una línea con ocupación proyectada del ciclo 2026-2027. Selector de mes "Noviembre 2026".
- 4 KPIs: Leads activos 24 (+4 esta semana), Tasa de conversión 32% (meta 30%, barra de progreso), Eventos este mes 8 (3 bodas · 3 galas · 2 sociales), Ingresos por anticipos $485,000 MXN (+12% vs mes anterior). Cada uno con "Ver desglose".
- Columna principal (65%): "Próximos eventos" en lista compacta de una línea por evento: fecha, nombre completo del evento, salón, invitados, horario y badge de estado (Confirmado / Anticipo recibido / Pendiente 2.º pago / Apartado vigente).
- Columna derecha (35%): 1) "Pagos vencidos o próximos" con 2 tarjetas (evento, folio, concepto, monto, días para vencer, botón "Enviar recordatorio"); 2) "Leads esperando atención humana" con 2 tarjetas (nombre, motivo, hace cuánto, botón "Atender ahora"); 3) "Apartados por expirar" con 1 tarjeta y contador de horas.`,
  },
  {
    id: "A02-crm-kanban",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: CRM de leads en vista Kanban (CRM de Leads activo).
- Título "CRM de Leads" y contador "18 leads en embudo". Filtros: chips Todos / Bodas / XV Años / Corporativo, selector "Vendedor: Todos", selector "Origen: Todos (WhatsApp, Web, Redes, Referido)", buscador.
- 6 columnas visibles completas con scroll horizontal y barra de scroll visible: Nuevo, Contactado, Cita agendada, Propuesta enviada, Ganado, Perdido. Columnas de 250px con contador.
- Tarjeta de lead: tipo de evento (badge), puntuación "94 pts", nombre, fecha tentativa e invitados, monto estimado en MXN, avatar del vendedor asignado, chip de origen, "Sin actividad: 2 días", "Próxima acción: …". Si el bot atiende: franja "Bot IA atendiendo" con botón "Tomar chat".
- Columna Ganado: tarjetas con "Anticipo recibido 30%". Columna Perdido: tarjetas con motivo ("Presupuesto", "Eligió otro salón").
- Las tarjetas se ven arrastrables (asa de arrastre).`,
  },
  {
    id: "A03-ficha-lead",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Ficha del lead (CRM de Leads activo en el menú). Migas: CRM de Leads / Folio LD-2026-089.
- Botones superiores: "Descargar expediente" y botón dorado "Registrar anticipo".
- Columna izquierda (420px): tarjeta principal "Camila Herrera & Andrés Mora", boda, puntuación 94 con tooltip "Fecha en temporada alta + presupuesto alto + respondió en <5 min". Etapa "Propuesta enviada". Datos: fecha tentativa 20/03/2027, 220 invitados, salón preferido, presupuesto del cliente $380,000 MXN, origen WhatsApp, vendedor asignado Mariana Garza, teléfono y correo. Debajo, secciones plegables: Bitácora de actividad (línea de tiempo), Citas y degustaciones, Cotizaciones (folio COT-1049 $385,000 MXN, "Vigencia: 15 días"), Renders de ambientación (2 miniaturas).
- Columna derecha: chat de WhatsApp a todo el alto, fijo al hacer scroll. Mensaje del prospecto preguntando disponibilidad; respuesta del "Asistente IA" diciendo que la fecha está libre y que "te la aparto 48 h mientras recibimos el anticipo". Aviso centrado "Mariana Garza tomó la conversación · 09:30". Indicador superior "Atiende: humano" con botón "Devolver al bot". Abajo: sugerencias de respuesta IA en chips y caja de texto con botón "Enviar".`,
  },
  {
    id: "A04-calendario",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Calendario de disponibilidad (Calendario activo).
- Título "Disponibilidad de salones", navegación de mes "Noviembre 2026", toggle "Vista salones / Vista mes" (activa: Vista salones).
- Leyenda con colores claramente distintos: Apartado tentativo (dorado claro con borde dorado), Confirmado (azul noche), Bloqueado/mantenimiento (gris con rayas diagonales). Días libres sin texto.
- Vista de recursos tipo línea de tiempo: filas = Salón Gran Imperial (500 pax), Jardín Principal (500 pax), Terraza Los Arcos (180 pax); columnas = días 1 al 30 con fines de semana sombreados. Cada evento es una barra de una sola línea con nombre corto ("Boda González", "XV Valentina", "Gala BBVA") y, en apartados, un ícono de reloj con "28 h".
- Panel derecho (380px) "Sábado 21 de noviembre de 2026": tarjeta del Salón Gran Imperial con apartado tentativo de "Sofía Valenzuela & Andrés Vivanco", 350 invitados, "Faltan 28 h para expirar · regla: 48 h sin anticipo", botones "Registrar anticipo y confirmar" (dorado), "Extender 24 h" y "Liberar fecha". Debajo, Jardín Principal y Terraza Los Arcos "Disponible" con botón "Iniciar apartado".`,
  },
  {
    id: "A05-visualizador-ia",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA ESTRELLA: Visualizador de ambientación con IA (Ambientación IA activo). Se usa en vivo con el cliente durante la cita de venta.
- Encabezado compacto: "Ambientación IA", vinculado a "Cotización COT-1049 · Boda Camila & Andrés · 220 invitados". Botones: "Guardar combinación", "Adjuntar a cotización", "Enviar por WhatsApp".
- Fila superior de chips para elegir zona: Mesas / Banquete (activa), Pista y escenario, Entrada / Photo booth, Jardín. A la izquierda de los chips, selector de recinto "Salón Gran Imperial".
- Imagen grande ocupando ~70% del ancho: foto real de un salón de banquetes elegante. Slider vertical arrastrable al centro: lado izquierdo etiquetado "Foto real vacía" (salón vacío), lado derecho "Render IA decorado" (EL MISMO salón con mesas redondas, mantel velvet terracota, sillas crossback de madera, centros de mesa altos de flores). Leyenda en la esquina inferior: "Representación ilustrativa generada con IA". Botón de pantalla completa "Modo presentación".
- Debajo de la imagen: barra de estado "Render en alta calidad · 78%" y dos botones: "Vista previa rápida (≈3 s)" y "Generar render en alta calidad".
- Panel derecho (30%) "Capas de la zona Mesas": Mantelería (muestras: Liso, Velvet, Brocado, Lentejuela, con color), Sillas (Tiffany, Crossback, Ghost, Phoenix, Luis XVI), Vajilla y cristalería (plato filo dorado, cerámica, mármol; copas), Centro de mesa (alto con herrería, bajo cilíndrico, guía de eucalipto; flor; paleta), Iluminación (presets: Cálida, Ámbar, RGB fiesta, Luz de día). Cada opción con miniatura y nombre completo.
- Tarjeta de costo en vivo: "Decoración seleccionada +$42,500 MXN · $193 por invitado" con "Ver desglose".
- Tira inferior "Renders guardados" con 4 miniaturas con nombre y fecha.`,
  },
  {
    id: "A06-cotizador",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Cotizador (Cotizador activo). Encabezado: "Cotización COT-1049 · v2", cliente "Camila Herrera & Andrés Mora", "Boda · 20/03/2027 · 220 invitados · Salón Gran Imperial". Botones: Guardar borrador, Descargar PDF, botón dorado "Enviar propuesta al cliente".
- Columna izquierda: tabla de conceptos con columnas Concepto | Cantidad | Precio unitario | Importe, agrupada por secciones: Renta del recinto (1 × $120,000), Banquete 4 tiempos (220 × $650), Barra libre 8 h (220 × $250), Mobiliario y decoración tomados del catálogo (sillas crossback 220 × $185, mantel velvet 22 × $490, centros de mesa 22 × $1,150...), Logística (coordinador, valet). Botón "+ Agregar concepto del catálogo". La suma de la tabla es $428,500.
- Sección "Reglas aplicadas automáticamente": Descuento por volumen +200 invitados −8% sobre renta y banquete (−$25,440), campo "Código de cupón" con botón Aplicar, aviso "Tolerancia de aforo: +5% (11 invitados) sin costo".
- Columna derecha (380px) "Resumen": Suma de conceptos $428,500.00; Descuento −$25,440.00; Subtotal $403,060.00; IVA 16% $64,489.60; TOTAL $467,549.60 MXN (grande). "Vigencia: 15 días (vence 29/11/2026)".
- Esquema de pagos sobre el total: Anticipo 30% $140,264.88 (al aceptar, bloquea la fecha), 2.º pago 40% $187,019.84 (20/12/2026), Liquidación 30% $140,264.88 (05/03/2027, 15 días antes).
- Vista previa en miniatura de la propuesta PDF con portada y render.`,
  },
  {
    id: "A07-reglas-negocio",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Reglas de negocio (Reglas de Negocio activo). Título "Reglas de negocio", subtítulo "Se aplican automáticamente en el cotizador, el calendario y el bot". Botón "Historial de versiones".
- Pestañas: Pagos y apartados (activa), Cancelación, Descuentos y cupones, Aforo y extras, Impuestos.
- Contenido de la pestaña activa: 1) Esquema de pagos predeterminado con 3 campos editables (Anticipo 30% al firmar · 2.º pago 40% a 90 días · Liquidación 30% 15 días antes) y barra visual de proporciones; 2) Apartado tentativo: "Mantener la fecha apartada 48 horas sin anticipo" (campo numérico) y toggle "Permitir una extensión de 24 h"; 3) Vigencia de cotización: 15 días.
- Debajo, vista resumen de las demás reglas en tarjetas: Cancelación como tabla simple (más de 90 días → 80% de reembolso; 30 a 90 días → 50%; menos de 30 días → 0%); Descuentos por volumen (tabla: 150-199 invitados −5%; 200+ −8%); Cupones (código, %, vigencia, usos); Aforo (tolerancia +5% sin costo, costo por persona excedente $1,150 MXN); Horas extra (salón $12,500/h, barra libre $4,800/h, desalojo tardío $6,000); Recargo por fecha festiva +20%; IVA 16%.
- Barra fija inferior: "Cambios sin guardar" con botones "Descartar" y "Guardar cambios".`,
  },
  {
    id: "A08-catalogo",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Catálogo de decoración (Catálogo de Decoración activo). Título "Catálogo de decoración", buscador, toggle Galería/Tabla, botón dorado "+ Nuevo insumo".
- Chips de categoría: Todos (68), Mantelería, Sillas, Vajilla y cristalería, Centros de mesa, Iluminación, Pista, Entrada, Jardín.
- Grid de tarjetas: foto del producto, categoría, nombre, variantes de color como círculos (ej. velvet: terracota, esmeralda, azul marino, champagne), precio y unidad ("$185 por silla", "$490 por mantel"), stock total, toggle "Disponible en cotizador", etiqueta "Usado en renders IA".
- Panel derecho de detalle "Silla Crossback roble": foto, muestra de textura, variantes, precio, unidad de cobro, stock total 320; bloque "Disponibilidad por fecha" con selector de fecha 21/11/2026 que muestra "220 apartadas para Boda González · 100 disponibles"; botones "Editar" y "Marcar en mantenimiento".`,
  },
  {
    id: "A09-recintos",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Recintos (Recintos activo). Título "Recintos y zonas", botón dorado "+ Registrar espacio".
- Fila de tarjetas de recintos: Salón Gran Imperial (seleccionado), Jardín & Kiosco, Terraza Los Arcos, Cava de degustación; cada una con foto, aforo banquete/cóctel, m² y estado de fotos.
- Ficha del recinto seleccionado: aforo banquete 500 (50 mesas redondas), aforo cóctel 650, superficie 540 m², medidas 30 m × 18 m, altura 6.2 m. Plano a escala de la planta (dibujo simple con cotas en metros, ubicación de pista, escenario, barra, entradas) y botón "Editar plano" (este plano alimenta el croquis 2D del anfitrión).
- Sección "Fotos base para ambientación con IA": tarjetas por zona con la foto del área vacía y estado simple: "Lista" (verde), "Procesando…", "Rehacer foto: hay muebles en la escena" (rojo, con botón "Subir otra"). Tarjeta para subir foto con requisitos en lenguaje simple: "Salón vacío, buena luz, foto horizontal, desde la entrada o una esquina".
- Sección "Zonas": Mesas/Banquete, Pista y escenario, Entrada, Barra; cada una con m², toggle "Visible en Ambientación IA".`,
  },
  {
    id: "A10-cierre-evento",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Cierre del evento (fase post-evento). Migas: Eventos / Boda González - Alatorre / Cierre.
- Resumen del evento: fecha, salón, invitados contratados 260, tolerancia +5% (13 sin costo), asistentes reales escaneados en puerta 275, aviso "2 invitados sobre la tolerancia".
- Tabla de conciliación de consumos: horas extra de salón (1 h × $12,500), barra libre extra (1 h × $4,800), 2 invitados excedentes × $1,150, consumos adicionales; total de cargos extra; saldo pendiente del cliente.
- Checklist de cierre: inventario devuelto, daños reportados (campo con foto), visto bueno del coordinador (firma).
- Botones: "Generar cargo final y enviar al cliente" (dorado) y "Cerrar evento".
- Panel derecho: "Encuesta de satisfacción" programada para mañana 10:00 por WhatsApp a anfitrión e invitados, y tarjeta "Historial del cliente" con sugerencia de re-contacto (aniversario en 12 meses).`,
  },
  {
    id: "A11-estados-vacios-error",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_ADMIN}
PANTALLA: Hoja de estados del sistema, mostrada como 3 paneles grandes lado a lado dentro del área de contenido:
1) CRM sin leads: ilustración lineal sencilla, "Aún no tienes leads", texto "Conecta tu WhatsApp Business y el bot empezará a registrar prospectos automáticamente", botones "Conectar WhatsApp" y "Crear lead manual".
2) Recinto sin fotos: "Sube la primera foto de tu salón vacío para usar la Ambientación IA", botón "Subir foto" y ejemplo de foto correcta vs incorrecta.
3) Error de render: la imagen del salón con un aviso "No pudimos generar el render. El servidor está ocupado." Botones "Reintentar" y "Usar el último render guardado".`,
  },

  // ───────────────────────── BLOQUE B · ANFITRIÓN / CLIENTE ─────────────────────────
  {
    id: "B01-panel-anfitrion",
    dispositivo: "MOBILE",
    prompt: `App móvil del anfitrión (390px). Mismo sistema visual, tono cálido.
PANTALLA: Panel "Mi evento". Encabezado con foto del salón y "Boda Camila & Andrés · Sábado 20/03/2027 · Salón Gran Imperial". Cuenta regresiva grande "136 días".
- Tarjeta "Pagos": anticipo pagado ✓ $140,264.88; próximo pago $187,019.84 el 20/12/2026, botón "Pagar ahora"; barra de progreso 30% pagado.
- Tarjeta "Confirmaciones": 142 de 220 confirmados, 18 no asistirán, 60 pendientes; mini barras de platillos: Res 80, Salmón 41, Vegano 12, Infantil 9; botón "Recordar a pendientes".
- Accesos rápidos en cuadrícula: Croquis de mesas, Invitados, Mi decoración (render), Propuesta y contrato.
- Navegación inferior: Inicio, Mesas, Invitados, Pagos.`,
  },
  {
    id: "B02-croquis-mesas",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_CLIENTE}
PANTALLA: Croquis de mesas 2D a escala (pestaña "Croquis de mesas" activa).
- Lienzo central con el plano del Salón Gran Imperial (30 m × 18 m) con cuadrícula métrica sutil y regla en los bordes. Elementos fijos: pista de baile, escenario, barra, entradas y salidas de emergencia, pasillos de servicio marcados.
- 22 mesas redondas numeradas y 1 mesa rectangular de honor (VIP). Cada mesa muestra ocupación "8/10". Una mesa seleccionada con borde dorado y sus 10 sillas con nombres de invitados en tooltips.
- Barra de herramientas: agregar mesa (redonda / rectangular / VIP), rotar, zoom, deshacer, alerta "Pasillo de servicio < 1.2 m entre mesas 7 y 8".
- Panel derecho "Invitados sin asignar (24)": buscador, grupos (Familia novia, Familia novio, Amigos universidad, Trabajo) con nombres arrastrables a las mesas.
- Panel inferior de la mesa seleccionada: "Mesa 5 · Familia de la novia · 10/10" con lista de nombres y platillo de cada uno.`,
  },
  {
    id: "B03-lista-invitados",
    dispositivo: "DESKTOP",
    prompt: `${LAYOUT_CLIENTE}
PANTALLA: Invitados (pestaña "Invitados" activa).
- Botones: "Importar Excel (.xlsx)" con enlace "Descargar plantilla", "+ Agregar invitado", botón dorado "Enviar invitaciones por WhatsApp".
- Contadores: 220 invitados, 142 confirmados, 18 no asistirán, 60 pendientes.
- Contadores de platillos para catering: Res 80, Salmón 41, Vegano 12, Infantil 9; botón "Enviar resumen al catering".
- Tabla: nombre, teléfono, grupo, estado RSVP (Pendiente / Confirmado / No asiste con badge de color), platillo, mesa, restricciones (alergias destacadas con ícono de alerta, ej. "Alergia a nueces"), silla para bebé, estado de la invitación de WhatsApp (Enviada / Leída / Respondida). Filtros por estado y grupo.
- Aviso discreto: "Los datos de alergias son sensibles y solo los ve el salón y el catering".`,
  },
  {
    id: "B04-propuesta-pago",
    dispositivo: "MOBILE",
    prompt: `Vista móvil (390px) que abre el cliente desde el link de WhatsApp. Mismo sistema visual, elegante.
PANTALLA: Revisión de la propuesta y pago del anticipo.
- Portada: "Propuesta para Camila & Andrés", Salón Gran Imperial, 20/03/2027, 220 invitados, "Vigente hasta 29/11/2026".
- Comparador antes/después con slider sobre la foto del salón: "Así está hoy" vs "Así se verá" y leyenda "Representación ilustrativa".
- Desglose plegable por secciones con totales; Total $467,549.60 MXN con IVA.
- Esquema de pagos en línea de tiempo (30% / 40% / 30%) con fechas.
- Casilla "Acepto los términos y la política de cancelación" (link) y botón dorado grande "Aceptar y pagar anticipo $140,264.88".
- Debajo: métodos de pago (tarjeta, transferencia SPEI, OXXO) y nota "Tu fecha queda bloqueada al recibir el anticipo".`,
  },

  // ───────────────────────── BLOQUE C · WHATSAPP ─────────────────────────
  {
    id: "C01-whatsapp-bot-comercial",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Bot comercial atendiendo a un prospecto nuevo.
- Prospecto: "Hola, quiero informes para una boda de 250 personas".
- Bot: saludo cálido y pregunta con botones: tipo de evento ya detectado; pide fecha tentativa, invitados y presupuesto.
- Prospecto responde "20 de marzo 2027, unos 250, presupuesto 400 mil".
- Bot: "¡Buenas noticias! El sábado 20/03/2027 el Salón Gran Imperial está disponible. Te lo aparto 48 h sin costo." Imagen de un render del salón decorado. Botones: "Agendar visita", "Ver paquetes", "Hablar con un asesor".
- Prospecto toca "Agendar visita"; bot muestra lista de horarios (Jue 17:00, Sáb 11:00, Sáb 13:00).
- Último mensaje: confirmación de cita con dirección y "Te enviaremos un recordatorio un día antes".`,
  },
  {
    id: "C02-whatsapp-rsvp",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Invitación y confirmación de asistencia (RSVP) de un invitado.
- Primer mensaje: tarjeta de invitación con imagen elegante "Camila & Andrés · Sábado 20 de marzo de 2027 · Salón Gran Imperial", texto "Hola Luis, nos encantaría que nos acompañes" y botones "Confirmar asistencia" / "No podré asistir".
- Invitado toca "Confirmar asistencia".
- Bot: "¡Qué gusto! ¿Qué platillo prefieres?" con lista: Medallón de res, Filete de salmón, Menú vegano, Menú infantil. Invitado elige "Filete de salmón".
- Bot: "¿Tienes alguna alergia o necesitas silla para bebé? (opcional)" con botones "No, todo bien" / "Sí, quiero indicarlo". Invitado toca "No, todo bien".
- Bot: "¡Listo! Tu pase está en el siguiente mensaje." Total: 3 toques del invitado.`,
  },
  {
    id: "C03-whatsapp-pase-qr",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Pase digital de acceso enviado al invitado.
- Mensaje con imagen tipo boleto elegante: "Pase de acceso · Luis Martínez", "Camila & Andrés · 20/03/2027 · 19:00 h", "Mesa 7", código QR grande y nítido centrado, "1 persona".
- Debajo, mensaje con ubicación de Google Maps del salón y botón "Cómo llegar".
- Mensaje final: "Guarda este mensaje. Si tienes dudas el día del evento, escríbeme aquí." con botones rápidos "Código de vestimenta", "Estacionamiento", "¿Cuál es mi mesa?".`,
  },
  {
    id: "C04-whatsapp-bot-dudas",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Bot de dudas logísticas el día del evento.
- Invitado: "¿Cuál es el código de vestimenta?" → Bot: "Etiqueta rigurosa: traje oscuro y vestido largo."
- Invitado: "¿Dónde me estaciono?" → Bot: "Hay valet parking en la entrada principal sin costo. También estacionamiento en Av. Constitución 450." con ubicación.
- Invitado: "¿En qué mesa me toca?" → Bot: "Estás en la mesa 7, junto a la pista. Te comparto tu pase de nuevo." con miniatura del pase QR.
- Invitado: "¿Puedo llevar a mi hijo?" → Bot: "Esa pregunta la tiene que responder el anfitrión. Ya le avisé a Camila y te responderá aquí mismo." (paso a humano).`,
  },
  {
    id: "C05-whatsapp-encuesta",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Encuesta de satisfacción al día siguiente del evento.
- Bot: "¡Gracias por celebrar con nosotros! ¿Cómo calificarías tu experiencia?" con lista de 1 a 5 estrellas. Usuario elige 5.
- Bot: "¿Qué fue lo que más te gustó?" con botones "Banquete", "Decoración", "Atención del personal". Usuario elige "Banquete".
- Bot: "¿Algo que podamos mejorar? (opcional)" y el usuario escribe un comentario corto.
- Bot: agradecimiento y "¿Nos dejarías una reseña en Google?" con botón "Escribir reseña".`,
  },

  // ───── Continuación de flujos de WhatsApp (la pantalla móvil solo alcanza a mostrar el primer paso) ─────
  {
    id: "C01b-whatsapp-bot-comercial-cont",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Continuación de la conversación del bot comercial (misma cuenta "Salón Gran Imperial", misma fecha). Empieza cuando el prospecto ya respondió "20 de marzo 2027, unos 250, presupuesto 400 mil".
- Bot: "¡Buenas noticias! El sábado 20/03/2027 el Salón Gran Imperial está disponible. Te lo aparto 48 h sin costo." + imagen de render del salón decorado con leyenda "Representación ilustrativa". Botones: "Agendar visita", "Ver paquetes", "Hablar con un asesor".
- Prospecto toca "Agendar visita".
- Bot: lista de horarios (Jue 17:00, Sáb 11:00, Sáb 13:00). Prospecto elige "Sáb 11:00".
- Bot: confirmación de cita con dirección, botón "Cómo llegar" y "Te enviaremos un recordatorio un día antes".`,
  },
  {
    id: "C02b-whatsapp-rsvp-cont",
    dispositivo: "MOBILE",
    prompt: `${WHATSAPP}
PANTALLA: Continuación del RSVP (misma conversación con Luis). Empieza con su toque "Confirmar asistencia" ya enviado.
- Bot: "¡Qué gusto, Luis! ¿Qué platillo prefieres?" con lista: Medallón de res, Filete de salmón, Menú vegano, Menú infantil. Luis elige "Filete de salmón".
- Bot: "¿Tienes alguna alergia o necesitas silla para bebé? (opcional)" con botones "No, todo bien" / "Sí, quiero indicarlo". Luis toca "No, todo bien".
- Bot: "¡Listo! Tu pase de acceso llega en el siguiente mensaje 🎉".
- Arriba un indicador pequeño "Confirmado en 3 toques".`,
  },

  // ───────────────────────── BLOQUE D · RECEPCIÓN DÍA DEL EVENTO ─────────────────────────
  {
    id: "D01-escaner-qr",
    dispositivo: "MOBILE",
    prompt: `${MOVIL_RECEPCION}
PANTALLA: Escáner QR a pantalla completa: vista de cámara con marco de escaneo dorado al centro, texto "Apunta al código QR del invitado". Contador superior grande "Llegadas: 186 / 214 confirmados". Botones inferiores grandes: "Buscar por nombre" y linterna. Indicador de modo sin conexión verde "Funciona sin internet · última sincronización 18:42".`,
  },
  {
    id: "D02-resultado-escaneo",
    dispositivo: "MOBILE",
    prompt: `${MOVIL_RECEPCION}
PANTALLA: Resultado de escaneo dividido en dos estados mostrados uno junto al otro (dos teléfonos):
1) Acceso válido: fondo verde completo, palomita grande, "Bienvenido, Luis Martínez", "MESA 7" en tamaño enorme, platillo "Salmón", alerta destacada en ámbar "Alergia a nueces · avisar al mesero", botón "Siguiente invitado".
2) Pase no válido: fondo rojo, ícono de alerta, "Este pase ya se usó a las 19:12" (o "Pase no reconocido"), botones "Buscar por nombre" y "Llamar al coordinador".`,
  },
  {
    id: "D03-lista-llegadas",
    dispositivo: "MOBILE",
    prompt: `${MOVIL_RECEPCION}
PANTALLA: Lista de llegadas en tiempo real. Buscador grande arriba "Buscar invitado por nombre". Resumen: 186 llegaron, 28 por llegar, 6 sin confirmar que llegaron. Filtros en chips: Todos, Llegaron, Por llegar. Lista con nombre, mesa (número grande), hora de llegada o "Pendiente", y botón "Registrar entrada manual" en los pendientes. Indicador "Sin conexión: 3 entradas por sincronizar".`,
  },
];
