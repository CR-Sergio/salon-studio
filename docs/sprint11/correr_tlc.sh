#!/bin/sh
# Corre Sprint11.tla y Sprint11b.tla con TLC real (skill statechart) en el diseño final y en cada variante sin una guarda.
# Uso (desde docs/sprint11): TLA2TOOLS=<ruta>/tla2tools.jar STATECHART=<pstack>/skills/statechart/scripts/statechart.ts \
#   sh correr_tlc.sh <carpeta nueva fuera del repo> > reporte_tlc.txt
# Cada corrida usa un worker de TLC (así lo corre el skill). Las cfg se generan en la carpeta de salida.
# La corrida 11b_v1_ciclo dibuja el ciclo de vida del evento y lo copia a flujo_evento_11b.mmd.
set -eu
out=${1:?falta la carpeta de salida}
: "${TLA2TOOLS:?falta TLA2TOOLS}" "${STATECHART:?falta STATECHART}"
mkdir -p "$out"
ALL='GUARDA_EVENTO GUARDA_RSVP SENT_AT_AL_AUTORIZAR DIA_DEL_SALON BORRA_PLATILLOS_AL_DECLINAR CAMBIO_MUEVE_UNO REPARTE_AL_CAMBIAR_PASES FECHA_LIMITE REGISTRA_INTENTO_TARDIO CONGELA_AL_ENTRAR'

# run <nombre> <guardas que se quitan ("-" = ninguna, "*" = todas)> <Scanner> <Token> <DishUI> <Guest> <Scanners>
run() {
  name=$1; drop=$2
  fixes=""
  for f in $ALL; do
    case " $drop " in *" $f "*|" * ") ;; *) fixes="$fixes${fixes:+, }\"$f\"" ;; esac
  done
  cfg="$out/$name.cfg"
  {
    echo "SPECIFICATION Spec"
    echo "CONSTANTS"
    echo "    Fixes = {$fixes}"
    echo "    Scanner = \"$3\""
    echo "    Token = \"$4\""
    echo "    DishUI = \"$5\""
    echo "    Guest = \"$6\""
    echo "    Scanners = $7"
    sed -n '/^INVARIANTS/,$p' Sprint11.cfg
  } > "$cfg"
  echo "=== $name · sin: $drop · Scanner=$3 Token=$4 DishUI=$5 Guest=$6 Scanners=$7"
  JAVA=${JAVA:-java} node --disable-warning=ExperimentalWarning "$STATECHART" Sprint11.tla \
    --config "$cfg" --view vista_invitado.mjs --out "$out/$name" >/dev/null 2>&1 || true
  sed '1d' "$out/$name/report.md"
  echo
}

B="FIRMA_Y_LISTA DETERMINISTA BOTONES LIBRE 1"
run v1_final            -                          $B
run v0_sin_guardas      '*'                        $B
run v1_token_aleatorio  -                          FIRMA_Y_LISTA ALEATORIO BOTONES LIBRE 1
run v1_sin_FECHA_LIMITE FECHA_LIMITE               $B
run v1_sin_REGISTRA     REGISTRA_INTENTO_TARDIO    $B
run v1_sin_CONGELA      CONGELA_AL_ENTRAR          $B
run v1_sin_MUEVE_UNO    CAMBIO_MUEVE_UNO           $B
run v1_sin_REPARTE      REPARTE_AL_CAMBIAR_PASES   $B
run v1_escaner_firma    -                          FIRMA DETERMINISTA BOTONES LIBRE 1
run v1_firma_aleatorio  -                          FIRMA ALEATORIO BOTONES LIBRE 1
run v1_dos_escaneres    -                          FIRMA_Y_LISTA DETERMINISTA BOTONES LIBRE 2
run v1_directo_botones  -                          FIRMA_Y_LISTA DETERMINISTA BOTONES DIRECTO 1
run v1_directo_lista    -                          FIRMA_Y_LISTA DETERMINISTA LISTA DIRECTO 1

# ---------- Sprint 11b · ciclo de vida del evento (docs/SPRINT11B_DISENO.md §6) ----------
ALL11B='DIA_DEL_SALON ANTES_DE_LA_FECHA CIERRE_DESDE_EL_DIA CANDADO_CANCELAR CANDADO_REEMBOLSO ENCUESTA_UNA_VEZ SOLO_TERMINADOS TELEFONO_COMPARTIDO CORTE ESPERA_ENCUESTA'

# run11b <nombre> <guardas que se quitan ("-" = ninguna, "*" = todas)> <Gate> <Clicks> <Detalle>
run11b() {
  name=$1; drop=$2
  fixes=""
  for f in $ALL11B; do
    case " $drop " in *" $f "*|" * ") ;; *) fixes="$fixes${fixes:+, }\"$f\"" ;; esac
  done
  cfg="$out/$name.cfg"
  {
    echo "SPECIFICATION Spec"
    echo "CONSTANTS"
    echo "    Fixes = {$fixes}"
    echo "    Gate = \"$3\""
    echo "    Clicks = $4"
    echo "    Detalle = \"$5\""
    sed -n '/^INVARIANTS/,$p' Sprint11b.cfg
  } > "$cfg"
  echo "=== $name · sin: $drop · Gate=$3 Clicks=$4 Detalle=$5"
  JAVA=${JAVA:-java} node --disable-warning=ExperimentalWarning "$STATECHART" Sprint11b.tla     --config "$cfg" --view vista_evento_11b.mjs --out "$out/$name" >/dev/null 2>&1 || true
  sed '1d' "$out/$name/report.md"
  echo
}

C="POR_PROPOSITO 2 COMPLETO"
run11b 11b_v1_final            -                    $C
run11b 11b_v1_ciclo            -                    POR_PROPOSITO 1 CICLO
cp "$out/11b_v1_ciclo/chart.mmd" flujo_evento_11b.mmd
run11b 11b_v0_sin_guardas      '*'                  AL_ENCOLAR 2 COMPLETO
run11b 11b_v1_guarda_actual    -                    ACTUAL 2 COMPLETO
run11b 11b_v1_guarda_al_encolar -                   AL_ENCOLAR 2 COMPLETO
for g in $ALL11B; do
  run11b "11b_v1_sin_$g" "$g" $C
done
