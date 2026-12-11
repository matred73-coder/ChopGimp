#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# ChopGimp 4.5.9 — test d'arrêt (banc graphique sans écran, cf. gui-test/)
#
#   tools/dev/quit-test.sh <fichier.xcf> [réf flatpak]
#
# ChopGimp (interface complète, configuration vierge) ouvre le XCF, deux
# fois encore par « Fichier récent », un greffon laisse une image orpheline
# avec des calques, puis Fichier > Quitter. Avant la 4.5.9 : « a stray
# image… » puis erreur de segmentation (tool_manager_get_active depuis
# overlay_hook). Lignes « OK|ÉCHEC  test  détail » sur la sortie.
# N'arrête que les processus de SON environnement (XDG_RUNTIME_DIR=$D/run).
# ═══════════════════════════════════════════════════════════════
set -u
XCF="${1:?usage : $0 fichier.xcf [réf]}"
REF="${2:-org.cen_na.ChopGimp}"
D="/tmp/cgquit-$(id -u)"
HERE="$(cd "$(dirname "$0")/../gui-test" && pwd)"
CLEAN="env -i HOME=$HOME USER=${USER:-$(id -un)} LANG=fr_FR.UTF-8 LANGUAGE=fr_FR:fr PATH=/usr/bin:/bin"

stop_all() {
    for pid in $(ls /proc | grep -E '^[0-9]+$'); do
        [ "$pid" = "$$" ] && continue
        grep -qa "XDG_RUNTIME_DIR=$D/run" /proc/$pid/environ 2>/dev/null && kill "$pid" 2>/dev/null
    done
    sleep 1
}
res() { printf '%s  %s  %s\n' "$1" "$2" "${3:-}"; }

stop_all; rm -rf "$D"
mkdir -p "$D/config" "$D/cache" "$D/data" "$D/cfg" && mkdir -p -m 700 "$D/run"
cp "$XCF" "$D/multi.xcf"
cat > "$D/stray.py" <<'PY'
img = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
for i in range(3):
    l = Gimp.Layer.new(img, "s%d" % i, 400, 300, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
    img.insert_layer(l, None, 0)
img.set_selected_layers([l])
PY
setsid $CLEAN XDG_RUNTIME_DIR="$D/run" XDG_CONFIG_HOME="$D/config" XDG_CACHE_HOME="$D/cache" \
    XDG_DATA_HOME="$D/data" GSETTINGS_BACKEND=memory \
    dbus-run-session -- bash -c "echo \"\$DBUS_SESSION_BUS_ADDRESS\" > '$D/bus'; \
        exec gnome-shell --headless --virtual-monitor 1600x900 --wayland-display wl-chop \
             --unsafe-mode --no-x11 > '$D/shell.log' 2>&1" < /dev/null > /dev/null 2>&1 &
for _ in $(seq 30); do [ -S "$D/run/wl-chop" ] && break; sleep 0.5; done
[ -S "$D/run/wl-chop" ] || { res "ÉCHEC " "4.5.9 Arrêt : banc graphique" "compositeur absent"; stop_all; exit 1; }
sleep 3

$CLEAN XDG_RUNTIME_DIR="$D/run" WAYLAND_DISPLAY=wl-chop XDG_SESSION_TYPE=wayland \
    DBUS_SESSION_BUS_ADDRESS="$(cat "$D/bus")" \
    flatpak run --env=GIMP3_DIRECTORY="$D/cfg" --filesystem="$D" "$REF" "$D/multi.xcf" \
    --batch-interpreter=python-fu-eval -b "exec(open('$D/stray.py').read())" \
    < /dev/null > "$D/gimp.log" 2>&1 &
GPID=$!
sleep 30
UI="$CLEAN python3 -I $HERE/ui.py $D"
$UI action file-open-recent-01 , sleep 3 , action file-open-recent-01 , sleep 4 > /dev/null 2>&1
$UI action file-quit > /dev/null 2>&1
for _ in $(seq 60); do kill -0 $GPID 2>/dev/null || break; sleep 1; done
if kill -0 $GPID 2>/dev/null; then
    rc=attente; kill $GPID 2>/dev/null
else
    wait $GPID; rc=$?
fi
crash=$(ls "$D/cfg/CrashLog" 2>/dev/null | wc -l)
grep -q "stray image" "$D/gimp.log" && stray=oui || stray=non
if [ "$rc" = 0 ] && [ "$crash" = 0 ] && ! grep -q "fatal error" "$D/gimp.log"; then
    res "OK    " "4.5.9 Quitter avec une image orpheline de greffon : pas de plantage" "code $rc, orpheline vue : $stray"
else
    res "ÉCHEC " "4.5.9 Quitter avec une image orpheline de greffon : pas de plantage" \
        "code $rc, rapports $crash, $(grep -m1 'fatal error' "$D/gimp.log")"
fi
n=$(grep -c "chopgimp_statusbar_info_set_image\|gtk_widget_destroy: assertion" "$D/gimp.log")
[ "$n" = 0 ] && res "OK    " "4.5.9 Fermeture des fenêtres sans CRITICAL de la barre d'état" \
             || res "ÉCHEC " "4.5.9 Fermeture des fenêtres sans CRITICAL de la barre d'état" "$n avertissement(s)"
stop_all
cp "$D/gimp.log" "${QUIT_LOG:-/dev/null}" 2>/dev/null
rm -rf "$D"
