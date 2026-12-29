#!/bin/bash
# Outil de développement ChopGimp. Données dans $DEV (modèles d'IA de test, fichiers de mesure).
DEV=${CHOPGIMP_DEV:-$HOME/.cache/chopgimp-dev}
D=$DEV/smoke
ROOT=$(cd "$(dirname "$0")/../.." && pwd)   # 4.5.9 : le dépôt du script (worktree compris)
REF=${CHOPGIMP_REF:-org.cen_na.ChopGimp}
rm -rf "$D"; mkdir -p "$D/cfg"
mkdir -p "$D/cfg/ia-modeles"; cp $DEV/models/u2netp.onnx "$D/cfg/ia-modeles/u2netp.onnx"; cp $DEV/models/super-resolution-10.onnx "$D/cfg/ia-modeles/superres.onnx"; echo '{"segmentation": "u2netp"}' > "$D/cfg/ia-modeles/reglages.json"
# 4.5.9 : greffon de test (export qui meurt), seulement dans cette configuration jetable
mkdir -p "$D/cfg/plug-ins/chopgimp_test_export_crash"
cp "$ROOT/tools/fixtures/chopgimp_test_export_crash/chopgimp_test_export_crash.py" "$D/cfg/plug-ins/chopgimp_test_export_crash/"
chmod +x "$D/cfg/plug-ins/chopgimp_test_export_crash/chopgimp_test_export_crash.py"
timeout 600 flatpak run --env=GIMP3_DIRECTORY=$D/cfg --env=SMOKE_OUT=$D/out.txt --env=SMOKE_TMP=$D/tmp --env=SMOKE_REPO=$ROOT \
  --filesystem=$D --filesystem=$ROOT:ro \
  --command=gimp-console-3.2 $REF -i --batch-interpreter=python-fu-eval \
  -b "exec(open('$ROOT/tools/smoke_test.py').read())" > $D/log.txt 2>&1
RC=$?
# 4.5.13 : un plantage ou un arrêt au milieu n'est plus une réussite
[ -f "$D/out.txt" ] || touch "$D/out.txt"
[ "$RC" = 0 ] || echo "ÉCHEC  Suite de tests  ChopGimp s'est arrêté avec le code $RC (voir $D/log.txt)" >> $D/out.txt
grep -aq "^FIN" $D/out.txt || echo "ÉCHEC  Suite de tests  interrompue avant la fin" >> $D/out.txt
# 4.5.9 : arrêt de l'interface complète avec une image orpheline (banc sans écran)
if [ -f "$D/tmp/orphelin-multi.xcf" ]; then
  QUIT_LOG=$D/quit.log bash "$ROOT/tools/dev/quit-test.sh" "$D/tmp/orphelin-multi.xcf" "$REF" >> $D/out.txt
else
  echo "ÉCHEC  4.5.9 Test d'arrêt  XCF du smoke absent" >> $D/out.txt
fi
# 4.5.10 : gros XCF (~300 Mo, 47 calques) ouvert / enregistré sans geler l'interface (banc sans écran)
STALL_LOG=$D/stall.log STALL_PROBE_OUT=$D/stall-probe.txt bash "$ROOT/tools/dev/load-stall-test.sh" "" "$REF" >> $D/out.txt
# 3.31.0 (lot 4b) : le PSD exporté relu par un lecteur indépendant (psd-tools)
V=$DEV/venv-psd-tools
if [ ! -x "$V/bin/python" ] || ! "$V/bin/python" -c "import psd_tools" 2>/dev/null; then
  { python3 -m venv "$V" 2>/dev/null || { python3 -m venv --without-pip "$V" && \
      curl -sS https://bootstrap.pypa.io/get-pip.py | "$V/bin/python" - -q; }; } && \
    "$V/bin/python" -m pip install -q psd-tools >/dev/null 2>&1
fi
if [ -f "$D/tmp/psd-tools.psd" ] && "$V/bin/python" -c "import psd_tools" 2>/dev/null; then
  "$V/bin/python" "$ROOT/tools/dev/check_psd_tools.py" "$D/tmp/psd-tools.psd" >> $D/out.txt
else
  echo "ÉCHEC  psd-tools  lecteur indépendant indisponible ou PSD absent" >> $D/out.txt
fi
grep -a "^ÉCHEC" $D/out.txt; echo "OK: $(grep -ac '^OK' $D/out.txt)  ÉCHEC: $(grep -ac '^ÉCHEC' $D/out.txt)"
[ "$(grep -ac "^ÉCHEC" $D/out.txt)" = "0" ] && [ "$(grep -ac "^OK" $D/out.txt)" -gt 0 ]
