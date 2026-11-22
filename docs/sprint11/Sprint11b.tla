---------------------------- MODULE Sprint11b ----------------------------
(* Sprint 11b · el ciclo de vida del evento: CONFIRMED -> CLOSED | CANCELLED (docs/SPRINT11B_DISENO.md §6).
   A10 cierra el evento (Op §2.6, Q14) o lo cancela (P-42, Q12). La encuesta C05 sale de un evento CLOSED (Q13).
   P-45 borra los teléfonos y las conversaciones de los invitados 90 días después del evento (Q16).
   Lo revisa TLC 1.7.4 (docs/sprint11/correr_tlc.sh). Las constantes eligen qué guardas del diseño están puestas,
   para ver el camino que rompe cada regla cuando falta su guarda.
   Sprint11.tla sigue siendo el modelo de la fila del invitado; este modelo no la repite. *)
EXTENDS Integers, FiniteSets

CONSTANTS Fixes,     \* subconjunto de {"DIA_DEL_SALON", "ANTES_DE_LA_FECHA", "CIERRE_DESDE_EL_DIA", "CANDADO_CANCELAR",
                     \*   "CANDADO_REEMBOLSO", "ENCUESTA_UNA_VEZ", "SOLO_TERMINADOS", "TELEFONO_COMPARTIDO", "CORTE", "ESPERA_ENCUESTA"}
          Gate,      \* authorize-send: "POR_PROPOSITO" (diseño) | "ACTUAL" (código del Sprint 11) | "AL_ENCOLAR" (sin revisar al enviar)
          Clicks,    \* 1 | 2: peticiones a la vez (doble clic, dos ADMIN, dos ejecutivos, dos ticks del broker)
          Detalle    \* "COMPLETO" (mensajes y otro evento con el mismo teléfono) | "CICLO" (solo el ciclo, para el diagrama)

Req == 1..Clicks
Full == Detalle = "COMPLETO"
Fix(f) == f \in Fixes
Min(x, y) == IF x < y THEN x ELSE y

\* Operativo §3.1: > 90 días 80 %, 30-90 días 50 %, < 30 días 0 %. Policy = pricing.refund_percentage con la política por defecto
Grid(d) == IF d > 90 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0
Policy(d) == IF d >= 91 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0
\* La tabla de authorize-send (kind = GUESTS): qué propósito puede salir con cada estado del evento
Allowed(s, p) == CASE s = "CONFIRMED" -> p \in {"INVITATION", "DISHES", "PASS", "ANSWER"}
                   [] s = "CLOSED"    -> p \in {"SURVEY", "ANSWER"}
                   [] s = "CANCELLED" -> p \in {"CANCEL_NOTICE", "ANSWER"}
Purposes == {"INVITATION", "PASS", "ANSWER", "CANCEL_NOTICE"}

VARIABLES ev, day,                                   \* estado del evento; tiempo respecto a event_date (zona del salón)
          cpc, notices, owed, badPct, cancelLate, closeEarly, flipped,  \* A10: cancelar y cerrar
          rpc, rread, regs,                          \* PAYMENTS.kind = REFUND que registra el ejecutivo
          q, badSend, wrongRefusal,                  \* mensajes en la cola del broker y lo que authorize-send decide
          due, claims, sq, surveys,                  \* C05: la encuesta
          gdata, conv, ev2, pick, cut, purgedCurrent, lostOther,  \* P-45
          surveyLost                                 \* la encuesta llega después de P-45

vars == <<ev, day, cpc, notices, owed, badPct, cancelLate, closeEarly, flipped, rpc, rread, regs,
          q, badSend, wrongRefusal, due, claims, sq, surveys, gdata, conv, ev2, pick, cut, purgedCurrent, lostOther, surveyLost>>
cancelVars == <<cpc, notices, owed, badPct, cancelLate, flipped>>
refundVars == <<rpc, rread, regs>>
msgVars == <<q, badSend, wrongRefusal>>
surveyVars == <<due, claims, sq, surveys>>
retVars == <<gdata, conv, ev2, pick, cut, purgedCurrent, lostOther, surveyLost>>

\* Días que faltan para el evento, contados en la zona del salón, según en qué parte del tiempo estamos
DaysNow == IF Full THEN (CASE day = "ANTES" -> {100, 91, 90, 60, 30, 29, 10, 1} [] day = "DIA" -> {0} [] OTHER -> {-90})
           ELSE (CASE day = "ANTES" -> {91, 60, 10} [] day = "DIA" -> {0} [] OTHER -> {-90})

