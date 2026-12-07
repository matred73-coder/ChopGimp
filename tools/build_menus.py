#!/usr/bin/env python3
"""
ChopGimp — génère la barre de menus « Photoshop » à partir des menus
de GIMP installé (aucun élément GIMP n'est supprimé, seulement réorganisé).

Ordre Photoshop :
  Fichier · Édition · Image · Calque · Vecteur · Texte · Sélection ·
  Filtres · Affichage · Fenêtres · Aide
- « Image > Réglages » reprend tout l'ancien menu Couleurs (fondu, sans
  doublons) ; Image > Guides passe dans Affichage, Fusionner les calques
  visibles / Aplatir dans Calque (patch 0139 : les plug-ins suivent).
- Calque : toutes les créations de calques en tête ; menu « Vecteur »
  (ex-Objet) : tout le vectoriel. Un garde-fou arrête la génération si
  une action d'origine de GIMP disparaît des menus.
- Le menu « Outils » de GIMP passe dans « Fenêtres > Outils ».
- Nouveau menu « Texte ».
- 3.32.0 (lot 5) : Fichier, Édition, Sélection, Fenêtres, Aide dans l'ordre
  de Photoshop (Exporter ▸, Générer ▸, Automatisation ▸ ; Rechercher et
  Barre d'outils dans Édition ; Sujet, Sélectionner et masquer dans
  Sélection) ; une seule place par commande (les panneaux et les outils
  dans Fenêtres) ; garde-fous : pas de doublon, ancrages des plug-ins gardés.

tools/install_data.sh recopie les .ui produits dans share/gimp/3.0/menus
(ils remplacent ceux de GIMP). Le dossier de sortie contient TOUS les .ui.

Usage : build_menus.py <dossier menus GIMP> <dossier de sortie>
"""
import os
import re
import shutil
import sys
import xml.dom.minidom

src_dir, out_dir = sys.argv[1], sys.argv[2]
os.makedirs(out_dir, exist_ok=True)
for f in os.listdir(src_dir):
    if f.endswith(".ui"):
        shutil.copy(os.path.join(src_dir, f), os.path.join(out_dir, f))

lines = open(os.path.join(src_dir, "image-menu.ui"), encoding="utf-8").read().split("\n")

# Découpe des sous-menus de premier niveau (indentation 4 espaces)
blocks, start = [], None
for n, l in enumerate(lines):
    if l == "    <submenu>":
        start = n
    elif l == "    </submenu>" and start is not None:
        label = re.search(r">([^<]+)</attribute>", lines[start + 1]).group(1)
        blocks.append((label, start, n))
        start = None

found = [b[0] for b in blocks]
expected = ["_File", "_Edit", "_Select", "_View", "_Image", "_Layer",
            "_Colors", "_Tools", "Filte_rs", "_Windows", "_Help"]
missing = [e for e in expected if e not in found]
if missing:
    sys.exit("Menus GIMP inattendus (version différente ?) : manquants %s, trouvés %s" % (missing, found))

head = lines[:blocks[0][1]]
tail = lines[blocks[-1][2] + 1:]
get = {b[0]: lines[b[1]:b[2] + 1] for b in blocks}


def insert_before_close(block, extra):
    """Ajoute des lignes juste avant le </submenu> final d'un bloc."""
    return block[:-1] + extra + block[-1:]


# IMPORTANT : les menus de 1er niveau gardent leur libellé GIMP d'origine
# (traduit à l'affichage : Fichier, Édition…). Les plug-ins s'y accrochent
# par ce nom (« <Image>/Filters/… ») : le renommer crée des menus en double.
# Exception (ChopGimp 3.27.4) : le menu « Couleurs » est fondu dans
# « Image > Réglages », Image > Guides passe dans Affichage et les
# commandes [Arrange] dans Calque ; les plug-ins qui visent les anciens
# chemins y sont redirigés par la table de app/plug-in/plug-in-menu-path.c
# (patch 0139). Le menu Image est construit plus bas (après les fonctions
# communes acts / submenu).

# Fenêtres (4.3.0) : espace de travail et mode Toile ; les panneaux rangés
# par thème (le reste dans « Fenêtres ancrables », le sous-menu de GIMP) ;
# « Interface ▸ » : apparence, fond du canevas, disposition des panneaux.
# La liste des outils (ancien menu Outils de GIMP) n'est plus dans les
# menus : boîte à outils et raccourcis.
PANNEAUX = [("Calques et _objets", [["dialogs-layers", "dialogs-channels", "dialogs-paths"],
                                     ["dialogs-appearance", "dialogs-stroke", "dialogs-global-colors",
                                      "dialogs-symbols", "dialogs-graphic-styles",
                                      "dialogs-transform", "dialogs-vbrushes",
                                      "dialogs-artboards", "dialogs-animation"],
                                     ["chopgimp-layer-comps", "chopgimp-references"]]),
            ("_Couleur et peinture", [["dialogs-colors", "dialogs-harmonies", "dialogs-palettes",
                                       "dialogs-gradients", "dialogs-patterns"],
                                      ["dialogs-brushes", "dialogs-mypaint-brushes",
                                       "dialogs-tool-presets", "dialogs-dynamics"]]),
            # 4.3.0 : « Polices » = le sélecteur de ChopGimp ; la liste de
            # GIMP est dans Fenêtres ancrables
            ("_Texte", [["dialogs-character", "dialogs-paragraph", "dialogs-glyphs",
                         "dialogs-text-styles"],
                        ["dialogs-fonts-preview", "dialogs-document-texts"]]),
            ("_Informations", [["dialogs-undo-history", "dialogs-navigation", "dialogs-histogram",
                                "dialogs-cursor"]])]
texte = """    <submenu>
      <attribute name="label" translatable="no">_Texte</attribute>
      <section>
        <item><attribute name="action">app.tools-text</attribute></item>
        <item><attribute name="action">app.dialogs-fonts</attribute></item>
        <item><attribute name="action">app.dialogs-character</attribute></item>
        <item><attribute name="action">app.dialogs-paragraph</attribute></item>
        <item><attribute name="action">app.dialogs-glyphs</attribute></item>
        <item><attribute name="action">app.dialogs-text-styles</attribute></item>
        <item><attribute name="action">app.dialogs-fonts-preview</attribute></item>
        <item><attribute name="action">app.dialogs-document-texts</attribute></item>
      </section>
      <section>
        <item><attribute name="action">app.chopgimp-text-warp</attribute></item>
        <item><attribute name="action">app.chopgimp-text-on-path</attribute></item>
        <item><attribute name="action">app.chopgimp-text-in-shape</attribute></item>
        <item><attribute name="action">app.chopgimp-text-fx-clear</attribute></item>
      </section>
      <section>
        <item><attribute name="action">app.chopgimp-text-outline</attribute></item>
        <item><attribute name="action">app.chopgimp-text-outline-letters</attribute></item>
        <item><attribute name="action">app.chopgimp-text-work-path</attribute></item>
      </section>
      <section>
        <item><attribute name="action">app.chopgimp-text-find-replace</attribute></item>
        <item><attribute name="action">app.chopgimp-text-lorem</attribute></item>
      </section>
      <section>
        <item><attribute name="action">app.layers-text-to-path</attribute></item>
        <item><attribute name="action">app.layers-text-along-path</attribute></item>
      </section>
    </submenu>""".split("\n")


# ── Calque : sous-menus Photoshop en tête ─────────────────────────────
# « Style de calque » : filtres non destructifs natifs (modifiables via
# l'icône fx du calque). Le plug-in photogimp_ps y ajoute Effacer le style
# (même libellé → même sous-menu).
# « Nouveau calque de réglage » : actions ChopGimp layers-adjustment-* (groupe
# « ◐ » + vraie fenêtre de réglage de GIMP sur le groupe).
ADJ_ACTIONS = ["layers-adjustment-" + k for k in ['levels', 'curves', 'brightness-contrast', 'exposure', 'vibrance', 'hue-saturation', 'color-balance', 'black-white', 'photo-filter', 'channel-mixer', 'colorize', 'invert', 'posterize', 'threshold', 'shadows-highlights']]


