#!/usr/bin/env python3
"""
ChopGimp — générateur de config/shortcutsrc (raccourcis Photoshop).

- PS_MAP : correspondance Photoshop (Windows/Linux) → actions GIMP 3.2.
- Chaque action est vérifiée contre data/gimp-3.2.8-default-shortcuts.json
  (actions réelles de GIMP 3.2.8 + raccourcis par défaut).
- Conflits : si une touche Photoshop est déjà prise par défaut par une autre
  action GIMP, cette action perd ce raccourci (ses autres raccourcis restent).
- Aucune touche n'est attribuée deux fois (vérifié, le script échoue sinon).

Usage : python3 tools/build_shortcuts.py  → écrit config/shortcutsrc
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = os.path.join(ROOT, "data", "gimp-3.2.8-default-shortcuts.json")
OUT = os.path.join(ROOT, "config", "shortcutsrc")

P, S, A = "<Primary>", "<Shift>", "<Alt>"

# (section, action, [raccourcis], commentaire)
PS_MAP = [
    # ── Outils (touches simples Photoshop) ─────────────────────────────
    ("Outils", "tools-move",               ["v"],            "Déplacement"),
    ("Outils", "tools-align",              [S + "v"],        "Alignement (groupe Déplacement)"),
    ("Outils", "tools-rect-select",        ["m"],            "Rectangle de sélection"),
    ("Outils", "tools-ellipse-select",     [S + "m"],        "Ellipse de sélection"),
    ("Outils", "tools-free-select",        ["l"],            "Lasso"),
    ("Outils", "tools-iscissors",          [S + "l"],        "Lasso magnétique (ciseaux intelligents)"),
    ("Outils", "tools-fuzzy-select",       ["w"],            "Baguette magique"),
    # 3.27.6 : Maj+W va à l'outil Largeur (Illustrator) ; la sélection de
    # premier plan reste dans le groupe W de la boîte à outils.
    ("Outils", "tools-foreground-select",  [],               "Sélection d'objet / rapide (premier plan)"),
    ("Outils", "tools-width",              [S + "w"],        "Largeur (Illustrator)"),
    # 3.28.1 : Peinture dynamique. K comme Illustrator ; la sélection de
    # peinture dynamique prend Maj+K (Maj+L reste au lasso magnétique).
    ("Outils", "tools-live-paint-bucket",  ["k"],            "Pot de peinture dynamique (Illustrator)"),
    ("Outils", "tools-live-paint-select",  [S + "k"],        "Sélection de peinture dynamique"),
    ("Outils", "tools-by-color-select",    [S + A + "w"],    "Plage de couleurs"),
    # 3.31.0 : Plan de travail (Illustrator Maj+O ; Maj+O était la sélection par
    # couleur de GIMP, qui a déjà Maj+Alt+W)
    ("Outils", "tools-artboard",           [S + "o"],        "Plan de travail (Illustrator)"),
    ("Outils", "tools-crop",               ["c"],            "Recadrage"),
    ("Outils", "tools-perspective",        [S + "c"],        "Perspective (transformation)"),
    ("Outils", "tools-color-picker",       ["i"],            "Pipette"),
    ("Outils", "tools-measure",            [S + "i"],        "Règle"),
    ("Outils", "tools-spot-heal",          ["j"],            "Correcteur localisé"),
    ("Outils", "tools-heal",               [S + "j"],        "Correcteur"),
    ("Outils", "tools-paintbrush",         ["b"],            "Pinceau"),
    ("Outils", "tools-pencil",             [S + "b"],        "Crayon"),
    ("Outils", "tools-airbrush",           [S + A + "b"],    "Aérographe"),
    ("Outils", "tools-mypaint-brush",      [P + A + "b"],    "Pinceau MyPaint"),
    ("Outils", "tools-clone",              ["s"],            "Tampon de duplication"),
    ("Outils", "tools-perspective-clone",  [S + "s"],        "Tampon de motif / perspective"),
    ("Outils", "tools-eraser",             ["e"],            "Gomme"),
    ("Outils", "tools-gradient",           ["g"],            "Dégradé"),
    ("Outils", "tools-bucket-fill",        [S + "g"],        "Pot de peinture"),
    ("Outils", "tools-convolve",           [S + "r"],        "Goutte d'eau / Netteté"),
    ("Outils", "tools-hand",               ["h"],            "Main"),
    ("Outils", "tools-rotate-view",        ["r"],            "Rotation de la vue"),
    ("Outils", "tools-smudge",             [S + A + "r"],    "Doigt"),
    ("Outils", "tools-dodge-burn",         ["o"],            "Densité − / +"),
    ("Outils", "tools-path",               ["p"],            "Plume"),
    # 3.29.0 : Courbure (Maj+~ dans Illustrator, absent des claviers
    # AZERTY : Maj+P, libre) et Crayon vectoriel (N comme Illustrator ;
    # le crayon de GIMP garde Maj+B)
    ("Outils", "tools-curvature",          [S + "p"],        "Courbure (Illustrator)"),
    # 3.29.1 : outil Filet (U dans Illustrator, pris par l'outil Forme : Maj+U) ;
    # l'outil Transition (W dans Illustrator, pris) reste sans raccourci
    ("Outils", "tools-vmesh",              [S + "u"],        "Filet (Illustrator)"),
    ("Outils", "tools-vpencil",            ["n"],            "Crayon vectoriel (Illustrator)"),
    # 3.30.0 : Pinceau goutte (Maj+B dans Illustrator) : Maj+B est pris par le
    # Crayon de GIMP (outil ci-dessus) : pas de raccourci, outil du groupe N
    ("Outils", "tools-text",               ["t"],            "Texte"),
    ("Outils", "tools-shape",              ["u"],            "Forme (rectangle, ellipse, polygone, étoile, ligne)"),
    ("Outils", "tools-shape-builder",      [S + A + "m"],    "Bâtisseur de formes (Illustrator)"),
    ("Outils", "tools-direct-select",      ["a"],            "Sélection directe (nœuds)"),
    ("Calque", "chopgimp-pathfinder-union",  [P + A + "u"],  "Pathfinder : réunir"),
    ("Texte",  "chopgimp-text-outline",      [P + S + "o"],  "Vectoriser le texte (Illustrator)"),
    ("Calque", "chopgimp-pathfinder-minus",  [P + A + "y"],  "Pathfinder : soustraire"),
    ("Outils", "tools-zoom",               ["z"],            "Zoom"),
    ("Outils", "tools-unified-transform",  [P + "t"],        "Transformation manuelle (Ctrl+T)"),
    ("Outils", "tools-scale",              [P + A + "t"],    "Mise à l'échelle"),
    ("Outils", "tools-rotate",             [S + "t"],        "Rotation"),
    ("Outils", "tools-warp",               [S + P + "x"],    "Fluidité (déformation)"),
    ("Outils", "tools-cage",               [S + A + "t"],    "Déformation de la marionnette (cage)"),

    ("Opacité", "tools-opacity-ps-10", ["1"], "Opacité 10 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-20", ["2"], "Opacité 20 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-30", ["3"], "Opacité 30 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-40", ["4"], "Opacité 40 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-50", ["5"], "Opacité 50 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-60", ["6"], "Opacité 60 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-70", ["7"], "Opacité 70 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-80", ["8"], "Opacité 80 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-90", ["9"], "Opacité 90 % (outil de peinture ou calque)"),
    ("Opacité", "tools-opacity-ps-100", ["0"], "Opacité 100 % (outil de peinture ou calque)"),

    # ── Couleurs, pinceau ──────────────────────────────────────────────
    ("Couleurs", "context-colors-default", ["d"],            "Couleurs par défaut"),
    ("Couleurs", "context-colors-swap",    ["x"],            "Permuter premier plan / arrière-plan"),
    ("Couleurs", "quick-mask-toggle",      ["q"],            "Mode masque"),
    ("Pinceau", "tools-size-decrease",     ["bracketleft"],  "Diminuer la taille ["),
    ("Pinceau", "tools-size-increase",     ["bracketright"], "Augmenter la taille ]"),
    ("Pinceau", "tools-hardness-decrease", [S + "bracketleft"],  "Diminuer la dureté"),
    ("Pinceau", "tools-hardness-increase", [S + "bracketright"], "Augmenter la dureté"),

    # ── Fichier ────────────────────────────────────────────────────────
    ("Fichier", "image-new",               [P + "n"],        "Nouveau"),
    ("Fichier", "file-open",               [P + "o"],        "Ouvrir"),
    ("Fichier", "file-open-as-layers",     [P + S + A + "o"], "Importer (ouvrir en calques)"),
    ("Fichier", "view-close",              [P + "w"],        "Fermer"),
    ("Fichier", "file-close-all",          [P + A + "w"],    "Tout fermer"),
    ("Fichier", "file-save",               [P + "s"],        "Enregistrer"),
    ("Fichier", "file-save-as",            [P + S + "s"],    "Enregistrer sous"),
    ("Fichier", "file-export-as",          [P + S + A + "w"], "Exporter sous"),
    ("Fichier", "file-export",             [P + S + A + "s"], "Exporter (ancien Enregistrer pour le Web)"),
    ("Fichier", "file-quit",               [P + "q"],        "Quitter"),

    # ── Édition ────────────────────────────────────────────────────────
    ("Édition", "edit-undo",               [P + "z"],        "Annuler"),
    ("Édition", "edit-redo",               [P + S + "z"],    "Rétablir"),
    ("Édition", "edit-strong-undo",        [P + A + "z"],    "Annuler (pas à pas)"),
    ("Édition", "edit-cut",                [P + "x"],        "Couper"),
    ("Édition", "edit-copy",               [P + "c"],        "Copier"),
    ("Édition", "edit-copy-visible",       [P + S + "c"],    "Copier avec fusion"),
    ("Édition", "edit-paste",              [P + "v"],        "Coller"),
    ("Édition", "edit-paste-in-place",     [P + S + "v"],    "Coller sur place"),
    ("Édition", "edit-paste-into",         [P + S + A + "v"], "Coller dedans"),
    ("Édition", "edit-paste-as-new-image", [P + A + "v"],    "Coller comme nouvelle image"),
    ("Édition", "edit-clear",              ["Delete"],       "Effacer"),
    ("Édition", "chopgimp-content-aware-fill", [S + "F5"],   "Remplir d'après le contenu"),
    ("Édition", "edit-fill-fg",            [A + "BackSpace"], "Remplir avec la couleur de premier plan"),
    ("Édition", "edit-fill-bg",            [P + "BackSpace"], "Remplir avec la couleur d'arrière-plan"),
    ("Édition", "dialogs-preferences",     [P + "k"],        "Préférences"),
    ("Édition", "dialogs-keyboard-shortcuts", [P + S + A + "k"], "Raccourcis clavier"),

    # ── Image ──────────────────────────────────────────────────────────
    ("Image", "filters-levels",            [P + "l"],        "Niveaux"),
    ("Image", "filters-curves",            [P + "m"],        "Courbes"),
    ("Image", "filters-hue-saturation",    [P + "u"],        "Teinte / Saturation"),
    ("Image", "filters-color-balance",     [P + "b"],        "Balance des couleurs"),
    ("Image", "filters-desaturate",        [P + S + "u"],    "Désaturation"),
    ("Image", "filters-invert-perceptual", [P + "i"],        "Négatif"),
    ("Image", "filters-threshold",         [P + S + A + "t"],    "Seuil"),
    ("Image", "drawable-levels-stretch",   [P + S + "l"],    "Tons auto"),
    ("Image", "filters-brightness-contrast", [P + A + "l"],  "Luminosité / Contraste"),
    ("Image", "image-scale",               [P + A + "i"],    "Taille de l'image"),
    ("Image", "image-resize",              [P + A + "c"],    "Taille de la zone de travail"),
    ("Image", "image-crop-to-selection",   [P + A + "x"],    "Recadrer sur la sélection"),
    ("Image", "image-duplicate",           [P + S + A + "d"], "Dupliquer l'image"),

    # ── Calque ─────────────────────────────────────────────────────────
    ("Calque", "layers-new",               [P + S + "n"],    "Nouveau calque"),
    ("Calque", "layers-duplicate",         [P + "j"],        "Dupliquer le calque (Calque par copie)"),
    ("Calque", "layers-new-group",         [P + "g"],        "Grouper les calques"),
    ("Calque", "layers-merge-down",        [P + "e"],        "Fusionner avec le calque inférieur"),
    ("Calque", "image-merge-layers",       [P + S + "e"],    "Fusionner les calques visibles"),
    ("Calque", "photogimp-stamp-visible",  [P + S + A + "e"], "Fusionner sur un nouveau calque (tampon visible)"),
    ("Calque", "photogimp-clipping-toggle", [P + A + "g"],   "Créer / annuler le masque d'écrêtage"),
    ("Calque", "layers-new-last-values",   [P + S + A + "n"], "Nouveau calque sans boîte de dialogue"),
    ("Calque", "layers-raise",             [P + "bracketright"], "Premier plan d'un niveau"),
    ("Calque", "layers-lower",             [P + "bracketleft"],  "Arrière-plan d'un niveau"),
    ("Calque", "layers-raise-to-top",      [P + S + "bracketright"], "Premier plan"),
    ("Calque", "layers-lower-to-bottom",   [P + S + "bracketleft"],  "Arrière-plan"),
    ("Calque", "layers-select-previous",   [A + "bracketright"], "Sélectionner le calque du dessus"),
    ("Calque", "layers-select-next",       [A + "bracketleft"],  "Sélectionner le calque du dessous"),
    ("Calque", "layers-mask-add",          [P + A + "m"],    "Ajouter un masque de fusion"),
    ("Calque", "layers-anchor",            [P + A + "h"],    "Ancrer la sélection flottante"),

    # ── Objet (objets des calques vectoriels, ChopGimp 3.27 lot V2) ────
    # Ctrl+G et Ctrl+[ ] / Maj+Ctrl+[ ] restent aux calques (Photoshop) :
    # quand des objets d'un calque vectoriel sont sélectionnés, ces mêmes
    # commandes les groupent et les disposent (vector-objects-commands.c).
    # Suppr supprime les objets sélectionnés (edit-clear). Les autres
    # touches sont celles d'Illustrator, libres dans ChopGimp.
    ("Vecteur", "layers-vobjects-ungroup",      [P + S + "g"],   "Dissocier (Illustrator)"),
    ("Vecteur", "layers-vobjects-lock",         [P + "2"],       "Verrouiller la sélection"),
    ("Vecteur", "layers-vobjects-unlock-all",   [P + A + "2"],   "Tout déverrouiller"),
    ("Vecteur", "layers-vobjects-hide",         [P + "3"],       "Masquer la sélection"),
    ("Vecteur", "layers-vobjects-show-all",     [P + A + "3"],   "Tout afficher"),
    ("Vecteur", "layers-vobjects-clip-make",    [P + "7"],       "Créer un masque d'écrêtage"),
    ("Vecteur", "layers-vobjects-clip-release", [P + A + "7"],   "Libérer le masque d'écrêtage"),
    # 3.29.3 (Illustrator : Ctrl+Alt+Maj+2 / 3 = verrouiller / masquer les autres)
    ("Vecteur", "layers-vobjects-select-next-above", [P + A + "bracketright"], "Objet suivant dessus"),
    ("Vecteur", "layers-vobjects-select-next-below", [P + A + "bracketleft"],  "Objet suivant dessous"),
    ("Vecteur", "layers-vobjects-lock-others",  [P + S + A + "2"], "Verrouiller les autres objets"),
    ("Vecteur", "layers-vobjects-hide-others",  [P + S + A + "3"], "Masquer les autres objets"),
    # 3.28.1 : raccourcis d'Illustrator, avec Maj en plus quand la touche
    # d'Illustrator est déjà prise par Photoshop (Ctrl+Alt+X Recadrer,
    # Ctrl+Alt+M Masque, Ctrl+Alt+C Taille de la zone de travail,
    # Ctrl+Maj+Alt+W Exporter sous)
    ("Vecteur", "layers-vobjects-livepaint-make", [P + S + A + "x"], "Créer une peinture dynamique"),
    ("Vecteur", "layers-vobjects-distort-warp", [P + S + A + "a"], "Distorsion : déformation"),
    ("Vecteur", "layers-vobjects-distort-mesh", [P + S + A + "m"], "Distorsion : d'après une maille"),
    ("Vecteur", "layers-vobjects-distort-top",  [P + S + A + "c"], "Distorsion : d'après l'objet du dessus"),
    # 3.29.0 : Transformer chaque (Alt+Maj+Ctrl+D dans Illustrator, déjà pris
    # par Dupliquer l'image) ; Répéter la transformation passe par Ctrl+D
    # (Désélectionner) quand aucune sélection de pixels n'est active
    ("Vecteur", "layers-vobjects-transform-each", [P + A + "d"], "Transformer chaque"),
    # 3.29.1 : Transition > Créer (Ctrl+Alt+B dans Illustrator, pris par le
    # pinceau MyPaint : avec Maj en plus)
    ("Vecteur", "layers-vobjects-blend-make", [P + S + A + "b"], "Transition : créer"),
    # 4.5.0 (lot 4) : Maj+D = mode de dessin suivant (Illustrator ; GIMP
    # l'avait pour Densité, qui est sur O)
    ("Vecteur", "layers-vobjects-draw-mode-cycle", [S + "d"], "Mode de dessin suivant"),

    # ── Sélection ──────────────────────────────────────────────────────
    ("Sélection", "select-all",            [P + "a"],        "Tout sélectionner"),
    ("Sélection", "select-none",           [P + "d", P + S + "a"], "Désélectionner"),
    ("Sélection", "select-invert",         [P + S + "i"],    "Intervertir"),
    ("Sélection", "select-feather",        [S + "F6"],       "Contour progressif"),
    ("Sélection", "select-cut-float",      [P + S + "j"],    "Calque par coupure (sélection flottante)"),

    # ── Filtre ─────────────────────────────────────────────────────────
    ("Filtre", "filters-repeat",           [P + A + "f"],    "Dernier filtre"),
    ("Filtre", "filters-reshow",           [P + S + A + "f"], "Réafficher le dernier filtre"),

    # ── Affichage ──────────────────────────────────────────────────────
    ("Affichage", "view-zoom-in",          [P + "plus", P + "equal", P + "KP_Add"], "Zoom avant"),
    ("Affichage", "view-zoom-out",         [P + "minus", P + "KP_Subtract"], "Zoom arrière"),
    ("Affichage", "view-zoom-fit-in",      [P + "0", P + "KP_0"], "Taille écran"),
    ("Affichage", "view-zoom-1-1",         [P + "1", P + A + "0"], "100 %"),
    ("Affichage", "view-show-rulers",      [P + "r"],        "Règles"),
    ("Affichage", "view-show-guides",      [P + "semicolon"], "Repères"),
    # 3.31.0 : grille de perspective (Ctrl+Maj+I dans Illustrator, pris par
    # Intervertir la sélection : avec Alt en plus)
    ("Affichage", "view-perspective-grid-show", [P + S + A + "i"], "Grille de perspective"),
    ("Affichage", "view-show-grid",        [P + "apostrophe"], "Grille"),
    # 4.5.0 : Ctrl+Maj+; = interrupteur général (Photoshop : Affichage >
    # Magnétisme) ; « Magnétisme des repères » reste dans le sous-menu
    ("Affichage", "view-snap-enabled",     [P + S + "semicolon"], "Magnétisme"),
    ("Affichage", "view-show-selection",   [P + "h"],        "Extras (afficher la sélection)"),
    ("Affichage", "view-fullscreen",       ["f", "F11"],     "Mode plein écran"),
    ("Affichage", "windows-hide-docks",    ["Tab"],          "Masquer les panneaux"),
    ("Affichage", "windows-hide-right-docks", [S + "Tab"],   "Masquer les panneaux de droite"),
    # 4.2.17 : « Classique | Mélange » (Pinceau ⇄ Pinceau MyPaint), touche ²
    ("Affichage", "tools-mix-toggle",      ["twosuperior"],  "Pinceau classique ⇄ mélange"),
    # 4.2.12 : mode Toile (outils, couleurs et brosses en plein écran)
    ("Affichage", "windows-canvas-mode",   [P + S + "f"],    "Mode Toile"),
    ("Affichage", "view-rotate-reset",     [S + "Escape"],   "Réinitialiser la rotation"),

    # ── Fenêtre ────────────────────────────────────────────────────────
    ("Affichage", "view-color-management-softproof", [P + "y"], "Épreuve écran (couleurs d'impression)"),
    ("Affichage", "view-softproof-gamut-check", [P + S + "y"], "Couleurs non imprimables"),
    # 4.5.0 (lot 3) : Vue tracés (Illustrator : Ctrl+Y = épreuve écran ici,
    # Ctrl+Alt+Y = Pathfinder soustraire) → Ctrl+Alt+Maj+Y
    ("Affichage", "view-outline",          [P + S + A + "y"], "Vue tracés (Illustrator)"),
    ("Fenêtre", "dialogs-action-search",   [P + "f", "slash"], "Rechercher (commandes, filtres, menus)"),
    ("Fenêtre", "dialogs-brushes",         ["F5"],           "Pinceaux"),
    ("Fenêtre", "dialogs-colors",          ["F6"],           "Couleur"),
    ("Fenêtre", "dialogs-layers",          ["F7"],           "Calques"),
    ("Fenêtre", "dialogs-cursor",         ["F8"],           "Infos"),
    ("Fenêtre", "dialogs-transform",      [S + "F8"],       "Transformation (Illustrator)"),
    ("Fenêtre", "dialogs-undo-history",    [A + "F9"],       "Historique"),
    # 4.4.0 : animation (panneau Animation, Calque > Animation)
    ("Animation", "layers-anim-play",       [S + "Return"],   "Lecture / pause"),
    ("Animation", "layers-anim-prev-frame", ["comma"],        "Image précédente"),
    ("Animation", "layers-anim-next-frame", ["period"],       "Image suivante"),
    ("Animation", "layers-anim-prev-key",   [A + "comma"],    "Image clé précédente"),
    ("Animation", "layers-anim-next-key",   [A + "period"],   "Image clé suivante"),
    ("Animation", "layers-anim-new-key",    [A + "n"],        "Nouvelle image"),
    ("Animation", "layers-anim-dup-key",    [S + A + "n"],    "Dupliquer l'image"),
    ("Animation", "layers-anim-onion",      [A + "o"],        "Pelure d'oignon"),
    ("Animation", "layers-anim-flip",       [S + A + "f"],    "Feuilleter"),
]


def norm(k):
    """Normalise un raccourci pour comparaison (modificateurs triés, touche en minuscules)."""
    mods = re.findall(r"<([^>]+)>", k)
    key = re.sub(r"<[^>]+>", "", k)
    mods = sorted({{"control": "primary", "ctrl": "primary"}.get(m.lower(), m.lower()) for m in mods})
    if len(key) == 1:
        key = key.lower()
    return "".join("<%s>" % m for m in mods) + key


def main():
    defaults = json.load(open(DEFAULTS))
    errors = []

    # 1. actions valides
    for _, act, _, _ in PS_MAP:
        if act not in defaults and not act.startswith(("photogimp-", "chopgimp-", "tools-opacity-ps-", "tools-hand", "tools-rotate-view", "tools-shape", "tools-spot-heal", "windows-hide-right-docks", "windows-canvas-mode", "tools-mix-toggle", "tools-shape-builder", "tools-direct-select", "tools-width", "tools-envelope", "tools-live-paint-", "layers-vobjects-", "tools-curvature", "tools-vpencil", "tools-vsmooth", "tools-vscissors", "tools-vknife", "tools-vjoin", "dialogs-transform", "tools-vmesh", "tools-vblend", "tools-vblob", "tools-artboard", "view-perspective-", "view-outline", "view-snap-enabled", "layers-anim-", "dialogs-animation")):
            errors.append("action inconnue de GIMP 3.2.8 : %s" % act)

    # 2. aucune touche attribuée deux fois dans PS_MAP
    owner = {}
    for _, act, keys, _ in PS_MAP:
        for k in keys:
            n = norm(k)
            if n in owner and owner[n] != act:
                errors.append("touche %s attribuée à %s ET %s" % (k, owner[n], act))
            owner[n] = act
    if errors:
        print("\n".join(errors))
        sys.exit(1)

    # 3. conflits avec les raccourcis par défaut des autres actions
    mapped = {act for _, act, _, _ in PS_MAP}
    freed = {}
    for act, keys in defaults.items():
        # Les actions contextuelles (édition de texte, outil chemin) cohabitent
        # avec les raccourcis globaux : on ne les touche pas.
        if act in mapped or not keys or act.startswith(("text-tool-", "tool-path-")):
            continue
        keep = [k for k in keys if norm(k) not in owner]
        if len(keep) != len(keys):
            freed[act] = (keys, keep)

    lines = ["# GIMP shortcutsrc — ChopGimp (raccourcis Photoshop)",
             "# Généré par tools/build_shortcuts.py — ne pas éditer à la main.",
             "# Les actions absentes gardent leur raccourci GIMP par défaut.",
             "", "(file-version 1)", ""]
    section = None
    for sec, act, keys, comment in PS_MAP:
        if sec != section:
            lines += ["", "# ── %s %s" % (sec, "─" * (60 - len(sec)))]
            section = sec
        lines.append('(action "%s"%s)  # %s' % (act, "".join(' "%s"' % k for k in keys), comment))

    lines += ["", "# ── Raccourcis GIMP libérés (touche reprise par un raccourci Photoshop) ──"]
    for act in sorted(freed):
        old, keep = freed[act]
        lines.append('(action "%s"%s)  # était : %s' % (act, "".join(' "%s"' % k for k in keep), " ".join(old)))
    lines += ["", "# end of shortcutsrc", ""]

    # GIMP n'accepte pas les commentaires en fin de ligne : on les place au-dessus.
    final = []
    for l in lines:
        if l.startswith("(action") and "  # " in l:
            code, com = l.split("  # ", 1)
            final += ["# " + com, code]
        else:
            final.append(l)
    open(OUT, "w").write("\n".join(final))
    print("%d raccourcis Photoshop, %d actions GIMP libérées → %s" % (len(PS_MAP), len(freed), OUT))
    for act in sorted(freed):
        print("  libéré :", act, freed[act][0], "→", freed[act][1])


if __name__ == "__main__":
    main()
