# Fiche commune — agents ChopGimp 4.6.0 (animation complète, fluidité, mémoire)

Plan et cases : `docs/PLAN-4.6-ANIMATION.md` (cocher `[~]` ce qui est codé et compilé, avec le fichier). Ergonomie E1–E10 du plan : obligatoire. Carte du code : fin de cette fiche et `docs/dev/AGENT-BRIEF-4.5.md` (vectoriel).

## Règles
- Code C dans `build/gimp-src` (fork GIMP 3.2.8), greffons Python dans `plug-ins/`, menus générés par `tools/build_menus.py`, raccourcis par `tools/build_shortcuts.py`.
- **Ne pas commiter** (le chef de projet fait les commits/fixups par thème). Ne rien pousser.
- Menus BD : restent masqués. Anciens fichiers 4.4 : doivent s'ouvrir à l'identique (compatibilité des parasites).
- Économiser les tokens : lire des extraits ciblés (grep, sed -n), pas des fichiers entiers ; rapport final ≤ 15 lignes (fait / non fait / fichiers / risques).
- Style GIMP (GNU, 2 espaces, `_("…")` pour les chaînes, commentaires en anglais, interface en français). Rien d'écarté en silence : tout ce qui n'est pas fait est listé dans le rapport.
- Réutiliser l'existant (`chopgimp-vobject*.c`, `chopgimp-geom.cc`, `chopgimp-objects-strip.c`…) plutôt que réinventer. Undo : une étape par action (`chopgimp_vlayer_push_undo`, groupes d'undo d'image).
- Interrupteur `CHOPGIMP_NO_…` pour un comportement nouveau risqué.
- Piège : `g_strndup (gimp_parasite_get_data (p, &len), len)` = ordre d'évaluation indéfini ; idem `f (g (), tableau[x])` si g initialise x.

## Compiler vite (environnement de dev déjà prêt)
```
D=$HOME/.cache/chopgimp-dev; B=$D/gimp-build; S=/home/dsi/DOCKER/photogimp-pro/build/gimp-src
cd /home/dsi/DOCKER/photogimp-pro/flatpak && flatpak build --filesystem=$S --filesystem=$D build-dev sh -c "cd $B && ninja 2>&1 | grep -E 'error|warning:' | grep -v discards"
```
(nouveau fichier .c : l'ajouter au meson.build du dossier ; ninja reconfigure tout seul).
Ne PAS lancer `make build` (le chef s'en charge). Lancer les commandes avec `dangerouslyDisableSandbox` si besoin.

## Tester le cœur (batch, binaire de dev, données/greffons installés)
```
timeout 300 flatpak run --env=GIMP3_DIRECTORY=$D/smoke/cfg --filesystem=$D --filesystem=$HOME/DOCKER/photogimp-pro:ro \
  --command=$B/app/gimp-console-3.2 org.cen_na.ChopGimp -i --batch-interpreter=python-fu-eval \
  -b "exec(open('$D/mon_test.py').read())" > $D/mon_test.log 2>&1
```
Le script Python écrit ses résultats dans un fichier et finit par `gimp-quit`. Exemples : `tools/smoke_test.py` (fonctions `scene`, `vcmd`, `vxml`, PDB `chopgimp-vobjects-command`). Les greffons Python modifiés ne sont pas installés : les importer depuis `plug-ins/<dossier>` (sys.path) pour les tester.

## Banc graphique (si utile)
`CHOPGIMP_GUITEST_FLATPAK_ARGS="--filesystem=$D --command=$B/app/gimp-3.2" tools/gui-test/guitest.sh start <fichier dans ~/.cache/chopgimp-dev/prof/>` puis `guitest.sh ui shot /tmp/cg-guitest-$(id -u)/shots/x.png`, `ui click x y 1`, `ui action <nom>`, `ui sleep <secondes>`, `guitest.sh stop`. Clavier US, `ui sleep` en secondes.

## Ajouter des tests
Ajouter des tests au bloc « 4.6.0 » (le créer s'il manque) de `tools/smoke_test.py` (avant « # 4. Réglages d'usine »), style `report(ok, "4.6.0 …", détail)`.

## Carte du code animation (4.4.0)
- Modèle : `app/core/chopgimp-animation.h/.c` (calque animé = groupe + parasite `chopgimp-anim`, clés = calques avec `chopgimp-anim-start` ; mouvement = parasite `chopgimp-anim-tween` (ChopGimpTweenKey : x y rotation scale opacity ease sx sy bez tangentes joints), réglages image `chopgimp-animation` (ChopGimpAnimSettings), lecture, cache, scènes, remap).
- Pantin, os, tracé, effets animés, substitution, caméra, son : `app/core/chopgimp-animation-rig.h/.c` ; opération os `app/operations/chopgimp-operationbones.c`.
- Panneau Animation (ligne de temps, cairo : `names_draw`, `grid_draw`, `grid_press`…) : `app/widgets/chopgimp-timeline.c` ; actions `app/actions/animation-commands.c` (+ animation-actions) ; outil Animation `app/tools/chopgimp-animtool.c`.
- Canevas : pelure d'oignon `app/display/chopgimp-canvasonion.c`, trajectoires/pivots/os `app/display/chopgimp-canvasrig.c`.
- Export : greffon(s) Python sous `plug-ins/chopgimp_animation/chopgimp_animation.py`. Menus : `tools/build_menus.py` (`MONTRER_ANIMATION_BD`).
- Fichier → thème de patch : `docs/dev/patchs-4.2-fichiers.tsv` (animation = T23) ; tout nouveau fichier C : l'y ajouter (thème le plus proche).