def adjustment_submenu(indent):
    i = " " * indent
    return ([i + "<submenu>",
             i + '  <attribute name="label" translatable="no">Nouveau calque de réglage</attribute>',
             i + "  <section>"] +
            [i + '    <item><attribute name="action">app.%s</attribute></item>' % a for a in ADJ_ACTIONS] +
            [i + "  </section>", i + "</submenu>"])
# Contour, Lueur externe, Ombre interne : actions ChopGimp filters-chopgimp-*
# (fenêtre du filtre, comme l'ombre portée, avec des réglages de départ)
# 3.32.0 : Satin et Incrustation de motif (gimpoperationinnereffects.c) ;
# Ombre longue et Estampage, qui ne sont pas des styles de Photoshop,
# restent dans Filtres seulement (une seule place par commande)
STYLE_NATIFS = ["filters-dropshadow", "filters-chopgimp-stroke", "filters-chopgimp-outer-glow",
                "filters-chopgimp-inner-shadow", "filters-chopgimp-inner-glow",
                "filters-chopgimp-satin", "filters-gegl-bevel",
                "filters-gegl-color-overlay", "filters-chopgimp-pattern-overlay"]

# Fenêtre « Style de calque » unifiée (ChopGimp 3.26, lot B) : tous les effets
# du calque, à cocher et à régler (tools/gimpfiltertool-layerstyle.c)
STYLE_FENETRE = ["layers-style-dialog"]

# Copier / coller le style de calque (ChopGimp, presse-papiers de styles)
STYLE_PRESSE_PAPIERS = ["layers-style-copy", "layers-style-paste", "layers-style-paste-add"]

# Pixelliser le style de calque (ChopGimp) : fusion des filtres de GIMP
# (bouton de la liste fx) sur tous les calques sélectionnés
STYLE_PIXELLISER = ["layers-style-rasterize"]


def style_submenu(indent):
    i = " " * indent
    l = [i + "<submenu>",
         i + '  <attribute name="label" translatable="no">Style de calque</attribute>',
         i + "  <section>"]
    l += [i + '    <item><attribute name="action">app.%s</attribute></item>' % a for a in STYLE_FENETRE]
    l += [i + "  </section>", i + "  <section>"]
    l += [i + '    <item><attribute name="action">app.%s</attribute></item>' % a for a in STYLE_NATIFS]
    l += [i + "  </section>", i + "  <section>"]
    l += [i + '    <item><attribute name="action">app.%s</attribute></item>' % a for a in STYLE_PRESSE_PAPIERS]
    l += [i + "  </section>", i + "  <section>"]
    l += [i + '    <item><attribute name="action">app.%s</attribute></item>' % a for a in STYLE_PIXELLISER]
    l += [i + "  </section>", i + "</submenu>"]
    return l


# ── Calque (ChopGimp 3.27.4, réorganisation des menus) ─────────────────
# Ordre Photoshop : toutes les créations de calques en tête, puis
# dupliquer / fusionner / supprimer, style, masques, pile, taille.
# Les sections d'origine de GIMP (texte/pixelliser, Pile, Masque,
# Transparence, Transformer, tailles) sont reprises telles quelles. Les
# actions des plug-ins sont placées par leur nom (app.<procédure>) : ces
# plug-ins ne déclarent plus de chemin « <Image>/Layer… » (sinon elles
# apparaîtraient deux fois).
def layer_sections(block):
    """Sections de 1er niveau (indentation 6) du menu Calque de GIMP."""
    secs, cur = [], None
    for l in block[2:-1]:
        if l == "      <section>":
            cur = [l]
        elif l == "      </section>" and cur is not None:
            cur.append(l)
            secs.append(cur)
            cur = None
        elif cur is not None:
            cur.append(l)
    return secs


def pick(secs, marker):
    found = [s for s in secs if any(marker in l for l in s)]
    if len(found) != 1:
        sys.exit("Menu Calque de GIMP inattendu : section « %s » introuvable" % marker)
    return found[0]


def acts(actions, indent):
    # 4.6.2 : (action, libellé) pour un libellé propre au menu
    return [" " * indent + ('<item><attribute name="label" translatable="no">%s</attribute>'
                            '<attribute name="action">app.%s</attribute></item>' % (a[1], a[0])
                            if isinstance(a, tuple) else
                            '<item><attribute name="action">app.%s</attribute></item>' % a)
            for a in actions]


def submenu(label, sections, indent):
    """Sous-menu ; sections = liste de listes d'actions (séparées par un trait)."""
    i = " " * indent
    l = [i + "<submenu>", i + '  <attribute name="label" translatable="no">%s</attribute>' % label]
    for sec in sections:
        l += [i + "  <section>"] + acts(sec, indent + 4) + [i + "  </section>"]
    return l + [i + "</submenu>"]


def sec_(lines, name=None):
    """Section de 1er niveau (indentation 6), nommée au besoin."""
    head_ = ["      <section>"]
    if name:
        head_.append('        <attribute name="section-name" translatable="no">%s</attribute>' % name)
    return head_ + lines + ["      </section>"]


def drop(lines, actions):
    """Retire les éléments (une ligne) de ces actions."""
    pat = re.compile(r'name="action">app\.([^<]+)<')
    out_ = []
    for l in lines:
        m = pat.search(l)
        if m and m.group(1) in actions and l.strip().startswith("<item>") and l.strip().endswith("</item>"):
            continue
        out_.append(l)
    return out_


_secs = layer_sections(get["_Layer"])
SEC_TEXTE = pick(_secs, "layers-text-to-path")  # texte vers chemin, pixelliser
SEC_PILE = pick(_secs, "Stac_k")                # Pile, Masque, Transparence, Transformer
SEC_TAILLE = pick(_secs, "layers-resize")       # tailles et recadrages
# 4.6.3 : les deux recadrages du calque en sous-menu (menu Calque limité à
# 30 entrées de premier niveau, « Fusionner les calques sélectionnés » ajouté)
_RECADRER = ["layers-crop-to-selection", "layers-crop-to-content"]
SEC_TAILLE = (drop(SEC_TAILLE, _RECADRER)[:-1] +
              submenu("Re_cadrer le calque", [_RECADRER], 8) + SEC_TAILLE[-1:])

calque = get["_Layer"][:2] + [
    "      <section>",
    '        <attribute name="section-name" translatable="no">Structure</attribute>'] + \
    acts(["layers-new", "layers-new-vector-layer", "layers-new-group", "layers-new-from-visible"], 8) + \
    adjustment_submenu(8) + \
    submenu("Nouveau calque de _remplissage",
            [["chopgimp-fill-color", "chopgimp-fill-gradient", "chopgimp-fill-pattern"]], 8) + \
    acts(["chopgimp-sketch-layer"], 8) + [
    "      </section>",
    "      <section>"] + \
    acts(["layers-duplicate", "layers-anchor"], 8) + \
    submenu("_Supprimer", [["layers-delete", "layers-delete-hidden"]], 8) + [
    "      </section>",
    # fusions (Fusionner les calques visibles et Aplatir viennent du menu
    # Image, comme Photoshop) ; section « Arrange » : Aligner les calques
    # visibles (plug-in, redirigé depuis <Image>/Image/[Arrange])
    "      <section>",
    '        <attribute name="section-name" translatable="no">Arrange</attribute>'] + \
    acts(["layers-merge-down", "layers-merge-selected", "layers-merge-group", "image-merge-layers",
          "image-flatten",
          "photogimp-stamp-visible"], 8) + [
    "      </section>",
    "      <section>"] + \
    style_submenu(8) + \
    acts(["photogimp-clipping-toggle"], 8) + \
    submenu("Objet _dynamique",
            [["chopgimp-smart-convert", "chopgimp-smart-edit", "chopgimp-smart-replace"]], 8) + \
    [
    "      </section>"] + \
    SEC_TEXTE + SEC_PILE + SEC_TAILLE + [
    "      <section>"] + \
    acts(["layers-image-trace", "chopgimp-flats"], 8) + [
    "      </section>"] + get["_Layer"][-1:]

