# App de recepción (Expo / React Native)

Valida en la puerta los pases QR que los invitados reciben por WhatsApp, **también sin internet** (Operativo §2.5 y §4; SRS §6 Fase 4; mockups D01, D02 y D03). La usa el personal del salón con su cuenta del portal. Diseño: [`docs/FASE4_DISENO.md`](../../docs/FASE4_DISENO.md) §5.

## Usarla

1. Entra **con internet** y abre la puerta del evento: el teléfono guarda la lista. Desde ahí ya no necesita red.
2. Escanea el pase. Si la fila tiene varias personas, la app pregunta cuántas entran.
3. Quien no trae su pase entra desde **Llegadas**, buscando su nombre.
4. No cierres sesión en la puerta: borra las listas del teléfono y, sin internet, no se puede volver a entrar.
5. Al volver la red, las entradas pendientes se mandan solas. La app dice cuántas faltan, en la puerta y en la lista de eventos.
6. Con dos puertas y red, un pase usado en una ya no entra en la otra. Sin red no se ven entre sí: usen un solo teléfono.

## Correrla

```bash
npm ci
EXPO_PUBLIC_API_URL=http://IP-DE-TU-PC:8000 npx expo start   # escanea el QR con Expo Go
npm run typecheck && npm test                                # lo mismo que corre scripts/check.sh
npm run export:web                                           # versión web, la que usa Playwright
```

El teléfono no ve el `localhost` de tu PC: usa su IP en la red local. Una app instalada exige `EXPO_PUBLIC_API_URL` y debe ser `https://`: Android e iOS bloquean `http://`. La versión web sirve para probar; su origen debe estar en `CORS_ORIGINS`.

## Prueba en un iPad simulado

`.github/workflows/ipad.yml` corre en cada PR que toca esta carpeta, en una Mac de GitHub: compila la app, la instala en un iPad simulado y recorre `e2e/ipad.yaml` con Maestro contra `e2e/servidor.mjs`. Registra y anula sin red, cierra la app a medias y revisa que todo llegue al volver la red. Las capturas quedan en el artefacto `ipad`. El simulador no tiene cámara: leer un QR se prueba en un iPad o teléfono de verdad.

## Dónde está cada cosa

| Archivo | Qué hace |
|---|---|
| `src/door/pass.ts` | Lee el pase y revisa la firma Ed25519 con la llave pública del salón |
| `src/door/door.ts` | Reglas de la puerta: pase válido, usado o rechazado, totales y búsqueda |
| `src/door/store.ts` | Lo que guarda el teléfono: sesión, lista, cola de entradas y sincronización |
| `src/device.ts` | Conexión con el teléfono: almacenamiento, llavero, red y reloj |
| `src/ui/` | Pantallas |

`src/door/` no depende de React: se prueba con Node. `pass-vectors.json` lo genera core-api (`WRITE_PASS_VECTORS=1 pytest tests/test_pass_vectors.py`) para que los dos lados lean el mismo pase igual.
