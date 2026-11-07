# Especificación de la ambientación IA · capas, zonas y modos

> Fuente: SRS v5.0 §2.1-§2.4 y Definición Operativa §2.2, §3.2. Decisión de MrM del 07/11/2026 (`docs/DECISIONES.md`). Este archivo no agrega requisitos: ordena lo que dicen los documentos y marca qué está hecho.

## Modos
| Modo | Foto de entrada | Qué hace | Estado |
|---|---|---|---|
| **Vestir** (principal) | Zona **vacía o con distribución base** (SRS §2.1, §2.3 paso 2; Op §3.2 "salón vacío"; slider "Foto Real Vacía", SRS §2.4) | COLOCA las capas elegidas sobre la foto, sin borrar nada | Parcial: mantel, sillas (reemplazo en su lugar) y luz sí; colocar lugares puestos y centro de mesa en la mesa vacía, en construcción |
| **Reestilizar** (extensión) | Zona ya decorada ("Mesa montada") | REEMPLAZA elementos existentes, conservando el resto | Hecho como respaldo: borrado previo (LaMa), vajilla por homografía, matting de copas, fondo original fuera de las siluetas, métricas calibradas |

Los elementos salen del **catálogo activo** del salón (SRS §2.2, Op §2.2). Las imágenes de diseño que suba el cliente no están en los documentos (extensión futura posible).

## Capas (SRS §2.2)
| Grupo | Opciones del documento | Implementado | Falta |
|---|---|---|---|
| **Mantelería y textiles** | Mantel base: Liso, Velvet, Brocado, Lentejuela | ✅ Mantel por material del catálogo (ZeST), con caída y borde liso | Lentejuela y brocado sin probar con fotos reales |
| | Camino de mesa | — | Colocar sobre el eje de la mesa (como el centro de mesa) |
| | Servilletas en tela con aro metálico/madera | Reestilizar: se conservan las de la foto | Vestir: colocar una por lugar |
| **Sillería y mobiliario** | Silla: Phoenix, Tiffany, Crossback, Ghost de acrílico, Luis XVI | ✅ Reemplazo en su lugar, cantidad y pose (generación del Sprint 7, ControlNet Depth) | Fidelidad de material (color) y forma exacta del catálogo |
| | Sillas VIP, salas lounge | — | Colocar mobiliario nuevo (no reemplazo) |
| **Vajilla, cristalería y cubertería** | Plato base: Cristal con filo dorado, Cerámica artesanal, Mármol | ✅ Reestilizar: por homografía sobre los platos reales | Vestir: colocar un lugar por silla |
| | Cubertería: Dorada, Negra mate, Plata | Reestilizar: se conserva la de la foto | Vestir: colocar |
| | Copas: Labradas, Filo de oro, Color tintado | Reestilizar: originales con matting | Vestir: colocar |
| **Diseño floral y centros de mesa** | Estilo (Altos con base de herrería, Bajos cilíndricos, Guías de eucalipto), Flor (Rosas, Orquídeas, Hortensias), Paleta (Pastel, Otoñal, Blanco puro) | ✅ Modo agregar (P-35) en la franja central con espacio libre; estilo/flor/paleta desde el insumo del catálogo | Reestilizar: reemplazar el centro existente |
| **Iluminación y efectos** | Luz arquitectónica: Warm White, Amber, RGB | ✅ `lighting_preset` WARM, AMBER, RGB_PARTY (+ NATURAL_DAY) como corrección global + texto | — |
| | Chandeliers de cristal, techo LED "cielo estrellado", humo denso para el vals | — | Sin implementar |

## Zonas (SRS §2.1) y vocabulario de segmentación
| Zona | Para qué (documento) | Vocabulario (`vocabulary.json`) | Falta |
|---|---|---|---|
| **Mesas / Banquete** | Mantelería, vajilla y centros de mesa sobre el área vacía o con distribución base | mesa, mantel, silla, vajilla (platos), **copa, cubertería, servilleta, camino de mesa, centro de mesa** (07/11/2026), piso, fondo | — |
| **Pista y escenario** | Tipos de pista (madera, charol, acrílico iluminado, vinil impreso), estructuras de luz y pantallas | pista, escenario, piso, fondo | Estructuras y pantallas |
| **Entrada / Recepción / Photo booth** | Arcos florales, letreros neón, arreglos de bienvenida, túneles de luz | arco, entrada, piso, fondo | Neón, arreglos y túneles |
| **Jardín y exteriores** (P-28) | Carpas, iluminación serie/hada, sombrillas, salas lounge | piso, mesa, silla, carpa, fondo | Luces serie, sombrillas, lounge |

## Fotos base (A09)
Se piden fotos de la **zona vacía o con distribución base**. Si el pre-proceso detecta vajilla o centro de mesa en una foto de Mesas, A09 la marca **"Mesa montada (modo Reestilizar)"** y recomienda subir la foto vacía.