# ── Vecteur (ex-« Objet ») : tout le vectoriel au même endroit ─────────
# Commandes de ChopGimp (layers-vobjects-*, layers-image-trace-*) et des
# plug-ins chopgimp_vector / chopgimp_fx / chopgimp_atelier / photogimp_ps
# (app.<procédure>). Un seul Pathfinder : celui du plug-in agit sur les
# objets sélectionnés d'un calque vectoriel, sinon sur les calques
# vectoriels sélectionnés (les actions layers-vobjects-pathfinder-* ne
# sont plus dans les menus, les raccourcis visent déjà le plug-in).
# (libellé du sous-menu ou None, [sections d'actions])
VECTEUR_MENU = [
    # 4.3.0 : menu Vecteur réorganisé (154 entrées dans 23 sous-menus →
    # 18 entrées de premier niveau) ; les panneaux sont dans Fenêtres, la
    # perspective dans Affichage > Grille de perspective
    [(None, [["layers-vobjects-group", "layers-vobjects-ungroup"]]),
     # 4.5.0 (lot 4) : Dessin normal / derrière / à l'intérieur (Maj+D)
     ("Mode de d_essin", [["layers-vobjects-draw-normal", "layers-vobjects-draw-behind",
                           "layers-vobjects-draw-inside"],
                          ["layers-vobjects-draw-mode-cycle"]])],
    [("_Disposition", [["layers-vobjects-raise-to-top", "layers-vobjects-raise",
                        "layers-vobjects-lower", "layers-vobjects-lower-to-bottom"],
                       # 4.5.0 : objets d'un calque à l'autre (Illustrator)
                       ["layers-vobjects-send-to-layer",
                        "layers-vobjects-new-layer-from-selection"]]),
     ("_Aligner et répartir", [["layers-vobjects-align-left", "layers-vobjects-align-hcenter",
                                "layers-vobjects-align-right", "layers-vobjects-align-top",
                                "layers-vobjects-align-vcenter", "layers-vobjects-align-bottom"],
                               ["layers-vobjects-distribute-h", "layers-vobjects-distribute-v"],
                               ["layers-vobjects-align-to-selection", "layers-vobjects-align-to-key",
                                "layers-vobjects-align-to-artboard", "layers-vobjects-key-none"]]),
     ("_Transformer", [["layers-vobjects-transform-again", "layers-vobjects-transform-each"],
                       ["layers-vobjects-flip-h", "layers-vobjects-flip-v"],
                       ["layers-vobjects-corners-reset"], ["dialogs-transform"]]),
     ("_Verrouiller et masquer", [["layers-vobjects-lock", "layers-vobjects-unlock-all",
                                   "layers-vobjects-hide", "layers-vobjects-show-all"],
                                  ["layers-vobjects-lock-others", "layers-vobjects-hide-others"]])],
    [("_Combiner", [["chopgimp-pathfinder-union", "chopgimp-pathfinder-minus",
                     "chopgimp-pathfinder-intersect", "chopgimp-pathfinder-exclude"],
                    ["chopgimp-pathfinder-divide"],
                    ["layers-vobjects-clip-make", "layers-vobjects-clip-release"],
                    ["layers-vobjects-opmask-make", "layers-vobjects-opmask-release",
                     "layers-vobjects-opmask-clip", "layers-vobjects-opmask-invert"]]),
     ("Tracés et _nœuds", [["chopgimp-contour-offset", "chopgimp-contour-outline",
                            "chopgimp-contour-simplify", "chopgimp-contour-round"],
                           ["chopgimp-contour-reverse", "chopgimp-contour-close"],
                           ["chopgimp-nodes-corner", "chopgimp-nodes-smooth",
                            "chopgimp-nodes-symmetric", "chopgimp-nodes-auto",
                            "chopgimp-nodes-line", "chopgimp-nodes-curve"],
                           ["chopgimp-nodes-align-left", "chopgimp-nodes-align-hcenter",
                            "chopgimp-nodes-align-right", "chopgimp-nodes-align-top",
                            "chopgimp-nodes-align-vcenter", "chopgimp-nodes-align-bottom",
                            "chopgimp-nodes-distribute-h", "chopgimp-nodes-distribute-v"],
                           ["chopgimp-nodes-select-all", "chopgimp-nodes-delete",
                            "chopgimp-nodes-join", "chopgimp-nodes-break"]])],
    # 4.5.0 : un seul système d'effets, ceux des OBJETS sélectionnés (tous les
    # objets du calque sans sélection), modifiables dans le panneau Aspect.
    # Les anciennes entrées « tout le calque » (chopgimp-fx-zigzag… qui
    # reconstruisaient le calque) ne sont plus dans les menus ; « Modifier /
    # Supprimer l'effet » restent pour les fichiers faits avant.
    [("_Effets", [["layers-vobjects-fx-zigzag", "layers-vobjects-fx-roughen",
                   "layers-vobjects-fx-wave", "layers-vobjects-fx-pucker",
                   "layers-vobjects-fx-twist", "layers-vobjects-fx-bend"],
                  ["layers-vobjects-fx-taper", "layers-vobjects-fx-powerstroke",
                   "layers-vobjects-fx-offset", "layers-vobjects-fx-round"],
                  ["layers-vobjects-fx-shadow", "layers-vobjects-fx-outer-glow",
                   "layers-vobjects-fx-inner-glow", "layers-vobjects-fx-blur",
                   "layers-vobjects-fx-bevel"],
                  ["chopgimp-fx-arrows", "chopgimp-fx-stroke-inside", "chopgimp-fx-stroke-outside",
                   "chopgimp-fx-brush-stroke", "chopgimp-vector-eraser"],
                  ["chopgimp-path-effects-dialog", "layers-vobjects-expand-appearance"],
                  ["chopgimp-fx-edit", "chopgimp-fx-remove"]]),
     ("D_istorsion et transition", [["layers-vobjects-distort-warp", "layers-vobjects-distort-mesh",
                                     "layers-vobjects-distort-top", "layers-vobjects-distort-free"],
                                    ["layers-vobjects-distort-edit-envelope",
                                     "layers-vobjects-distort-edit-contents",
                                     "layers-vobjects-distort-to-mesh",
                                     "layers-vobjects-distort-expand",
                                     "layers-vobjects-distort-release"],
                                    ["layers-vobjects-blend-make", "layers-vobjects-blend-options",
                                     "layers-vobjects-blend-spine", "layers-vobjects-blend-reverse"],
                                    ["layers-vobjects-blend-expand", "layers-vobjects-blend-release"]]),
     ("Ré_pétition et motif", [["layers-vobjects-repeat-radial", "layers-vobjects-repeat-grid",
                                "layers-vobjects-repeat-mirror", "layers-vobjects-repeat-options"],
                               ["layers-vobjects-repeat-expand", "layers-vobjects-repeat-release"],
                               ["layers-vobjects-pattern-make", "layers-vobjects-pattern-apply",
                                "layers-vobjects-pattern-options"],
                               ["layers-vobjects-pattern-edit", "layers-vobjects-pattern-finish"]]),
     ("Formes de pi_nceau", [["layers-vobjects-brush-calligraphic", "layers-vobjects-brush-art",
                              "layers-vobjects-brush-pattern", "layers-vobjects-brush-scatter",
                              "layers-vobjects-brush-options"],
                             ["layers-vobjects-brush-define"],
                             ["layers-vobjects-brush-expand", "layers-vobjects-brush-release"]])],
    [("Couleur et _aspect", [["layers-vobjects-style-picker", "layers-vobjects-recolor",
                              "layers-vobjects-drawing-colors"],
                             ["layers-vobjects-swap-fill-stroke", "layers-vobjects-fill-none",
                              "layers-vobjects-stroke-none"],
                             ["layers-vobjects-mesh-make", "layers-vobjects-freeform-make"],
                             ["layers-vobjects-stroke-gradient-within",
                              "layers-vobjects-stroke-gradient-along",
                              "layers-vobjects-stroke-gradient-across"]]),
     ("_Peinture dynamique", [["layers-vobjects-livepaint-make", "layers-vobjects-livepaint-add",
                               "layers-vobjects-livepaint-gap"],
                              ["layers-vobjects-livepaint-expand",
                               "layers-vobjects-livepaint-release"]]),
     ("S_ymboles", [["layers-vobjects-symbol-new", "layers-vobjects-symbol-edit",
                     "layers-vobjects-symbol-break"]])],
    [("_Sélectionner", [["layers-vobjects-select-all", "layers-vobjects-select-inverse"],
                        ["layers-vobjects-select-next-above", "layers-vobjects-select-next-below"],
                        ["layers-vobjects-select-same-fill", "layers-vobjects-select-same-stroke",
                         "layers-vobjects-select-same-color",
                         # 4.5.0 (lot 3) : Sélectionner > Même … (Illustrator)
                         "layers-vobjects-select-same-width", "layers-vobjects-select-same-opacity",
                         "layers-vobjects-select-same-mode", "layers-vobjects-select-same-appearance",
                         "layers-vobjects-select-smaller"],
                        # 4.5.0 (lot 4) : Modification globale (Illustrator)
                        ["layers-vobjects-global-edit"]]),
     ("C_onvertir et nettoyer", [["layers-image-trace", "layers-image-trace-options",
                                  "layers-image-trace-expand"],
                                 ["layers-vobjects-merge", "layers-vobjects-split",
                                  "layers-vobjects-decompose", "photogimp-split-shapes"],
                                 ["layers-vobjects-delete-smaller", "layers-vobjects-fill-holes",
                                  "layers-vobjects-simplify", "layers-vobjects-merge-same-color"]])],
    [(None, [["layers-vobjects-delete"]])],
]


