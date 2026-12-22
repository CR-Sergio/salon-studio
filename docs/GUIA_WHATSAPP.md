# Guía · Probar WhatsApp (Meta Cloud API) sin pagar

> Para MrM. **Las cuentas las creas tú**: el código nunca crea cuentas ni guarda llaves en el repo. Plan: `docs/PLAN_FASE3.md` (P-38, P-39).
> Las pantallas de Meta cambian seguido: si un nombre no coincide, busca la opción equivalente en el panel de la app.

## 0. Sin cuentas: el SIMULADOR

Para desarrollo y demos no hace falta Meta.
- Con `WHATSAPP_SIMULATOR=1` el portal muestra `/simulador-whatsapp`: un chat donde tú eres el lead o el invitado.
- Los mensajes pasan por el mismo webhook firmado y por el mismo bot que en producción.
- Las pruebas automáticas (Playwright) usan este camino.

## 1. Lo que da Meta gratis para probar

- **App de desarrollador** en developers.facebook.com, con el producto **WhatsApp**.
- **Número de prueba** de Meta, para mandar mensajes sin registrar un número propio. Admite **hasta 5 destinatarios verificados**: los números a los que les mandarás, cada uno confirmado con un código.
- **Token temporal**, que dura pocas horas: sirve para una primera prueba. Para trabajar varios días, un **token de System User** desde el Business Manager.
- La plantilla preaprobada **`hello_world`**, para probar envíos fuera de la ventana de 24 h.

**Costos (página oficial de precios, 12/11/2026)**
- Lo que te mandan los usuarios no se cobra.
- Desde el 01/10/2026, Meta da **1,000 mensajes de servicio gratis por número al mes**: respuestas dentro de la ventana de 24 h.
- Las plantillas *utility*, *marketing* y *authentication* se cobran por mensaje entregado, según el país.

Para las pruebas basta con quedarse en el número de prueba y en pocas conversaciones.

## 2. Pasos (los haces tú)

1. **Crea la app** en developers.facebook.com: tipo "Business", y agrega el producto **WhatsApp**.
2. En **WhatsApp → API Setup** anota:
   - el **Phone number ID** del número de prueba;
   - el **WhatsApp Business Account ID** (WABA).
3. En **"To"**, agrega y verifica hasta 5 números destinatarios: el tuyo y los de prueba.
4. En **App settings → Basic**, copia el **App Secret**. Con él el broker verifica `X-Hub-Signature-256`.
5. Inventa un **Verify token**: una frase aleatoria, por ejemplo con `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
6. Genera un **token de acceso**: el temporal para probar, o uno de System User.
7. **Captura las credenciales en el panel `/plataforma` → WhatsApp del salón**:
   - Phone number ID, WABA, token, App Secret y Verify token.
   - Se guardan cifradas (Fernet); la pantalla solo muestra los últimos 4 caracteres.
   - Pulsa **"Probar conexión"**.
   - **No las pongas en `.env`, en el código ni en un chat.**

## 3. Túnel gratis para el webhook

Meta necesita una URL pública con HTTPS. Sin pagar y sin cuenta:

```bash
cloudflared tunnel --url http://localhost:8003
```

- `cloudflared` es de Cloudflare y gratis. El *quick tunnel* no pide cuenta y da una URL `https://<algo>.trycloudflare.com`, que cambia en cada arranque.
- `8003` es el puerto del whatsapp-broker en docker-compose.
- **Qué queda expuesto:** el túnel publica todo el puerto, pero el broker solo atiende ahí el webhook. `/internal/*` responde 404 si la petición trae encabezados de proxy o túnel (`X-Forwarded-For`, `Cf-Connecting-IP`), y la documentación (`/docs`) está apagada. En producción, el proxy debe enrutar solo `/api/v1/webhooks/whatsapp` al broker.