Init == /\ ev = "CONFIRMED" /\ day = "ANTES"
        /\ cpc = [r \in Req |-> "IDLE"] /\ notices = 0 /\ owed = FALSE /\ badPct = FALSE
        /\ cancelLate = FALSE /\ closeEarly = FALSE /\ flipped = FALSE
        /\ rpc = [r \in Req |-> "IDLE"] /\ rread = [r \in Req |-> 0] /\ regs = 0
        /\ q = {} /\ badSend = FALSE /\ wrongRefusal = FALSE
        /\ due = FALSE /\ claims = 0 /\ sq = 0 /\ surveys = 0
        /\ gdata = "PRESENT" /\ conv = {"E1"} /\ ev2 = "NONE" /\ pick = "NONE" /\ cut = {}
        /\ purgedCurrent = FALSE /\ lostOther = FALSE /\ surveyLost = FALSE

\* ---------- El tiempo pasa (tenant_today) ----------
TimePasses == /\ \/ day = "ANTES" /\ day' = "DIA"
                 \/ day = "DIA" /\ day' = "MAS_90"
              /\ UNCHANGED <<ev, cancelVars, closeEarly, refundVars, msgVars, surveyVars, retVars>>

\* ---------- A10 · cancelar (P-42) ----------
DateOk == ~Fix("ANTES_DE_LA_FECHA") \/ day = "ANTES"           \* Q12: solo antes de la fecha del evento
\* Lo que escribe una cancelación: estado, aviso, porcentaje y si hay reembolso
CancelWrite ==
  \E d \in DaysNow, evening \in BOOLEAN :
    LET counted == IF Fix("DIA_DEL_SALON") \/ ~evening THEN d ELSE d - 1   \* date.today() en UTC: de noche ya es mañana
    IN /\ ev' = "CANCELLED"
       /\ flipped' = (flipped \/ ev # "CONFIRMED")              \* un evento ya cerrado o cancelado cambia de estado
       /\ notices' = Min(notices + 1, 2)                       \* aviso_cancelacion al anfitrión
       /\ badPct' = (badPct \/ Policy(counted) # Grid(d))
       /\ owed' = (Policy(counted) > 0)
       /\ cancelLate' = (cancelLate \/ day # "ANTES")
       /\ q' = IF Full THEN q \cup {"CANCEL_NOTICE"} ELSE q    \* notify_guests: aviso a los invitados
\* Con candado: SELECT … FOR UPDATE, revisa y escribe en la misma transacción; repetir devuelve lo guardado
CancelLocked(r) ==
  /\ Fix("CANDADO_CANCELAR") /\ cpc[r] = "IDLE" /\ cpc' = [cpc EXCEPT ![r] = "DONE"]
  /\ IF ev = "CONFIRMED" /\ DateOk
       THEN CancelWrite
       ELSE UNCHANGED <<ev, notices, owed, badPct, cancelLate, flipped, q>>
  /\ UNCHANGED <<day, closeEarly, refundVars, badSend, wrongRefusal, surveyVars, retVars>>
\* Sin candado: lee el evento, revisa, y escribe después (UPDATE por id, sin volver a revisar)
CancelRead(r) ==
  /\ ~Fix("CANDADO_CANCELAR") /\ cpc[r] = "IDLE"
  /\ cpc' = [cpc EXCEPT ![r] = IF ev = "CONFIRMED" /\ DateOk THEN "READ" ELSE "DONE"]
  /\ UNCHANGED <<ev, day, notices, owed, badPct, cancelLate, flipped, closeEarly, refundVars, msgVars, surveyVars, retVars>>
CancelCommit(r) ==
  /\ cpc[r] = "READ" /\ cpc' = [cpc EXCEPT ![r] = "DONE"]
  /\ CancelWrite
  /\ UNCHANGED <<day, closeEarly, refundVars, badSend, wrongRefusal, surveyVars, retVars>>

