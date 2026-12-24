# App de recepción (D01-D03), llegadas en B01 y asistencia en A10

La app valida pases sin internet y guarda las entradas hasta que vuelve la red (Operativo §2.5 y §4). Aquí corre su versión web en 3012.

## Driving it

**Cámara, sin red y sincronización:** `cs` no puede poner una imagen frente a la cámara ni cortar la red. La receta son las pruebas "Puerta", "Puerta con red" (dos puertas a la vez, entradas pendientes y cierre) y "Trabajador" (alta en Reglas, solo recepción, anular sin red) de `apps/web/e2e/sprint12.spec.ts`, que usa la imagen del pase que salió por WhatsApp. Necesita S3 en 8333 y esta instancia apagada (comparten base):

```bash
bash .claude/skills/verify-salon-studio/verify.sh down
cd apps/web && npx playwright test --trace off sprint12
```

Deja las capturas en `docs/capturas/fase4/`: escáner sin conexión, cuántos entran, acceso registrado, pase usado, llegadas y el panel B01.

**Entrada a mano, con `cs`** (evento de hoy con invitados: [cierre-a10.md](cierre-a10.md), Preconditions):

1. `cs goto http://localhost:3012/`, `cs fill --label "Correo" --value mariana@salon-studio.example`, `cs fill --label "Contraseña" --value salon2026`, `cs click --role button --name "Entrar"`.
2. Elige el evento de hoy y `cs click --role button --name "Abrir la puerta"` → `cs wait-text "En línea"`.
3. `cs click --role button --name "Buscar por nombre" --last`, `cs fill --label "Buscar por nombre, grupo o mesa" --value "<nombre>"` y `cs click --role button --name "Registrar entrada manual de <nombre>"`. Con varias personas, elige cuántas y pulsa "Registrar N personas".
4. **Lado del dato.** `cs api-get /events/$E/door --as mariana --expr "d => d.guests.map(g => [g.name, g.entries])"`.
5. `cs goto /eventos/$E` → la región "Llegadas" cuenta a las personas. `cs goto /eventos/$E/cierre` → "Asistentes reales" ya viene lleno.

**Anular, con `cs`:** en la fila, `cs click --role button --name "Anular última entrada de <nombre>"` y "Sí, anular" → la fila vuelve a "Por llegar" o "Sin confirmar", y en el paso 4 la entrada ya no sale.

**Trabajador:** `cs goto /reglas`, pestaña "Invitados y recepción", región "Trabajadores de recepción". Con esa cuenta la app solo lista el evento de hoy y el de anoche; en el portal dice "Esta cuenta es para la app de recepción".

**Pase con la mesa anterior:** cambia la mesa de alguien con pase enviado en `/eventos/$E/invitados` antes del día del evento → el aviso con "Reenviar pase" y, en `/eventos/$E`, "Pases con la mesa anterior".

## Gotchas

- La puerta no abre antes del día del evento ("Todavía no es el evento").
- En la versión web la sesión vive en memoria: al recargar hay que volver a entrar. En el teléfono queda en el llavero.
- Dos teléfonos sin red pueden admitir de más (Q19): B01 lo avisa con "Entraron más personas que pases".
