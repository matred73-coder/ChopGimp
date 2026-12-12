#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# ChopGimp 4.5.10 — ouverture / enregistrement d'un gros XCF sans geler
# (banc graphique sans écran, cf. gui-test/ et quit-test.sh)
#
#   tools/dev/load-stall-test.sh [fichier.xcf] [réf flatpak]
#
# Sans fichier : ~/.cache/chopgimp-dev/stall/big.xcf, fabriqué au besoin par
# make_big_xcf.py (3975×3875, 47 calques, ~300 Mo). ChopGimp ouvre le XCF,
# puis stall_probe.py mesure le plus long blocage de la boucle principale
# pendant : ouverture par « récent » (une image déjà affichée), Dupliquer le
# calque + Enregistrer (XCF), Fermer tout, réouverture par « récent » (fenêtre
# vide). Au-delà de STALL_MAX_MS (1000 ms par défaut), GNOME finit par
# afficher « ChopGimp ne répond pas ». Lignes « OK|ÉCHEC  test  détail ».
# N'arrête que les processus de SON environnement (XDG_RUNTIME_DIR=$D/run).
# ═══════════════════════════════════════════════════════════════
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEV=${CHOPGIMP_DEV:-$HOME/.cache/chopgimp-dev}
XCF="${1:-$DEV/stall/big.xcf}"
REF="${2:-org.cen_na.ChopGimp}"
MAX=${STALL_MAX_MS:-1000}
D="/tmp/cgstall-$(id -u)"
CLEAN="env -i HOME=$HOME USER=${USER:-$(id -un)} LANG=fr_FR.UTF-8 LANGUAGE=fr_FR:fr PATH=/usr/bin:/bin"

stop_all() {
    for pid in $(ls /proc | grep -E '^[0-9]+$'); do
        [ "$pid" = "$$" ] && continue
        grep -qa "XDG_RUNTIME_DIR=$D/run" /proc/$pid/environ 2>/dev/null && kill "$pid" 2>/dev/null
    done
    sleep 1
}
res() { printf '%s  %s  %s\n' "$1" "$2" "${3:-}"; }

if [ ! -s "$XCF" ]; then
    mkdir -p "$(dirname "$XCF")"
    timeout 1200 flatpak run --env=BIG_OUT="$XCF" --filesystem="$(dirname "$XCF")" \
        --filesystem="$ROOT/tools:ro" --command=gimp-console-3.2 "$REF" -i \
        --batch-interpreter=python-fu-eval -b "exec(open('$ROOT/tools/dev/make_big_xcf.py').read())" > /dev/null 2>&1
    [ -s "$XCF" ] || { res "ÉCHEC " "4.5.10 Gros XCF sans geler" "XCF de test non créé"; exit 1; }
fi

stop_all; rm -rf "$D"
mkdir -p "$D/config" "$D/cache" "$D/data" "$D/cfg" && mkdir -p -m 700 "$D/run"
cp "$XCF" "$D/gros.xcf"
setsid $CLEAN XDG_RUNTIME_DIR="$D/run" XDG_CONFIG_HOME="$D/config" XDG_CACHE_HOME="$D/cache" \
    XDG_DATA_HOME="$D/data" GSETTINGS_BACKEND=memory \
    dbus-run-session -- bash -c "echo \"\$DBUS_SESSION_BUS_ADDRESS\" > '$D/bus'; \
        exec gnome-shell --headless --virtual-monitor 1600x900 --wayland-display wl-chop \
             --unsafe-mode --no-x11 > '$D/shell.log' 2>&1" < /dev/null > /dev/null 2>&1 &
for _ in $(seq 30); do [ -S "$D/run/wl-chop" ] && break; sleep 0.5; done
[ -S "$D/run/wl-chop" ] || { res "ÉCHEC " "4.5.10 Gros XCF sans geler" "compositeur absent"; stop_all; exit 1; }
sleep 3

$CLEAN XDG_RUNTIME_DIR="$D/run" WAYLAND_DISPLAY=wl-chop XDG_SESSION_TYPE=wayland \
    DBUS_SESSION_BUS_ADDRESS="$(cat "$D/bus")" \
    flatpak run --env=GIMP3_DIRECTORY="$D/cfg" --filesystem="$D" ${STALL_FLATPAK_ARGS:-} "$REF" "$D/gros.xcf" \
    < /dev/null > "$D/gimp.log" 2>&1 &
GPID=$!
sleep "${STALL_WAIT:-45}"

PROBE="$CLEAN python3 -I $ROOT/tools/dev/stall_probe.py $D"
$PROBE file-open-recent-01 layers-duplicate file-save file-close-all file-open-recent-01 \
    > "$D/probe.txt" 2> "$D/probe.err"
n=$(grep -c . "$D/probe.txt")
crit=$(grep -c "CRITICAL\|CRITIQUE" "$D/gimp.log")
first_crit=$(grep -m1 -A1 "CRITICAL\|CRITIQUE" "$D/gimp.log" | tr "\n" " " | cut -c1-200)
kill -0 $GPID 2>/dev/null && alive=oui || alive=non
detail() { awk -v a="$1" -v k="$2" '$1==a{c++} $1==a&&c==k{printf "%s ms (action %s ms)", $3, $2}' "$D/probe.txt"; }
check() {   # check <libellé> <action> <occurrence>
    local w; w=$(awk -v a="$2" -v k="$3" '$1==a{c++} $1==a&&c==k{print $3}' "$D/probe.txt")
    if [ -n "$w" ] && [ "$w" -le "$MAX" ]; then
        res "OK    " "4.5.10 $1 : boucle principale jamais bloquée plus de $MAX ms" "$(detail "$2" "$3")"
    else
        [ -n "$w" ] && why=$(detail "$2" "$3") || why="pas de mesure ($(head -c 200 "$D/probe.err"))"
        res "ÉCHEC " "4.5.10 $1 : boucle principale jamais bloquée plus de $MAX ms" "$why"
    fi
}
check "Ouverture d'un gros XCF (image déjà affichée)" file-open-recent-01 1
check "Enregistrement d'un gros XCF" file-save 1
check "Ouverture d'un gros XCF (fenêtre vide)" file-open-recent-01 2
if [ "$n" = 5 ] && [ "$alive" = oui ] && [ "$crit" = 0 ]; then
    res "OK    " "4.5.10 Gros XCF : 5 actions menées, ChopGimp vivant, aucun CRITICAL" ""
else
    res "ÉCHEC " "4.5.10 Gros XCF : 5 actions menées, ChopGimp vivant, aucun CRITICAL" \
        "$n action(s), vivant : $alive, CRITICAL : $crit $first_crit"
fi
stop_all
cp "$D/gimp.log" "${STALL_LOG:-/dev/null}" 2>/dev/null
cp "$D/probe.txt" "${STALL_PROBE_OUT:-/dev/null}" 2>/dev/null
[ -n "${STALL_KEEP:-}" ] || rm -rf "$D"
