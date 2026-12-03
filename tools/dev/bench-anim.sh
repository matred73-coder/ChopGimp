#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# ChopGimp — banc « animation sur grande image » (interface réelle)
#
#   env -i HOME=$HOME PATH=$PATH USER=$USER bash tools/dev/bench-anim.sh [fichier.xcf …]
#
# Scènes (tools/dev/make_anim_xcf.py, dans $CHOPGIMP_DEV/prof) : A4 300 dpi
# et 150 dpi, un calque image par image (un rond, une cellule 1→53), un
# mouvement linéaire (clés 1, 27, 53), 12 i/s ; témoin sans animation.
# Gestes :
#   deplacement  glisser le rond à l'outil Déplacement (⏱ : clé enregistrée)
#   regle        10 × image suivante (changement d'image sur la règle)
#   lecture1..3  trois boucles de lecture (i/s réelles : CHOPGIMP_ANIM_STATS
#                dans le journal, binaire de dev seulement)
# Binaire de dev : CHOPGIMP_GUITEST_FLATPAK_ARGS="--filesystem=$D --command=$B/app/gimp-3.2"
# Colonnes : voir tools/dev/bench_probe.py.
# ═══════════════════════════════════════════════════════════════
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DEV=${CHOPGIMP_DEV:-$HOME/.cache/chopgimp-dev}
export CHOPGIMP_GUITEST=${CHOPGIMP_GUITEST:-/tmp/claude-1000/cgb-anim}
export CHOPGIMP_GUITEST_FLATPAK_ARGS="--env=CHOPGIMP_ANIM_STATS=1 ${CHOPGIMP_GUITEST_FLATPAK_ARGS:-}"
D=$CHOPGIMP_GUITEST
G="$ROOT/tools/gui-test/guitest.sh"
FILES=("$@"); [ ${#FILES[@]} -eq 0 ] && FILES=(a4-300-anim.xcf a4-150-anim.xcf a4-300-plain.xcf)
OUT=$(mktemp -d)
RES="$OUT/results.tsv"
PID=

ui() { "$G" ui "$@" > /dev/null 2>&1; }

bench_stop() {
    env XDG_RUNTIME_DIR="$D/run" flatpak kill org.cen_na.ChopGimp 2> /dev/null
    sleep 1
    for p in $(ls /proc | grep -E '^[0-9]+$'); do
        [ "$p" = "$$" ] && continue
        grep -qa "XDG_RUNTIME_DIR=$D/run" /proc/$p/environ 2> /dev/null && kill "$p" 2> /dev/null
    done
    sleep 1
    rm -rf "$D"
}
trap 'bench_stop; rm -rf "$OUT"' EXIT

find_pid() {
    local p
    for p in $(pgrep '^gimp'); do
        grep -qxE 'gimp(-3\.2)?' /proc/$p/comm 2> /dev/null || continue
        tr '\0' '\n' < /proc/$p/environ 2> /dev/null | grep -qx "GIMP3_DIRECTORY=$D/cfg" && { echo "$p"; return; }
    done
}

cpu() { awk '{print $14 + $15}' /proc/$PID/stat; }

settle() {
    local a b n=0
    a=$(cpu)
    while [ $n -lt ${1:-60} ]; do
        sleep 2; b=$(cpu); n=$((n + 2))
        [ $((b - a)) -le 10 ] && return
        a=$b
    done
}

measure() {
    local name=$1 r; shift
    rm -f "$D/done" "$D/done.ready"
    python3 -I "$HERE/bench_probe.py" "$D" "$PID" "$D/done" > "$OUT/r.json" &
    local probe=$!
    while [ ! -e "$D/done.ready" ]; do sleep 0.05; done
    ui "$@"
    touch "$D/done"
    wait $probe
    r=$(cat "$OUT/r.json")
    printf '%s\t%s\t%s\n' "$FILE" "$name" "$r" >> "$RES"
    echo "  $name $r" >&2
}

# un glisser réaliste : 40 petits pas espacés de 16 ms
DRAG=(move 480 490 , down)
for i in $(seq 40); do DRAG+=(, rel 4 2 , sleep 0.016); done
DRAG+=(, up)

for FILE in "${FILES[@]}"; do
    echo "== $FILE" >&2
    bench_stop
    "$G" start > /dev/null 2>&1
    PID=$(find_pid)
    [ -n "$PID" ] || { echo "ChopGimp n'a pas démarré (voir $D/gimp.log)"; exit 1; }
    settle 90
    ui key Escape , sleep 1 , move 1042 49 , click 1042 49 , sleep 1 , move 242 49 , click 242 49 , sleep 1
    cp "$DEV/prof/$FILE" "$D/"
    rm -f "$D/done" "$D/done.ready"
    python3 -I "$HERE/bench_probe.py" "$D" "$PID" "$D/done" --open "$D/$FILE" > "$OUT/r.json"
    printf '%s\t%s\t%s\n' "$FILE" ouverture "$(cat "$OUT/r.json")" >> "$RES"
    settle
    ui click 430 49 , sleep 1 , action tools-move; settle

    for i in 1 2; do
        measure deplacement "${DRAG[@]}"
        settle
    done
    ui action edit-undo , sleep 1 , action edit-undo; settle
    measure regle action layers-anim-next-frame , sleep 0.1 , action layers-anim-next-frame , sleep 0.1 , \
        action layers-anim-next-frame , sleep 0.1 , action layers-anim-next-frame , sleep 0.1 , \
        action layers-anim-next-frame , sleep 0.1 , action layers-anim-next-frame , sleep 0.1 , \
        action layers-anim-next-frame , sleep 0.1 , action layers-anim-next-frame , sleep 0.1 , \
        action layers-anim-next-frame , sleep 0.1 , action layers-anim-next-frame
    settle
    case "$FILE" in *plain*) continue ;; esac
    ui action layers-anim-first; settle
    : > "$D/stats.mark"; L0=$(wc -l < "$D/gimp.log")
    measure lecture action layers-anim-play , sleep 14 , action layers-anim-play
    tail -n +"$((L0 + 1))" "$D/gimp.log" | grep chopgimp-anim-stats | sed "s/^/  /" >&2
    settle
done

python3 - "$RES" <<'PYEOF'
import json, sys
from collections import OrderedDict
rows = OrderedDict()
for line in open(sys.argv[1]):
    f, name, js = line.rstrip("\n").split("\t", 2)
    rows.setdefault((f, name), []).append(json.loads(js))
cols = [("wall_s", "durée s"), ("main_cpu_s", "CPU fil pr. s"), ("total_cpu_s", "CPU total s"),
        ("busy_max_ms", "occup. max ms"), ("lat_max_ms", "délai max ms"), ("lat_p95_ms", "délai p95 ms")]
print("%-18s %-12s" % ("fichier", "geste") + "".join(" %13s" % c[1] for c in cols))
for (f, name), rs in rows.items():
    med = {k: sorted(r[k] for r in rs)[len(rs) // 2] for k, _ in cols}
    print("%-18s %-12s" % (f[:18], name) + "".join(" %13s" % med[k] for k, _ in cols))
PYEOF
