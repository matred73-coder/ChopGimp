#!/bin/sh
# ChopGimp 4.6.0 (12.13) : rendu AVX2 comparé au repli forcé (CHOPGIMP_NO_AVX2=1),
# binaire de dev. Sortie : étiquette, empreinte, temps médian (s).
D=${CHOPGIMP_DEV:-$HOME/.cache/chopgimp-dev}; B=$D/gimp-build
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT=$D/avx2-compare.txt; rm -f "$OUT"; cp "$HERE/avx2_compare.py" "$D/avx2_compare.py"
for tag in avx2 repli avx2 repli; do
  E=""; [ $tag = repli ] && E="--env=CHOPGIMP_NO_AVX2=1"
  timeout 600 flatpak run --env=GIMP3_DIRECTORY=$D/smoke/cfg --env=AVX2_OUT=$OUT --env=AVX2_TAG=$tag $E \
    --filesystem=$D --command=$B/app/gimp-console-3.2 org.cen_na.ChopGimp -i \
    --batch-interpreter=python-fu-eval -b "exec(open('$D/avx2_compare.py').read())" > $D/avx2-compare.log 2>&1
done
cat "$OUT"
n=$(cut -d' ' -f2 "$OUT" | sort -u | wc -l)
[ "$n" = 1 ] && echo "identique au bit près" || { echo "ÉCART"; exit 1; }
