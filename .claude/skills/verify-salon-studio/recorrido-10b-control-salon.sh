#!/usr/bin/env bash
# El recorrido del Sprint 10b (recorrido-10b.mjs), pero solo con comandos de control-salon. Prueba de terminado del Paso 2.
# Uso, desde la raíz y con `verify.sh up` recién hecho (la fecha 20/03/2027 debe estar libre):
#   bash .claude/skills/verify-salon-studio/recorrido-10b-control-salon.sh
# El transcript de cada comando queda en .verify-run/evidencia/control-salon/transcript.log.
set -euo pipefail
cs() { node "$(dirname "$0")/control-salon.mjs" "$@"; }
T="814$(date +%s | tail -c 8)"
OUT=.verify-run/evidencia/control-salon
HOST_PASS="Fiesta-demo-2027"
mkdir -p "$OUT"
echo "=== recorrido-10b con control-salon · teléfono $T ===" >>"$OUT/transcript.log"

cs doctor
cs login mariana

# Simulador: C01 → apartado (las opciones llegan como lista: "Apartar Jardín Principal" no cabe en 20 caracteres)
cs goto /simulador-whatsapp
cs fill --label "Teléfono del cliente" --value "$T"
cs fill --within "Teléfono simulado" --label Mensaje --value "Hola"
cs click --role button --name Enviar --exact
cs wait-text "asistente virtual" --timeout 90
cs fill --within "Teléfono simulado" --label Mensaje --value "Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil"
cs click --role button --name Enviar --exact
cs wait-text "¡Buenas noticias!" --timeout 90
cs click --role button --name "Apartar Jardín Principal" --within "Conversación" --last
cs wait-text "Te aparté" --timeout 90
cs screenshot --path "$OUT/01-simulador-c01-apartado.png"

LID=$(cs api-get /crm/leads --expr "d => d.find(l => l.phone.endsWith('$T')).id")
QID=$(cs api-get "/quotations?lead_id=$LID" --expr "d => d[0].id")

# Render adjunto (render falso de verify) con la cámara sembrada del mismo recinto de la cotización
LOC=$(cs api-get "/quotations/$QID" --expr "d => d.location_id")
FOTO=$(cs api-get "/locations/$LOC/photos" --expr "d => d.find(p => p.status === 'READY').id")
ITEMS=$(cs api-get /catalog/items --expr "d => JSON.stringify(d.filter(i => i.available_in_quoter).slice(0, 2).map(i => i.id))")
RID=$(cs api-post /ai/render-decoration --json "{\"location_photo_id\":\"$FOTO\",\"selected_decoration_ids\":$ITEMS,\"lighting_preset\":\"WARM\",\"quotation_id\":\"$QID\"}" --expr "d => d.id")
for _ in $(seq 60); do
  [ "$(cs api-get "/ai/renders/$RID" --expr "d => d.status")" = DONE ] && break
  sleep 1
done
cs api-post "/quotations/$QID/renders/$RID" --expr "d => d.status"

# A06: un concepto, "Enviar propuesta" y "Enviar por WhatsApp"
ITEM=$(cs api-get /catalog/items --expr "d => d.find(i => i.available_in_quoter).id")
cs api-post "/quotations/$QID/items" --json "{\"catalog_item_id\":\"$ITEM\",\"quantity\":\"250\"}" --expr "d => d.quote_number"
cs goto "/cotizador/$QID"
cs click --role button --name "Enviar propuesta al cliente"
cs wait-text "Enviada"
cs click --role button --name "Enviar por WhatsApp"
cs wait-text "Cotización enviada por WhatsApp." --timeout 60

# B04 sin sesión: "Ambientación del Salón" y aceptar
cs open-link "$T" propuesta
cs wait-text "Ambientación del Salón"
cs screenshot --path "$OUT/02-b04-ambientacion.png"
cs check --role checkbox
cs click --role button --name "Aceptar propuesta y apartar la fecha"
cs wait-settle
cs screenshot --path "$OUT/03-b04-aceptada.png"

# A06: anticipo por la web
cs login mariana
cs goto "/cotizador/$QID"
cs click --role button --name Registrar --exact --within "Registrar pago"
cs wait-text "Evento confirmado" --timeout 60
cs screenshot --path "$OUT/04-a06-anticipo.png"

# Enlace del anfitrión en el teléfono simulado → crear acceso → login del anfitrión
cs open-link "$T" anfitrion --timeout 90
cs wait-text "Tu panel de anfitrión"
HOST_EMAIL="anfitrion$T@example.com"
cs fill --label "Tu correo" --value "$HOST_EMAIL" --timeout 3 || true   # solo si el lead no tiene correo
cs fill --label "Contraseña (mínimo 10 caracteres)" --value "$HOST_PASS"
cs fill --label "Repite la contraseña" --value "$HOST_PASS"
cs click --role button --name "Crear mi acceso"
cs wait-text "Listo. Entra con"
cs screenshot --path "$OUT/06-anfitrion-acceso-creado.png"
cs login host --email "$HOST_EMAIL" --password "$HOST_PASS"
cs screenshot --path "$OUT/07-anfitrion-dentro.png"

# Lado del dato
STATUS=$(cs api-get "/quotations/$QID" --expr "d => d.status + ' · ' + d.acceptance.by")
STAGE=$(cs api-get "/crm/leads/$LID" --expr "d => d.stage")
BOT=$(cs api-get "/crm/leads/$LID/activity" --expr "d => { const b = d.filter(a => a.description.startsWith('Bot de WhatsApp:')); return b.length + ' renglones del bot, con usuario: ' + b.filter(a => a.user_id).length }")
RENDERS=$(cs api-get "/quotations/$QID/renders" --expr "d => d.length")
cs login mariana
cs goto "/crm/$LID"
cs wait-text "Aceptó el cliente en línea"
cs screenshot --path "$OUT/08-a03-bitacora-y-aceptacion.png"
echo "RESULTADO: cotización $STATUS · lead $STAGE · renders $RENDERS · $BOT" | tee -a "$OUT/transcript.log"
[ "$STATUS" = "ACCEPTED · ONLINE" ] && [ "$STAGE" = WON ] && [ "$RENDERS" = 1 ] && [[ "$BOT" == *"con usuario: 0" ]] && echo PASS | tee -a "$OUT/transcript.log"