def vecteur_menu(indent):
    i = " " * indent
    l = []
    for sec in VECTEUR_MENU:
        l.append(i + "<section>")
        for label, sections in sec:
            if label is None:
                for s_ in sections:
                    l += acts(s_, indent + 2)
            else:
                l += submenu(label, sections, indent + 2)
        l.append(i + "</section>")
    return l


# ── 4.4.0 : menus Animation et BD (premier niveau, à part) ─────────
# 4.6.0 : drapeau séparé — menu Animation affiché (export et réglages ; on
# anime dans la ligne de temps du bas), menu BD toujours masqué
MONTRER_ANIMATION = True
MONTRER_BD = False
def top_menu(label, sections):
    l = ["    <submenu>", '      <attribute name="label" translatable="no">%s</attribute>' % label]
    for sec in sections:
        l += ["      <section>"] + acts(sec, 8) + ["      </section>"]
    return l + ["    </submenu>"]


# 4.6.0 (E1, R1) : on anime dans la ligne de temps du bas (toutes ces actions
# y sont, raccourcis inchangés) ; le menu ne garde que l'ouverture du panneau,
# les réglages (pelure d'oignon, caméra) et l'import / export.
# CHOPGIMP_NO_ANIM_MENU_SHORT=1 au moment de générer : menu complet 4.4.
ANIMATION_MENU_COURT = not os.environ.get("CHOPGIMP_NO_ANIM_MENU_SHORT")
# 4.6.2 (audit, point 8) : en tête, la ligne de temps et l'espace Animation
# (CHOPGIMP_NO_ANIM_MENU_TOP=1 au moment de générer : comme en 4.6.1)
ANIM_MENU_TOP = not os.environ.get("CHOPGIMP_NO_ANIM_MENU_TOP")
animation_menu_court = top_menu("_Animation", ([
    [("dialogs-animation", "_Ligne de temps"),
     ("windows-workspace-animation", "_Espace Animation (ligne de temps en bas)")],
    ["layers-anim-onion", "layers-anim-camera"]] if ANIM_MENU_TOP else [
    ["dialogs-animation", "layers-anim-onion", "layers-anim-camera"]]) + [
    ["chopgimp-anim-sound-import", "chopgimp-anim-import", "chopgimp-anim-export"]])

animation_menu = animation_menu_court if ANIMATION_MENU_COURT else top_menu("_Animation", [
    ["layers-anim-new-layer", "layers-anim-sketch", "layers-anim-convert", "layers-anim-switch"],
    ["layers-anim-play", "layers-anim-flip", "layers-anim-prev-frame", "layers-anim-next-frame",
     "layers-anim-prev-key", "layers-anim-next-key", "layers-anim-first", "layers-anim-last"],
    ["layers-anim-new-key", "layers-anim-dup-key", "layers-anim-del-key",
     "layers-anim-insert", "layers-anim-remove"],
    ["tools-animation", "layers-anim-auto-rig", "layers-anim-pose-copy", "layers-anim-pose-paste",
     "layers-anim-pose-mirror", "layers-anim-camera"],
    ["layers-anim-onion"],
    ["chopgimp-anim-sound-import", "chopgimp-anim-import", "chopgimp-anim-export"]])

bd_menu = top_menu("_BD", [
    ["chopgimp-bd-new-page", "chopgimp-bd-pages"],
    ["chopgimp-comic-panels", "chopgimp-comic-balloon", "chopgimp-bd-onomatopoeia",
     "chopgimp-bd-reading-order"],
    ["chopgimp-screentone", "chopgimp-speed-lines", "chopgimp-focus-lines"],
    ["chopgimp-bd-export"]])


objet = (["    <submenu>",
          '      <attribute name="label" translatable="no">_Vecteur</attribute>'] +
         vecteur_menu(6) + ["    </submenu>"])


# ── Image (ChopGimp 3.27.4) : ordre Photoshop, Couleurs fondu dedans ───
# Mode / Codage / Gestion des couleurs ; Réglages (tout l'ancien menu
# Couleurs, sans doublons) ; Tons / Contraste / Couleur auto ; tailles et
# rotation ; recadrages ; contenu et IA ; dupliquer, instantanés ;
# propriétés. Les sous-menus et sections nommées de GIMP gardent leur
# libellé d'origine : les plug-ins redirigés (« <Image>/Image/Réglages/
# Info », « …/[Modify] », « …/Map/[Colormap] »…) s'y retrouvent.
def sub_block(block, marker):
    """Lignes du sous-menu de GIMP dont le libellé contient « marker »."""
    for n, l in enumerate(block):
        if marker in l and 'name="label"' in l:
            start = n - 1
            ind = block[start][:len(block[start]) - len(block[start].lstrip())]
            for m in range(start + 1, len(block)):
                if block[m] == ind + "</submenu>":
                    return block[start:m + 1]
    sys.exit("Menu de GIMP inattendu : sous-menu « %s » introuvable" % marker)


def reindent(lines, indent):
    cur = len(lines[0]) - len(lines[0].lstrip())
    return [" " * indent + l[cur:] if l.strip() else l for l in lines]


def gimp_submenu(label_line, sections, indent):
    """Sous-menu au libellé GIMP d'origine (traduit), sections d'actions."""
    i = " " * indent
    l = [i + "<submenu>", i + "  " + label_line.strip()]
    for sec in sections:
        name = None
        if sec and sec[0].startswith("["):
            name, sec = sec[0][1:-1], sec[1:]
        l.append(i + "  <section>")
        if name:
            l.append(i + '    <attribute name="section-name" translatable="no">%s</attribute>' % name)
        l += acts(sec, indent + 4)
        l.append(i + "  </section>")
    return l + [i + "</submenu>"]


