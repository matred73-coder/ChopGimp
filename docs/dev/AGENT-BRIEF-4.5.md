# Fiche commune — agents ChopGimp 4.5.0 (vectoriel façon Illustrator)

Plan et cases : `docs/PLAN-4.5-VECTEUR.md`. Carte du code vectoriel : voir la fin de cette fiche.

## Règles
- Code C dans `build/gimp-src` (fork GIMP 3.2.8), greffons Python dans `plug-ins/`, menus générés par `tools/build_menus.py`, raccourcis par `tools/build_shortcuts.py`.
- **Ne pas commiter** (le chef de projet fait les commits/fixups par thème). Ne rien pousser.
- Ne pas toucher à l'animation / BD (4.4.0) sauf nécessité.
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
Ajouter des tests au bloc « 4.5.0 » de `tools/smoke_test.py` (avant « # 4. Réglages d'usine »), style `report(ok, "4.5.0 …", détail)`.

## Carte du code (résumé)
- Modèle : `app/path/chopgimp-vobject.h/.c` (ChopGimpVObject : id, name, path, transform, style = pile ChopGimpVEntry fond/contour, opacity, mode, visible, locked, lpe, children…), état par calque `ChopGimpVLayer` (root, by_id, selection = ids, entered), parasite XCF `chopgimp-vobjects` (XML). API : `chopgimp_vlayer_insert/remove/reorder/group/ungroup/get_object/get_leaves/set_props/set_style/set_lpe/get_selection/set_selection/select/deselect/enter_group/hit_test/objects_in_rect/push_undo/freeze/thaw`, `chopgimp_vobject_copy (obj, dest_image)`, `chopgimp_vobjects_to_xml/from_xml`.
- Opérations : `app/path/chopgimp-vobject-ops.c/.h` (clipboard copy/paste, select same/next, arrange, align, pathfinder, get_target_layer/get_active_layer).
- Panneau : bande d'objets `app/widgets/chopgimp-objects-strip.c` (GtkTreeView sous la liste des calques, glisser = SAME_WIDGET seulement), bande des filtres `chopgimp-fx-strip.c`, `gimplayertreeview.c`.
- Outils : `app/tools/chopgimp-vobjecttool.c` (ChopGimpVSel, un seul calque, `vsel_target`, `chopgimp_vsel_button_press`), sélection directe dans `gimppathtool.c` (`gimp_path_tool_vobj_press`).
- Effets vivants : `chopgimp_geom_effects (path, spec)` (`app/path/chopgimp-geom.cc`, types zigzag wave roughen twist pucker bend taper powerstroke envelope pattern along offset round corners distort) ; par objet `o->lpe`, sinon parasite de calque `chopgimp-lpe`. Dialogue Python `plug-ins/chopgimp_vector/chopgimp_vector.py` (effects_dialog, écrit le parasite du CALQUE). Ancien greffon `plug-ins/chopgimp_fx/chopgimp_fx.py` `apply_vector_fx` reconstruit tout le calque (détruit les objets).
- Aspect : `app/widgets/chopgimp-appearance-editor.c` (pile fond/contour des objets sélectionnés du calque actif).
- Copier : `app/actions/edit-commands.c` (copy :389, paste :486 ; couper = coupe de pixels qui pixellise le calque).
- PDB : `chopgimp-vobjects-command` dans `app/pdb/chopgimp-cmds.c` (verbes listés dans le code).
- Message « Le calque vectoriel choisi a été pixellisé… » : `app/tools/gimppathtool.c` `gimp_path_tool_confirm_dialog` ; un calque vectoriel est pixellisé par toute poussée d'undo de pixels (`app/path/gimpvectorlayer.c:380-428`).
