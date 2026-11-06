# Guía · Procesamiento IA en la nube con RunPod Serverless

> Decisión de MrM del 06/11/2026 (P-22): el sistema trae **dos procesamientos intercambiables**, `LOCAL` (la GPU de la máquina, hoy la GTX 1660) y `CLOUD_RUNPOD` (RunPod Serverless). Se cambia desde el panel **Procesamiento IA** del dueño de la plataforma, sin reiniciar nada.
> Esta guía explica cómo dejar listo `CLOUD_RUNPOD`. El código ya está hecho y probado con simulaciones; lo único que falta es la cuenta de RunPod y publicar la imagen.

## Cómo funciona (para entender qué se configura)

```
core-api ──(cola Redis, mensaje firmado)──► ai-pipeline (worker) ──► proveedor activo
                                                                     ├─ LOCAL: corre el pipeline aquí, en la GPU
                                                                     └─ CLOUD_RUNPOD: POST /run al endpoint de RunPod,
                                                                        espera con /status y devuelve el resultado
```

- El worker de RunPod corre **la misma imagen base, las mismas versiones y los mismos pesos** que el local (`services/ai-pipeline/Dockerfile.runpod`, `requirements-gpu.txt`, `app/pipeline/models.lock.json`).
- RunPod **no** necesita llegar a core-api: quien le habla es ai-pipeline, y quien reporta a core-api también es ai-pipeline.
- RunPod **sí** necesita llegar al almacenamiento de fotos: baja la foto y sube los resultados con URLs firmadas. Ver el paso 6.
- La API key y el endpoint ID se guardan **cifrados** en la base (llave `AI_CREDENTIALS_KEY` del `.env`), viajan cifrados por la cola y el panel solo los muestra enmascarados.

## Paso 1 · Crear la cuenta

