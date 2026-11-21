#!/bin/sh
# Corre Sprint11.tla con TLC real (skill statechart) en el diseño final y en cada variante sin una guarda.
# Uso (desde docs/sprint11): TLA2TOOLS=<ruta>/tla2tools.jar STATECHART=<pstack>/skills/statechart/scripts/statechart.ts \
#   sh correr_tlc.sh <carpeta nueva fuera del repo> > reporte_tlc.txt
# Cada corrida usa un worker de TLC (así lo corre el skill). Las cfg se generan en la carpeta de salida.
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