def label_line(block, marker):
    return [l for l in sub_block(block, marker) if 'name="label"' in l][0]


_img, _col = get["_Image"], get["_Colors"]
_img_secs = layer_sections(_img)
SEC_MODE = pick(_img_secs, "image-convert-rgb")            # Mode, Codage, Gestion des couleurs
TRANSFORMER = reindent(sub_block(_img, ">_Transform<"), 8)
GUIDES = reindent(sub_block(_img, ">_Guides<"), 8)
METADONNEES = reindent(sub_block(_img, ">Meta_data<"), 8)

REGLAGES = reindent(
    ["<submenu>", '  <attribute name="label" translatable="no">_Réglages</attribute>'] +
    ["  " + l for l in
     ["<section>"] + acts(["filters-brightness-contrast", "filters-levels", "filters-curves",
                           "filters-exposure"], 2) + ["</section>"] +
     ["<section>"] + acts(["filters-hue-saturation", "filters-hue-chroma", "filters-saturation",
                           "filters-color-balance", "filters-color-temperature",
                           "filters-colorize", "photogimp-split-toning",
                           "filters-channel-mixer", "filters-mono-mixer"], 2) + ["</section>"] +
     ["<section>", '  <attribute name="section-name" translatable="no">Invert</attribute>'] +
     acts(["filters-invert-perceptual", "filters-invert-linear", "filters-invert-value"], 2) +
     ["</section>"] +
     # « Modify » : Ôter les pixels chauds (plug-in) s'y ajoute ;
     # Couleur vers alpha reste dans Calque > Transparence
     ["<section>", '  <attribute name="section-name" translatable="no">Modify</attribute>'] +
     acts(["filters-posterize", "filters-threshold", "filters-dither", "filters-rgb-clip"], 2) +
     ["</section>"] +
     ["<section>"] + acts(["filters-shadows-highlights", "filters-desaturate"], 2) +
     ["</section>"] +
     ["<section>"] +
     gimp_submenu(label_line(_col, ">_Auto<"),
                  [["drawable-equalize", "drawable-levels-stretch", "filters-stretch-contrast",
                    "filters-stretch-contrast-hsv", "filters-color-enhance"]], 2) +
     gimp_submenu(label_line(_col, ">C_omponents<"), [["filters-component-extract"]], 2) +
     gimp_submenu(label_line(_col, ">D_esaturate<"), [["filters-c2g", "filters-sepia"]], 2) +
     gimp_submenu(label_line(_col, ">_Map<"),
                  [["[Colormap]"], ["filters-alien-map", "filters-color-exchange",
                                    "filters-color-rotate"]], 2) +
     gimp_submenu(label_line(_col, ">_Tone Mapping<"),
                  [["filters-fattal-2002", "filters-mantiuk-2006", "filters-reinhard-2005",
                    "filters-stress"]], 2) +
     gimp_submenu(label_line(_col, ">I_nfo<"), [["dialogs-histogram"]], 2) +
     ["</section>"]] +
    ["</submenu>"], 8)

image = _img[:2] + SEC_MODE + [
    "      <section>"] + REGLAGES + [
    "      </section>",
    "      <section>",
    '        <attribute name="section-name" translatable="no">Scale</attribute>'] + \
    acts(["image-scale", "image-resize", "image-print-size", "image-resize-to-layers",
          "image-resize-to-selection"], 8) + TRANSFORMER + [
    "      </section>",
    "      <section>",
    '        <attribute name="section-name" translatable="no">Crop</attribute>'] + \
    acts(["image-crop-to-selection", "image-crop-to-content", "chopgimp-perspective-crop",
          "chopgimp-straighten"], 8) + [
    "      </section>",
    "      <section>"] + \
    acts(["chopgimp-liquid-rescale", "chopgimp-ia-remove-background", "chopgimp-ia-upscale"], 8) + [
    "      </section>",
    "      <section>",
    '        <attribute name="section-name" translatable="no">New</attribute>'] + \
    acts(["image-duplicate"], 8) + \
    submenu("I_nstantané", [["chopgimp-snapshot-new", "chopgimp-snapshot-revert"]], 8) + [
    "      </section>",
    "      <section>",
    '        <attribute name="section-name" translatable="no">Properties</attribute>'] + \
    acts(["image-properties"], 8) + METADONNEES + [
    "      </section>"] + _img[-1:]

# Affichage : Guides (sous-menu de GIMP, scripts redirigés depuis
# <Image>/Image/Guides) et Configurer la grille, après « Afficher… »
GUIDES_SECTION = ["      <section>"] + GUIDES + acts(["image-configure-grid"], 8) + ["      </section>"]

# Affichage > Apparence (ChopGimp) : variantes, accent, densité, police, taille
def radio_sub(label, prefix, keys):
    return ["      <submenu>",
            '        <attribute name="label" translatable="no">%s</attribute>' % label,
            "        <section>"] + \
           ['          <item><attribute name="action">app.windows-%s-%s</attribute></item>' % (prefix, k)
            for k in keys] + \
           ["        </section>", "      </submenu>"]


apparence = ["    <submenu>",
             '      <attribute name="label" translatable="no">_Apparence</attribute>',
             "      <section>"] + \
    ['        <item><attribute name="action">app.windows-appearance-%s</attribute></item>' % k
     for k in ["sombre", "gris", "gris-clair", "clair", "contraste", "affinity", "krita"]] + \
    ["      </section>", "      <section>"] + \
    ["  " + l for l in radio_sub("_Couleur d'accent", "accent",
                                 ["variante", "bleu", "cyan", "violet", "vert", "orange",
                                  "rouge", "rose", "jaune"])] + \
    ["  " + l for l in radio_sub("_Densité", "density", ["compact", "normal", "comfortable"])] + \
    ["  " + l for l in radio_sub("_Police de l'interface", "ui-font", ["inter", "source", "system"])] + \
    ["  " + l for l in radio_sub("_Taille de l'interface", "ui-size", ["90", "100", "115", "130"])] + \
    ["      </section>", "    </submenu>"]
# 4.3.0 : les mêmes, à plat dans Fenêtres > Interface
APP_THEMES = acts(["windows-appearance-%s" % k
                   for k in ["sombre", "gris", "gris-clair", "clair", "contraste", "affinity",
                             "krita"]], 10)
APP_SUBS = ["    " + l for l in
            radio_sub("_Couleur d'accent", "accent",
                      ["variante", "bleu", "cyan", "violet", "vert", "orange", "rouge", "rose",
                       "jaune"]) +
            radio_sub("_Densité", "density", ["compact", "normal", "comfortable"]) +
            radio_sub("_Police de l'interface", "ui-font", ["inter", "source", "system"]) +
            radio_sub("_Taille de l'interface", "ui-size", ["90", "100", "115", "130"])]


def insert_after_section_of(block, marker, extra):
    """Insère « extra » après la section de 1er niveau contenant « marker »."""
    n = [i for i, l in enumerate(block) if marker in l]
    if len(n) != 1:
        sys.exit("Menu de GIMP inattendu : « %s » introuvable" % marker)
    end = next(i for i in range(n[0], len(block)) if block[i] == "      </section>")
    return block[:end + 1] + extra + block[end + 1:]


# 3.31.0 (lot 4a) : Grille de perspective (Illustrator : Affichage > Grille
# de perspective) et plans de travail, après les guides et la grille
PERSPECTIVE_SECTION = (["      <section>"] +
                       acts(["view-show-artboards"], 8) +
                       submenu("Grille de _perspective",
                               [["view-perspective-grid-show", "view-perspective-grid-snap",
                                 "view-perspective-grid-lock"],
                                ["view-perspective-grid-1", "view-perspective-grid-2",
                                 "view-perspective-grid-3"],
                                ["view-perspective-grid-reset"],
                                ["view-perspective-attach", "view-perspective-release"]], 8) +
                       ["      </section>"])

