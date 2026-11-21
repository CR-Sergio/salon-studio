---------------------------- MODULE Sprint11 ----------------------------
(* Sprint 11 / 11b · un invitado y su evento (docs/SPRINT11_DISENO.md §8).
   Lo revisa TLC 1.7.4 (docs/sprint11/correr_tlc.sh). docs/sprint11/modelo_s11.py es su gemelo en Python:
   explora los mismos estados y dibuja los diagramas.
   Las constantes eligen qué guardas del diseño están puestas, para ver el camino
   que rompe cada regla cuando falta su guarda.
   Q5 (MrM 21/11/2026): la fila cubre n personas (1 o 2), un pase y un platillo por persona (A o B).
   Q2: el invitado puede cambiar su respuesta mientras el evento esté CONFIRMED y antes de la fecha límite;
       si vuelve a confirmar, recibe el mismo pase.
   Q3: después de la fecha límite, todo toque se rechaza sin cambiar nada y el intento queda anotado para B01.
   Q20: después de la primera entrada de la fila, su respuesta ya no cambia y el pase sigue sirviendo. *)
EXTENDS Integers, FiniteSets

CONSTANTS Fixes,        \* subconjunto de {"GUARDA_EVENTO", "GUARDA_RSVP", "SENT_AT_AL_AUTORIZAR", "DIA_DEL_SALON",
                        \*   "BORRA_PLATILLOS_AL_DECLINAR", "CAMBIO_MUEVE_UNO", "REPARTE_AL_CAMBIAR_PASES",
                        \*   "FECHA_LIMITE", "REGISTRA_INTENTO_TARDIO", "CONGELA_AL_ENTRAR"}
          Scanner,      \* "FIRMA" | "FIRMA_Y_LISTA"
          Token,        \* "DETERMINISTA" (P-41) | "ALEATORIO"
          DishUI,       \* "BOTONES" | "LISTA"
          Guest,        \* "LIBRE" | "DIRECTO" (solo el siguiente toque útil)
          Scanners      \* 1 | 2 escáneres sin red al mismo tiempo (Fase 4)

Days == {100, 91, 90, 60, 30, 29, 10, 0}
Grid(d) == IF d > 90 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0           \* Operativo §3.1
Policy(d) == IF d >= 91 THEN 80 ELSE IF d >= 30 THEN 50 ELSE 0         \* pricing.refund_percentage, política por defecto
Min(x, y) == IF x < y THEN x ELSE y

VARIABLES ev, notify, notice, inv, sentAt, rsvp, listMsg, dishes, cur, issued,
          pmsg, ptok, phone, taps, firstPassTaps, badSend, badPass, pct, expected, refund, survey,
          n, g, a, b, l1, l2, synced,
          late, lateLog, lateTry, lateChange, frozenChange

vars == <<ev, notify, notice, inv, sentAt, rsvp, listMsg, dishes, cur, issued,
          pmsg, ptok, phone, taps, firstPassTaps, badSend, badPass, pct, expected, refund, survey,
          n, g, a, b, l1, l2, synced,
          late, lateLog, lateTry, lateChange, frozenChange>>
eventVars == <<ev, notify, notice, pct, expected, refund, survey>>
invVars == <<inv, sentAt>>
guestVars == <<rsvp, listMsg, dishes, cur, issued, taps>>
passVars == <<pmsg, ptok, phone, firstPassTaps>>
ghosts == <<badSend, badPass>>
dishVars == <<g, a, b>>                \* GUESTS.selected_menu (platillo del grupo) y menu_counts
doorVars == <<l1, l2, synced>>         \* entradas sin sincronizar por escáner y ya sincronizadas
\* Q3 y Q20: ya pasó la fecha límite; intento tardío anotado (B01); fantasmas que observan los toques
lateVars == <<late, lateLog, lateTry, lateChange, frozenChange>>

Init == /\ ev = "CONFIRMED" /\ notify = FALSE /\ notice = FALSE
        /\ inv = "NOT_SENT" /\ sentAt = FALSE
        /\ rsvp = "PENDING" /\ listMsg = FALSE /\ dishes = FALSE /\ cur = 0 /\ issued = 0
        /\ pmsg = "NONE" /\ ptok = 0 /\ phone = {} /\ taps = 0 /\ firstPassTaps = -1
        /\ badSend = FALSE /\ badPass = FALSE
        /\ pct = -1 /\ expected = -1 /\ refund = "NONE" /\ survey = FALSE
        /\ n = 2 /\ g = "" /\ a = 0 /\ b = 0 /\ l1 = 0 /\ l2 = 0 /\ synced = 0
        /\ late = FALSE /\ lateLog = FALSE /\ lateTry = FALSE /\ lateChange = FALSE /\ frozenChange = FALSE