En la app de Meta, ve a **WhatsApp → Configuration → Webhook**:
- **Callback URL:** `https://<algo>.trycloudflare.com/api/v1/webhooks/whatsapp`
- **Verify token:** el mismo del paso 5. Meta llama al GET y el broker responde el `hub.challenge` si coincide.
- **Suscríbete** a `messages`, que incluye los estados de entrega, y a `user_id_update`, que avisa cuando Meta le cambia el identificador a un cliente con nombre de usuario.

## 4. Prueba de punta a punta

1. Desde tu teléfono (verificado en el paso 3), escribe "Hola" al número de prueba.
2. En los logs del broker debe verse el mensaje recibido. Los teléfonos salen enmascarados y nunca se imprime el token.
3. Debe verse también la firma válida y la respuesta del bot comercial.
4. En el portal, el lead nuevo aparece en el Kanban con origen WhatsApp.
5. Si mandas el mismo mensaje dos veces (Meta reintenta si no respondemos 200 a tiempo), se procesa una sola vez.

## 5. Plantillas

Se crean en **WhatsApp Manager → Message templates**, con idioma **Spanish (MEX), `es_MX`** y el nombre exacto. La aprobación puede tardar de minutos a días; mientras tanto, el simulador permite seguir.

El orden de las variables y de los botones es fijo, porque lo llena `services/whatsapp-broker/app/outbound.py`. **Los textos son una propuesta**: se pueden cambiar sin tocar el código si las variables quedan en el mismo orden. Meta puede pedir ajustes o cambiar la categoría.

| Nombre | Categoría | Variables, en orden | Botones de respuesta rápida, en orden |
|---|---|---|---|
| `invitacion_evento` | Utility | 1 anfitriones, 2 tipo de evento, 3 fecha, 4 recinto, 5 fecha límite, 6 pases | "Confirmar asistencia", "No podré asistir" |
| `pase_listo` | Utility | Encabezado: **imagen**. Cuerpo: 1 leyenda del pase (nombre, pases, platillos y mesa) | — |
| `acceso_anfitrion` | Utility | 1 mensaje completo con el enlace al panel | — |
| `aviso_cancelacion` | Utility | 1 nombre, 2 evento ("la boda de Camila y Andrés"), 3 fecha, 4 recinto, 5 frase del reembolso o de contacto | — |
| `encuesta_evento` | Marketing | 1 nombre, 2 evento, 3 recinto | "5 · Excelente", "4 · Muy bien", "1 a 3" |

Textos propuestos:

- **`invitacion_evento`:** "¡Hola! {{1}} te invitan a su evento ({{2}}) el {{3}} en {{4}}. Confirma antes de: {{5}}. Tu invitación incluye {{6}} pases. ¿Nos acompañas?"
- **`pase_listo`:** "Tu pase para el evento está listo: {{1}}. Muestra el código QR en la entrada."
- **`acceso_anfitrion`:** "Hola, tenemos noticias de tu evento. {{1}} Si no reconoces este mensaje, ignóralo."
- **`aviso_cancelacion`:** "Hola, {{1}}. Te avisamos que se canceló {{2}}, programado para el {{3}} en {{4}}. {{5}} Gracias por tu comprensión."
- **`encuesta_evento`:** "¡Gracias por celebrar con nosotros, {{1}}! Fue un gusto recibirlos en {{2}} en {{3}}. ¿Cómo calificas el salón?"

`recordatorio_cita` y `cotizacion_lista` están previstas en el plan, pero la app todavía no las manda: no hace falta crearlas.

Cuando Meta las apruebe, pulsa **"Probar conexión"** en `/plataforma` para que la app lo sepa.

## 6. Seguridad

- **Nunca** pegues el token ni el App Secret en el repo, en un ticket o en un chat. Si se expone, **regenéralo** en Meta y vuelve a capturarlo en `/plataforma`.
- El broker rechaza con 401 todo POST sin firma válida.
- El túnel rápido es solo para pruebas. En producción, el webhook va detrás del dominio propio con HTTPS.
