#!/bin/bash
# ChopGimp 4.6.0 — scénario du banc graphique : tour de l'animation en gestes
# réels (défauts corrigés au tour de décembre 2026). Captures dans
# $D/shots/tour-*.png, à relire. Écran virtuel 1600x900, espace Animation.
#  1. rond image par image + outil Déplacement avec « ● Enreg. » à l'image 24
#     puis à l'image 1 : la clé va sur la ligne « Mouvement » du calque animé
#     (jamais sur une ligne « Image 1 ») ; image 12 : le rond est au milieu ;
#  2. sous-lignes : Rotation 90 et Opacité 30 tapées + Entrée (la fenêtre se
#     ferme, la valeur suivante s'ouvre au 1er clic) : à l'image 12 elles
#     valent ~45° et ~65 % (première clé d'une propriété depuis sa valeur) ;
#  3. double-clic sur une clé : éditeur de courbe ;
#  4. outil Animation sur la cellule (image neuve) : clé sur « Mouvement » ;
#  5. calque ordinaire « Animer un calque » + outil Déplacement sans « Enreg. »
#     à l'image 24 : clé posée (⏱ actif), trajectoire à l'image 12 ;
#  6. Espace tapé juste après l'ouverture (focus canevas) : la lecture part.
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
D="${CHOPGIMP_GUITEST:-/tmp/cg-guitest-$(id -u)}"
S="$D/shots"
mkdir -p "$S"
U() { "$HERE/guitest.sh" ui "$@" > /dev/null; }
prep() {
  cp "$HERE/scenarios/neuf-rond.py" "$D/prep.py"
  timeout 200 flatpak run --env=PREP_OUT="$D/$1" --env=PREP_ROND="$2" --filesystem="$D" \
    --command=gimp-console-3.2 org.cen_na.ChopGimp -i --batch-interpreter=python-fu-eval \
    -b "exec(open('$D/prep.py').read())" -b "Gimp.get_pdb().lookup_procedure('gimp-quit').run(None)" \
    > "$D/prep.log" 2>&1 || true
}
open_file() {
  if [ -S "$D/run/wl-chop" ]; then "$HERE/guitest.sh" gimp "$D/$1"; else "$HERE/guitest.sh" start "$D/$1"; fi
  U click 430 49 , sleep 1 , action windows-workspace-animation , sleep 1 , action view-zoom-fit-in , sleep 1
}
prep neuf.xcf 0
prep rond.xcf 1

# 6 et 1 à 3 : image par image
open_file neuf.xcf
U move 1000 880 , click 600 797 , sleep 1.5 , drag 460 360 478 370 , drag 460 370 478 360 , sleep 0.5
U key space , sleep 1 , shot "$S/tour-6-espace.png" , key space
U click 738 658 , click 594 717 , sleep 1 , action tools-move , sleep 0.5 , drag 469 365 820 365 , sleep 1.5
U click 223 717 , sleep 1 , drag 820 365 469 365 , sleep 1.5 , click 18 765 , sleep 1 , click 594 717 , sleep 1
U click 190 837 , sleep 0.8 , key BackSpace , key BackSpace , key BackSpace , key 9 , key 0 , key Return , sleep 0.8
U click 190 861 , sleep 0.8 , key BackSpace , key BackSpace , key BackSpace , key BackSpace , key 3 , key 0 , key Return , sleep 0.8
U click 400 717 , sleep 1 , move 1000 870 , sleep 0.5 , shot "$S/tour-1-2-image12.png"
U dclick 224 765 , sleep 1.5 , shot "$S/tour-3-courbe.png" , key Escape

# 4 : outil Animation sur une cellule
open_file neuf.xcf
U click 600 797 , sleep 1.5 , drag 460 360 478 370 , drag 460 370 478 360 , sleep 0.5 , click 594 717 , sleep 1
U action tools-animation , sleep 0.5 , drag 469 365 820 365 , sleep 1.5 , move 1000 880 , shot "$S/tour-4-outil-animation.png"

# 5 : calque ordinaire, clé auto
open_file rond.xcf
U click 797 797 , sleep 1.5 , click 594 717 , sleep 1 , action tools-move , sleep 0.5 , drag 469 365 820 365 , sleep 1.5
U click 400 717 , sleep 1 , move 1000 880 , shot "$S/tour-5-cle-auto.png"
echo "captures : $S/tour-*.png (arrêt : tools/gui-test/guitest.sh stop)"
