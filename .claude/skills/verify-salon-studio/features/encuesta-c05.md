# Encuesta de satisfacción (C05) y borrado a 90 días (P-45)

Sale por WhatsApp a las 10:00 del día siguiente al cierre: tres calificaciones de un toque y un comentario opcional.

## Driving it with control-salon

Preconditions: [cierre-a10.md](cierre-a10.md) corrida. No se puede esperar un día: se adelanta la hora programada con SQL, solo en la base `salon_e2e`.

```bash
sql() { services/core-api/.venv/bin/python -c "import psycopg,sys; psycopg.connect('postgresql://salon:salon@127.0.0.1:5433/salon_e2e', autocommit=True).execute(sys.argv[1])" "$1"; }
E=$(cat .verify-run/ev11b.txt); P=8182490007   # Camila Herrera, la anfitriona
sql "update events set survey_due_at = now() - interval '1 minute' where id = '$E'"
```

1. Unos 5 s después, `cs sim-read $P --last 1` → `encuesta_evento` con `[enc:<id>:salon:5 · 5 · Excelente]`, `4 · Muy bien` y `1 a 3`.
2. `S=$(cs sim-read $P --last 1 | grep -o 'enc:[0-9a-f-]*' | head -1)` y contesta: `$S:salon:5`, `$S:banquet:4`, `$S:service:bajo` (abre 3, 2 y 1) y `$S:service:2`, cada uno con `cs sim-send $P --reply-id … --reply-title …`.
3. `cs sim-send $P "La barra se quedó sin hielo"` → "¡Gracias por tu comentario!…".
4. En A10: Respuestas 1; Salón 5, Banquete 4, Servicio 2 y el comentario.
5. **Borrado.** `sql "update events set event_date = event_date - 95, survey_due_at = survey_due_at - interval '4 days' where id = '$E'"`. En unos 5 s, `cs api-get /events/$E/guests --as mariana` trae los nombres sin teléfono ni alergias, A10 conserva las calificaciones sin comentario y `cs sim-read` de un invitado ya no tiene mensajes.

Corrido el 22/12/2026.

## Gotchas

- La instancia revisa la agenda cada 3 s; en producción, cada 5 min.
- El borrado espera a que cierre la ventana de comentarios de la encuesta: mover solo `event_date` no borra nada.
- El borrado respeta el teléfono de quien tiene otro evento vigente o es un prospecto del salón.
