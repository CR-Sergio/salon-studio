---------------------------- MODULE Sprint11 ----------------------------
(* Sprint 11 / 11b · un invitado y su evento (docs/SPRINT11_DISENO.md §8).
   Espejo de docs/sprint11/modelo_s11.py, que es el que se corrió (TLC no está instalado).
   Las constantes eligen qué guardas del diseño están puestas, para ver el camino
   que rompe cada regla cuando falta su guarda. *)
EXTENDS Integers, FiniteSets

CONSTANTS Fixes,        \* subconjunto de {"GUARDA_EVENTO", "GUARDA_RSVP", "SENT_AT_AL_AUTORIZAR", "DIA_DEL_SALON"}
          AllowChange,  \* ¿el invitado puede cambiar su respuesta? (pendiente de MrM)
          Scanner,      \* "FIRMA" | "FIRMA_Y_LISTA"
          Token,        \* "DETERMINISTA" (P-41) | "ALEATORIO"
          DishUI,       \* "BOTONES" | "LISTA"
          Guest         \* "LIBRE" | "DIRECTO" (solo el siguiente toque útil)

Days == {100, 91, 90, 60, 30, 29, 10, 0}
Grid(d) == IF d > 90 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0           \* Operativo §3.1
Policy(d) == IF d >= 91 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0         \* pricing.refund_percentage, política por defecto
Min(a, b) == IF a < b THEN a ELSE b

VARIABLES ev, notify, notice, inv, sentAt, rsvp, listMsg, dishes, cur, issued,
          pmsg, ptok, phone, taps, firstPassTaps, badSend, badPass, pct, expected, refund, survey

vars == <<ev, notify, notice, inv, sentAt, rsvp, listMsg, dishes, cur, issued,
          pmsg, ptok, phone, taps, firstPassTaps, badSend, badPass, pct, expected, refund, survey>>
eventVars == <<ev, notify, notice, pct, expected, refund, survey>>
invVars == <<inv, sentAt>>
guestVars == <<rsvp, listMsg, dishes, cur, issued, taps>>
passVars == <<pmsg, ptok, phone, firstPassTaps>>
ghosts == <<badSend, badPass>>

Init == /\ ev = "CONFIRMED" /\ notify = FALSE /\ notice = FALSE
        /\ inv = "NOT_SENT" /\ sentAt = FALSE
        /\ rsvp = "PENDING" /\ listMsg = FALSE /\ dishes = FALSE /\ cur = 0 /\ issued = 0
        /\ pmsg = "NONE" /\ ptok = 0 /\ phone = {} /\ taps = 0 /\ firstPassTaps = -1
        /\ badSend = FALSE /\ badPass = FALSE
        /\ pct = -1 /\ expected = -1 /\ refund = "NONE" /\ survey = FALSE

Fix(f) == f \in Fixes
OkEv == ev = "CONFIRMED"
EvOpen == ~Fix("GUARDA_EVENTO") \/ OkEv
RsvpOpen == ~Fix("GUARDA_RSVP") \/ rsvp \in {"PENDING", "CONFIRMED"} \/ AllowChange
Direct == Guest = "DIRECTO"
Tap == IF phone = {} THEN Min(taps + 1, 3) ELSE taps

\* El anfitrión o el ejecutivo manda las invitaciones (B03)
SendInvitations == /\ OkEv /\ inv = "NOT_SENT" /\ inv' = "QUEUED"
                   /\ UNCHANGED <<eventVars, sentAt, guestVars, passVars, ghosts>>

\* El broker pide permiso al core-api (authorize-send) y llama al proveedor
AuthorizeInvitation ==
  /\ inv = "QUEUED"
  /\ IF Fix("GUARDA_EVENTO") /\ ~OkEv
       THEN inv' = "SKIPPED" /\ UNCHANGED <<sentAt, badSend>>
       ELSE /\ inv' = "IN_FLIGHT"
            /\ sentAt' = (sentAt \/ Fix("SENT_AT_AL_AUTORIZAR"))
            /\ badSend' = (badSend \/ ev = "CANCELLED")
  /\ UNCHANGED <<eventVars, guestVars, passVars, badPass>>

InvitationArrives == /\ inv = "IN_FLIGHT" /\ inv' = "DELIVERED" /\ sentAt' = TRUE
                     /\ UNCHANGED <<eventVars, guestVars, passVars, ghosts>>
InvitationFails == /\ inv = "IN_FLIGHT" /\ inv' = "QUEUED"
                   /\ UNCHANGED <<eventVars, sentAt, guestVars, passVars, ghosts>>

