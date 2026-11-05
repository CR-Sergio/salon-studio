**DOCUMENTO DE DEFINICIÓN OPERATIVA Y JOURNEYS DEL SISTEMA DE GESTIÓN DE
EVENTOS**

*Modelo Funcional Detallado, Ciclo de Vida del Negocio, Flujos de
Usuario e Interacción con Inteligencia Artificial*

| **Proyecto:**              | Ecosistema Integral de Gestión de Salones, Eventos, CRM, Cotizaciones y Logística                                   |
|----------------------------|---------------------------------------------------------------------------------------------------------------------|
| **Enfoque del Documento:** | Definición Operativa Exhaustiva, Journeys de Usuario y Comprensión del Negocio (Sin Especificación Técnica de API)  |
| **Versión & Fecha:**       | v1.0 — Noviembre 2026                                                                                               |
| **Audiencia Objetivo:**    | Líderes de Operaciones, Diseñadores de Producto (Product Managers/UX), Equipos de Ventas & Coordinadores de Eventos |

**1. Visión Holística del Negocio y Modelo de Operación**

La industria de la organización de eventos y banquetes enfrenta una
desconexión crítica entre la prospección comercial, la planeación visual
de espacios, la personalización de la experiencia y la ejecución
logística en tiempo real. Esta plataforma unifica a los cuatro actores
fundamentales de un evento (Administrador del Recinto, Ejecutivo de
Ventas, Anfitrión/Cliente Final e Invitados) dentro de un mismo
ecosistema operativo continuo.

A través de este modelo, cada interacción—desde la primera pregunta en
WhatsApp de un prospecto hasta el escaneo del código QR en la entrada
del salón—se ejecuta bajo reglas de negocio automatizadas, asistencia
visual basada en Inteligencia Artificial y sincronización omnicanal sin
fisuras.

**1.1 Matriz de Roles y Alcance Operativo**

| **Rol / Actor**                   | **Objetivo Operativo Principal**                                                                 | **Puntos de Contacto con la Plataforma**                                                                 |
|-----------------------------------|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| Administrador del Salón / Gerente | Configurar políticas operativas, precios, capacidades, catálogos e inventario.                   | Portal Web: Configuración de Reglas, Catálogo de Productos y Alta de Fotos Base de Recintos.             |
| Ejecutivo de Ventas / Planner     | Convertir prospectos en contratos firmados, elaborar cotizaciones y dar seguimiento al pipeline. | Portal Web / App Móvil: CRM de Leads, Cotizador Dinámico, Generador de Renders y Calendario de Reservas. |
| Anfitrión (Cliente Final)         | Personalizar la ambientación, gestionar la lista de invitados, menús y distribución de mesas.    | App Móvil / Portal Web del Cliente: Simulador 3D de Decoración, Mapeador de Mesas 2D, Monitor de RSVP.   |
| Invitado al Evento                | Confirmar asistencia, seleccionar menú, especificar alergias y recibir acceso sin contratiempos. | WhatsApp (Mensajería Interactiva): Tarjeta de Invitación, Selección de Platillo, Bot de Dudas y Pase QR. |

**2. Definición Detallada de los Journeys Operativos (End-to-End)**

A continuación se describe el viaje completo que sigue una oportunidad
comercial desde su nacimiento hasta la ejecución y cierre posterior al
evento, dividida en 6 fases estratégicas.

**2.1 Fase 1: Prospección, Ingesta de Leads y Calificación Asistida por
IA**

• Origen de la Interacción: Un cliente potencial descubre el salón a
través de redes sociales, página web o envía un mensaje directo por
WhatsApp solicitando informes para una boda de 250 personas.  
• Atención Inmediata por el Agente Comercial IA: El bot saluda al
prospecto de manera cálida y profesional, analiza la consulta y solicita
datos clave (fecha tentativa, tipo de evento, aforo proyectado y
presupuesto estimado).  
• Consulta de Disponibilidad en Tiempo Real: La IA verifica el
calendario de salones y le confirma al cliente si la fecha está libre o
le ofrece alternativas cercanas si existe un bloqueo.  
• Calificación y Registro en CRM: El sistema crea automáticamente la
ficha del Lead en el CRM Básico, le asigna una puntuación de prioridad
(Lead Scoring) y programa una alerta para el ejecutivo de ventas
asignado.  
• Agendamiento de Cita Presencial / Virtual: La IA le ofrece al
prospecto horarios disponibles para visitar el salón. Si el cliente
elige un horario, se confirma la cita y se envía un recordatorio por
WhatsApp.

**2.2 Fase 2: Experiencia Inmersiva de Ambientación y Generación de
Cotizaciones**