Fix(f) == f \in Fixes
OkEv == ev = "CONFIRMED"
EvOpen == ~Fix("GUARDA_EVENTO") \/ OkEv
Late == Fix("FECHA_LIMITE") /\ late                    \* apply_tap: RSVP_CLOSED
Entered == l1 + l2 + synced > 0
Frozen == Fix("CONGELA_AL_ENTRAR") /\ Entered          \* apply_tap: ALREADY_CHECKED_IN
Direct == Guest = "DIRECTO"
Tap == IF phone = {} THEN Min(taps + 1, 3) ELSE taps
ValidTokens == {t \in phone : Scanner = "FIRMA" \/ (t = cur /\ rsvp = "CONFIRMED" /\ ev # "CANCELLED")}
Answer == <<rsvp, cur, g, a, b>>                       \* la respuesta de la fila: estado, pase y platillos
Passes == phone \cup ({cur, ptok} \ {0})               \* todo pase que existe: en el teléfono, en la base o en camino

\* Fantasmas: van al final de cada toque, cuando ya está fijo el estado siguiente
Observe == /\ lateTry' = (lateTry \/ (late /\ OkEv))
           /\ lateChange' = (lateChange \/ (late /\ Answer' # Answer))
           /\ frozenChange' = (frozenChange \/ (Entered /\ Answer' # Answer))
           /\ UNCHANGED late
\* apply_tap rechaza el toque; si fue por la fecha límite, lo anota (Q3: B01 muestra el intento)
Refuse == lateLog' = (lateLog \/ (EvOpen /\ Late /\ Fix("REGISTRA_INTENTO_TARDIO")))

\* El anfitrión o el ejecutivo manda las invitaciones (B03)
SendInvitations == /\ OkEv /\ inv = "NOT_SENT" /\ inv' = "QUEUED"
                   /\ UNCHANGED <<eventVars, sentAt, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>

\* El broker pide permiso al core-api (authorize-send) y llama al proveedor
AuthorizeInvitation ==
  /\ inv = "QUEUED"
  /\ IF Fix("GUARDA_EVENTO") /\ ~OkEv
       THEN inv' = "SKIPPED" /\ UNCHANGED <<sentAt, badSend>>
       ELSE /\ inv' = "IN_FLIGHT"
            /\ sentAt' = (sentAt \/ Fix("SENT_AT_AL_AUTORIZAR"))
            /\ badSend' = (badSend \/ ev = "CANCELLED")
  /\ UNCHANGED <<eventVars, guestVars, passVars, badPass, n, dishVars, doorVars, lateVars>>

InvitationArrives == /\ inv = "IN_FLIGHT" /\ inv' = "DELIVERED" /\ sentAt' = TRUE
                     /\ UNCHANGED <<eventVars, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>
InvitationFails == /\ inv = "IN_FLIGHT" /\ inv' = "QUEUED"
                   /\ UNCHANGED <<eventVars, sentAt, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>

\* Q3: llega la fecha límite de EVENT_DETAILS.rsvp_deadline
DeadlinePasses == /\ OkEv /\ ~late /\ late' = TRUE
                  /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, n, dishVars, doorVars,
                                 lateLog, lateTry, lateChange, frozenChange>>

TapConfirm ==
  /\ inv = "DELIVERED"
  /\ ~(Direct /\ (listMsg \/ dishes \/ phone # {}))
  /\ taps' = Tap
  /\ IF EvOpen /\ ~Late
       THEN /\ UNCHANGED lateLog
            /\ IF rsvp = "CONFIRMED" /\ cur # 0
                 THEN /\ pmsg' = "QUEUED" /\ ptok' = cur            \* ya confirmado: reenvía su pase
                      /\ UNCHANGED <<listMsg, dishes, badSend>>
                 ELSE /\ badSend' = (badSend \/ ev = "CANCELLED")
                      /\ IF DishUI = "BOTONES"
                           THEN dishes' = TRUE /\ UNCHANGED listMsg
                           ELSE listMsg' = TRUE /\ UNCHANGED dishes
                      /\ UNCHANGED <<pmsg, ptok>>
       ELSE Refuse /\ UNCHANGED <<listMsg, dishes, badSend, pmsg, ptok>>
  /\ UNCHANGED <<eventVars, invVars, rsvp, cur, issued, phone, firstPassTaps, badPass, n, dishVars, doorVars>>
  /\ Observe

OpenList == /\ DishUI = "LISTA" /\ inv = "DELIVERED" /\ listMsg /\ ~dishes
            /\ dishes' = TRUE /\ taps' = Tap
            /\ UNCHANGED <<eventVars, invVars, rsvp, listMsg, cur, issued, passVars, ghosts, n, dishVars, doorVars, lateVars>>

PickDish ==
  /\ inv = "DELIVERED" /\ dishes /\ ~(Direct /\ cur # 0)
  /\ taps' = Tap
  /\ IF EvOpen /\ ~Late /\ ~Frozen
       THEN LET tok == IF Token = "DETERMINISTA" THEN 1 ELSE Min(issued + 1, 2)
            IN /\ rsvp' = "CONFIRMED" /\ cur' = tok /\ issued' = tok
               /\ pmsg' = "QUEUED" /\ ptok' = tok
               /\ UNCHANGED lateLog
               /\ \E dish \in {"A", "B"} :            \* el toque 2 elige el platillo de todos (Q5)
                    /\ g' = dish
                    /\ a' = (IF dish = "A" THEN n ELSE 0)
                    /\ b' = (IF dish = "B" THEN n ELSE 0)
       ELSE Refuse /\ UNCHANGED <<rsvp, cur, issued, pmsg, ptok, dishVars>>
  /\ UNCHANGED <<eventVars, invVars, listMsg, dishes, phone, firstPassTaps, ghosts, n, doorVars>>
  /\ Observe

TapDecline ==
  /\ inv = "DELIVERED" /\ ~Direct /\ rsvp # "DECLINED"
  /\ IF EvOpen /\ ~Late /\ ~Frozen
       THEN /\ rsvp' = "DECLINED"
            /\ cur' = IF Fix("GUARDA_RSVP") THEN 0 ELSE cur          \* sin la guarda, el hash se queda
            /\ IF Fix("BORRA_PLATILLOS_AL_DECLINAR")                   \* sin la guarda, B01 sigue contando sus platillos
                 THEN g' = "" /\ a' = 0 /\ b' = 0
                 ELSE UNCHANGED dishVars
            /\ UNCHANGED lateLog
       ELSE Refuse /\ UNCHANGED <<rsvp, cur, dishVars>>
  /\ UNCHANGED <<eventVars, invVars, listMsg, dishes, issued, taps, passVars, ghosts, n, doorVars>>
  /\ Observe

AuthorizePass ==
  /\ pmsg = "QUEUED"
  /\ IF EvOpen /\ (~Fix("GUARDA_RSVP") \/ (rsvp = "CONFIRMED" /\ ptok = cur))
       THEN /\ pmsg' = "IN_FLIGHT" /\ UNCHANGED ptok
            /\ badSend' = (badSend \/ ev = "CANCELLED")
            /\ badPass' = (badPass \/ rsvp # "CONFIRMED")
       ELSE pmsg' = "NONE" /\ ptok' = 0 /\ UNCHANGED ghosts
  /\ UNCHANGED <<eventVars, invVars, guestVars, phone, firstPassTaps, n, dishVars, doorVars, lateVars>>

PassArrives == /\ pmsg = "IN_FLIGHT" /\ pmsg' = "NONE" /\ ptok' = 0
               /\ phone' = phone \cup {ptok}
               /\ firstPassTaps' = IF phone = {} THEN taps ELSE firstPassTaps
               /\ UNCHANGED <<eventVars, invVars, guestVars, ghosts, n, dishVars, doorVars, lateVars>>
PassFails == /\ pmsg = "IN_FLIGHT" /\ pmsg' = "QUEUED"
             /\ UNCHANGED <<eventVars, invVars, guestVars, ptok, phone, firstPassTaps, ghosts, n, dishVars, doorVars, lateVars>>

\* A10 (Sprint 11b): cancelar (P-42) o cerrar (Op §2.6)
Cancel ==
  /\ OkEv
  /\ \E d \in Days, evening \in BOOLEAN, tell \in BOOLEAN :
       LET counted == IF Fix("DIA_DEL_SALON") \/ ~evening THEN d ELSE d - 1  \* date.today() en UTC: de noche ya es mañana
       IN /\ ev' = "CANCELLED" /\ notify' = tell /\ notice' = (tell /\ sentAt)
          /\ pct' = Policy(counted) /\ expected' = Grid(d)
          /\ refund' = IF Policy(counted) > 0 THEN "OWED" ELSE "NONE"
  /\ UNCHANGED <<survey, invVars, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>
Close == /\ OkEv /\ ev' = "CLOSED"
         /\ UNCHANGED <<notify, notice, pct, expected, refund, survey, invVars, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>
RegisterRefund == /\ ev = "CANCELLED" /\ refund = "OWED" /\ refund' = "REGISTERED"
                  /\ UNCHANGED <<ev, notify, notice, pct, expected, survey, invVars, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>
SendSurvey == /\ ev = "CLOSED" /\ ~survey /\ survey' = TRUE
              /\ UNCHANGED <<ev, notify, notice, pct, expected, refund, invVars, guestVars, passVars, ghosts, n, dishVars, doorVars, lateVars>>

\* Q22 · opcional, después del pase: "si alguien quiere otro platillo, toca uno por persona"
MoveOnePerson ==
  /\ inv = "DELIVERED" /\ rsvp = "CONFIRMED" /\ OkEv /\ Guest = "LIBRE"
  /\ IF ~Late /\ ~Frozen
       THEN /\ UNCHANGED lateLog
            /\ IF Fix("CAMBIO_MUEVE_UNO")
                 THEN /\ (IF g = "A" THEN a ELSE b) > 0                \* pasa a una persona del platillo del grupo al otro
                      /\ a' = (IF g = "A" THEN a - 1 ELSE a + 1)
                      /\ b' = (IF g = "A" THEN b + 1 ELSE b - 1)
                 ELSE /\ a + b <= n                                     \* lectura ingenua de "+1": suma sin quitar
                      /\ a' = (IF g = "B" THEN a + 1 ELSE a)
                      /\ b' = (IF g = "A" THEN b + 1 ELSE b)
       ELSE Refuse /\ UNCHANGED <<a, b>>
  /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, n, g, doorVars>>
  /\ Observe

\* Q5 · el anfitrión cambia los pases de la fila en B03 (antes de que entre alguien).
\* Con la guarda, el reparto se rehace: quita primero del otro platillo y agrega al del grupo.
Mine == IF g = "A" THEN a ELSE b
Other == IF g = "A" THEN b ELSE a
NewOther(k) == IF k >= a + b THEN Other ELSE IF Other >= a + b - k THEN Other - (a + b - k) ELSE 0
NewMine(k) == k - NewOther(k)
HostChangesPasses ==
  /\ OkEv /\ ~Entered
  /\ \E k \in {1, 2} \ {n} :
       /\ n' = k
       /\ IF rsvp = "CONFIRMED" /\ Fix("REPARTE_AL_CAMBIAR_PASES")
            THEN /\ a' = (IF g = "A" THEN NewMine(k) ELSE NewOther(k))
                 /\ b' = (IF g = "A" THEN NewOther(k) ELSE NewMine(k))
            ELSE UNCHANGED <<a, b>>
  /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, g, doorVars, lateVars>>

\* Fase 4 · cada escaneo deja pasar a una persona; sin red, cada escáner solo ve lo suyo
Scan1 == /\ OkEv /\ ValidTokens # {} /\ synced + l1 < n /\ l1' = l1 + 1
         /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, n, dishVars, l2, synced, lateVars>>
Scan2 == /\ Scanners = 2 /\ OkEv /\ ValidTokens # {} /\ synced + l2 < n /\ l2' = l2 + 1
         /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, n, dishVars, l1, synced, lateVars>>
Sync == /\ l1 + l2 > 0 /\ synced' = synced + l1 + l2 /\ l1' = 0 /\ l2' = 0
        /\ UNCHANGED <<eventVars, invVars, guestVars, passVars, ghosts, n, dishVars, lateVars>>

\* Estados finales: evento terminado y nada en camino
Done == /\ ev # "CONFIRMED" /\ inv \notin {"QUEUED", "IN_FLIGHT"} /\ pmsg = "NONE" /\ l1 + l2 = 0
        /\ UNCHANGED vars

Next == SendInvitations \/ AuthorizeInvitation \/ InvitationArrives \/ InvitationFails
        \/ DeadlinePasses \/ TapConfirm \/ OpenList \/ PickDish \/ TapDecline
        \/ AuthorizePass \/ PassArrives \/ PassFails
        \/ MoveOnePerson \/ HostChangesPasses \/ Scan1 \/ Scan2 \/ Sync
        \/ Cancel \/ Close \/ RegisterRefund \/ SendSurvey \/ Done

Spec == Init /\ [][Next]_vars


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
UnPlatilloPorPersona == IF rsvp = "CONFIRMED" THEN a + b = n ELSE a + b = 0
EntradasMaxN == synced + l1 + l2 <= n
\* Q2: volver a confirmar da el mismo pase (mismo token, mismo hash); nunca existe un segundo pase
MismoPaseAlReconfirmar == Cardinality(Passes) <= 1
\* Q3: después de la fecha límite ningún toque cambia la respuesta, y cada intento queda anotado para B01
SinCambiosTrasFechaLimite == ~lateChange
IntentoTardioRegistrado == lateTry => lateLog
\* Q20: después de la primera entrada la respuesta no cambia y el pase sigue sirviendo para el resto
CongeladaTrasEntrar == ~frozenChange
PaseSirveAlResto == (Entered /\ ev # "CANCELLED") => ValidTokens # {}
=============================================================================