TapConfirm ==
  /\ inv = "DELIVERED"
  /\ ~(Direct /\ (listMsg \/ dishes \/ phone # {}))
  /\ taps' = Tap
  /\ IF EvOpen /\ RsvpOpen
       THEN IF rsvp = "CONFIRMED" /\ cur # 0
              THEN /\ pmsg' = "QUEUED" /\ ptok' = cur            \* ya confirmado: reenvía su pase
                   /\ UNCHANGED <<listMsg, dishes, badSend>>
              ELSE /\ badSend' = (badSend \/ ev = "CANCELLED")
                   /\ IF DishUI = "BOTONES"
                        THEN dishes' = TRUE /\ UNCHANGED listMsg
                        ELSE listMsg' = TRUE /\ UNCHANGED dishes
                   /\ UNCHANGED <<pmsg, ptok>>
       ELSE UNCHANGED <<listMsg, dishes, badSend, pmsg, ptok>>
  /\ UNCHANGED <<eventVars, invVars, rsvp, cur, issued, phone, firstPassTaps, badPass>>

OpenList == /\ DishUI = "LISTA" /\ inv = "DELIVERED" /\ listMsg /\ ~dishes
            /\ dishes' = TRUE /\ taps' = Tap
            /\ UNCHANGED <<eventVars, invVars, rsvp, listMsg, cur, issued, passVars, ghosts>>

PickDish ==
  /\ inv = "DELIVERED" /\ dishes /\ ~(Direct /\ cur # 0)
  /\ taps' = Tap
  /\ IF EvOpen /\ RsvpOpen
       THEN LET tok == IF Token = "DETERMINISTA" THEN 1 ELSE Min(issued + 1, 2)
            IN /\ rsvp' = "CONFIRMED" /\ cur' = tok /\ issued' = tok
               /\ pmsg' = "QUEUED" /\ ptok' = tok
       ELSE UNCHANGED <<rsvp, cur, issued, pmsg, ptok>>
  /\ UNCHANGED <<eventVars, invVars, listMsg, dishes, phone, firstPassTaps, ghosts>>

TapDecline ==
  /\ inv = "DELIVERED" /\ ~Direct /\ rsvp # "DECLINED"
  /\ EvOpen
  /\ ~Fix("GUARDA_RSVP") \/ rsvp = "PENDING" \/ (AllowChange /\ rsvp = "CONFIRMED")
  /\ rsvp' = "DECLINED"
  /\ cur' = IF Fix("GUARDA_RSVP") THEN 0 ELSE cur          \* sin la guarda, el hash se queda
  /\ UNCHANGED <<eventVars, invVars, listMsg, dishes, issued, taps, passVars, ghosts>>

AuthorizePass ==
  /\ pmsg = "QUEUED"
  /\ IF EvOpen /\ (~Fix("GUARDA_RSVP") \/ (rsvp = "CONFIRMED" /\ ptok = cur))
       THEN /\ pmsg' = "IN_FLIGHT" /\ UNCHANGED ptok
            /\ badSend' = (badSend \/ ev = "CANCELLED")
            /\ badPass' = (badPass \/ rsvp # "CONFIRMED")
       ELSE pmsg' = "NONE" /\ ptok' = 0 /\ UNCHANGED ghosts
  /\ UNCHANGED <<eventVars, invVars, guestVars, phone, firstPassTaps>>

PassArrives == /\ pmsg = "IN_FLIGHT" /\ pmsg' = "NONE" /\ ptok' = 0
               /\ phone' = phone \cup {ptok}
               /\ firstPassTaps' = IF phone = {} THEN taps ELSE firstPassTaps
               /\ UNCHANGED <<eventVars, invVars, guestVars, ghosts>>
PassFails == /\ pmsg = "IN_FLIGHT" /\ pmsg' = "QUEUED"
             /\ UNCHANGED <<eventVars, invVars, guestVars, ptok, phone, firstPassTaps, ghosts>>

\* A10 (Sprint 11b): cancelar (P-42) o cerrar (Op §2.6)
Cancel ==
  /\ OkEv
  /\ \E d \in Days, evening \in BOOLEAN, n \in BOOLEAN :
       LET counted == IF Fix("DIA_DEL_SALON") \/ ~evening THEN d ELSE d - 1  \* date.today() en UTC: de noche ya es mañana
       IN /\ ev' = "CANCELLED" /\ notify' = n /\ notice' = (n /\ sentAt)
          /\ pct' = Policy(counted) /\ expected' = Grid(d)
          /\ refund' = IF Policy(counted) > 0 THEN "OWED" ELSE "NONE"
  /\ UNCHANGED <<survey, invVars, guestVars, passVars, ghosts>>
Close == /\ OkEv /\ ev' = "CLOSED"
         /\ UNCHANGED <<notify, notice, pct, expected, refund, survey, invVars, guestVars, passVars, ghosts>>
RegisterRefund == /\ ev = "CANCELLED" /\ refund = "OWED" /\ refund' = "REGISTERED"
                  /\ UNCHANGED <<ev, notify, notice, pct, expected, survey, invVars, guestVars, passVars, ghosts>>
SendSurvey == /\ ev = "CLOSED" /\ ~survey /\ survey' = TRUE
              /\ UNCHANGED <<ev, notify, notice, pct, expected, refund, invVars, guestVars, passVars, ghosts>>

\* Estados finales: evento terminado y nada en camino
Done == /\ ev # "CONFIRMED" /\ inv \notin {"QUEUED", "IN_FLIGHT"} /\ pmsg = "NONE"
        /\ UNCHANGED vars

Next == SendInvitations \/ AuthorizeInvitation \/ InvitationArrives \/ InvitationFails
        \/ TapConfirm \/ OpenList \/ PickDish \/ TapDecline
        \/ AuthorizePass \/ PassArrives \/ PassFails
        \/ Cancel \/ Close \/ RegisterRefund \/ SendSurvey \/ Done

Spec == Init /\ [][Next]_vars

ValidTokens == {t \in phone : Scanner = "FIRMA" \/ (t = cur /\ rsvp = "CONFIRMED" /\ ev # "CANCELLED")}

\* ---------- Reglas (docs/SPRINT11_DISENO.md §8.2) ----------
SinPaseSinConfirmar == /\ (cur = 0 \/ rsvp = "CONFIRMED")
                       /\ ~badPass
                       /\ \A t \in ValidTokens : rsvp = "CONFIRMED"
UnSoloPaseValido == Cardinality(ValidTokens) <= 1
CanceladoNoEnvia == ~badSend
AvisoATodoInvitado == (ev = "CANCELLED" /\ notify /\ inv = "DELIVERED") => notice
Reembolso80_50_0 == pct = expected
CanceladoSinEncuesta == survey => ev = "CLOSED"
RsvpEnDosToques == Guest # "DIRECTO" \/ firstPassTaps <= 2
=============================================================================