# 4.3.0 : Affichage réorganisé : zoom (les niveaux fixes rares retirés :
# raccourcis 1 à 5 et Zoom > Autre), « Afficher ▸ » et « Magnétisme ▸ »
# en sous-menus ; l'apparence de l'interface et la couleur de fond du
# canevas passent dans Fenêtres > Interface. Les sous-menus de GIMP
# (Zoom, Miroir et rotation, Gestion des couleurs…) gardent leur libellé.
_V = get["_View"]
ZOOMS_RETIRES = ["view-zoom-16-1", "view-zoom-8-1", "view-zoom-4-1",
                 "view-zoom-1-4", "view-zoom-1-8", "view-zoom-1-16"]
ZOOM = reindent(drop(sub_block(_V, ">_Zoom<"), ZOOMS_RETIRES), 8)
FLIP = reindent(sub_block(_V, ">_Flip &amp; Rotate<"), 8)
ECRAN = reindent(sub_block(_V, ">Move to Screen<"), 8)
GC_VUE = reindent(sub_block(_V, ">_Color Management<"), 8)
FOND = reindent(sub_block(_V, ">_Padding Color<"), 6)

affichage = _V[:2] + \
    sec_(acts(["view-new", "view-show-all", "view-dot-for-dot"], 8) + ZOOM + FLIP +
         acts(["view-scroll-center"], 8)) + \
    sec_(acts(["view-shrink-wrap", "view-fullscreen"], 8) + ECRAN) + \
    sec_(acts(["view-outline"], 8)) + \
    sec_(acts(["view-navigation-window", "view-display-filters"], 8) + GC_VUE) + \
    sec_(submenu("A_fficher", [["view-show-selection", "view-show-layer-boundary",
                                "view-show-canvas-boundary", "view-show-guides",
                                "view-show-grid", "view-show-sample-points"],
                               ["view-show-menubar", "view-show-rulers",
                                "view-show-scrollbars", "view-show-statusbar"]], 8) +
         submenu("_Magnétisme", [["view-snap-enabled"], ["view-snap-to-guides", "view-snap-to-grid",
                                  "view-snap-to-canvas", "view-snap-to-path",
                                  "view-snap-to-bbox", "view-snap-to-equidistance",
                                  "view-snap-to-pixels"]], 8)) + \
    GUIDES_SECTION + PERSPECTIVE_SECTION + \
    sec_(acts(["view-popup-palette", "view-timelapse"], 8)) + _V[-1:]

# ── 3.32.0 (lot 5) : Fichier, Édition, Sélection, Fenêtres, Aide façon
# Photoshop ; une seule place par commande (dédoublonnage plus bas) ───────
# Les sections nommées et les sous-menus de GIMP sont gardés (les plug-ins
# s'y accrochent : « <Image>/File/[Send] », « Open _Recent »…) ; un
# garde-fou le vérifie. Les commandes des plug-ins ChopGimp sont placées
# par leur nom (app.<procédure>) : ces plug-ins ne déclarent plus de
# chemin dans la barre de menus.
def item_mac(action, indent):
    """Élément masqué dans la barre de menus de macOS (comme GIMP)."""
    return [" " * indent + '<item><attribute name="hidden-when">macos-menubar</attribute>'
            '<attribute name="action">app.%s</attribute></item>' % action]


_F = get["_File"]
CREER = drop(sub_block(_F, ">Crea_te<"), ["edit-paste-as-new-image"])   # captures (plug-ins)
RECENTS = drop(sub_block(_F, ">Open _Recent<"), ["dialogs-document-history"])
DEBUG = sub_block(_F, ">_Debug<")

# Fichier (Photoshop) : Nouveau, Créer, Ouvrir, Importer (en calques, liés),
# Ouvrir récent ; Fermer ; Enregistrer ; Exporter ▸ ; Générer ▸,
# Automatisation ▸ ; Envoyer (impression), Informations ; Quitter
fichier = _F[:2] + \
    sec_(acts(["image-new"], 8) + CREER +
         acts(["file-open", "file-open-as-layers", "file-open-as-link-layers",
               "file-open-location"], 8) + RECENTS, "Open") + \
    sec_(acts(["view-close", "file-close-all"], 8), "Close") + \
    sec_(acts(["file-save", "file-save-as", "file-save-a-copy", "file-revert"], 8), "Save") + \
    sec_(submenu("E_xporter", [["file-export", "file-overwrite", "file-export-as"],
                               ["file-export-artboards"],
                               ["chopgimp-export-web", "photogimp-multi-page-pdf",
                                "chopgimp-timelapse-export"]], 8) +
         acts(["file-create-template"], 8), "Export") + \
    sec_(submenu("_Générer", [["chopgimp-generate-assets", "chopgimp-generator-toggle"],
                              ["python-fu-icon-generator"]], 8) +
         submenu("_Automatisation", [["chopgimp-batch"]], 8) +
         acts(["chopgimp-pdf-flatten"], 8)) + \
    sec_([], "Send") + \
    sec_(acts(["file-copy-location", "file-show-in-file-manager"], 8), "Info") + \
    sec_(item_mac("file-quit", 8)) + _F[-1:]

# Édition (Photoshop) : Annuler / Rétablir / pas à pas ; Couper, Copier,
# Copier avec fusion, Coller, Collage spécial ▸, Tampon ▸, Effacer ;
# Rechercher ; Remplir… / Contour… (avec Remplir d'après le contenu) ;
# Actions ▸ ; Barre d'outils, Préférences, Raccourcis…
_E = get["_Edit"]
PREFS = pick(layer_sections(_E), "app.dialogs-preferences<")
edition = _E[:2] + \
    sec_(acts(["edit-undo", "edit-redo"], 8), "Undo") + \
    sec_(acts(["edit-cut", "edit-copy", "edit-copy-visible", "edit-paste",
               "edit-paste-in-place"], 8) +
         sub_block(_E, ">Paste _as<") +
         acts(["edit-clear"], 8), "Paste") + \
    sec_(["        <submenu>",
          '          <attribute name="label" translatable="no">A_vancé</attribute>',
          "          <section>"] +
         acts(["edit-strong-undo", "edit-strong-redo"], 12) +
         ["          </section>", "          <section>"] +
         ["    " + l for l in sub_block(_E, ">_Buffer<")] +
         ["          </section>", "        </submenu>"]) + \
    sec_(acts(["dialogs-action-search"], 8)) + \
    sec_(acts(["edit-fill-fg", "edit-fill-bg", "edit-fill-pattern", "select-fill", "paths-fill",
               "chopgimp-content-aware-fill", "select-stroke", "paths-stroke"], 8), "Stroke") + \
    sec_(submenu("Actions", [["edit-macro-record", "edit-macro-play"]], 8)) + \
    PREFS[:-1] + acts(["windows-edit-toolbar", "chopgimp-ia-models"], 8) + PREFS[-1:] + \
    _E[-1:]

# Sélection (Photoshop) : Tout, Désélectionner, Intervertir ; Plage de
# couleurs, Sujet, Sélectionner et masquer, Masques de luminosité ;
# Modifier (Cadre, Lisser, Dilater, Contracter, Contour progressif) ;
# tracés ↔ sélection, Flottante ▸ ; Mode Masque, Mémoriser la sélection
_S = get["_Select"]
selection = _S[:2] + \
    sec_(acts(["select-all", "select-none", "select-invert"], 8)) + \
    sec_(acts(["tools-by-color-select-short", "chopgimp-ia-select-subject",
               "python-fu-select-and-mask", "python-fu-luminosity-masks"], 8)) + \
    sec_(acts(["select-border", "select-sharpen", "select-grow", "select-shrink",
               "select-feather", "select-flood"], 8), "Modify") + \
    sec_(acts(["paths-selection-from-paths", "paths-selection-to-path"], 8) +
         sub_block(_S, ">_Float<")) + \
    sec_(acts(["quick-mask-toggle", "select-save"], 8)) + \
    sec_(acts(["layers-anim-animate-selection"], 8)) + _S[-1:]   # 4.6.2

