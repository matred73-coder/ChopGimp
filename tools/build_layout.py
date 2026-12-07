#!/usr/bin/env python3
"""
ChopGimp — génère config/toolrc (boîte à outils façon Photoshop) et
config/sessionrc (espace de travail « Essentiel »).

Usage : build_layout.py   → écrit config/toolrc et config/sessionrc
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Boîte à outils : ordre et groupes de la barre d'outils Photoshop.
# Un tuple = un groupe (le 1er est l'outil affiché), une chaîne = outil seul.
TOOLBOX = [
    # ── Sélection / composition ──────────────────────────────────────
    ("move", "align", "animation"),                           # V (4.4.0 : Animation)
    ("rect-select", "ellipse-select"),                        # M
    ("magnetic-lasso", "free-select", "iscissors"),           # L (3.28.3 : lasso magnétique)
    ("fuzzy-select", "paint-select", "foreground-select",
     "by-color-select"),                                      # W (3.28.3 : sélection rapide)
    ("crop", "perspective"),                                  # C
    # 4.3.0 : « -outil » = dans le groupe mais masqué (Modifier la barre
    # d'outils le réaffiche) : les outils rares
    ("unified-transform", "scale", "rotate", "shear", "flip", "warp",
     "-transform-3d", "-handle-transform", "-cage", "-offset"),  # Ctrl+T
    ("color-picker", "measure"),                              # I
    # ── Peinture ─────────────────────────────────────────────────────
    ("paintbrush", "pencil", "airbrush", "mypaint-brush", "ink"),  # B
    ("eraser",),                                              # E (sous le pinceau)
    ("gradient", "bucket-fill"),                              # G
    ("convolve", "smudge"),                                   # Goutte d'eau / Doigt
    ("dodge-burn",),                                          # O
    # ── Retouche ─────────────────────────────────────────────────────
    ("spot-heal", "heal"),                                    # J
    ("clone", "perspective-clone"),                           # S
    # ── Vectoriel / texte ────────────────────────────────────────────
    # 3.29.3 : rangé par intention (ordre d'usage), raccourcis inchangés
    # 4.3.0 : 7 cases au lieu de 10, rangées par intention (raccourcis
    # inchangés)
    ("direct-select", "direct-lasso"),                        # A
    ("path", "curvature", "vpencil", "vsmooth", "vblob"),     # P : tracer (Plume et ses variantes)
    ("shape",),                                               # U : formes
    ("shape-builder", "live-paint-bucket", "live-paint-select",
     "vmesh", "vblend"),                                      # construire et colorier
    ("width", "envelope", "vscissors", "vknife", "vjoin"),    # modifier les tracés
    ("artboard", "perspective-grid", "perspective-select"),   # Maj+O : plan de travail et perspective
    ("text",),                                                # T
    # ── Navigation ───────────────────────────────────────────────────
    ("hand", "rotate-view"),                                  # H / R
    ("zoom",),                                                # Z
]
# Outils de réglage : accessibles par Image > Réglages, masqués de la boîte.
HIDDEN = ["brightness-contrast", "threshold", "levels", "curves", "gegl"]

ICON = {"dodge-burn": "gimp-tool-dodge", "convolve": "gimp-tool-blur",
        "gegl": "gimp-gegl", "hand": "chopgimp-tool-hand",
        "rotate-view": "chopgimp-tool-rotate-view", "shape": "chopgimp-tool-shape",
        "spot-heal": "chopgimp-tool-spot-heal",
        "direct-select": "chopgimp-tool-direct-select",
        "direct-lasso": "chopgimp-tool-direct-lasso",
        "shape-builder": "chopgimp-tool-shape-builder",
        "width": "chopgimp-tool-width", "envelope": "chopgimp-tool-envelope",
        "live-paint-bucket": "chopgimp-tool-live-paint-bucket",
        "live-paint-select": "chopgimp-tool-live-paint-select",
        "magnetic-lasso": "chopgimp-tool-magnetic-lasso",
        "curvature": "chopgimp-tool-curvature", "vpencil": "chopgimp-tool-vpencil",
        "vsmooth": "chopgimp-tool-vsmooth", "vscissors": "chopgimp-tool-vscissors",
        "vknife": "chopgimp-tool-vknife", "vjoin": "chopgimp-tool-vjoin",
        "vmesh": "chopgimp-tool-mesh", "vblend": "chopgimp-tool-blend",
        "vblob": "chopgimp-tool-vblob",
        "artboard": "chopgimp-tool-artboard",
        "animation": "chopgimp-tool-animation",
        "perspective-grid": "chopgimp-tool-perspective-grid",
        "perspective-select": "chopgimp-tool-perspective-select"}


def info(tool, visible=True, indent=""):
    if tool.startswith("-"):
        tool, visible = tool[1:], False
    icon = ICON.get(tool, "gimp-tool-" + tool)
    return ('%s(GimpToolInfo "gimp-%s-tool"\n%s    (icon-name "%s")\n%s    (visible %s))'
            % (indent, tool, indent, icon, indent, "yes" if visible else "no"))


def toolrc():
    out = ["# GIMP toolrc — ChopGimp (ordre de la barre d'outils Photoshop)",
           "# Généré par tools/build_layout.py", "", "(file-version 1)", ""]
    for g in TOOLBOX:
        if len(g) == 1:
            out.append(info(g[0]))
            continue
        children = "\n".join(info(t, indent="        ") for t in g)
        out.append('(GimpToolGroup "tool group"\n    (visible yes)\n    (active-tool "gimp-%s-tool")\n'
                   '    (children\n%s))' % (g[0], children))
    for t in HIDDEN:
        out.append(info(t, visible=False))
    out += ["", "# end of toolrc", ""]
    return "\n".join(out)


def dockable(name, tab="automatic", preview=None, extra=None, locked=False):
    s = '            (dockable "%s"\n' % name
    if locked:
        s += "                (locked)\n"
    s += "                (tab-style %s)\n" % tab
    if preview:
        s += "                (preview-size %d)\n" % preview
    aux = ['(show-button-bar "true")'] + (extra or [])
    s += "                (aux-info\n" + "\n".join("                    " + a for a in aux) + "))"
    return s


def book(pos, dockables):
    s = "        (book\n"
    if pos is not None:
        s += "            (position %d)\n" % pos
    s += "            (current-page 0)\n" + "\n".join(dockables) + ")"
    return s


def workspace_books(name):
    """Les trois groupes de panneaux de droite d'un espace de travail
    (comme les espaces de travail de Photoshop)."""
    info = dockable("gimp-cursor-view", extra=['(frame-1-mode "pixel")', '(frame-2-mode "rgb-percent")'])
    layers3 = [dockable("gimp-layer-list", tab="name", preview=32),
               dockable("gimp-channel-list", tab="name", preview=32),
               dockable("gimp-path-list", tab="name", preview=32)]
    if name == "photographie":
        return (book(None, [dockable("gimp-histogram-editor"), dockable("gimp-color-editor"), info]),
                book(250, [dockable("gimp-navigation-view"), dockable("gimp-undo-history"),
                           dockable("gimp-sample-point-editor")]),
                book(330, layers3))
    if name == "peinture":
        return (book(None, [dockable("gimp-color-editor"), dockable("chopgimp-harmonies"),
                            dockable("gimp-palette-editor"), dockable("gimp-pattern-grid")]),
                book(250, [dockable("gimp-brush-grid"), dockable("gimp-mypaint-brush-grid"),
                           dockable("gimp-tool-preset-list"), dockable("gimp-dynamics-list")]),
                book(330, [dockable("gimp-layer-list", tab="name", preview=32),
                           dockable("gimp-navigation-view"), dockable("gimp-symmetry-editor")]))
    if name == "toile":
        # 4.2.12 : mode Toile (Fenêtres > Mode Toile) : la boîte à outils,
        # les couleurs et les brosses, rien d'autre
        return (book(None, [dockable("gimp-color-editor"), dockable("chopgimp-harmonies"),
                            dockable("gimp-palette-editor")]),
                book(470, [dockable("gimp-mypaint-brush-list", preview=24),
                           dockable("gimp-brush-grid")]),
                "")
    if name == "typographie":
        return (book(None, [dockable("chopgimp-character"), dockable("chopgimp-paragraph")]),
                book(250, [dockable("chopgimp-fonts"), dockable("chopgimp-document-texts"),
                           dockable("chopgimp-glyphs"), dockable("chopgimp-text-styles")]),
                book(330, [dockable("gimp-layer-list", tab="name", preview=32),
                           dockable("gimp-path-list", tab="name", preview=32)]))
    if name == "illustration":
        # 4.3.0 : au plus 5 onglets par groupe
        return (book(None, [dockable("gimp-color-editor"), dockable("gimp-palette-editor"),
                            dockable("chopgimp-global-colors"), dockable("gimp-gradient-list")]),
                # 3.27.2 : Aspect et Contour des objets vectoriels en tête
                # 3.29.5 : groupe du milieu plus haut (Aspect n'y est plus tassé)
                book(220, [dockable("chopgimp-appearance"), dockable("chopgimp-stroke"),
                           dockable("chopgimp-symbols"), dockable("chopgimp-brushes"),
                           dockable("chopgimp-artboards")]),
                book(400, [dockable("gimp-layer-list", tab="name", preview=32),
                           dockable("gimp-path-list", tab="name", preview=32),
                           dockable("gimp-undo-history")]))
    if name == "animation":
        # 4.6.0 : la ligne de temps est dans la zone d'ancrage du bas, sur
        # toute la largeur (voir BOTTOM) ; à droite couleurs, brosses, calques
        # 4.6.2 (audit, point 8) : le panneau Calques garde au moins 4 lignes
        # (groupe des couleurs plus bas, vignettes de 24 px) ;
        # CHOPGIMP_NO_ANIM_LAYERS_ROOM=1 au moment de générer : comme en 4.6.1
        room = not os.environ.get("CHOPGIMP_NO_ANIM_LAYERS_ROOM")
        return (book(None, [dockable("gimp-color-editor"), dockable("gimp-palette-editor"),
                            dockable("gimp-brush-grid"), dockable("gimp-mypaint-brush-grid")]),
                book(170 if room else 300,
                     [dockable("gimp-layer-list", tab="name", preview=24 if room else 32),
                      dockable("gimp-undo-history")]),
                "")
    if name == "bd":
        # 4.4.0 : mode BD : planches (plans de travail), encrage, lettrage
        return (book(None, [dockable("gimp-color-editor"), dockable("gimp-palette-editor"),
                            dockable("gimp-brush-grid"), dockable("gimp-tool-preset-list")]),
                book(250, [dockable("chopgimp-artboards"), dockable("chopgimp-text-styles"),
                           dockable("chopgimp-character")]),
                book(330, [dockable("gimp-layer-list", tab="name", preview=32),
                           dockable("gimp-navigation-view"), dockable("gimp-undo-history")]))
    return None


# 4.6.0 : zone d'ancrage du bas (pleine largeur) : panneaux et hauteur
BOTTOM = {"animation": ([dockable("chopgimp-animation")],
                        260 if not os.environ.get("CHOPGIMP_NO_ANIM_LAYERS_ROOM") else 300)}


def bottom_dock(workspace):
    if workspace not in BOTTOM:
        return "", ""
    dockables, height = BOTTOM[workspace]
    return ('\n        (bottom-docks-height "%d")' % height,
            "\n    (gimp-dock\n        (side bottom)\n%s)" % book(None, dockables))


WORKSPACES = ["essentiel", "photographie", "peinture", "typographie", "illustration",
              "animation", "bd",
              "toile"]   # 4.2.12 : toile = mode Toile, hors du menu des espaces de travail


def sessionrc(workspace="essentiel"):
    # 4.3.0 : Essentiel allégé (Photoshop « Essentiels ») : 5 / 4 / 3 onglets ;
    # les panneaux de texte sont dans Typographie, Contour dans Illustration
    color = book(None, [dockable("gimp-color-editor"), dockable("chopgimp-harmonies"),
                        dockable("gimp-palette-editor"), dockable("gimp-gradient-list"),
                        dockable("gimp-pattern-grid")])
    # v3 : les options d'outil sont dans la barre d'options horizontale ;
    # le panneau complet reste accessible (bouton à droite de la barre).
    # 3.29.5 : groupe du milieu plus haut (le panneau Aspect y était tassé)
    props = book(220, [dockable("gimp-undo-history"),
                       dockable("chopgimp-appearance"),
                       dockable("gimp-brush-grid"),
                       dockable("gimp-cursor-view", extra=['(frame-1-mode "pixel")', '(frame-2-mode "rgb-percent")'])])
    layers = book(400, [dockable("gimp-layer-list", tab="name", preview=32),
                        dockable("gimp-channel-list", tab="name", preview=32),
                        dockable("gimp-path-list", tab="name", preview=32)])
    if workspace != "essentiel":
        color, props, layers = workspace_books(workspace)
    return """# GIMP sessionrc — ChopGimp (espace de travail « %s »)
