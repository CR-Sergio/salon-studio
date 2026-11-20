# Mapa de verificación de Salón Studio

Fuente mantenida para verificar el comportamiento que ve el usuario en el portal. Lee este índice antes de manejar la app y usa el archivo de la función como receta.

## Condiciones de partida

- Instancia levantada con `bash .claude/skills/verify-salon-studio/verify.sh up` (web 3011, API 8011, broker 8014, base `salon_e2e` recién sembrada).
- `verify.sh doctor` sale con 0 antes de empezar.
- Nunca manejes una instancia que no levantó esta corrida (la de `npm run dev` en 3000 es de MrM).

## Convenciones

- Entra por `/login` ("Correo electrónico", "Contraseña", botón "Entrar") con los usuarios del seed (contraseña `salon2026`): Mariana (ADMIN), Carlos (SALES).
- Roles y nombres accesibles (ARIA) antes que selectores CSS o posiciones.
- Comprobaciones por API: `POST http://127.0.0.1:8011/api/v1/auth/login` con el encabezado `X-Client-Type: native` devuelve `access_token` para `Authorization: Bearer`.
- Lo que crees en la corrida lleva un sufijo único (`Prueba <hora>`); el siguiente `up` recrea la base.

## Pruebas y omisiones

- Captura la acción y el estado que resulta, no solo la pantalla final, más una lectura por API del dato guardado.
- Anota con cada evidencia la función y la entrada usada.
- Si un camino no se puede alcanzar, repórtalo con el comando intentado y la condición que faltó; no lo des por verificado por otra entrada.

## Funciones

| Archivo | Pantalla | Qué cubre |
|---|---|---|
| [ficha-lead.md](ficha-lead.md) | A03 `/crm/<id>` | Expediente, citas, conversación de WhatsApp, reenviar acceso del anfitrión |
| [cotizador.md](cotizador.md) | A06 `/cotizador/<id>` | Conceptos, enviar, aceptación, anticipo → WON, PDF y WhatsApp |
| [simulador-whatsapp.md](simulador-whatsapp.md) | `/simulador-whatsapp` | Bot comercial C01/C01b, RAG, pedir asesor |
| [propuesta-b04.md](propuesta-b04.md) | B04 `/propuesta/<token>` y `/anfitrion/acceso/<token>` | Ver y aceptar la propuesta sin sesión; acceso del anfitrión |
| [ambientacion.md](ambientacion.md) | A05 `/ambientacion` | Render (falso), adjuntar a cotización, enviar por WhatsApp |