1. Crea una cuenta en [runpod.io](https://www.runpod.io) con el correo de la empresa.
2. Agrega saldo (Billing). Serverless cobra por segundo de GPU en uso; los **workers activos** (paso 5) cobran aunque no haya trabajo.

## Paso 2 · Crear la API key

1. En la consola de RunPod, entra a **Settings → API Keys** y crea una llave nueva.
2. Si te deja limitar permisos, dale acceso solo a Serverless (lectura y ejecución del endpoint).
3. Cópiala a un lugar seguro: la vas a pegar en el panel en el paso 7. No la pongas en el repositorio, en el `.env` ni en un chat.

> La ubicación exacta del menú puede cambiar; si no la encuentras, busca "API Keys" en la consola.

## Paso 3 · Publicar la imagen del worker

Desde la raíz del proyecto, con Docker Desktop abierto. Usa un registro de imágenes (Docker Hub o GitHub Container Registry) **privado** si puedes.

```bash
docker build -f services/ai-pipeline/Dockerfile.runpod -t TU_USUARIO/salon-ai-runpod:0.5.0 services/ai-pipeline
```

```bash
docker push TU_USUARIO/salon-ai-runpod:0.5.0
```

- La imagen trae los pesos horneados, así que el arranque en frío no depende de Hugging Face. Desde el Sprint 6 son unos 12.5 GB: pre-proceso (Depth Anything V2 Small, Grounding DINO tiny, SAM 2.1 tiny) y render (SDXL-Lightning, ControlNet Depth, IP-Adapter, SigLIP).
- Usa siempre una **etiqueta con versión** (no `latest`) para saber qué corre en la nube. Si cambias `models.lock.json` o `requirements-gpu.txt`, publica una versión nueva y reconstruye también la imagen local (`docker compose up -d --build ai-pipeline`) para que sigan iguales.
- Si el registro es privado, en RunPod agrega las credenciales del registro (Settings → Container Registry Auth) y selecciónalas al crear el endpoint.

## Paso 4 · Crear el endpoint

1. En la consola: **Serverless → New Endpoint** y elige desplegar desde una imagen de Docker.
2. Imagen: `TU_USUARIO/salon-ai-runpod:0.5.0`.
3. GPU: puedes poner hasta tres tipos en orden de prioridad; si el primero no está disponible usa el siguiente. Para el render de Sprint 6 (SDXL + ControlNet + IP-Adapter) conviene 24 GB o más (el plan de la Fase 2 lista las opciones y costos).
4. Ajustes recomendados (defaults de la consola entre paréntesis, según la documentación de RunPod):
   - **Max workers** (3): cuántos trabajos a la vez como máximo; también es tu tope de gasto.
   - **Active workers** (0): ver el paso 5.
   - **Idle timeout** (5 s): súbelo a 60–120 s para que un worker que acaba de terminar espere al siguiente trabajo y no arranque en frío otra vez.
   - **Execution timeout** (600 s): déjalo en 600 s. Un pre-proceso tarda segundos; un render alta calidad, menos de un minuto.
   - **FlashBoot**: encendido (la consola lo trae encendido) para arranques en frío más rápidos.
   - Disco del contenedor: al menos 40 GB (la imagen con CUDA y unos 12.5 GB de pesos).
   - Variables de entorno: no hace falta ninguna.
5. Crea el endpoint y copia su **Endpoint ID** (aparece en la página del endpoint y en sus URLs: `https://api.runpod.ai/v2/<ENDPOINT_ID>/run`).

## Paso 5 · Worker tibio en horario de ventas

Sin workers activos, el primer trabajo después de un rato sin uso paga el arranque en frío (bajar la imagen la primera vez, cargar CUDA y modelos). Para que el vendedor vea la vista previa rápido mientras atiende clientes:

- En horario de ventas pon **Active workers = 1** (se cobra todo el tiempo que esté activo).
- Fuera de horario, regrésalo a **0**.
- Se cambia en la configuración del endpoint (Edit Endpoint). También se puede automatizar con la API de RunPod para actualizar endpoints; si se quiere un horario automático, es una tarea aparte (no está implementada).

## Paso 6 · Almacenamiento alcanzable desde internet

En desarrollo el almacenamiento S3 es local (`storage` en docker-compose) y RunPod **no puede verlo**. Antes de usar `CLOUD_RUNPOD` con fotos reales:

1. Usa un S3 en la nube (P-24: Cloudflare R2 o AWS S3) con un bucket **privado**.
2. En el `.env` del servidor configura `S3_ENDPOINT`, `S3_PIPELINE_ENDPOINT` y `S3_PUBLIC_ENDPOINT` con la URL pública del proveedor, y `S3_ACCESS_KEY` / `S3_SECRET_KEY` con sus llaves.
3. Las URLs firmadas vencen en 6 h (lo mismo que dura un trabajo en la cola).

La prueba de conexión y el benchmark **no** usan el almacenamiento, así que funcionan antes de este paso.

## Paso 7 · Conectar desde el panel

1. Entra como dueño de la plataforma (`/plataforma/ia`).
2. En la tarjeta **Nube (RunPod Serverless)** pega la **API key** y el **Endpoint ID** y pulsa **Guardar credenciales**. Verás algo como `llave rpa…AB12 · endpoint abc123`; la llave completa no se vuelve a mostrar.
3. Pulsa **Probar conexión**. Corre una inferencia pequeña en RunPod y muestra OK o el error, la GPU y el tiempo. La primera vez tarda más (arranque en frío).
4. Con la prueba en OK se habilita **Activar**. Desde ese momento los trabajos nuevos van a la nube; los que ya estaban en curso terminan donde empezaron.
5. Opcional: enciende **Respaldo automático**. Si el proveedor activo falla, el trabajo se reintenta en el otro, solo si el otro ya pasó su prueba.
6. Opcional: en **Salones y planes → Editar**, puedes forzar un proveedor para un salón concreto.

Cambiar la API key o el endpoint invalida la prueba anterior: hay que volver a probar antes de activar.

## Paso 8 · Medir la meta de < 4 s

La meta del Operativo §4 es que el render de vista previa salga en menos de 4.0 s (p95). Con el proveedor ya activo y un worker tibio:

1. En el panel, **Benchmark** → proveedor de la nube → 50 corridas.
2. Desde el Sprint 6 el benchmark mide el **render de vista previa** (SDXL-Lightning de 4 pasos) y compara su p95 contra 4.0 s. La tabla **Tiempos reales por proveedor** guarda también los tiempos de los renders reales (`generation_time_ms`).
3. Con 24 GB o más el render corre todo en la GPU; con menos, el mismo código usa CPU offload y tarda mucho más.

## Problemas comunes

| Síntoma en el panel | Causa probable | Qué hacer |
|---|---|---|
| "RunPod respondió 401" | API key mal copiada o sin permiso | Crea otra llave y vuelve a guardarla |
| "RunPod respondió 404" | Endpoint ID equivocado | Cópialo de la URL del endpoint |
| La prueba tarda varios minutos la primera vez | Arranque en frío bajando la imagen | Normal la primera vez; con Active workers = 1 desaparece |
| "No se pudieron descifrar las credenciales" | `AI_CREDENTIALS_KEY` distinta entre core-api y ai-pipeline, o cambió | Deben ser iguales; si se perdió, vuelve a capturar las credenciales |
| Pre-proceso en la nube falla al bajar la foto | El almacenamiento no es alcanzable desde internet | Paso 6 |
| "RunPod terminó en TIMED_OUT" | Execution timeout muy bajo o GPU saturada | Sube el timeout o los Max workers |

## Referencias
- Ajustes de endpoints de RunPod (defaults de workers, idle timeout, execution timeout, FlashBoot): [Endpoint settings](https://docs.runpod.io/serverless/endpoints/endpoint-configurations)
- Crear endpoints por API: [Create a serverless endpoint](https://docs.runpod.io/api-reference-v2/serverless/create-a-serverless-endpoint)
- Código: `services/ai-pipeline/app/providers.py` (cliente), `services/ai-pipeline/runpod_handler.py` (handler), `services/ai-pipeline/Dockerfile.runpod` (imagen).