• Cita y Demostración Visual Inmersiva: Durante la visita al salón o en
sesión remota, el ejecutivo de ventas utiliza la App Móvil o Portal Web
para mostrar la ambientación real del espacio.  
• Selección Granular de Combinaciones: Sobre la foto real del área de
banquetes o jardín del salón, el ejecutivo combina junto con el cliente
diferentes modelos de sillas (Crossback, Tiffany, Ghost), manteles
(Velvet, Liso, Brocado), vajilla (filo de oro, cerámica), arreglos
florales e iluminación.  
• Generación del Render Fotorrealista IA: Al dar clic en 'Visualizar
Ambientación Real', la Inteligencia Artificial procesa la foto del salón
real y aplica la combinación elegida respetando las luces, perspectiva y
arquitectura del lugar.  
• Construcción de la Cotización con Reglas de Negocio: El sistema
calcula automáticamente el subtotal consumiendo el catálogo activo. El
motor de reglas evalúa si aplica descuento por volumen de invitados,
recargo por fecha festiva o código de cupón promocional.  
• Emisión de la Propuesta Formal: Se genera una propuesta interactiva
con enlace web y versión PDF profesional con las fotos renderizadas de
la ambientación. La cotización cuenta con una vigencia parametrizada
(ej. 7 días).

**2.3 Fase 3: Cierre Comercial, Anticipo y Firma de Contrato**

• Revisión por el Cliente: El cliente recibe el enlace en su WhatsApp,
visualiza la cotización desglosada y hace comparativa interactiva con la
foto vacía vs render decorado.  
• Aceptación en Línea y Pago de Anticipo: El cliente acepta la propuesta
desde el portal. El sistema le exige el pago del anticipo estipulado en
las reglas de negocio (ej. 30%) para bloquear definitivamente la
fecha.  
• Conversión Automática de Lead a Evento Confirmado: El Lead cambia a
estado 'GANADO' en el CRM, el evento se bloquea en la agenda general y
se desbloquea el Panel de Planeación para el Anfitrión.

**2.4 Fase 4: Planeación Logística, Mapeo de Salón y Confirmación
WhatsApp (RSVP)**

• Distribución Métricade Mesas (Layout 2D): El anfitrión accede a la
herramienta de croquis interactivas. Posiciona las mesas (circulares,
rectangulares, VIP) respetando las medidas métricas reales y pasillos de
servicio.  
• Carga de Invitados y Asignación de Asientos: El anfitrión sube su
lista (.xlsx) y distribuye a los invitados en las mesas correspondientes
por grupos familiares o de amigos.  
• Envío Masivo de Invitaciones Interactivas vía WhatsApp: El sistema
programa el envío masivo de tarjetas digitales personalizadas a cada
invitado con botones interactivos \[Confirmar Asistencia / No
Asistir\].  
• Conversación Interactiva de RSVP: Al dar clic en 'Confirmar', el bot
de WhatsApp le pregunta al invitado su elección de menú (Carne, Pescado,
Vegano, Infantil), si requiere silla para bebé o si tiene alguna alergia
severa.  
• Emisión del Pase Digital con Código QR: Una vez completada la
encuesta, el invitado recibe su tarjeta digital personalizada con su
código QR de acceso y la asignación de su mesa.

**2.5 Fase 5: Día del Evento, Soporte IA en Tiempo Real y Check-in QR en
Puerta**

• Soporte Conversacional a Invitados (Bot de Dudas Logísticas): Horas
antes del evento, los invitados pueden preguntar al bot por WhatsApp:
'¿Cuál es el código de vestir?', '¿Dónde me puedo estacionar?', '¿A qué
hora es la recepción?' o '¿En qué mesa me toca?'. El bot RAG responde
con la información exacta del evento.  
• Control de Acceso y Escaneo QR en Puerta: El personal de recepción
utiliza la App Móvil para escanear el código QR del invitado. La
aplicación valida el pase en tiempo real, indica la mesa asignada, marca
la entrada y notifica al anfitrión en su panel.

**2.6 Fase 6: Cierre del Evento, Métrica y Evaluaciones Post-Evento**

• Conciliación de Consumos y Tiempos: El coordinador registra el cierre
del evento, contabiliza si hubo horas extra o consumos adicionales e
imparte el visto bueno final.  
• Encuesta Automatizada de Satisfacción: Al día siguiente, el sistema
envía un mensaje de agradecimiento y encuesta de satisfacción al
anfitrión y a los invitados para calificar el servicio del salón,
banquetes y atención.  
• Historial Comercial y Re-engagement: El cliente queda registrado en el
historial del CRM para futuros eventos (aniversarios, fiestas
corporativas).

**3. Detalle Exhaustivo de los Procesos Operativos Clave**

**3.1 Proceso de Reglas de Negocio Configurables por Salón**

Cada empresa o salón posee políticas comerciales únicas. El panel de
configuración permite parametrizar sin necesidad de programar:

