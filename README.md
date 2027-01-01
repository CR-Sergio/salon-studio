# Salón Studio

Sistema para salones de eventos: prospectos (CRM), cotizador con PDF, calendario, vista previa de la decoración con IA y un bot de WhatsApp para clientes e invitados.

Esta página dice **qué hay que crear para que la app funcione al 100 % con clientes reales**: cuentas, conexiones, claves y lo que falta programar. Por decisión de MrM (22/12/2026), **hoy todo sigue en simulación** y nada de esto es necesario para usar la demo.

- Reglas y alcance: [`CLAUDE.md`](CLAUDE.md), [SRS v5](docs/Requerimientos_Tecnicos_Sistema_Eventos_Render_IA_v5.md) y [Definición Operativa](docs/Definicion_Operativa_Procesos_Journeys_Eventos_v1.md).
- Demo privada con link de Cloudflare: `bash deploy/demo/up.sh` ([instrucciones en el archivo](deploy/demo/up.sh)).
- Decisiones: [`docs/DECISIONES.md`](docs/DECISIONES.md). Avance por sprint: [`docs/AVANCE.md`](docs/AVANCE.md).

## 1. Qué funciona hoy y qué falta

| Parte | Hoy | Para que sea real |
|---|---|---|
| CRM, catálogo, cotizador, PDF, calendario, cierre y cancelación | Funciona completo | Servidor, dominio y base de datos (§3) |
| WhatsApp: bot de ventas, invitaciones, pases, encuesta y avisos | Funciona en el simulador del portal; no sale ningún mensaje real | Cuenta de Meta por salón (§4) y un ajuste de programación (§9) |
| Respuestas del bot | Modelo de lenguaje gratis en la computadora local | Servidor con ese modelo, o un modelo en la nube (§5) |
| Vista previa con IA | Corre en la GPU local: unos 34 min por imagen en la GTX 1660. La mejora de calidad está en pausa | GPU con 24 GB o más, propia o rentada (§6) |
| Cobros | El vendedor registra a mano los pagos recibidos | Pasarela de pago: falta decidir cuál y programarla (§9) |
| Croquis 2D de mesas | Funciona completo en el portal, a la escala del recinto | Capturar el largo y ancho de cada recinto en Recintos |
| Pase QR en la puerta | Funciona, también sin internet, en la app de recepción (`apps/mobile`). El administrador da de alta a los trabajadores de la puerta en Reglas de negocio. Se probó en el navegador, no en un teléfono | Generar la app para Android y iPhone, y publicarla (§9) |

## 2. Lista de cuentas por crear

Créalas a nombre de la empresa, con un correo de la empresa y verificación en dos pasos. "Obligatoria" significa que sin ella la app no puede salir a producción.

| # | Cuenta | Para qué | ¿Obligatoria? |
|---|---|---|---|
| 1 | Registrador de dominios | El dominio, por ejemplo `app.tudominio.com` | Sí |
| 2 | Proveedor de servidor (VPS o nube) | Donde corren la web, la API y el broker de WhatsApp | Sí |
| 3 | PostgreSQL administrado | Los datos y sus respaldos. Puede ir en el mismo servidor si alguien se encarga de respaldarlo | Recomendada |
| 4 | Cloudflare R2 o AWS S3 | Fotos, renders e imágenes de los pases | Sí |
| 5 | Meta: portafolio comercial, app de desarrollador y cuenta de WhatsApp Business | Mandar y recibir WhatsApp | Sí, para vender los módulos de WhatsApp |
| 6 | RunPod, y un registro de imágenes (Docker Hub o GitHub) | GPU rentada para la vista previa | Solo si no hay GPU propia suficiente |
| 7 | Modelo de lenguaje en la nube compatible con OpenAI | Bot más rápido, sin GPU propia | Opcional |
| 8 | Mercado Pago o Stripe, a nombre de cada salón | Cobro en línea | Todavía no: falta programarlo |
| 9 | Expo, y Google Play Console o Apple Developer | Generar y publicar la app de recepción | Sí, para validar pases en la puerta |

No hace falta cuenta de correo (la app no manda correos), de mapas (usa enlaces de OpenStreetMap) ni de Hugging Face (los modelos de imagen que se usan son de descarga pública).

## 3. Servidor, dominio, base de datos y archivos