\* ---------- A10 · cerrar (Op §2.6, Q14: asistencia a mano) ----------
Close == /\ ev = "CONFIRMED" /\ (~Fix("CIERRE_DESDE_EL_DIA") \/ day # "ANTES")
         /\ ev' = "CLOSED" /\ closeEarly' = (closeEarly \/ day = "ANTES")
         /\ UNCHANGED <<day, cancelVars, refundVars, msgVars, surveyVars, retVars>>

\* ---------- El ejecutivo registra el reembolso (PAYMENTS.kind = REFUND, tope events.refund_amount) ----------
RefundRead(x) ==
  /\ rpc[x] = "IDLE" /\ ev = "CANCELLED" /\ owed
  /\ IF Fix("CANDADO_REEMBOLSO")
       THEN /\ rpc' = [rpc EXCEPT ![x] = "DONE"]
            /\ regs' = IF regs = 0 THEN 1 ELSE regs              \* bajo FOR UPDATE: lo pagado no pasa del tope
            /\ UNCHANGED rread
       ELSE /\ rpc' = [rpc EXCEPT ![x] = "READ"] /\ rread' = [rread EXCEPT ![x] = regs]
            /\ UNCHANGED regs
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, msgVars, surveyVars, retVars>>
RefundCommit(x) ==
  /\ rpc[x] = "READ" /\ rpc' = [rpc EXCEPT ![x] = "DONE"]
  /\ regs' = IF rread[x] = 0 THEN Min(regs + 1, 2) ELSE regs   \* el tope se revisó con lo que leyó antes
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, rread, msgVars, surveyVars, retVars>>

\* ---------- Mensajes: la cola del broker y authorize-send ----------
Guard(p) == CASE Gate = "POR_PROPOSITO" -> Allowed(ev, p)
              [] Gate = "ACTUAL"        -> p = "CANCEL_NOTICE" \/ ev = "CONFIRMED"   \* guest_tools.authorize_guest_message hoy
              [] OTHER                  -> TRUE                                        \* solo se revisó al encolar
Enqueue(p) == /\ Full /\ p \in {"INVITATION", "PASS", "ANSWER"} /\ p \notin q
              /\ (p = "ANSWER" \/ ev = "CONFIRMED")              \* invitaciones y pases se encolan con el evento CONFIRMED
              /\ q' = q \cup {p}
              /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, badSend, wrongRefusal, surveyVars, retVars>>
Authorize(p) == /\ p \in q /\ q' = q \ {p}
                /\ IF Guard(p)
                     THEN badSend' = (badSend \/ ~Allowed(ev, p)) /\ UNCHANGED wrongRefusal
                     ELSE wrongRefusal' = (wrongRefusal \/ Allowed(ev, p)) /\ UNCHANGED badSend
                /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, surveyVars, retVars>>

\* ---------- C05 · la encuesta ----------
SurveyDue == /\ ev = "CLOSED" /\ ~due /\ due' = TRUE           \* survey_due_at: las 10:00 del salón después del cierre
             /\ surveyLost' = (surveyLost \/ gdata = "PURGED")    \* P-45 ya borró los teléfonos: la encuesta no tiene a quién ir
             /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, claims, sq, surveys,
                            gdata, conv, ev2, pick, cut, purgedCurrent, lostOther>>
\* El tick del broker pide /surveys/due: devuelve las filas sin sent_at; dos ticks pueden devolver la misma fila
Claim == /\ due /\ surveys = 0 /\ claims < Clicks /\ claims' = claims + 1 /\ sq' = sq + 1
         /\ surveyLost' = (surveyLost \/ gdata = "PURGED")
         /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, due, surveys,
                        gdata, conv, ev2, pick, cut, purgedCurrent, lostOther>>
AuthorizeSurvey ==
  /\ sq > 0 /\ sq' = sq - 1
  /\ IF ~Guard("SURVEY")
       THEN wrongRefusal' = (wrongRefusal \/ Allowed(ev, "SURVEY")) /\ UNCHANGED <<badSend, surveys>>
       ELSE IF Fix("ENCUESTA_UNA_VEZ") /\ surveys > 0
              THEN UNCHANGED <<badSend, wrongRefusal, surveys>>  \* ALREADY_SENT: sent_at ya estaba puesto
              ELSE /\ surveys' = Min(surveys + 1, 2)
                   /\ badSend' = (badSend \/ ~Allowed(ev, "SURVEY"))
                   /\ UNCHANGED wrongRefusal
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, q, due, claims, retVars>>

\* ---------- P-45 · retención de 90 días ----------
\* Otro evento del salón invita al mismo teléfono (Q9: un invitado de dos eventos)
OtherEventStarts == /\ Full /\ ev2 = "NONE" /\ ev2' = "CURRENT" /\ conv' = conv \cup {"E2"}
                    /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, surveyVars,
                                   gdata, pick, cut, purgedCurrent, lostOther, surveyLost>>
\* Fase 1 (core-api): elige los eventos vencidos y los teléfonos que se pueden borrar, con la hora de corte
RetentionPick ==
  /\ gdata = "PRESENT" /\ pick = "NONE" /\ day = "MAS_90"
  /\ (~Fix("SOLO_TERMINADOS") \/ ev # "CONFIRMED")
  /\ (~Fix("ESPERA_ENCUESTA") \/ ev # "CLOSED" \/ (due /\ claims > 0 /\ sq = 0))   \* cerrado: ya salió la encuesta
  /\ pick' = IF Fix("TELEFONO_COMPARTIDO") /\ ev2 = "CURRENT" THEN "KEEP" ELSE "PURGE"
  /\ cut' = conv
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, surveyVars, gdata, conv, ev2, purgedCurrent, lostOther, surveyLost>>
\* Fase 2 (broker): borra la conversación; con CORTE, solo los mensajes de antes del corte
BrokerPurges ==
  /\ pick = "PURGE" /\ pick' = "DELETED"
  /\ LET left == IF Fix("CORTE") THEN conv \ cut ELSE {}
     IN /\ conv' = left
        /\ lostOther' = (lostOther \/ ("E2" \in conv \ left /\ ev2 = "CURRENT"))
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, surveyVars, gdata, ev2, cut, purgedCurrent, surveyLost>>
\* Fase 3 (core-api): guests.phone = NULL, invitations.whatsapp_msg_id = NULL, events.guest_data_purged_at
RetentionDone ==
  /\ pick \in {"KEEP", "DELETED"} /\ pick' = "NONE" /\ gdata' = "PURGED"
  /\ purgedCurrent' = (purgedCurrent \/ ev = "CONFIRMED")
  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, surveyVars, conv, ev2, cut, lostOther, surveyLost>>
\* El broker se cae entre fases: el siguiente tick vuelve a empezar (idempotente)
RetentionCrash == /\ Full /\ pick \in {"KEEP", "PURGE", "DELETED"} /\ pick' = "NONE"
                  /\ UNCHANGED <<ev, day, cancelVars, closeEarly, refundVars, msgVars, surveyVars,
                                 gdata, conv, ev2, cut, purgedCurrent, lostOther, surveyLost>>

\* Estados finales: evento terminado, 90 días después, nada en camino
Done == /\ ev # "CONFIRMED" /\ day = "MAS_90" /\ q = {} /\ sq = 0 /\ pick = "NONE"
        /\ \A r \in Req : cpc[r] # "READ" /\ rpc[r] # "READ"
        /\ UNCHANGED vars

Next == \/ TimePasses
        \/ \E r \in Req : CancelLocked(r) \/ CancelRead(r) \/ CancelCommit(r) \/ RefundRead(r) \/ RefundCommit(r)
        \/ Close
        \/ \E p \in Purposes : Enqueue(p) \/ Authorize(p)
        \/ SurveyDue \/ Claim \/ AuthorizeSurvey
        \/ OtherEventStarts \/ RetentionPick \/ BrokerPurges \/ RetentionDone \/ RetentionCrash
        \/ Done

Spec == Init /\ [][Next]_vars

\* ---------- Reglas (docs/SPRINT11B_DISENO.md §6.2) ----------
\* B0: CLOSED y CANCELLED son finales: ninguna petición los cambia
EstadoFinalNoCambia == ~flipped
\* B1: un evento CLOSED o CANCELLED no manda invitaciones, pases ni encuestas, salvo la encuesta de un CLOSED
EnviosSegunEstado == ~badSend
\* B2: lo que la tabla permite sí sale: la encuesta de un CLOSED, el aviso de un CANCELLED y la respuesta de Q12
NoBloqueaLoPermitido == ~wrongRefusal
\* B3: reembolso 80/50/0 % por días, contados en la zona del salón
Reembolso80_50_0 == ~badPct
\* B4: solo se cancela antes de la fecha del evento (Q12); B5: solo se cierra desde el día del evento
CancelaSoloAntes == ~cancelLate
CierraSoloDesdeElDia == ~closeEarly
\* B6: cancelar dos veces da un solo aviso y un solo reembolso
UnAvisoDeCancelacion == notices <= 1
UnSoloReembolso == regs <= (IF owed THEN 1 ELSE 0)
\* B7: una encuesta por destinatario
UnaEncuesta == surveys <= 1
\* B8: P-45 nunca borra un evento vigente; B9: ni la conversación de un invitado de otro evento vigente
RetencionSoloTerminados == ~purgedCurrent
NoBorraConversacionDeOtroEvento == ~lostOther
\* B10: la encuesta de un evento cerrado sale antes de que P-45 borre los teléfonos
EncuestaAntesDeBorrar == ~surveyLost
=============================================================================