# Affichage : croquis et guides de perspective (plug-in chopgimp_atelier)
# avec les guides
affichage = insert_after_section_of(affichage, "app.image-configure-grid<",
                                    sec_(acts(["chopgimp-perspective-guides",
                                               "chopgimp-sketch-toggle"], 8)))

# Fenêtres (4.3.0)
_W = get["_Windows"]
RECENTS_DOCKS = sub_block(_W, ">_Recently Closed Docks<")
ANCRABLES = sub_block(_W, ">_Dockable Dialogs<")
ONGLETS = reindent(sub_block(_W, ">_Tabs Position<"), 8)
espace = ["      <section>",
          "      <submenu>",
          '        <attribute name="label" translatable="no">_Espace de travail</attribute>',
          "        <section>"] + \
    ['          <item><attribute name="action">app.windows-workspace-%s</attribute></item>' % w
     for w in ["essentiel", "photographie", "peinture", "typographie", "illustration"] +
              (["animation"] if MONTRER_ANIMATION else []) + (["bd"] if MONTRER_BD else [])] + \
    ["        </section>", "        <section>",
     '          <item><attribute name="action">app.windows-workspace-personnel</attribute></item>',
     '          <item><attribute name="action">app.windows-workspace-save</attribute></item>',
     "        </section>",
     "      </submenu>",
     '      <item><attribute name="action">app.windows-canvas-mode</attribute></item>',
     "      </section>"]
panneaux = ["      <section>"]
for _lab, _secs_ in PANNEAUX:
    panneaux += submenu(_lab, _secs_, 6)
panneaux += ["  " + l for l in ANCRABLES] + RECENTS_DOCKS[:0] + \
    acts(["dialogs-toolbox"], 6) + ["      </section>"]
interface = ["      <section>",
             "      <submenu>",
             '        <attribute name="label" translatable="no">I_nterface</attribute>',
             "        <section>"] + \
    APP_THEMES + \
    ["        </section>", "        <section>"] + \
    APP_SUBS + \
    ["  " + l for l in FOND] + \
    ["        </section>", "        <section>"] + \
    acts(["windows-hide-docks", "windows-hide-right-docks", "windows-reset-panels",
          "windows-show-tabs"], 10) + ["  " + l for l in ONGLETS] + \
    acts(["windows-use-single-window-mode"], 10) + \
    ["        </section>", "      </submenu>"] + ["  " + l for l in RECENTS_DOCKS] + \
    ["      </section>"]
fenetre = _W[:2] + espace + panneaux + \
    ['      <section>', '        <attribute name="section-name" translatable="no">Images</attribute>',
     '      </section>',
     '      <section>', '        <attribute name="section-name" translatable="no">Docks</attribute>',
     '      </section>'] + interface + _W[-1:]

# Aide : « Rechercher » est dans Édition (Ctrl+F)
aide = get["_Help"]
# 4.2.15 : Rechercher une mise à jour (plug-in chopgimp_update)
aide = insert_before_close(aide, sec_(acts(["chopgimp-update-check"], 6)))
# 4.3.0 : les outils de développement (ex-Fichier > Debug) dans
# Aide > Dépannage
aide = insert_before_close(aide, sec_(["  " + l for l in DEBUG]))

order = [
    fichier,
    edition,
    image,
    calque,
    objet,
    texte,
    # 4.4.0 : menus Animation et BD masqués à la demande de l'utilisateur
    # (2026-12-01, « on verra une autre fois ») ; 4.6.0 : Animation
    # réaffiché (MONTRER_ANIMATION), BD toujours masqué (MONTRER_BD)
    *([animation_menu] if MONTRER_ANIMATION else []),
    *([bd_menu] if MONTRER_BD else []),
    selection,
    get["Filte_rs"],
    affichage,
    fenetre,
    aide,
]

# ── Une seule place par commande (3.32.0) ─────────────────────────────
# Une action présente plusieurs fois reste dans son menu « maison » :
# les panneaux et les outils dans Fenêtres (Fenêtres > Outils), le reste
# là où Photoshop la range ; ailleurs, sa première place.
HOME = {
    "edit-paste-as-new-image": "_Edit",
    "dialogs-action-search": "_Edit",
    "windows-edit-toolbar": "_Edit",
    "filters-dropshadow": "_Layer",         # style de calque
    "filters-semi-flatten": "_Layer",       # Calque > Transparence
    "layers-text-to-path": "_Texte",
    "layers-text-along-path": "_Texte",
    "layers-image-trace": "_Vecteur",
    "view-perspective-attach": "_View",
    "view-perspective-release": "_View",
    "view-perspective-grid-show": "_View",
}
# 4.6.2 : la ligne de temps et l'espace Animation, en tête du menu Animation
if ANIM_MENU_TOP:
    HOME["dialogs-animation"] = "_Animation"
    HOME["windows-workspace-animation"] = "_Animation"


def menu_of(block):
    m = re.search(r'name="label"[^>]*>([^<]+)<', block[1])
    return m.group(1) if m else ""


def dedupe(blocks):
    pat = re.compile(r'name="action">app\.([^<]+)<')
    seen = {}
    for b in blocks:
        for l in b:
            m = pat.search(l)
            if m:
                seen.setdefault(m.group(1), []).append(menu_of(b))
    home = {}
    for a, menus in seen.items():
        if len(menus) < 2:
            continue
        h = HOME.get(a)
        if h is None and (a.startswith("dialogs-") or a.startswith("tools-")) and "_Windows" in menus:
            h = "_Windows"
        home[a] = h if h in menus else menus[0]
    kept, result = set(), []
    for b in blocks:
        top = menu_of(b)
        nb = []
        for l in b:
            m = pat.search(l)
            st = l.strip()
            if m and m.group(1) in home and st.startswith("<item>") and st.endswith("</item>"):
                a = m.group(1)
                if top != home[a] or a in kept:
                    continue
                kept.add(a)
            nb.append(l)
        result.append(nb)
    return result


order = dedupe(order)

out = list(head)
out[0:0] = []
for b in order:
    out += b + [""]
out += tail
text = "\n".join(out)
text = text.replace("This file is automatically generated. Do not edit!",
                    "ChopGimp : généré par tools/build_menus.py — ne pas éditer.")
xml.dom.minidom.parseString(text.encode("utf-8"))   # validation XML
_act = re.compile(r'name="action">app\.([^<]+)<')
# 4.3.0 : retirés des menus volontairement (boîte à outils, raccourcis,
# Zoom > Autre, recherche de commandes)
RETIRES = set(ZOOMS_RETIRES) | set(a for a in _act.findall("\n".join(get["_Tools"]))
                                     if a != "dialogs-toolbox")
_lost = sorted(set(_act.findall("\n".join(lines))) - set(_act.findall(text)) - RETIRES)
if _lost:
    sys.exit("Actions GIMP perdues par la réorganisation des menus : %s" % ", ".join(_lost))
# 3.32.0 : plus de doublon dans la barre de menus
_all = _act.findall(text)
_dup = sorted(set(a for a in _all if _all.count(a) > 1))
if _dup:
    sys.exit("Actions en double dans la barre de menus : %s" % ", ".join(_dup))