- **Esquema de Pagos y Liquidación:** Configuración de porcentaje de
  anticipo inicial (ej. 30%), segundo pago (40%) y liquidación total
  obligatoria (15 días antes del evento).

- **Tolerancias de Aforo y Overbooking:** Porcentaje de cortesía de
  invitados imprevistos (ej. +5% de sillas/platillos) y cobro automático
  del costo extra por persona excedente.

- **Políticas de Cancelación:** Grilla de reembolsos en caso de
  cancelación del evento según el tiempo de anticipación (ej. \>90 días:
  80%; 30-90 días: 50%; \<30 días: 0%).

- **Horas Extra y Penalizaciones:** Establecimiento de costo por hora
  adicional de espacio, personal de servicio, barra libre y recargos por
  desalojo tardío.

**3.2 Proceso de Composición Visual IA y Fotometría de Salones**

El motor de Inteligencia Artificial actúa sobre fotografías tomadas
directamente en las instalaciones del cliente. El proceso de composición
visual comprende:

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>📌 COMPOSICIÓN DE ESPACIOS E IA VISUAL<br />
</strong>DETALLE DEL PROCESO DE AMBIENTACIÓN VISUAL CON IA:<br />
1. Mapeo de Geometría Base: El administrador sube fotos del salón vacío.
El sistema calcula los planos horizontales (piso), verticales
(paredes/columnas) y puntos de luz naturales.<br />
2. Superposición de Capas Decorativas: El usuario selecciona la
combinación de mantel, servilleta, cubiertos, copa, silla y centro de
mesa.<br />
3. Síntesis Fotorrealista: La IA genera la escena manteniendo las
dimensiones reales, integrando las sombras producidas por las luces del
recinto y reflejos en la cristalería.<br />
4. Slider Comparativo: Permite desplazar una línea vertical sobre la
foto para comparar 'Salón Vacío' vs 'Salón Decorado' en tiempo
real.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

**3.3 Proceso de Gestión de Confirmaciones y Asistencia vía WhatsApp**

El flujo de confirmación no es un simple mensaje de texto, sino un canal
conversacional interactivo:

- **Entrega Dinámica:** Cada invitado recibe un mensaje personalizado
  con el nombre de los anfitriones, tipo de evento y botones
  interactivos.

- **Recolección de Menú y Dietas:** Si el invitado confirma, el bot le
  despliega las opciones de platillo principales (Ej. Medallón de Res /
  Filete de Salmón / Menú Vegano) y pregunta por restricciones
  médicas/alergias.

- **Sincronización de Contadores:** El panel del anfitrión actualiza al
  instante la cantidad de platillos requeridos por tipo para entregar al
  proveedor de catering.

- **Boleta Digital con QR:** Se expide el pase de ingreso con el resumen
  de mesa, mapa GPS de llegada y código de barra/QR seguro.

**4. Criterios de Calidad, Experiencia de Usuario y Desempeño
Operativo**

| **Dimensión de Calidad**  | **Criterio / Expectativa Operativa**                                  | **Impacto en la Experiencia de Negocio**                                                     |
|---------------------------|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------------|
| Tiempo de Respuesta IA    | Generación de render decorativo en \< 4.0 segundos.                   | Permite mostrar combinaciones en vivo durante la cita de ventas sin impaciencia del cliente. |
| Facilidad de Confirmación | Proceso de RSVP por WhatsApp en \< 3 clics.                           | Aumenta la tasa de respuesta de invitados del 40% tradicional a más del 85%.                 |
| Operatividad Offline QR   | Lectura de códigos QR en puerta sin dependencia de internet alto.     | Evita filas o retrasos en la recepción del evento aunque falle el Wi-Fi del salón.           |
| Fidelidad Fotorrealista   | Alta concordancia entre el render generado y la decoración instalada. | Elimina falsas expectativas y reduce reclamos de clientes sobre la ambientación final.       |

**5. Roadmap de Adopción e Implementación Operativa**

**🚀 Fase A: Configuración y Carga de Catálogos (Semanas 1 - 3)  
** Alta de salones, configuración del motor de reglas de negocio, carga
del catálogo de banquetes/mobiliario y subida de fotografías base de las
áreas del recinto.

**🚀 Fase B: Habilitación Comercial & CRM (Semanas 4 - 6)  
** Puesta en marcha del CRM de Leads, capacitación al equipo de ventas
en el cotizador interactivo y conexión del bot comercial por WhatsApp.

**🚀 Fase C: Despliegue de Inmersión IA & Croquis 2D (Semanas 7 - 9)  
** Activación del motor de renders de ambientación fotorrealista y del
diseñador métrico de croquis/mesas para anfitriones.

**🚀 Fase D: Operación Logística Total & Bot de Invitados (Semanas 10 -
12)  
** Lanzamiento del bot de soporte a invitados en tiempo real y
habilitación del escáner de pases QR en la App Móvil para puerta.
