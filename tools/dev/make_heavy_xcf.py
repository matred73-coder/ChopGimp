# ChopGimp — fichier de mesure lourd et reproductible (Lot 11 du plan 4.6).
#
# 4000×3000, 30 calques (fond, 2 textures pleine taille, 27 formes), dont
# 10 avec effets de calque (ombre portée, lueur externe, biseau) et 4 avec
# filtres non destructifs (flou gaussien, bruit) ; quelques modes de fusion
# non associatifs (Produit, Écran, Incrustation). Tirage pseudo-aléatoire
# à graine fixe : le fichier est identique à chaque exécution.
#
# Lancer dans gimp-console (python-fu-eval), par exemple :
#   HEAVY_OUT=$D/prof/heavy.xcf gimp-console-3.2 -i --batch-interpreter=python-fu-eval \
#     -b "exec(open('tools/dev/make_heavy_xcf.py').read())"
import os, random
import gi
gi.require_version('Gimp', '3.0'); gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gio, Gegl

OUT = os.environ.get("HEAVY_OUT",
                     os.path.expanduser("~/.cache/chopgimp-dev/prof/heavy.xcf"))
W, H = 4000, 3000
rnd = random.Random(4600)
im = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)

def color(r, g, b):
    c = Gegl.Color.new("black"); c.set_rgba(r, g, b, 1.0); return c

def new_layer(name, w, h, x=0, y=0, mode=Gimp.LayerMode.NORMAL, alpha=True):
    t = Gimp.ImageType.RGBA_IMAGE if alpha else Gimp.ImageType.RGB_IMAGE
    l = Gimp.Layer.new(im, name, w, h, t, 100, mode)
    im.insert_layer(l, None, 0); l.set_offsets(x, y)
    return l

def add_filter(l, op, name, **props):
    f = Gimp.DrawableFilter.new(l, op, name)
    cfg = f.get_config()
    for k, v in props.items():
        try: cfg.set_property(k, v)
        except Exception: pass
    f.update(); l.append_filter(f)

bg = new_layer("Fond", W, H, alpha=False)
Gimp.context_set_gradient_fg_bg_rgb()
Gimp.context_set_foreground(color(0.15, 0.25, 0.45)); Gimp.context_set_background(color(0.9, 0.8, 0.6))
bg.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0, False, 0, 0, W, H)

# deux textures pleine taille (plasma), l'une en Incrustation
for i, mode in enumerate((Gimp.LayerMode.NORMAL, Gimp.LayerMode.OVERLAY)):
    t = new_layer("Texture %d" % (i + 1), W, H, mode=mode)
    t.fill(Gimp.FillType.WHITE)
    add_filter(t, "gegl:plasma", "Plasma", seed=7 + i, turbulence=2.0)
    t.merge_filters()
    t.set_opacity(35.0)

modes = [Gimp.LayerMode.NORMAL] * 5 + [Gimp.LayerMode.MULTIPLY, Gimp.LayerMode.SCREEN, Gimp.LayerMode.OVERLAY]
fx_layers = set(range(2, 27, 5)) | set(range(4, 27, 5))   # 10 calques à effets
nde_layers = {6, 11, 17, 23}                               # 4 calques à filtres
for i in range(27):
    w, h = rnd.randint(700, 1600), rnd.randint(500, 1200)
    x, y = rnd.randint(0, W - w), rnd.randint(0, H - h)
    if i == 24:   # calque actif du banc : grand et centré (gestes de bench-all.sh)
        w, h, x, y = 2600, 2000, 700, 500
    mode = Gimp.LayerMode.NORMAL if i in fx_layers else rnd.choice(modes)
    l = new_layer("Forme %02d" % (i + 1), w, h, x, y, mode)
    l.fill(Gimp.FillType.TRANSPARENT)
    m = 60
    if i % 2: im.select_ellipse(Gimp.ChannelOps.REPLACE, x + m, y + m, w - 2 * m, h - 2 * m)
    else: im.select_round_rectangle(Gimp.ChannelOps.REPLACE, x + m, y + m, w - 2 * m, h - 2 * m, 80, 80)
    Gimp.context_set_foreground(color(rnd.random(), rnd.random(), rnd.random()))
    l.edit_fill(Gimp.FillType.FOREGROUND)
    Gimp.Selection.none(im)
    if i in fx_layers:
        k = len([j for j in fx_layers if j < i]) % 3
        if k == 0:
            add_filter(l, "gegl:dropshadow", "Ombre portée", x=25.0, y=25.0, radius=18.0, opacity=0.8)
        elif k == 1:
            add_filter(l, "gegl:dropshadow", "Lueur externe", x=0.0, y=0.0, radius=30.0, grow_radius=8,
                       color=color(1.0, 0.9, 0.3), opacity=1.0)
        else:
            add_filter(l, "gegl:bevel", "Biseau", radius1=12.0, depth=40)
            add_filter(l, "gegl:dropshadow", "Ombre portée", x=15.0, y=15.0, radius=10.0)
    if i in nde_layers:
        if i % 2: add_filter(l, "gegl:gaussian-blur", "Flou gaussien", std_dev_x=6.0, std_dev_y=6.0)
        else: add_filter(l, "gegl:noise-rgb", "Bruit RVB", seed=i)

# calque actif : « Forme 25 », avec effets, 3e du panneau Calques
im.set_selected_layers([im.get_layers()[2]])
Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(OUT), None)
with open(OUT + ".log", "w") as fh:
    fh.write("OK %d calques, %d avec effets\n" % (len(im.get_layers()),
             sum(1 for l in im.get_layers() if l.get_filters())))
Gimp.get_pdb().lookup_procedure("gimp-quit").run(Gimp.get_pdb().lookup_procedure("gimp-quit").create_config())