# 3.32.0 : les points d'ancrage des plug-ins (sections nommées, sous-menus
# de GIMP) restent
_anchor = re.compile(r'name="(?:section-name|label)"[^>]*>([^<]+)<')
_src_anchors = set(_anchor.findall("\n".join(lines)))
# (le menu Couleurs est fondu dans Image > Réglages : patch 0139)
_missing = sorted(_src_anchors - set(_anchor.findall(text)) - {"_Colors"} -
                  {"_Tools", "_Selection Tools", "_Paint Tools", "_Transform Tools"})
if _missing:
    sys.exit("Ancrages de menus GIMP perdus : %s" % ", ".join(_missing))
open(os.path.join(out_dir, "image-menu.ui"), "w", encoding="utf-8").write(text)

# ── Clic droit du panneau Calques : ordre du menu contextuel Photoshop ──
# Racine conservée (« Layers Menu ») : les plug-ins s'y accrochent via
# « <Layers>/Layers Menu/… ».
def items(actions, ind=8):
    return "\n".join(" " * ind + '<item><attribute name="action">app.%s</attribute></item>' % a
                     for a in actions)


def sub(label, actions, ind=6, translatable=False):
    t = 'translatable="no"' if not translatable else 'translatable="yes" context="layers-action"'
    return ("%s<submenu>\n%s  <attribute name=\"label\" %s>%s</attribute>\n%s\n%s</submenu>"
            % (" " * ind, " " * ind, t, label, items(actions, ind + 2), " " * ind))


def sec(*parts):
    return "      <section>\n" + "\n".join(parts) + "\n      </section>"


layers_popup = """<?xml version="1.0" encoding="utf-8"?>
<!-- ChopGimp : généré par tools/build_menus.py — ne pas éditer. -->
<interface>
  <menu id="/layers-popup">
    <submenu>
      <attribute name="label" translatable="yes" context="layers-action">Layers Menu</attribute>
      <attribute name="icon">gimp-layers</attribute>
%s
%s
%s
%s
%s
%s
%s
%s
    </submenu>
  </menu>
</interface>
""" % (
    sec(items(["layers-edit-attributes", "layers-edit-text", "layers-edit-vector"])),
    sec(items(["layers-new", "layers-new-vector-layer", "layers-duplicate", "layers-delete",
               "layers-delete-hidden", "layers-new-group",
               "layers-new-from-visible"])),
    sec("\n".join(style_submenu(8)),
        "\n".join(adjustment_submenu(8)),
        sub("Mode de composition", ["layers-composite-mode-auto", "layers-composite-mode-union",
                                    "layers-composite-mode-clip-to-backdrop",
                                    "layers-composite-mode-clip-to-layer",
                                    "layers-composite-mode-intersection"], 8)),
    sec(items(["layers-rasterize", "layers-revert-rasterize", "layers-text-to-path",
               "layers-text-along-path"])),
    sec(sub("Masque de fusion", ["layers-mask-add", "layers-mask-apply", "layers-mask-delete",
                                 "layers-mask-show", "layers-mask-edit", "layers-mask-disable",
                                 "layers-mask-selection-replace"], 8),
        sub("Transparence", ["layers-alpha-add", "layers-alpha-remove",
                             "layers-alpha-selection-replace"], 8),
        sub("Taille", ["layers-resize", "layers-resize-to-image", "layers-scale"], 8)),
    sec(items(["layers-anchor", "layers-merge-down", "layers-merge-selected", "layers-merge-group",
               "layers-merge-layers",
               "layers-flatten-image"])),
    sec(sub("Couleur de l'étiquette", ["layers-color-tag-none", "layers-color-tag-red",
                                        "layers-color-tag-orange", "layers-color-tag-yellow",
                                        "layers-color-tag-green", "layers-color-tag-blue",
                                        "layers-color-tag-violet", "layers-color-tag-gray",
                                        "layers-color-tag-brown"], 8)),
    sec(sub("Espaces de fusion avancés", ["layers-blend-space-auto", "layers-blend-space-rgb-linear",
                                          "layers-blend-space-rgb-non-linear",
                                          "layers-blend-space-rgb-perceptual",
                                          "layers-composite-space-auto",
                                          "layers-composite-space-rgb-linear",
                                          "layers-composite-space-rgb-non-linear",
                                          "layers-composite-space-rgb-perceptual"], 8)),
)
xml.dom.minidom.parseString(layers_popup.encode("utf-8"))
open(os.path.join(out_dir, "layers-menu.ui"), "w", encoding="utf-8").write(layers_popup)

# ── 4.3.0 : clic droit sur l'image selon le contexte ──────────────────
# Quatre petits menus au lieu de toute la barre de menus (choisis par
# app/display/gimpdisplayshell-tool-events.c : objets vectoriels,
# sélection, outil de peinture, sinon général). Maj+clic droit : la barre
# de menus complète. Les outils qui ont leur propre menu (Texte…) le
# gardent.
def ctx_menu(menu_id, sections):
    l = ['  <menu id="%s">' % menu_id]
    for sec in sections:
        l.append("    <section>")
        for part in sec:
            if isinstance(part, tuple):
                l += submenu(part[0], part[1], 6)
            else:
                l += acts([part], 6)
        l.append("    </section>")
    return l + ["  </menu>"]


_vec = dict((lab, secs) for sec in VECTEUR_MENU for lab, secs in sec if lab)
CONTEXT = [
    ("/image-context-vector", [
        ["edit-cut", "edit-copy", "edit-paste"],
        ["layers-vobjects-group", "layers-vobjects-ungroup",
         ("_Disposition", _vec["_Disposition"]),
         ("_Aligner et répartir", _vec["_Aligner et répartir"]),
         ("_Combiner", _vec["_Combiner"]),
         ("_Transformer", _vec["_Transformer"])],
        ["layers-vobjects-style-picker", "layers-vobjects-swap-fill-stroke"],
        ["layers-vobjects-lock", "layers-vobjects-hide", "layers-vobjects-delete"]]),
    ("/image-context-selection", [
        ["layers-anim-animate-selection"],          # 4.6.2 (masqué hors sélection)
        ["select-none", "select-invert", "select-all"],
        ["select-feather", "select-grow", "select-shrink", "select-border"],
        ["edit-cut", "edit-copy", "edit-paste", "edit-clear"],
        ["edit-fill-fg", "edit-fill-bg", "chopgimp-content-aware-fill", "select-stroke"],
        ["image-crop-to-selection", "paths-selection-to-path", "select-save",
         "quick-mask-toggle"]]),
    ("/image-context-paint", [
        ["edit-undo", "edit-redo"],
        ["tools-mix-toggle", "context-colors-default", "context-colors-swap"],
        ["dialogs-brushes", "dialogs-mypaint-brushes", "dialogs-tool-presets"],
        ["layers-new", "layers-merge-down"]]),
    ("/image-context-default", [
        ["edit-undo", "edit-redo"],
        ["edit-cut", "edit-copy", "edit-paste", "edit-paste-in-place"],
        ["select-all", "select-none"],
        ["layers-new", "layers-duplicate", "layers-merge-down", "layers-merge-selected",
         "layers-style-dialog"],
        ["image-scale", "image-resize", "image-crop-to-content"],
        ["view-zoom-fit-in", "view-zoom-1-1", "view-fullscreen"]]),
]
_ctx = ['<?xml version="1.0" encoding="utf-8"?>',
        "<!-- ChopGimp : généré par tools/build_menus.py — ne pas éditer. -->",
        "<interface>"]
for _id, _secs_ in CONTEXT:
    _ctx += ctx_menu(_id, _secs_)
_ctx.append("</interface>")
_ctx_text = "\n".join(_ctx) + "\n"
xml.dom.minidom.parseString(_ctx_text.encode("utf-8"))
open(os.path.join(out_dir, "image-context-menu.ui"), "w", encoding="utf-8").write(_ctx_text)

print("menus Photoshop écrits dans", out_dir)