# Généré par tools/build_layout.py. L'installeur conserve la position/taille
# de votre fenêtre principale ; GIMP réécrit ce fichier à chaque fermeture.

(session-info "toplevel"
    (factory-entry "gimp-single-image-window")
    @GEOMETRY@
    (open-on-exit)
    (aux-info
        (left-docks-width "46")
        (right-docks-width "%s")%s
        (maximized "yes"))
    (gimp-toolbox
        (side left))
    (gimp-dock
        (side right)
%s
%s
%s)%s)

(hide-docks no)
(single-window-mode yes)
(show-tabs yes)
(tabs-position 0)
(last-tip-shown 0)

# end of sessionrc
""" % ({"bd": "BD"}.get(workspace, workspace.capitalize()),
       "330", bottom_dock(workspace)[0], color, props, layers, bottom_dock(workspace)[1])


if __name__ == "__main__":
    open(os.path.join(ROOT, "config", "toolrc"), "w").write(toolrc())
    sess = sessionrc()
    open(os.path.join(ROOT, "config", "sessionrc"), "w").write(sess)
    # espaces de travail d'usine (Fenêtres > Espace de travail)
    os.makedirs(os.path.join(ROOT, "config", "workspaces"), exist_ok=True)
    for w in WORKSPACES:
        open(os.path.join(ROOT, "config", "workspaces", w + ".sessionrc"), "w").write(sessionrc(w))
    print("config/toolrc, config/sessionrc et %d espaces de travail générés" % len(WORKSPACES))