**Dominio y HTTPS**
- [ ] Compra el dominio y apúntalo al servidor.
- [ ] Instala un certificado HTTPS (Let's Encrypt es gratis). La sesión y Meta lo exigen.
- [ ] Pon un proxy, por ejemplo nginx, con estas rutas:
  - `/api/v1/webhooks/whatsapp` va al broker (puerto 8003);
  - todo lo demás va a la web (puerto 3000), que ya reenvía `/api/v1` a la API.
- [ ] Haz que el proxy **sobrescriba** `X-Forwarded-For` con la IP real, y pon en `TRUSTED_PROXIES` la IP desde la que la web se conecta a la API. Sin eso, el límite de intentos de inicio de sesión por IP es uno solo para todos.
- [ ] No publiques la API (8000), la base, Redis, el pipeline de IA (8002) ni Ollama (11434).

**Base de datos y cola**
- [ ] PostgreSQL 16 con las extensiones **PostGIS** y **pgvector**. Confirma que el proveedor permite las dos.
- [ ] Usuario y contraseña propios: `salon/salon`, de `docker-compose.yml`, es solo para desarrollo.
- [ ] Respaldo diario automático, y una prueba de restauración antes de abrir.
- [ ] Redis 7 con contraseña y guardado en disco.

Las tablas se crean solas: la API aplica las migraciones al arrancar en Docker.

**Archivos (S3)**
- [ ] Un bucket **privado**, por ejemplo `salon-fotos`.
- [ ] Llaves con permiso solo sobre ese bucket.
- [ ] Una regla CORS que permita `GET` desde tu dominio: la pantalla de fotos la necesita para pintar las zonas detectadas.
- [ ] El bucket debe responder por internet con enlaces firmados: Meta descarga de ahí los pases y RunPod, las fotos.

## 4. WhatsApp (Meta), por cada salón

Paso a paso para la app, el número de prueba y el webhook: [`docs/GUIA_WHATSAPP.md`](docs/GUIA_WHATSAPP.md).

**Se crea en Meta**
- [ ] Portafolio comercial y **verificación del negocio**. Un portafolio nuevo empieza con un límite de 250 mensajes iniciados por el salón; verificarlo es una de las formas de subir a 2,000. Una boda de 300 invitados ya no cabe en el límite inicial.
- [ ] App de tipo negocio con el producto WhatsApp, publicada en modo activo (*Live*).
- [ ] Cuenta de WhatsApp Business (WABA) con un **número propio** que reciba SMS o llamadas. Si ese número ya usa WhatsApp, hay que borrar esa cuenta antes de registrarlo, y después ya no se puede usar en la app de WhatsApp.
- [ ] Nombre para mostrar, y un PIN de dos pasos para el número. Guarda el PIN.
- [ ] **Forma de pago.** Desde el 01/10/2026 Meta cobra los mensajes de servicio después de 1,000 gratis al mes por número, y sin forma de pago deja de entregarlos. Las plantillas se cobran por mensaje entregado.
- [ ] Usuario del sistema con token permanente y permisos `whatsapp_business_messaging` y `whatsapp_business_management`.
- [ ] Webhook con la dirección `https://TU-DOMINIO/api/v1/webhooks/whatsapp`, suscrito a `messages` y a `user_id_update` (avisa cuando Meta le cambia el identificador a un cliente).
- [ ] Las 5 plantillas que usa la app, en español de México (`es_MX`) y **aprobadas**: `invitacion_evento`, `pase_listo`, `acceso_anfitrion`, `aviso_cancelacion` y `encuesta_evento`. Variables y botones exactos: [guía, §5](docs/GUIA_WHATSAPP.md#5-plantillas).

**Se captura en la app**, en `/plataforma` → WhatsApp del salón. Se guarda cifrado:
- [ ] Phone number ID, WABA ID, token, App Secret y Verify token.
- [ ] Pulsa **Probar conexión**: también trae las plantillas aprobadas. Repítelo cada vez que Meta apruebe una.

La app usa la versión v23.0 de la API de Meta, vigente hasta el 08/10/2027. Se cambia con `META_GRAPH_URL`.

## 5. Modelo de lenguaje del bot

Ollama hace falta **siempre**: con el modelo `bge-m3` busca en la información del salón, y basta con CPU. Para redactar las respuestas hay dos opciones, que se cambian en `/plataforma/ia`:

| Opción | Qué se crea | Nota |
|---|---|---|
| **Local** (gratis) | Los modelos `qwen3.5:4b` (GPU) y `qwen3.5:2b` (CPU) en Ollama | En la GTX 1660 contesta en unos 2 s; con 5 chats y un render a la vez, en más de 20 s |
| **Nube** | Cuenta y API key de un servicio compatible con OpenAI. Se capturan su URL `https://…/v1`, el modelo y la llave | Se paga por uso. Las conversaciones salen a ese proveedor: menciónalo en el aviso de privacidad |

```bash
docker volume create ollama-models
docker compose --profile llm up -d ollama
docker compose exec ollama ollama pull bge-m3
docker compose exec ollama ollama pull qwen3.5:4b
docker compose exec ollama ollama pull qwen3.5:2b
```

En `docker-compose.yml`, `ollama` pide una GPU NVIDIA. En un servidor sin GPU hay que quitarle el bloque `deploy`.

El `reranker` mejora las respuestas y es opcional. Para usarlo, descarga `bge-reranker-v2-m3-Q8_0.gguf` (repositorio `gpustack/bge-reranker-v2-m3-GGUF` de Hugging Face) en `datos/modelos/` y corre `docker compose --profile llm up -d reranker`.

## 6. GPU para la vista previa con IA

La meta es menos de 4 segundos por imagen. Se elige en `/plataforma/ia`:
- **Local:** una tarjeta NVIDIA de 24 GB o más en el servidor, con NVIDIA Container Toolkit. Los modelos se descargan solos la primera vez.
- **Nube (RunPod):** cuenta con saldo, API key, imagen publicada en un registro y Endpoint ID. Paso a paso: [`docs/GUIA_GPU_NUBE.md`](docs/GUIA_GPU_NUBE.md). El código está hecho, pero nunca se ha probado con una cuenta real. El servicio `ai-pipeline` debe seguir corriendo en tu servidor, porque es el que habla con RunPod; en un servidor sin GPU también hay que quitarle el bloque `deploy`.

Cada insumo del catálogo necesita además [su propia foto](docs/GUIA_FOTOS_CATALOGO.md).

Un salón sin el módulo de IA no necesita nada de esta sección.

## 7. Claves y configuración del servidor

Van en el `.env` del servidor, **nunca en git ni en un chat**. Las claves de producción deben ser nuevas, no las de desarrollo.

| Variable | Valor en producción |
|---|---|
| `APP_ENV` | `production` |
| `WHATSAPP_SIMULATOR` | `0`. Con `1`, la app no arranca en producción |
| `FEATURES_DISABLED` | Vacía para ofrecer todos los módulos. `.env.example` apaga `WHATSAPP_INVITADOS`: quítalo para usar el bot de invitados, también en el simulador. **Si tu `.env` es anterior a la Fase 4, quita de ahí `CROQUIS_2D,CHECKIN_QR`**: con ellos el croquis y la recepción siguen apagados |
| `WEB_PUBLIC_URL` | `https://TU-DOMINIO`. De ahí salen los enlaces de propuestas y anfitriones; sin ella la app no arranca en producción |
| `CORS_ORIGINS` | `https://TU-DOMINIO` |
| `COOKIE_SECURE` | `1` |
| `TRUSTED_PROXIES` | La IP desde la que la web se conecta a la API |
| `DATABASE_URL`, `REDIS_URL` | Las conexiones de §3 |
| `WHATSAPP_BROKER_URL`, `AI_PIPELINE_URL` (API); `CORE_API_INTERNAL_URL` (API y broker); `OLLAMA_URL`, `RERANKER_URL` (broker) | Las direcciones internas entre servicios. `docker-compose.yml` ya las trae |
| `JWT_SECRET`, `INTERNAL_SECRET` | Dos claves distintas. `INTERNAL_SECRET` y `AI_CREDENTIALS_KEY` deben ser iguales en la API, el broker y el pipeline de IA: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `REDIS_PASSWORD` | Otra clave, con el mismo comando |
| `AI_CREDENTIALS_KEY` | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `S3_ENDPOINT`, `S3_PUBLIC_ENDPOINT`, `S3_PIPELINE_ENDPOINT` | La dirección del proveedor S3 |
| `S3_BUCKET`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Los datos de tu bucket |
| `CORE_API_URL` (en la web, también al compilar) | La dirección interna de la API |

**Guarda una copia de `AI_CREDENTIALS_KEY` en un gestor de contraseñas.** Si se pierde, hay que volver a capturar las credenciales de Meta, RunPod y el modelo en la nube, y repetir la verificación en dos pasos.

`docker-compose.yml` es de desarrollo. Tiene valores fijos para `DATABASE_URL`, `CORS_ORIGINS` y las direcciones S3, y no pasa `WEB_PUBLIC_URL`, `S3_BUCKET`, `S3_REGION` ni `TRUSTED_PROXIES`: ponerlas en el `.env` no basta (§9).

## 8. Primer arranque

1. **No corras `python -m app.seed` en producción**: crea salones de ejemplo y usuarios con una contraseña que está publicada en el código.
2. Crea la cuenta del dueño de la plataforma. Dentro del contenedor `core-api`:

   ```bash
   python -c '
   import getpass
   from app.db import SessionLocal
   from app.models import User, UserRole
   from app.security import hash_password
   correo, nombre = input("Correo: ").strip().lower(), input("Nombre: ").strip()
   clave = getpass.getpass("Contraseña (12 o más): ")
   assert len(clave) >= 12, "La contraseña es muy corta"
   with SessionLocal() as db:
       db.add(User(tenant_id=None, email=correo, full_name=nombre, role=UserRole.PLATFORM_OWNER, password_hash=hash_password(clave)))
       db.commit()
   print("Cuenta creada")'
   ```

3. Entra a `/plataforma`, activa la verificación en dos pasos con una app como Google Authenticator y guarda los códigos de respaldo.
4. Crea cada empresa en `/plataforma` → «Nueva empresa»: elige la plantilla de su giro (o copia otra empresa) y completa lo que pide «Falta para entregar»: contacto, marca, reglas, recintos, precios y usuarios. Todo se cambia ahí mismo después.
5. Conecta su WhatsApp (§4) y elige los proveedores de IA (§5 y §6).
6. El administrador del salón sube las fotos de sus recintos y revisa sus reglas y política de cancelación.

## 9. Lo que falta programar

No se resuelve creando cuentas. Lo marcado con **(bloquea)** va antes de atender al primer cliente real.

- [ ] **(bloquea)** Despliegue de producción: contenedor para la web y una configuración aparte de `docker-compose.yml` que reciba las variables de §7.
- [ ] **(bloquea)** Política de seguridad de contenido (CSP) en la web y límite de intentos en Redis, pendientes de la revisión de seguridad.
- [ ] Prueba completa con el número de prueba de Meta: hasta hoy solo se ha probado con el simulador. Incluye a un cliente con nombre de usuario, que Meta puede entregar sin teléfono: el bot ya lo atiende, pero solo se probó con mensajes hechos según la documentación de Meta.
- [ ] Pasarela de pago. Falta que MrM elija Mercado Pago o Stripe.
- [ ] Recordatorio de cita por WhatsApp: la plantilla está prevista, pero la app todavía no lo manda.
- [ ] Calidad de la vista previa con IA, en pausa desde el 12/11/2026.
- [ ] App de recepción: generarla con Expo (`EXPO_PUBLIC_API_URL=https://TU-DOMINIO`, siempre con `https`), decidir el nombre y el identificador en las tiendas, y probarla con teléfonos reales, sin red y de noche. La app necesita que el proxy deje pasar `/api/v1`, como ya lo hace la web.
- [ ] Vigilancia: avisos si se cae un servicio, falla un respaldo o se llena el disco.

**Legal:** cada salón maneja teléfonos y alergias de los invitados. Un abogado debe revisar el aviso de privacidad, los términos de uso y el contrato con los salones. Meta también pide la dirección pública de un aviso de privacidad para publicar la app.

## 10. Desarrollo

Cómo llega un cambio del pedido a la demo: [`docs/FLUJO_DESARROLLO.md`](docs/FLUJO_DESARROLLO.md).

```bash
bash scripts/setup.sh        # deja todo listo desde un clon limpio
bash scripts/check.sh        # pruebas, tipos y estilo
cd apps/mobile && npx expo start   # la app de recepción (ver apps/mobile/README.md)
bash scripts/check.sh full   # lo anterior más las pruebas de pantalla (necesita Docker)
```

Para probar WhatsApp sin cuentas, deja `APP_ENV=development` y `WHATSAPP_SIMULATOR=1` y abre `/simulador-whatsapp` en el portal.

## Fuentes de los datos de Meta

Consultadas el 22/12/2026. Meta cambia precios y reglas seguido: confírmalos antes de contratar.
[Precios](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing) · [Límites de mensajes](https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits) · [Números](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers/) · [Nombres de usuario](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids) · [Versiones de la API](https://developers.facebook.com/docs/graph-api/changelog/versions)
