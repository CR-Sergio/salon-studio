# Dudas del invitado (C04)

Después de confirmar, el invitado escribe por WhatsApp. "¿En qué mesa me toca?" sale del dato (`GUESTS.table_id`), sin LLM. Una duda del evento se contesta solo con los datos de su evento y su recinto (P-44). Una alergia o una silla para bebé se guardan, y el bot repite lo que guardó (Q8). Lo demás recibe una respuesta corta (Q27) (PLAN_FASE3 §10 Sprint 11, Op §2.5).

## Sub-features

- `c04-mesa` "¿En qué mesa me toca?" → "Te toca la mesa 8." o, sin mesa, "Aún no tienes mesa asignada.".
- `c04-evento` código de vestimenta, estacionamiento y hora de recepción, de los datos del evento.
- `c04-ajena` lo que no está en los datos → "No tengo ese dato. Escríbele a los anfitriones o al salón.".
- `c04-nota` "Mi hija es alérgica a la nuez" → "Anoté: …", y B03 lo muestra en la columna Alergias y en "Con alergias (1)".
- `c04-aislado` el bot comercial no ve los datos del evento: un número que no es invitado recibe "No tengo ese dato…".

## How to get to it (user POV)

- El invitado, en el mismo chat de WhatsApp de su invitación. En esta instancia, el simulador.

## Driving it with control-salon

Preconditions: [rsvp-whatsapp.md](rsvp-whatsapp.md) corrida (López con mesa 8, Mateo sin mesa) y los datos del evento de [invitados-b03.md](invitados-b03.md) (vestimenta, estacionamiento y recepción).

1. **Mesa.** `cs sim-send 8155501001 "¿En qué mesa me toca?"` → "Te toca la mesa 8.". `cs sim-send 8155501002 "¿En qué mesa me toca?"` → "Aún no tienes mesa asignada.".
2. **Datos del evento.**
   - `cs sim-send 8155501001 "¿Cuál es el código de vestimenta?"` → "Con gusto. Código de vestimenta: Etiqueta rigurosa.".
   - `cs sim-send 8155501001 "¿Hay estacionamiento?"` → "Con gusto. Estacionamiento: Valet parking en la entrada principal.".
   - `cs sim-send 8155501001 "¿A qué hora es la recepción?"` → "Con gusto. La recepción es a las 19:00.".
3. **Ajena.** `cs sim-send 8155501001 "¿Venden boletos de avión?"` → "No tengo ese dato. Escríbele a los anfitriones o al salón.".
4. **Nota.** `cs sim-send 8155501001 "Mi hija es alérgica a la nuez"` → "Anoté: Mi hija es alérgica a la nuez".
5. **Aislamiento.** Con un teléfono nuevo que no es invitado (`814` + 7 dígitos), `cs sim-send $TEL "Hola"` y `cs sim-send $TEL "¿Cuál es el código de vestimenta?"` → "No tengo ese dato. ¿Quieres que te comunique con una persona del salón?…".
6. **En pantalla.** `cs goto /simulador-whatsapp`, `cs fill --label "Teléfono del cliente" --value 8155501001`, `cs wait-text "La recepción es a las 19:00"`, `cs click --text "Te toca la mesa 8." --exact` y `cs screenshot --path docs/capturas/sprint11/C04-dudas.png`.
7. **Lado del dato.**
   - `cs api-get /events/$(cat .verify-run/ev.txt)/guests --as mariana --expr "d => (d.items ?? d.guests ?? d).filter(g => g.allergies).map(g => [g.first_name, g.allergies])"` → `[["Familia López","Mi hija es alérgica a la nuez"]]`.
   - `cs goto /eventos/$(cat .verify-run/ev.txt)/invitados` y `cs snapshot | grep "Con alergias"` → `Con alergias (1)`.

Corrido el 21/11/2026: las respuestas de los pasos 1 a 5 salieron tal cual; la alergia quedó en la fila de López.

## Gotchas

- El LLM y los embeddings son falsos (`E2E_FAKE_LLM`). Con ellos, "¿Dónde me estaciono?" contesta "No tengo ese dato" porque no comparte palabras con "Estacionamiento"; usa "¿Hay estacionamiento?". Con el modelo real, la suite de Q8 sí la clasifica como duda (DECISIONES, Implementación del Sprint 11); que bge-m3 encuentre el fragmento es inferido, aquí no se corrió.
- El clasificador falso guarda el texto completo como detalle ("Mi hija es alérgica a la nuez"); el real lo resume ("alergia a nueces").
- La mesa nunca pasa por el LLM: si contesta otra cosa, el número no es invitado o no tiene invitación.
- El texto del bot de invitados sin dato no ofrece "asesor"; el del bot comercial sí.
