"""
ChopGimp — test de fonctionnement exécuté DANS le paquet Flatpak :
  flatpak run --command=gimp-console-3.2 <app-id> -i --batch-interpreter=python-fu-eval \
      -b 'exec(open("tools/smoke_test.py").read())'
Résultats : <SMOKE_OUT> (une ligne « OK|ÉCHEC  test  détail » par test).
"""
import functools
import json
import math
import os
import sys
import re
import traceback
import time
import zlib

from gi.repository import Gimp, Gegl, Gio, GLib

OUT = os.environ.get("SMOKE_OUT", "/tmp/chopgimp-smoke.txt")
TMP = os.environ.get("SMOKE_TMP", "/tmp/chopgimp-smoke")
os.makedirs(TMP, exist_ok=True)
pdb = Gimp.get_pdb()
results = []


def report(ok, name, detail=""):
    results.append("%s  %s  %s" % ("OK    " if ok else "ÉCHEC ", name, detail))
    # 4.0.0 : repère dans le journal (relie un avertissement à son test)
    sys.stderr.write("[smoke] %s %s\n" % ("OK" if ok else "ÉCHEC", name))
    sys.stderr.flush()


def run(proc, **kw):
    p = pdb.lookup_procedure(proc)
    cfg = p.create_config()
    for k, v in kw.items():
        if k == "drawables":
            cfg.set_core_object_array(k, v)
        else:
            cfg.set_property(k, v)
    res = p.run(cfg)
    return res


def color(r, g, b):
    c = Gegl.Color.new("black")
    c.set_rgba(r, g, b, 1.0)
    return c


def test_image():
    img = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
    bg = Gimp.Layer.new(img, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
    img.insert_layer(bg, None, 0)
    Gimp.context_set_foreground(color(0.2, 0.4, 0.8))
    bg.edit_fill(Gimp.FillType.FOREGROUND)
    grp = Gimp.GroupLayer.new(img, "Groupe")
    img.insert_layer(grp, None, 0)
    a = Gimp.Layer.new(img, "Rouge", 400, 300, Gimp.ImageType.RGBA_IMAGE, 80, Gimp.LayerMode.MULTIPLY)
    img.insert_layer(a, grp, 0)
    a.fill(Gimp.FillType.TRANSPARENT)
    img.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 200, 150)
    Gimp.context_set_foreground(color(0.9, 0.1, 0.1))
    a.edit_fill(Gimp.FillType.FOREGROUND)
    Gimp.Selection.none(img)
    mask = a.create_mask(Gimp.AddMaskType.WHITE)
    a.add_mask(mask)
    return img


def count_layers(items):
    n = 0
    for it in items:
        n += 1
        if it.is_group():
            n += count_layers(it.get_children())
    return n


# 4.1.0 : aides communes des tests vectoriels (autrefois recopiées dans
# chaque section)
def vxml(layer):
    """XML des objets d'un calque vectoriel ("" en cas d'échec)."""
    r = run("chopgimp-vobjects-get-xml", layer=layer)
    return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else ""


def vcmd(image, c):
    """Commande d'objets vectoriels ; vrai si elle a réussi et agi."""
    r = run("chopgimp-vobjects-command", image=image, command=c)
    return bool(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1))


def layer_bytes(layer):
    """Décalage, taille et pixels R'G'B'A u8 d'un calque (comparaison exacte)."""
    b = layer.get_buffer()
    e = b.get_extent()
    return (layer.get_offsets()[1:], e.width, e.height,
            bytes(b.get(e, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE)))


def rgba_at(l, x, y):
    """Pixel (0-255) d'un calque en coordonnées de l'image."""
    x0, y0 = l.get_offsets()[1:]
    return tuple(round(c * 255) for c in l.get_pixel(x - x0, y - y0).get_rgba_with_space(None))


def alpha_at(layer, x, y):
    """Alpha (0-255) d'un calque en coordonnées de l'image, 0 hors du calque."""
    ox, oy = layer.get_offsets()[1:]
    if x < ox or y < oy or x >= ox + layer.get_width() or y >= oy + layer.get_height():
        return 0
    b = layer.get_buffer()
    return bytes(b.get(Gegl.Rectangle.new(x - ox, y - oy, 1, 1), 1.0,
                       "R'G'B'A u8", Gegl.AbyssPolicy.NONE))[3]


def square(x, y, s):
    return ([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], True)


def scene(w, h, shapes, fill=True, stroke=True, sw=2):
    """Image avec un calque vectoriel fait de @shapes, séparé en objets."""
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    pa = Gimp.Path.new(im, "Formes")
    im.insert_path(pa, None, 0)
    for pts, closed in shapes:
        st = pa.bezier_stroke_new_moveto(*pts[0])
        for x, y in pts[1:]:
            pa.bezier_stroke_lineto(st, x, y)
        if closed:
            pa.stroke_close(st)
    vl = Gimp.VectorLayer.new(im, pa)
    im.insert_layer(vl, None, 0)
    vl.set_enable_fill(fill); vl.set_enable_stroke(stroke); vl.set_stroke_width(sw)
    vl.refresh()
    im.set_selected_layers([vl])
    c = functools.partial(vcmd, im)
    c("split-new")
    return im, vl, c


def all_layers(ls):
    for l in ls:
        yield l
        if isinstance(l, Gimp.GroupLayer):
            yield from all_layers(l.get_children())


try:
    # 1. PSD : export puis réimport (calques, groupe, masque, mode, opacité)
    img = test_image()
    psd = Gio.File.new_for_path(os.path.join(TMP, "test.psd"))
    res = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": img, "file": psd})
    report(res.index(0) == Gimp.PDBStatusType.SUCCESS, "Export PSD", psd.get_path())
    img2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, psd)
    top = img2.get_layers()
    grp = [l for l in top if l.is_group()]
    report(len(grp) == 1, "PSD : groupe de calques conservé", "%d groupe(s)" % len(grp))
    report(count_layers(top) == 3, "PSD : nombre de calques", "%d (attendu 3)" % count_layers(top))
    if grp:
        child = grp[0].get_children()[0]
        report(child.get_mask() is not None, "PSD : masque de fusion conservé")
        report(child.get_mode() == Gimp.LayerMode.MULTIPLY, "PSD : mode de fusion conservé",
               str(child.get_mode()))
        report(abs(child.get_opacity() - 80) < 1, "PSD : opacité conservée", "%.0f %%" % child.get_opacity())

    # 2. PDF : export puis réimport
    pdf = Gio.File.new_for_path(os.path.join(TMP, "test.pdf"))
    res = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": img, "file": pdf})
    report(res.index(0) == Gimp.PDBStatusType.SUCCESS, "Export PDF", pdf.get_path())
    img3 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, pdf)
    report(img3 is not None and len(img3.get_layers()) >= 1, "Import PDF",
           "%dx%d, %d page(s)" % (img3.get_width(), img3.get_height(), len(img3.get_layers())))

    # 3. Fonctions de calques façon Photoshop (plug-in photogimp_ps)
    for proc in ["photogimp-style-stroke", "photogimp-style-outer-glow", "photogimp-style-inner-shadow",
                 "photogimp-adj-curves", "photogimp-adj-hue-saturation", "photogimp-clipping-toggle",
                 "photogimp-stamp-visible", "photogimp-style-clear"]:
        im = test_image()
        lay = [l for l in im.get_layers() if l.is_group()][0].get_children()[0]
        if proc == "photogimp-clipping-toggle":
            # calque posé sur un autre (cas d'usage réel de l'écrêtage)
            lay = Gimp.Layer.new(im, "Texture", 400, 300, Gimp.ImageType.RGBA_IMAGE, 100,
                                 Gimp.LayerMode.NORMAL)
            im.insert_layer(lay, None, 0)
        im.set_selected_layers([lay])
        try:
            r = run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [lay]})
            ok_ = r.index(0) == Gimp.PDBStatusType.SUCCESS
            detail = ""
            if proc == "photogimp-clipping-toggle" and ok_:
                ok_ = lay.get_composite_mode() == Gimp.LayerCompositeMode.CLIP_TO_BACKDROP
                detail = "groupe « %s »" % lay.get_parent().get_name() if lay.get_parent() else ""
            report(ok_, "Calques : " + proc, detail)
        except Exception as e:
            report(False, "Calques : " + proc, repr(e)[:120])

    # 3b. Formes : un calque vectoriel à 2 formes → 2 calques vectoriels
    try:
        im = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        path = Gimp.Path.new(im, "Formes")
        im.insert_path(path, None, 0)
        path.bezier_stroke_new_ellipse(100, 150, 50, 40, 0)
        path.bezier_stroke_new_ellipse(280, 150, 60, 50, 0)
        vl = Gimp.VectorLayer.new(im, path)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True)
        vl.set_fill_color(color(0.9, 0.2, 0.2))
        vl.refresh()
        r = run("photogimp-split-shapes", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": [vl]})
        vls = [l for l in im.get_layers() if isinstance(l, Gimp.VectorLayer)]
        ok_ = r.index(0) == Gimp.PDBStatusType.SUCCESS and len(vls) == 2
        same = ok_ and all(l.get_enable_fill() for l in vls)
        report(ok_ and same, "Formes : séparer les formes", "%d calque(s) vectoriel(s)" % len(vls))
    except Exception as e:
        report(False, "Formes : séparer les formes", repr(e)[:160])

    # 3c. Remplir d'après le contenu (Resynthesizer) : un carré rouge sur un
    #     dégradé doit disparaître
    try:
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(0.2, 0.5, 0.3))
        Gimp.context_set_background(color(0.6, 0.8, 0.5))
        bg.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0, True, 0, 0, 300, 200)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 130, 80, 40, 40)
        Gimp.context_set_foreground(color(1.0, 0.0, 0.0))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        r = run("chopgimp-content-aware-fill", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                  "drawables": [bg]})
        px = bg.get_pixel(150, 100).get_rgba()
        reddish = px[0] > 0.8 and px[1] < 0.2
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not reddish,
               "Remplir d'après le contenu", "pixel central %.2f %.2f %.2f" % (px[0], px[1], px[2]))
    except Exception as e:
        report(False, "Remplir d'après le contenu", repr(e)[:160])

    # 3d. Effets de forme et style de calque (plug-in chopgimp_fx)
    for proc in ["chopgimp-fx-zigzag", "chopgimp-fx-wave", "chopgimp-fx-width",
                 "chopgimp-fx-stroke-outside", "chopgimp-layer-style", "chopgimp-fx-gradient-overlay"]:
        try:
            im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
            bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(bg, None, 0)
            path = Gimp.Path.new(im, "Forme")
            im.insert_path(path, None, 0)
            path.bezier_stroke_new_ellipse(150, 100, 60, 40, 0)
            vl = Gimp.VectorLayer.new(im, path)
            im.insert_layer(vl, None, 0)
            vl.set_enable_fill(True); vl.set_enable_stroke(True); vl.set_stroke_width(4)
            vl.refresh()
            r = run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [vl]})
            report(r.index(0) == Gimp.PDBStatusType.SUCCESS, "Effets : " + proc)
        except Exception as e:
            report(False, "Effets : " + proc, repr(e)[:160])

    # 3e. Effets dynamiques : modifier / supprimer l'effet (parasite chopgimp-fx)
    def shape_image():
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        path = Gimp.Path.new(im, "Forme")
        im.insert_path(path, None, 0)
        path.bezier_stroke_new_ellipse(150, 100, 60, 40, 0)
        vl = Gimp.VectorLayer.new(im, path)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True); vl.set_enable_stroke(True); vl.set_stroke_width(4)
        vl.refresh()
        return im, vl

    def nonint(proc, im, d, **kw):
        return run(proc, **dict({"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [d]}, **kw))

    def fx_of(item):
        par = item.get_parasite("chopgimp-fx")
        return par is not None

    # 4.5.0 : Zigzag, Position du contour, Flèches = effets vivants des objets
    # (le calque n'est plus reconstruit, pas de parasite chopgimp-fx)
    for proc, mark in [("chopgimp-fx-zigzag", "type=zigzag"), ("chopgimp-fx-stroke-outside", 'align="outside"'),
                       ("chopgimp-fx-arrows", "arrow-end=")]:
        name = "4.5.0 Effet vivant par objet : " + proc.replace("chopgimp-fx-", "")
        try:
            im, vl = shape_image()
            if proc == "chopgimp-fx-arrows":
                p2 = Gimp.Path.new(im, "Trait")
                im.insert_path(p2, None, 0)
                p2.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                          [20, 20, 20, 20, 20, 20, 250, 150, 250, 150, 250, 150], False)
                im.remove_layer(vl)
                vl = Gimp.VectorLayer.new(im, p2)
                im.insert_layer(vl, None, 0)
                vl.set_enable_stroke(True); vl.set_stroke_width(4); vl.refresh()
            n0 = len(im.get_layers())
            r1 = nonint(proc, im, vl)
            x = vxml(vl)
            okk = (r1.index(0) == Gimp.PDBStatusType.SUCCESS and vl.is_valid() and len(im.get_layers()) == n0
                   and im.get_selected_layers()[0] == vl and not fx_of(vl) and mark in x)
            report(okk, name, "couches %d→%d, %s" % (n0, len(im.get_layers()), mark in x))
        except Exception as e:
            report(False, name, repr(e)[:160])

    # 4.5.0 : un effet d'un ancien fichier (parasite chopgimp-fx, calque
    # reconstruit) reste modifiable : la forme d'origine revient avec l'effet vivant
    try:
        im, vl = shape_image()
        strokes = []
        for sid in vl.get_path().get_strokes():
            t, pts, closed = vl.get_path().stroke_get_points(sid)
            strokes.append([int(t), list(pts), bool(closed)])
        src = {"name": "Forme", "strokes": strokes, "fill": True, "fill-color": [1, 1, 1, 1],
               "stroke": True, "stroke-color": [0, 0, 0, 1], "stroke-width": 4}
        old = {"proc": "chopgimp-fx-zigzag", "args": {"size": 6, "ridges": 20, "smooth": False}, "src": src}
        vl.attach_parasite(Gimp.Parasite.new("chopgimp-fx", 3, json.dumps(old).encode()))
        r2 = nonint("chopgimp-fx-edit", im, vl)
        res = im.get_selected_layers()[0]
        x = vxml(res)
        report(r2.index(0) == Gimp.PDBStatusType.SUCCESS and res != vl and "type=zigzag" in x
               and not fx_of(res) and len(im.get_layers()) == 2,
               "4.5.0 Ancien effet (chopgimp-fx) modifié : forme d'origine + effet vivant",
               "%s %d" % ("type=zigzag" in x, len(im.get_layers())))
    except Exception as e:
        report(False, "4.5.0 Ancien effet (chopgimp-fx) modifié", repr(e)[:160])

    for proc in ["chopgimp-fx-brush-stroke", "chopgimp-fx-gradient-overlay"]:
        name = "Effet dynamique : " + proc.replace("chopgimp-fx-", "")
        try:
            im, vl = shape_image()
            if proc == "chopgimp-fx-arrows":       # les flèches s'appliquent aux traits ouverts
                p2 = Gimp.Path.new(im, "Trait")
                im.insert_path(p2, None, 0)
                p2.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                          [20, 20, 20, 20, 20, 20, 250, 150, 250, 150, 250, 150], False)
                im.remove_layer(vl)
                vl = Gimp.VectorLayer.new(im, p2)
                im.insert_layer(vl, None, 0)
                vl.set_enable_stroke(True); vl.set_stroke_width(4); vl.refresh()
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 50, 40)
            n0 = len(im.get_layers())
            r1 = nonint(proc, im, vl)
            res = im.get_selected_layers()[0]
            r2 = nonint("chopgimp-fx-edit", im, res)
            res2 = im.get_selected_layers()[0]
            kept = fx_of(res2)
            r3 = nonint("chopgimp-fx-remove", im, res2)
            back = im.get_selected_layers()[0]
            sel = Gimp.Selection.bounds(im)
            okk = (r1.index(0) == r2.index(0) == r3.index(0) == Gimp.PDBStatusType.SUCCESS and kept
                   and not fx_of(back) and len(im.get_layers()) == n0
                   and isinstance(back, Gimp.VectorLayer)
                   and sel[1] and (sel[2], sel[3], sel[4], sel[5]) == (10, 10, 60, 50))
            report(okk, name, "couches %d→%d, sélection %r" % (n0, len(im.get_layers()), tuple(sel)[1:]))
        except Exception as e:
            report(False, name, repr(e)[:160])

    try:
        im, vl = shape_image()
        nonint("chopgimp-layer-style", im, vl)
        has_style = vl.get_parasite("chopgimp-style") is not None and \
            any(f.get_name().startswith("Style : ") for f in (vl.get_filters() or []))
        nonint("chopgimp-fx-remove", im, vl)
        gone = not any(f.get_name().startswith("Style : ") for f in (vl.get_filters() or []))
        report(has_style and gone, "Style de calque mémorisé puis supprimé")
    except Exception as e:
        report(False, "Style de calque mémorisé puis supprimé", repr(e)[:160])

    try:
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc")).read()
        report('"tools-spot-heal" "j"' in sc or '(action "tools-spot-heal" "j")' in sc,
               "Correcteur localisé sur J", "")
    except Exception as e:
        report(False, "Correcteur localisé sur J", repr(e)[:160])

    # 3f. Outils vectoriels (moteur d'Inkscape, procédures chopgimp-path-*)
    def vrun(name, **kw):
        p = pdb.lookup_procedure(name)
        if p is None:
            return None
        c = p.create_config()
        for k, v in kw.items():
            if k == "paths":
                c.set_core_object_array(k, v)
            else:
                c.set_property(k, v)
        return p.run(c)

    def vinfo(path):
        r = vrun("chopgimp-path-info", path=path)
        return r.index(1), r.index(2)

    try:
        import math
        im = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        a = Gimp.Path.new(im, "a"); im.insert_path(a, None, 0); a.bezier_stroke_new_ellipse(150, 200, 80, 80, 0)
        b = Gimp.Path.new(im, "b"); im.insert_path(b, None, 0); b.bezier_stroke_new_ellipse(250, 200, 80, 80, 0)
        sq = Gimp.Path.new(im, "sq"); im.insert_path(sq, None, 0)
        sq.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                  [100, 100] * 3 + [200, 100] * 3 + [200, 200] * 3 + [100, 200] * 3, True)
        A = vinfo(a)[1]
        areas = {}
        for op, nm in enumerate(["union", "soustraction", "intersection", "exclusion"]):
            r = vrun("chopgimp-path-boolean", paths=[a, b], operation=op)
            p = r.index(1); im.insert_path(p, None, 0)
            areas[nm] = vinfo(p)[1]
        inter = areas["intersection"]
        okk = (abs(areas["union"] - (2 * A - inter)) < 0.01 * A and
               abs(areas["soustraction"] - (A - inter)) < 0.01 * A and
               abs(areas["exclusion"] - (2 * A - 2 * inter)) < 0.01 * A and inter > 0)
        report(okk, "Vectoriel : Pathfinder (aires)", " ".join("%s=%.0f" % kv for kv in areas.items()))

        r = vrun("chopgimp-path-divide", paths=[a, b])
        report(r.index(1) == 3, "Vectoriel : Diviser", "%d morceaux" % r.index(1))

        res = {}
        for d in (10, -10):
            p = vrun("chopgimp-path-offset", path=sq, distance=d, join=0).index(1); im.insert_path(p, None, 0)
            res[d] = vinfo(p)[1]
        report(abs(res[10] - 120 * 120) < 150 and abs(res[-10] - 80 * 80) < 0.04 * 6400,
               "Vectoriel : décaler ±10 px", "aires %.0f / %.0f" % (res[10], res[-10]))

        p = vrun("chopgimp-path-outline", path=sq, width=10, join=0, cap=0).index(1); im.insert_path(p, None, 0)
        report(abs(vinfo(p)[1] - (110 * 110 - 90 * 90)) < 150, "Vectoriel : vectoriser le contour",
               "aire %.0f" % vinfo(p)[1])

        p = vrun("chopgimp-path-round-corners", path=sq, radius=20, **{"selected-only": False}).index(1)
        im.insert_path(p, None, 0)
        expect = 100 * 100 - (4 - math.pi) * 20 * 20
        report(abs(vinfo(p)[1] - expect) < 100, "Vectoriel : arrondir les coins", "aire %.0f" % vinfo(p)[1])

        p = vrun("chopgimp-path-simplify", path=a, tolerance=2.0).index(1); im.insert_path(p, None, 0)
        report(abs(vinfo(p)[1] - A) < 0.02 * A, "Vectoriel : simplifier", "%r" % (vinfo(p),))

        # nœuds : tout sélectionner puis rendre angulaires (lignes droites)
        n = Gimp.Path.new(im, "n"); im.insert_path(n, None, 0); n.bezier_stroke_new_ellipse(200, 200, 50, 50, 0)
        vrun("chopgimp-path-nodes", path=n, operation=18, value=0.0)
        vrun("chopgimp-path-nodes", path=n, operation=0, value=0.0)
        report(abs(vinfo(n)[1] - 2 * 50 * 50) < 20, "Vectoriel : nœuds angulaires", "aire %.0f" % vinfo(n)[1])

        # effet vivant : le rendu suit le chemin source
        vl = Gimp.VectorLayer.new(im, sq)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True); vl.refresh()
        w0 = vl.get_width()
        vl.attach_parasite(Gimp.Parasite.new("chopgimp-lpe", 3, list(b"[0]\ntype=offset\ndistance=20\n")))
        vl.refresh()
        w1 = vl.get_width()
        report(w1 >= w0 + 39, "Vectoriel : effet vivant (décalage)", "largeur %d → %d" % (w0, w1))
        for spec in ["taper\nwidth=20", "powerstroke\nwidths=0:2,0.5:30,1:2", "zigzag\nsize=8\nridges=20",
                     "wave\nsize=6", "envelope\ntl-x=30", "bend\nangle=90", "twist", "pucker", "round\nradius=15"]:
            r = vrun("chopgimp-path-effects", path=sq, spec="[0]\ntype=" + spec + "\n")
            if r.index(0) != Gimp.PDBStatusType.SUCCESS or not r.index(1):
                report(False, "Vectoriel : effet " + spec.split("\n")[0])
                break
        else:
            report(True, "Vectoriel : 9 effets de chemin calculés")
    except Exception as e:
        report(False, "Vectoriel", repr(e)[:200])

    # 3g. Texte : balises ChopGimp (Pango) et vectorisation
    try:
        im = Gimp.Image.new(800, 300, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 800, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()

        def width_of(markup):
            t = Gimp.TextLayer.new(im, "x", font, 40.0, Gimp.Unit.pixel())
            im.insert_layer(t, None, 0)
            t.set_markup(markup)
            w = t.get_width()
            im.remove_layer(t)
            return w

        plain = width_of("<markup>Bonjour Monde</markup>")
        caps = width_of('<markup><span text_transform="uppercase">Bonjour Monde</span></markup>')
        sup = width_of('<markup>Bonjour <span baseline_shift="superscript">'
                       '<span font_scale="superscript">Monde</span></span></markup>')
        report(caps > plain and sup < plain, "Texte : capitales et exposant (balises Pango)",
               "largeurs %d / %d / %d" % (plain, caps, sup))

        t = Gimp.TextLayer.new(im, "Abc", font, 80.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        t.set_color(color(0.8, 0.1, 0.1))
        r = run("chopgimp-text-outline", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                            "drawables": [t]})
        sel = im.get_selected_layers()
        vl = sel[0] if sel else None
        okk = (r.index(0) == Gimp.PDBStatusType.SUCCESS and isinstance(vl, Gimp.VectorLayer) and
               vl.get_fill_color().get_rgba()[0] > 0.7 and len(vl.get_path().get_strokes()) >= 4)
        report(okk, "Texte : vectoriser (Ctrl+Maj+O)",
               "%d contours" % (len(vl.get_path().get_strokes()) if vl else 0))

        t = Gimp.TextLayer.new(im, "Abc", font, 80.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        r = run("chopgimp-text-outline-letters", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                    "drawables": [t]})
        grp = im.get_selected_layers()[0]
        n = len(grp.get_children()) if isinstance(grp, Gimp.GroupLayer) else 0
        report(n == 3, "Texte : vectoriser lettre par lettre", "%d lettres" % n)
    except Exception as e:
        report(False, "Texte", repr(e)[:200])

    # 3h. Texte : déformation, texte sur tracé / dans une forme, transformations
    try:
        im = Gimp.Image.new(1000, 700, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 1000, 700, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()

        def fx(layer, spec):
            return run("chopgimp-text-fx-set", layer=layer, spec=spec, **{"push-undo": True})

        t = Gimp.TextLayer.new(im, "Bonjour ChopGimp", font, 60.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        t.set_offsets(100, 100)
        h0, off0 = t.get_height(), t.get_offsets()[1:]
        fx(t, "warp=arc;bend=50")
        h1 = t.get_height()
        okk = (h1 > h0 * 1.3 and isinstance(t, Gimp.TextLayer) and
               run("chopgimp-text-fx-get", layer=t).index(1).startswith("warp=arc"))
        fx(t, "")
        report(okk and t.get_height() == h0 and t.get_offsets()[1:] == off0,
               "Texte : déformation « arc » (texte modifiable, retour exact)",
               "hauteur %d → %d" % (h0, h1))

        styles = ["arc-lower", "arc-upper", "arch", "bulge", "shell-lower", "shell-upper", "flag",
                  "wave", "fish", "rise", "fisheye", "inflate", "squeeze", "twist"]
        bad = []
        for st in styles:
            fx(t, "warp=%s;bend=60;hdist=10;vdist=-10" % st)
            if t.get_width() < 50 or t.get_height() < 20:
                bad.append(st)
        fx(t, "")
        report(not bad, "Texte : 15 styles de déformation rendus", " ".join(bad))

        path = Gimp.Path.new(im, "courbe")
        im.insert_path(path, None, 0)
        sid = path.bezier_stroke_new_moveto(100, 600)
        path.bezier_stroke_cubicto(sid, 300, 300, 700, 300, 900, 600)
        fx(t, "path=%d;start=0;flip=0;shift=0" % path.get_tattoo())
        x, y = t.get_offsets()[1:]
        okk = t.get_height() > 150 and 50 < x < 200 and 250 < y < 450
        report(okk, "Texte : texte sur tracé", "%dx%d @ %d,%d" % (t.get_width(), t.get_height(), x, y))
        fx(t, "")

        ell = Gimp.Path.new(im, "forme")
        im.insert_path(ell, None, 0)
        ell.bezier_stroke_new_ellipse(500, 350, 250, 200, 0)
        t2 = Gimp.TextLayer.new(im, "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do "
                                    "eiusmod tempor incididunt ut labore et dolore magna aliqua.",
                                font, 24.0, Gimp.Unit.pixel())
        im.insert_layer(t2, None, 0)
        fx(t2, "shape=%d;inset=4" % ell.get_tattoo())
        x, y = t2.get_offsets()[1:]
        okk = t2.get_width() <= 500 and 250 <= x and x + t2.get_width() <= 760 and t2.get_height() > 60
        report(okk, "Texte : texte dans une forme",
               "%dx%d @ %d,%d" % (t2.get_width(), t2.get_height(), x, y))

        t3 = Gimp.TextLayer.new(im, "Rotation", font, 50.0, Gimp.Unit.pixel())
        im.insert_layer(t3, None, 0)
        t3.set_offsets(300, 300)
        w0, h0 = t3.get_width(), t3.get_height()
        t3.transform_rotate(0.6, True, 0, 0)
        okk = isinstance(t3, Gimp.TextLayer) and t3.get_text() == "Rotation" and t3.get_height() > h0 * 1.5
        t3.transform_scale(300, 300, 700, 500)
        report(okk and abs(t3.get_width() - 400) <= 8,
               "Texte : rotation / mise à l'échelle sans pixelliser",
               "%dx%d → %dx%d" % (w0, h0, t3.get_width(), t3.get_height()))

        fx(t, "warp=flag;bend=40")
        xcf = os.path.join(TMP, "texte-fx.xcf")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        specs = [run("chopgimp-text-fx-get", layer=l).index(1)
                 for l in im2.get_layers() if isinstance(l, Gimp.TextLayer)]
        report(any(sp.startswith("warp=flag") for sp in specs) and
               any(sp.startswith("shape=") for sp in specs),
               "Texte : effets conservés dans le XCF", " | ".join(specs))
    except Exception as e:
        report(False, "Texte (effets)", repr(e)[:200])

    # 3 bis. Import PSD avancé (plug-in chopgimp_psd) sur le PSD de test
    try:
        import runpy
        repo = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        psd_path = os.path.join(TMP, "test.psd")
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_psd.py"))["write"](psd_path)
        im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd_path))
        def walk_all(ls):
            for l in ls:
                yield l
                if isinstance(l, Gimp.GroupLayer) and not l.get_name().startswith("⟲"):
                    yield from walk_all(l.get_children())
        top = {l.get_name(): l for l in walk_all(im.get_layers())}
        texts = [l for l in top.values() if isinstance(l, Gimp.TextLayer)]
        report(len(texts) == 3, "PSD : 3 textes modifiables", ", ".join(sorted(l.get_name() for l in texts)))
        titre = top.get("Titre")
        report(isinstance(titre, Gimp.TextLayer) and "Bonjour" in (titre.get_markup() or "") and
               "DejaVu Sans Bold" in titre.get_font().get_name() and abs(titre.get_font_size()[0] - 48) < 0.5,
               "PSD : texte à 2 styles (police, taille, balises)",
               titre.get_font().get_name() if titre else "absent")
        para = top.get("Paragraphe")
        spec = run("chopgimp-text-fx-get", layer=para).index(1) if isinstance(para, Gimp.TextLayer) else ""
        report((spec or "").startswith("warp=arc"), "PSD : déformation Arc reprise", spec or "")
        rect = top.get("Rectangle")
        report(isinstance(rect, Gimp.VectorLayer) and rect.get_enable_stroke() and
               abs(rect.get_stroke_width() - 4) < 0.1, "PSD : forme → calque vectoriel avec contour",
               type(rect).__name__)
        photo = top.get("Photo masquée")
        report(photo is not None and photo.get_mask() is not None and
               any(p.get_name().startswith("Masque vectoriel") for p in im.get_paths()),
               "PSD : masque vectoriel → masque + chemin")
        # 3.31.0 (lot 4b) : les effets deviennent les filtres de la fenêtre
        # Style de calque (nommés comme elle), plus des « Style : … » de chopgimp_fx
        styles = ("Ombre portée", "Contour", "Incrustation couleur")
        fx = [f.get_name() for f in (top["Effets"].get_filters() or []) if f.get_name() in styles] if "Effets" in top else []
        report(len(fx) == 3, "PSD : effets lfx2 → styles ChopGimp", ", ".join(fx))
        orig = [l for l in im.get_layers() if l.get_name().startswith("⟲")]
        report(len(orig) == 1 and not orig[0].get_visible() and len(orig[0].get_children()) == 10,
               "PSD : originaux gardés dans un groupe masqué",
               str(len(orig[0].get_children())) if orig else "absent")
        ops = {n: [f.get_operation_name() for f in (l.get_filters() or [])] for n, l in top.items()}
        report("gimp:levels" in ops.get("◐ Niveaux", []) and "gimp:curves" in ops.get("◐ Courbes", []) and
               "gimp:hue-saturation" in ops.get("◐ Teinte", []),
               "PSD : réglages Niveaux, Courbes, Teinte → filtres modifiables")
        report("gimp:brightness-contrast" in ops.get("Effets", []),
               "PSD : réglage écrêté → filtre sur le calque de base")
        fill = top.get("Remplissage")
        report(isinstance(fill, Gimp.VectorLayer) and abs(fill.get_opacity() - 30.2) < 1,
               "PSD : calque de remplissage → calque vectoriel")
        logo = top.get("Logo")
        report(isinstance(logo, Gimp.LinkLayer) and logo.get_offsets()[1:] == (20, 520),
               "PSD : objet dynamique → calque lié placé",
               str(logo.get_offsets()[1:]) if logo else "absent")
        # aller-retour : export PSD (formes + textes modifiables) puis réimport
        out_psd = os.path.join(TMP, "aller-retour.psd")
        ep = pdb.lookup_procedure("file-psd-export")
        ecfg = ep.create_config()
        ecfg.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
        ecfg.set_property("image", im)
        ecfg.set_property("file", Gio.File.new_for_path(out_psd))
        ecfg.set_property("editable-shapes", True)
        ecfg.set_property("editable-text", True)
        ep.run(ecfg)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(out_psd))
        all2 = {l.get_name(): l for l in walk_all(im2.get_layers())}
        report(isinstance(all2.get("Rectangle"), Gimp.VectorLayer) and
               all2["Rectangle"].get_enable_stroke(),
               "PSD : aller-retour, forme toujours vectorielle", type(all2.get("Rectangle")).__name__)
        report(isinstance(all2.get("Police absente"), Gimp.TextLayer) and
               all2["Police absente"].get_text() == "Police absente",
               "PSD : aller-retour, texte toujours modifiable", type(all2.get("Police absente")).__name__)
        par = im.get_parasite("chopgimp-psd-report")
        txt = bytes(b & 255 for b in par.get_data()).decode() if par else ""
        report("FooBarSans-Regular" in txt, "PSD : police absente signalée dans le rapport")
    except Exception as e:
        report(False, "Import PSD", repr(e)[:200])

    # 3 ter. Import vectoriel PDF / SVG / EPS (plug-in chopgimp_pdf)
    try:
        import runpy
        repo = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        vdir = os.path.join(TMP, "vectoriel")
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_vector.py"))["write"](vdir)
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_pdf.py"))["write"](
            os.path.join(vdir, "test.pdf"))

        def load_v(name):
            im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(vdir, name)))
            return im, list(all_layers(im.get_layers()))

        def n_objects(layers):
            return sum(vxml(l).count("<path ") for l in layers if isinstance(l, Gimp.VectorLayer))

        im, ls = load_v("test.pdf")
        by = {l.get_name(): l for l in ls}
        vec = [l for l in ls if isinstance(l, Gimp.VectorLayer)]
        report(n_objects(vec) >= 3 and "Bleu" in by and by["Bleu"].get_visible() and
               "Vert" in by and not by["Vert"].get_visible(),
               "PDF : calques OCG, un calque vectoriel à objets par calque",
               "%d calques, %d objets" % (len(vec), n_objects(vec)))
        report(isinstance(by.get("Bonjour PDF"), Gimp.TextLayer), "PDF : texte modifiable")
        report(any(n.startswith("Image ") for n in by) and
               any('type="linear"' in vxml(l) for l in vec),
               "PDF : image placée et dégradé vectoriel")
        im, ls = load_v("test.svg")
        by = {l.get_name(): l for l in ls}
        report("Fond" in by and "Dessin" in by and "Caché" in by and not by["Caché"].get_visible() and
               isinstance(by.get("Salut SVG"), Gimp.TextLayer),
               "SVG : calques Inkscape et texte modifiable")
        im, ls = load_v("test.eps")
        by = {l.get_name(): l for l in ls}
        report(isinstance(by.get("Bonjour EPS"), Gimp.TextLayer) and n_objects(ls) >= 2,
               "EPS : formes vectorielles et texte (Ghostscript)")
        # aller-retour SVG : export (calques Inkscape, noms, masqués) puis réimport
        im, ls = load_v("test.svg")
        report(not any(isinstance(l, Gimp.VectorLayer) and "aa0000" in l.get_name() for l in ls),
               "SVG : texte sans doublon en tracés")
        out_svg = os.path.join(vdir, "aller-retour.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out_svg), None)
        txt = open(out_svg, encoding="utf-8").read()
        import re as _re
        report(not _re.search(r'="-?\d+,\d', txt) and 'inkscape:groupmode="layer"' in txt and
               'inkscape:label="Caché"' in txt and "<text" in txt,
               "SVG : export valide (nombres, calques Inkscape, calque masqué, texte)")
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(out_svg))
        by2 = {l.get_name(): l for l in all_layers(im2.get_layers())}
        report("Fond" in by2 and "Caché" in by2 and not by2["Caché"].get_visible() and
               any(isinstance(l, Gimp.TextLayer) for l in by2.values()),
               "SVG : aller-retour (groupes, visibilité, texte)")
        # 3.27.2 (lot V4) : aller-retour des objets (groupes, découpes,
        # dégradés, transformations) : même arbre d'objets après réimport
        import sys as _sys
        _sys.path.insert(0, os.path.join(repo, "tools", "dev"))
        tsv = runpy.run_path(os.path.join(repo, "tools", "dev", "test_svg_vobjects.py"))
        with open(os.path.join(vdir, "objets.svg"), "w", encoding="utf-8") as f:
            f.write(tsv["TEST_SVG"])
        V = tsv["V"]

        def obj_sig(layers):
            out = []
            for l in layers:
                if isinstance(l, Gimp.VectorLayer):
                    out.append((l.get_name(), tuple(tsv["node_sig"](n) for n in V.from_xml(vxml(l)))))
            return out

        im, ls = load_v("objets.svg")
        sig1 = obj_sig(ls)
        dessin = dict(sig1).get("Dessin") or ()
        report(len(sig1) >= 2 and len(dessin) == 3 and dessin[0][0] == "G" and dessin[0][2],
               "SVG : objets, groupes et masque d'écrêtage dans un calque", "%d calques" % len(sig1))
        out2 = os.path.join(vdir, "objets-export.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out2), None)
        txt2 = open(out2, encoding="utf-8").read()
        report("<linearGradient" in txt2 and "<radialGradient" in txt2 and "clip-path=" in txt2 and
               'inkscape:label="Soleil"' in txt2,
               "SVG : export des objets (dégradés, découpes, noms)")
        im2, ls2 = load_v("objets-export.svg")
        sig2 = obj_sig(ls2)
        d = tsv["diff"](sig1, sig2)
        report(not d, "SVG : aller-retour des objets, même structure", "; ".join(d[:3]))
        res = run("file-chopgimp-svg-load-thumb", file=Gio.File.new_for_path(os.path.join(vdir, "test.svg")),
                  **{"thumb-size": 128})
        report(res is not None and res.index(0) == Gimp.PDBStatusType.SUCCESS and res.index(2) == 400,
               "SVG : vignette (fenêtre d'ouverture)")
    except Exception as e:
        report(False, "Import vectoriel", repr(e)[:200])

    # 3 quater. Objet dynamique : calques → XCF lié
    try:
        im = test_image()
        grp = [l for l in im.get_layers() if isinstance(l, Gimp.GroupLayer)][0]
        red = grp.get_children()[0]
        red.set_offsets(30, 40)
        r = run("chopgimp-smart-convert", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": [red]})
        links = [l for l in grp.get_children() if isinstance(l, Gimp.LinkLayer)]
        ok_ = (r.index(0) == Gimp.PDBStatusType.SUCCESS and len(links) == 1 and
               links[0].get_offsets()[1:] == (30, 40) and links[0].get_file().query_exists(None))
        report(ok_, "Objet dynamique : conversion en calque lié (XCF)",
               links[0].get_file().get_path() if links else str(r.index(0)))
    except Exception as e:
        report(False, "Objet dynamique", repr(e)[:200])

    # 3 quinquies. Base I : recadrage en perspective, redresser, Liquid Rescale
    try:
        def path_img(points):
            im = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
            l = Gimp.Layer.new(im, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.WHITE)
            p = Gimp.Path.new(im, "Repères")
            flat = []
            for x, y in points:
                flat += [x, y, x, y, x, y]
            p.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, flat, False)
            im.insert_path(p, None, 0)
            im.set_selected_paths([p])
            return im, l

        im, l = path_img([(50, 40), (350, 60), (330, 260), (70, 240)])
        r = run("chopgimp-perspective-crop", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                "drawables": [l]})
        # côtés moyens : (300,7 + 260,8) / 2 ≈ 281 et (200,9 + 200,6) / 2 ≈ 201
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and abs(im.get_width() - 281) <= 2 and
               abs(im.get_height() - 201) <= 2, "Recadrage en perspective (4 points)",
               "%dx%d" % (im.get_width(), im.get_height()))
        im, l = path_img([(20, 100), (380, 130)])
        r = run("chopgimp-straighten", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                          "drawables": [l]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and 300 < im.get_width() < 400 and
               im.get_height() < 300, "Redresser (2 points)", "%dx%d" % (im.get_width(), im.get_height()))
        im, l = path_img([(0, 0), (1, 1)])
        r = run("chopgimp-liquid-rescale", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                              "drawables": [l], "width-factor": 0.5, "height-factor": 1.0,
                                              "protect-selection": False})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and im.get_width() == 200 and l.get_width() == 200,
               "Mise à l'échelle selon le contenu (liblqr)", "%dx%d" % (im.get_width(), im.get_height()))
    except Exception as e:
        report(False, "Base I", repr(e)[:200])

    # 3 sexies. Base II : calques de remplissage, instantané
    try:
        im = test_image()

        n0 = len(list(all_layers(im.get_layers())))
        r1 = run("chopgimp-fill-color", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                           "drawables": []})
        r2 = run("chopgimp-fill-pattern", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": []})
        kinds = [type(l).__name__ for l in all_layers(im.get_layers())]
        report(r1.index(0) == Gimp.PDBStatusType.SUCCESS and r2.index(0) == Gimp.PDBStatusType.SUCCESS and
               len(kinds) == n0 + 2 and "VectorLayer" in kinds,
               "Calques de remplissage (couleur unie, motif)", ", ".join(kinds))
        before = len(Gimp.get_images())
        r = run("chopgimp-snapshot-new", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                            "drawables": []})
        snaps = [i for i in Gimp.get_images() if i.get_parasite("chopgimp-snapshot-of")]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and len(Gimp.get_images()) == before + 1 and
               snaps and len(snaps[0].get_layers()) == len(im.get_layers()),
               "Instantané (copie de l'image)")
    except Exception as e:
        report(False, "Base II", repr(e)[:200])

    # 3 septies. Base III : génération de ressources (manuelle et à l'enregistrement)
    try:
        im = test_image()
        red = [l for l in im.get_layers() if isinstance(l, Gimp.GroupLayer)][0].get_children()[0]
        red.set_name("logo.png, vignette.jpg 50%")
        xcf = os.path.join(TMP, "ressources.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        res_dir = os.path.join(TMP, "ressources-ressources")
        r = run("chopgimp-generate-assets", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                               "drawables": []})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and
               os.path.exists(os.path.join(res_dir, "logo.png")) and
               os.path.exists(os.path.join(res_dir, "vignette.jpg")),
               "Génération de ressources (calques nommés comme des fichiers)")
        # (la génération à chaque enregistrement passe par l'enregistrement de
        # l'interface, Ctrl+S : vérifiée au banc graphique, pas ici)
    except Exception as e:
        report(False, "Base III", repr(e)[:200])

    # 3 octies. IA locale (modèles u2netp et super-résolution copiés par le lanceur)
    try:
        im = Gimp.Image.new(160, 120, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Photo", 160, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(0.2, 0.4, 0.9))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        im.select_ellipse(Gimp.ChannelOps.REPLACE, 50, 25, 60, 70)
        Gimp.context_set_foreground(color(0.95, 0.75, 0.6))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        r = run("chopgimp-ia-remove-background", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                    "drawables": [bg]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and bg.get_mask() is not None,
               "IA : supprimer l'arrière-plan (masque)", str(r.index(1)) if r.length() > 1 else "")
        r = run("chopgimp-ia-select-subject", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                 "drawables": [bg]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not Gimp.Selection.is_empty(im),
               "IA : sélection du sujet")
        before = {i.get_id() for i in Gimp.get_images()}
        r = run("chopgimp-ia-upscale", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                          "drawables": [bg], "factor": 2})
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and new and
               (new[0].get_width(), new[0].get_height()) == (320, 240),
               "IA : agrandissement ×2 (super-résolution)",
               "%dx%d" % (new[0].get_width(), new[0].get_height()) if new else str(r.index(1)))
    except Exception as e:
        report(False, "IA locale", repr(e)[:200])

    # 3 nonies. Atelier / BD (plug-in chopgimp_atelier, valeurs par défaut)
    try:
        im = Gimp.Image.new(600, 400, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 600, 400, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        bg.fill(Gimp.FillType.WHITE)
        ink = Gimp.Layer.new(im, "Encrage", 600, 400, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ink, None, 0)
        ink.fill(Gimp.FillType.TRANSPARENT)
        Gimp.context_set_foreground(color(0, 0, 0))
        for x, y, w, h in ((40, 40, 200, 150), (300, 60, 220, 260)):
            im.select_rectangle(Gimp.ChannelOps.REPLACE, x, y, w, h)
            im.select_rectangle(Gimp.ChannelOps.SUBTRACT, x + 6, y + 6, w - 12, h - 12)
            ink.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)

        def at(proc, drawables=None):
            return run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                "drawables": drawables if drawables is not None else [ink]})

        def names():
            out = []
            def w_(ls):
                for l in ls:
                    out.append(l)
                    if isinstance(l, Gimp.GroupLayer):
                        w_(l.get_children())
            w_(im.get_layers())
            return out

        r = at("chopgimp-flats")
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and any(l.get_name() == "Aplats" for l in names()),
               "Atelier : aplats sous l'encrage", str(r.index(1)) if r.length() > 1 else "")
        at("chopgimp-sketch-layer")
        sk = [l for l in names() if l.get_parasite("chopgimp-sketch")]
        report(len(sk) == 1 and len(sk[0].get_filters() or []) == 1, "Atelier : calque de croquis bleu")
        at("chopgimp-comic-panels")
        cases = [l for l in names() if l.get_name().startswith("Case ")]
        report(len(cases) == 6 and all(isinstance(l, Gimp.VectorLayer) for l in cases),
               "Atelier : cases de BD (3 × 2)", str(len(cases)))
        r = at("chopgimp-comic-balloon")
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and any(l.get_name() == "Bulle" for l in names()) and
               any(isinstance(l, Gimp.TextLayer) for l in names()), "Atelier : bulle + texte")
        at("chopgimp-speed-lines")
        at("chopgimp-focus-lines")
        at("chopgimp-perspective-guides")
        nm = [l.get_name() for l in names()]
        report("Lignes de vitesse" in nm and "Lignes concentriques" in nm and
               any(n.startswith("⟂ Perspective") for n in nm),
               "Atelier : lignes de vitesse, concentriques, perspective")
        at("chopgimp-screentone", [bg])
        report(any(f.get_operation_name() == "gegl:newsprint" for f in (bg.get_filters() or [])),
               "Atelier : trame non destructive")
        case1 = [l for l in names() if l.get_name() == "Case 1"][0]
        _, cx, cy = case1.get_offsets()
        im.select_rectangle(Gimp.ChannelOps.REPLACE, cx, cy, 30, 30)
        r = at("chopgimp-vector-eraser", [case1])
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and
               len([l for l in names() if l.get_name() == "Case 1"]) == 1,
               "Atelier : gomme vectorielle",
               "%s n=%d %s" % (r.index(0), len([l for l in names() if l.get_name() == "Case 1"]),
                               str(r.index(1)) if r.length() > 1 else ""))
    except Exception as e:
        report(False, "Atelier", repr(e)[:200])

    # 3 decies. Filtre Contour (chopgimp:stroke), non destructif
    try:
        def contour_img(props):
            im = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
            l = Gimp.Layer.new(im, "Objet", 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            Gimp.context_set_foreground(color(1.0, 0.0, 0.0))
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 100, 100)
            l.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(im)
            f = Gimp.DrawableFilter.new(l, "chopgimp:stroke", "Contour")
            cfg = f.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            f.update()
            l.append_filter(f)
            l.merge_filters()
            return im, l

        im, l = contour_img({"width": 6.0})
        out = rgba_at(l, 47, 100); inn = rgba_at(l, 53, 100); far = rgba_at(l, 30, 100)
        report(out[3] > 200 and out[0] < 60 and inn[0] > 200 and far[3] == 0,
               "Contour : extérieur noir autour de l'objet", "%s %s %s" % (out, inn, far))
        im.delete()
        im, l = contour_img({"width": 6.0, "position": 2})
        out = rgba_at(l, 47, 100); inn = rgba_at(l, 53, 100); mid = rgba_at(l, 100, 100)
        report(out[3] == 0 and inn[0] < 60 and inn[3] > 200 and mid[0] > 200,
               "Contour : intérieur", "%s %s %s" % (out, inn, mid))
        im.delete()
        im, l = contour_img({"width": 4.0, "dash-preset": 2})
        alphas = [rgba_at(l, 47, y)[3] for y in range(55, 145)]
        report(min(alphas) < 40 and max(alphas) > 200, "Contour : pointillés", str(alphas[:12]))
        im.delete()
    except Exception as e:
        report(False, "Contour", repr(e)[:200])

    # 3.27.3 (lot V5, V6 point 4) : Vectoriser, vectorisation dynamique
    try:
        def trace(drawable, options, sel=False, live=True):
            r = run("chopgimp-image-trace", drawable=drawable, options=options,
                    **{"selection-only": sel, "live": live})
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            return r.index(1) if ok else None

        def trace_cmd(layer, cmd):
            r = run("chopgimp-image-trace-command", layer=layer, command=cmd)
            return (r.index(1), r.index(2)) if r is not None else (False, "")

        # logo noir et blanc : un disque et un carré noirs sur blanc
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        logo = Gimp.Layer.new(im, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(logo, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        logo.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        im.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120)
        logo.edit_fill(Gimp.FillType.FOREGROUND)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 180, 50, 90, 90)
        logo.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        vl = trace(logo, "bw-logo")
        x = vxml(vl) if vl else ""
        report(vl is not None and isinstance(vl, Gimp.VectorLayer) and x.count("<path ") >= 2 and
               vl.get_parasite("chopgimp-trace") is not None,
               "Vectoriser : logo noir et blanc → calque vectoriel à objets, dynamique",
               "%s, %d objets" % (vl.get_name() if vl else "-", x.count("<path ")))
        # couleur : trois bandes de couleur → au moins 3 objets, groupés par couleur
        im2 = Gimp.Image.new(240, 120, Gimp.ImageBaseType.RGB)
        col = Gimp.Layer.new(im2, "Bandes", 240, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im2.insert_layer(col, None, 0)
        for i, c in enumerate([(0.9, 0.1, 0.1), (0.1, 0.7, 0.2), (0.1, 0.2, 0.9)]):
            im2.select_rectangle(Gimp.ChannelOps.REPLACE, i * 80, 0, 80, 120)
            Gimp.context_set_foreground(color(*c))
            col.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im2)
        cl = trace(col, "6-colors;ignore-white=0")
        cx = vxml(cl) if cl else ""
        report(cl is not None and cx.count("<path ") >= 3 and cx.count("<group ") >= 3,
               "Vectoriser : image en couleurs → objets groupés par couleur",
               "%d objets, %d groupes" % (cx.count("<path "), cx.count("<group ")))
        # sélection seulement : le carré seul
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 170, 40, 110, 110)
        sl = trace(logo, "bw-logo", sel=True, live=False)
        sx = vxml(sl) if sl else ""
        Gimp.Selection.none(im)
        report(sl is not None and sx.count("<path ") == 1 and sl.get_parasite("chopgimp-trace") is None,
               "Vectoriser : sélection seulement, sans vectorisation dynamique",
               "%d objets" % sx.count("<path "))
        if vl:
            done, opts = trace_cmd(vl, "options")
            report(done and "threshold" in opts, "Vectorisation dynamique : options relues", opts[:120])
            done, ed = trace_cmd(vl, "edited")
            report(done and ed == "0", "Vectorisation dynamique : objets non modifiés", ed)
            # revectoriser avec d'autres réglages : même calque, parasite à jour
            done, _ = trace_cmd(vl, "retrace:noise=2")
            done2, opts2 = trace_cmd(vl, "options")
            report(done and "noise=2" in opts2.replace(" ", ""), "Vectorisation dynamique : revectoriser",
                   opts2[:120])
            # XCF : le parasite survit, les objets aussi
            xcf = os.path.join(TMP, "vectoriser.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
            imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
            vx = [l for l in imx.get_layers() if isinstance(l, Gimp.VectorLayer) and
                  l.get_parasite("chopgimp-trace") is not None]
            okx = len(vx) == 1 and vxml(vx[0]).count("<path ") >= 2
            report(okx and trace_cmd(vx[0], "edited") == (True, "0"),
                   "Vectorisation dynamique : aller-retour XCF",
                   "%d calques dynamiques" % len(vx))
            # dupliquer garde la vectorisation dynamique
            dup = vl.copy()
            im.insert_layer(dup, None, 0)
            report(dup.get_parasite("chopgimp-trace") is not None,
                   "Vectorisation dynamique : gardée par la copie du calque")
            # décomposer : le parasite part, les objets restent
            n = vxml(vl).count("<path ")
            done, _ = trace_cmd(vl, "expand")
            report(done and vl.get_parasite("chopgimp-trace") is None and
                   vxml(vl).count("<path ") == n,
                   "Vectorisation dynamique : Décomposer", "%d objets" % n)
            imx.delete()
        im.delete()
        im2.delete()
    except Exception:
        report(False, "Vectoriser", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.27.5 : jointures, pixel art agrandi, allègement, vectorisation dynamique qui suit le calque
    try:
        import re, math

        def coords(layer):
            x = vxml(layer)
            nums = []
            for d in re.findall(r' d="([^"]*)"', x):
                nums += [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', d)]
            xs, ys = nums[0::2], nums[1::2]
            return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

        def anchors(layer):
            return sum(d.count("C") + d.count("M") for d in re.findall(r' d="([^"]*)"', vxml(layer)))

        def near(a, b, tol=1.5):
            return all(abs(u - v) <= tol for u, v in zip(a, b))

        def pxa(l, x, y):
            ok_, x0, y0 = l.get_offsets()
            return round(l.get_pixel(x - x0, y - y0).get_rgba_with_space(None)[3] * 255)

        # jointures : un disque rouge sur fond bleu, en mode adjacent (pas de liseré transparent)
        Gimp.context_set_antialias(True)
        ims = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        ls_ = Gimp.Layer.new(ims, "Disque", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(ls_, None, 0)
        Gimp.context_set_background(color(0.1, 0.2, 0.9)); ls_.fill(Gimp.FillType.BACKGROUND)
        ims.select_ellipse(Gimp.ChannelOps.REPLACE, 40, 40, 120, 120)
        Gimp.context_set_foreground(color(0.9, 0.1, 0.1)); ls_.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(ims)
        mins = {}
        for seams in (1, 0):
            v = trace(ls_, "6-colors;ignore-white=0;method=abutting;seams=%d" % seams, live=False)
            if v:
                mins[seams] = min(pxa(v, round(100 + 60 * math.cos(a / 57.3)), round(100 + 60 * math.sin(a / 57.3)))
                                  for a in range(0, 360, 3))
                ims.remove_layer(v)
        report(mins.get(1, 0) >= 250, "Vectoriser : pas de liseré entre formes adjacentes",
               "alpha min. sur le bord %s (sans « jointures » : %s)" % (mins.get(1), mins.get(0)))
        ims.delete()

        # pixel art agrandi 8× (1280 × 960 : plus d'1 Mpx) : tracé à sa vraie taille
        Gimp.context_set_antialias(False)
        Gimp.context_set_interpolation(Gimp.InterpolationType.NONE)
        imp = Gimp.Image.new(160, 120, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "Pixel", 160, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lp.fill(Gimp.FillType.BACKGROUND)
        for i, (c, r) in enumerate([((0.9, 0.2, 0.1), (10, 10, 40, 30)), ((0.1, 0.6, 0.2), (60, 20, 50, 50)),
                                    ((0.2, 0.2, 0.8), (30, 70, 90, 30))]):
            imp.select_ellipse(Gimp.ChannelOps.REPLACE, *r)
            Gimp.context_set_foreground(color(*c)); lp.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imp)
        imp.scale(1280, 960)
        t0 = time.time()
        vp = trace(lp, "pixel-art", live=False)
        dt = time.time() - t0
        b = coords(vp) if vp else (0, 0, 0, 0)
        report(vp is not None and b[2] <= 1280.01 and b[3] <= 960.01 and b[2] > 1000,
               "Vectoriser : pixel art agrandi 8× tracé à sa taille d'origine",
               "%.1f s, %d objets, cadre %s" % (dt, vxml(vp).count("<path ") if vp else 0,
                                                 tuple(round(v) for v in b)))
        # une grande image qui n'est pas du pixel art : refus clair, qui propose potrace
        lp2 = Gimp.Layer.new(imp, "Dégradé", 1280, 960, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp2, None, 0)
        Gimp.context_set_foreground(color(0, 0, 0)); Gimp.context_set_background(color(1, 1, 1))
        lp2.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0.0, True, 0, 0, 1280, 960)
        r = run("chopgimp-image-trace", drawable=lp2, options="pixel-art", **{"selection-only": False, "live": False})
        msg = r.index(1) if r is not None and r.index(0) != Gimp.PDBStatusType.SUCCESS else ""
        report(isinstance(msg, str) and "potrace" in msg, "Vectoriser : pixel art trop grand → message clair",
               str(msg)[:120])
        imp.delete()
        Gimp.context_set_antialias(True)
        Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)

        # allègement : 1500 petites taches de couleur en haute fidélité
        import random
        random.seed(7)
        iml = Gimp.Image.new(1200, 900, Gimp.ImageBaseType.RGB)
        ll = Gimp.Layer.new(iml, "Taches", 1200, 900, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        iml.insert_layer(ll, None, 0)
        Gimp.context_set_background(color(0.5, 0.5, 0.5)); ll.fill(Gimp.FillType.BACKGROUND)
        for i in range(3500):
            iml.select_ellipse(Gimp.ChannelOps.REPLACE, random.randint(-10, 1190), random.randint(-10, 890),
                               random.randint(3, 40), random.randint(3, 40))
            Gimp.context_set_foreground(color(random.random(), random.random(), random.random()))
            ll.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(iml)
        res = {}
        for lighten in (0, 1):
            t0 = time.time()
            v = trace(ll, "photo-high;lighten=%d" % lighten, live=False)
            t1 = time.time()
            if v:
                v.transform_translate(3, 0)          # fluidité : un déplacement
                t2 = time.time()
                res[lighten] = (anchors(v), t1 - t0, t2 - t1)
                iml.remove_layer(v)
        a0, a1 = res.get(0, (0, 0, 0)), res.get(1, (0, 0, 0))
        report(a0[0] > 150000 and 0 < a1[0] < a0[0],
               "Vectoriser : « Alléger les résultats lourds »",
               "%d → %d points d'ancrage ; tracé %.1f → %.1f s ; déplacement %.2f → %.2f s" %
               (a0[0], a1[0], a0[1], a1[1], a0[2], a1[2]))
        iml.delete()

        # vectorisation dynamique : suit l'échelle, le déplacement, le retournement et le recadrage
        imt = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        lt = Gimp.Layer.new(imt, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imt.insert_layer(lt, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lt.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        imt.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120); lt.edit_fill(Gimp.FillType.FOREGROUND)
        imt.select_rectangle(Gimp.ChannelOps.REPLACE, 180, 50, 90, 90); lt.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imt)
        vt = trace(lt, "bw-logo")
        if vt:
            steps = []
            def check(name, expect):
                b1 = coords(vt)
                ed = trace_cmd(vt, "edited")[1]
                done, _ = trace_cmd(vt, "retrace")
                b2 = coords(vt)
                ed2 = trace_cmd(vt, "edited")[1]
                ok = near(b1, expect) and near(b2, expect) and ed == "0" and ed2 == "0" and done
                steps.append(ok)
                report(ok, "Vectorisation dynamique : suit « %s »" % name,
                       "attendu %s, objets %s, revectorisé %s, modifié %s/%s" %
                       (tuple(round(v) for v in expect), tuple(round(v) for v in b1),
                        tuple(round(v) for v in b2), ed, ed2))
            b0 = coords(vt)
            imt.scale(600, 400)
            check("Mettre l'image à l'échelle", tuple(v * 2 for v in b0))
            b0 = coords(vt)
            vt.transform_translate(10, 5)
            check("déplacer le calque", (b0[0] + 10, b0[1] + 5, b0[2] + 10, b0[3] + 5))
            b0 = coords(vt)
            imt.flip(Gimp.OrientationType.HORIZONTAL)
            check("Retourner l'image", (600 - b0[2], b0[1], 600 - b0[0], b0[3]))
            b0 = coords(vt)
            imt.crop(500, 380, 40, 10)
            check("Recadrer l'image", (b0[0] - 40, b0[1] - 10, b0[2] - 40, b0[3] - 10))
            # aller-retour XCF après transformations : toujours « non modifié »
            xcft = os.path.join(TMP, "vectoriser-transforme.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imt, Gio.File.new_for_path(xcft), None)
            imx2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcft))
            vx2 = [l for l in imx2.get_layers() if l.get_parasite("chopgimp-trace") is not None]
            report(len(vx2) == 1 and trace_cmd(vx2[0], "edited")[1] == "0" and
                   vx2[0].get_parasite("chopgimp-trace-matrix") is not None,
                   "Vectorisation dynamique : transformée, aller-retour XCF",
                   "modifié %s" % (trace_cmd(vx2[0], "edited")[1] if vx2 else "-"))
            imx2.delete()
            # en couleurs (couleurs non exactes en flottant), mise à l'échelle 3/4, XCF
            imc = Gimp.Image.new(240, 160, Gimp.ImageBaseType.RGB)
            lc = Gimp.Layer.new(imc, "Couleurs", 240, 160, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            imc.insert_layer(lc, None, 0)
            Gimp.context_set_background(color(0.55, 0.62, 0.23)); lc.fill(Gimp.FillType.BACKGROUND)
            imc.select_ellipse(Gimp.ChannelOps.REPLACE, 30, 30, 100, 90)
            Gimp.context_set_foreground(color(0.31, 0.12, 0.67)); lc.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(imc)
            vc = trace(lc, "6-colors;ignore-white=0")
            imc.scale(180, 120)
            xcfc = os.path.join(TMP, "vectoriser-couleurs.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imc, Gio.File.new_for_path(xcfc), None)
            imx3 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcfc))
            vx3 = [l for l in imx3.get_layers() if l.get_parasite("chopgimp-trace") is not None]
            report(vc is not None and len(vx3) == 1 and trace_cmd(vx3[0], "edited")[1] == "0",
                   "Vectorisation dynamique : couleurs, mise à l'échelle 3/4, aller-retour XCF",
                   "modifié %s" % (trace_cmd(vx3[0], "edited")[1] if vx3 else "-"))
            imx3.delete()
            imc.delete()
            # une vraie modification reste détectée
            x = vxml(vt)
            run("chopgimp-vobjects-set-xml", layer=vt, xml=x.replace('color="0 0 0 1"', 'color="1 0 0 1"', 1))
            report(trace_cmd(vt, "edited")[1] == "1", "Vectorisation dynamique : modification détectée après transformations")
        imt.delete()
    except Exception:
        report(False, "Vectoriser 3.27.5", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.27.6 : outil Largeur (profils asymétriques, enregistrés), Distorsion d'objets,
    # filet anti-jointures qui suit le fond, vectorisation dynamique déplacée par l'outil Chemin
    try:
        import re

        def alpha_sum(layer):
            buf = layer.get_buffer()
            rect = buf.get_extent()
            data = buf.get(rect, 1.0, "A u8", Gegl.AbyssPolicy.NONE)
            return sum(data) / 255.0

        imw = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bgw = Gimp.Layer.new(imw, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imw.insert_layer(bgw, None, 0)
        pw = Gimp.Path.new(imw, "Deux")
        imw.insert_path(pw, None, 0)
        pw.bezier_stroke_new_ellipse(100, 150, 50, 40, 0)
        pw.bezier_stroke_new_ellipse(280, 150, 60, 50, 0)
        vw = Gimp.VectorLayer.new(imw, pw)
        imw.insert_layer(vw, None, 0)
        vw.set_enable_fill(False); vw.set_enable_stroke(True); vw.set_stroke_width(8)
        vw.refresh()
        imw.set_selected_layers([vw])

        ocmd = functools.partial(vcmd, imw)

        ocmd("split-new")
        ocmd("select-all")
        a_uni = alpha_sum(vw)
        ok_sym = ocmd("width-profile:0:1,0.5:3,1:1")
        a_sym = alpha_sum(vw)
        ok_asym = ocmd("width-profile:0:1,0.5:3/0.5,1:1")
        a_asym = alpha_sum(vw)
        x = vxml(vw)
        report(ok_sym and ok_asym and 'profile="0:1,0.5:3/0.5,1:1"' in x and a_uni < a_asym < a_sym,
               "Outil Largeur : profil asymétrique (un côté plus large)",
               "encre uniforme %d, asymétrique %d, symétrique %d" % (a_uni, a_asym, a_sym))
        ok_save = ocmd("save-profile:Test smoke")
        pf = os.path.join(Gimp.directory(), "chopgimp-width-profiles")
        txt = open(pf).read() if os.path.exists(pf) else ""
        report(ok_save and "Test smoke=0:1,0.5:3/0.5,1:1" in txt, "Outil Largeur : profil enregistré",
               txt.strip()[:80])
        ocmd("width-profile:uniform")

        # Déformation : les 15 styles, la distorsion reste modifiable et part dans le XML aplati
        styles = ["arc", "arc-lower", "arc-upper", "arch", "bulge", "shell-lower", "shell-upper", "flag",
                  "wave", "fish", "rise", "fisheye", "inflate", "squeeze", "twist"]
        b0 = (vw.get_offsets()[1:], vw.get_width(), vw.get_height())
        changed = []
        for st in styles:
            if ocmd("distort-warp:%s:60:0:0:0" % st):
                changed.append(alpha_sum(vw) != a_uni or
                               (vw.get_offsets()[1:], vw.get_width(), vw.get_height()) != b0)
            ocmd("distort-release")
        report(len(changed) == 15 and all(changed), "Distorsion : 15 déformations",
               "%d/%d appliquées et visibles" % (sum(changed), len(changed)))
        ocmd("distort-warp:arc:50:20:0:1")
        x = vxml(vw)
        report("type=distort" in x and "d-effective=" in x and "vertical=1" in x,
               "Distorsion : gardée dans les objets (modifiable), tracé aplati pour l'export")
        ocmd("distort-release")

        # Enveloppe à maille : un point tiré vers la gauche agrandit le calque
        w0, ox0 = vw.get_width(), vw.get_offsets()[1]
        ok_m = ocmd("distort-mesh:2:3") and ocmd("distort-mesh-point:0:-0.3:0")
        report(ok_m and vw.get_offsets()[1] < ox0 - 20, "Distorsion : enveloppe à maille, point déplacé",
               "x %d → %d" % (ox0, vw.get_offsets()[1]))
        ocmd("distort-release")
        # Distorsion libre : coin haut droit tiré vers la droite
        ok_f = ocmd("distort-free") and ocmd("distort-mesh-point:1:0.3:0")
        report(ok_f and vw.get_width() > w0 + 20, "Distorsion libre : 4 coins",
               "largeur %d → %d" % (w0, vw.get_width()))
        # XCF : la distorsion survit
        xcfw = os.path.join(TMP, "distorsion.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imw, Gio.File.new_for_path(xcfw), None)
        imwx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcfw))
        vwx = [l for l in imwx.get_layers() if isinstance(l, Gimp.VectorLayer)]
        report(len(vwx) == 1 and "type=distort" in vxml(vwx[0]) and vwx[0].get_width() == vw.get_width(),
               "Distorsion : aller-retour XCF", "largeur %s" % (vwx[0].get_width() if vwx else "-"))
        imwx.delete()
        # Décomposer : la forme distordue devient le tracé, plus d'effet
        wd = vw.get_width()
        ok_e = ocmd("distort-expand")
        x = vxml(vw)
        report(ok_e and "distort" not in x and abs(vw.get_width() - wd) <= 2 and x.count("<path ") == 2,
               "Distorsion : Décomposer", "largeur %d → %d" % (wd, vw.get_width()))
        # d'après l'objet du dessus : 2 objets → 1 objet dans l'enveloppe du second
        ocmd("select-all")
        ok_t = ocmd("distort-top")
        x = vxml(vw)
        report(ok_t and x.count("<path ") == 1 and "mode=mesh" in x,
               "Distorsion : créer d'après l'objet du dessus", "%d objet(s)" % x.count("<path "))
        imw.delete()

        # pixel art : le filet anti-jointures suit le fond
        imp = Gimp.Image.new(16, 16, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "Pixels", 16, 16, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lp.fill(Gimp.FillType.BACKGROUND)
        imp.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 6, 6)
        Gimp.context_set_foreground(color(1, 0, 0)); lp.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imp)
        r = run("chopgimp-image-trace", drawable=lp, options="pixel-art;ignore-white=0",
                **{"selection-only": False, "live": False})
        vp = r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
        x = vxml(vp) if vp else ""
        # le fond rouge seul passe au vert (comme dans le panneau Aspect)
        m = re.search(r'<fill type="color" color="1 0 0 1"/>', x)
        x2 = x[:m.start()] + '<fill type="color" color="0 1 0 1"/>' + x[m.end():] if m else x
        if vp:
            run("chopgimp-vobjects-set-xml", layer=vp, xml=x2)
        x3 = vxml(vp) if vp else ""
        report("follow-fill" in x and m is not None and
               re.search(r'<stroke type="color" color="0 1 0 1"[^>]*follow-fill', x3) is not None,
               "Vectoriser : le filet anti-jointures suit le fond", "%d objets" % x.count("<path "))
        imp.delete()

        # vectorisation dynamique : objets déplacés ensemble (outil Chemin), sans la matrice
        imv = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        lv = Gimp.Layer.new(imv, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imv.insert_layer(lv, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lv.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        imv.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120); lv.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imv)
        r = run("chopgimp-image-trace", drawable=lv, options="bw-logo", **{"selection-only": False, "live": True})
        vv = r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
        if vv:
            def box(layer):
                nums = []
                for d in re.findall(r' d="([^"]*)"', vxml(layer)):
                    nums += [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', d)]
                return (min(nums[0::2]), min(nums[1::2]), max(nums[0::2]), max(nums[1::2]))

            def shift(m):
                vals = [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', m.group(1))]
                out, k = [], 0
                def rep(mm):
                    nonlocal k
                    v = float(mm.group(0)) + (12 if k % 2 == 0 else 7)
                    k += 1
                    return repr(v)
                return ' d="%s"' % re.sub(r'-?[0-9.]+(?:e-?[0-9]+)?', rep, m.group(1))

            b1 = box(vv)
            run("chopgimp-vobjects-set-xml", layer=vv, xml=re.sub(r' d="([^"]*)"', shift, vxml(vv)))
            r1 = run("chopgimp-image-trace-command", layer=vv, command="edited")
            ed = r1.index(2) if r1 is not None else "?"
            run("chopgimp-image-trace-command", layer=vv, command="retrace")
            b2 = box(vv)
            okv = ed == "0" and all(abs(b2[i] - b1[i] - (12 if i % 2 == 0 else 7)) <= 1.5 for i in range(4))
            report(okv, "Vectorisation dynamique : suit un déplacement des objets (outil Chemin)",
                   "modifié %s, %s → %s" % (ed, tuple(round(v) for v in b1), tuple(round(v) for v in b2)))
        else:
            report(False, "Vectorisation dynamique : suit un déplacement des objets (outil Chemin)", "pas de tracé")
        imv.delete()
    except Exception:
        report(False, "3.27.6", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.1 : Peinture dynamique et Symboles
    try:
        import re

        iml = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        bgl = Gimp.Layer.new(iml, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        iml.insert_layer(bgl, None, 0)
        pl = Gimp.Path.new(iml, "Croix")
        iml.insert_path(pl, None, 0)
        s0 = pl.bezier_stroke_new_moveto(50, 50)
        for x, y in [(250, 50), (250, 250), (50, 250)]:
            pl.bezier_stroke_lineto(s0, x, y)
        pl.stroke_close(s0)
        s1 = pl.bezier_stroke_new_moveto(50, 150); pl.bezier_stroke_lineto(s1, 250, 150)
        s2 = pl.bezier_stroke_new_moveto(150, 50); pl.bezier_stroke_lineto(s2, 150, 250)
        vl2 = Gimp.VectorLayer.new(iml, pl)
        iml.insert_layer(vl2, None, 0)
        vl2.set_enable_fill(False); vl2.set_enable_stroke(True); vl2.set_stroke_width(2)
        vl2.refresh()
        iml.set_selected_layers([vl2])

        lcmd = functools.partial(vcmd, iml)

        lcmd("split-new"); lcmd("select-all")
        ok_mk = lcmd("livepaint-make")
        x = vxml(vl2)
        nf = x.count('livepaint="face"')
        report(ok_mk and 'livepaint="group' in x and nf == 4 and x.count('livepaint="edge') >= 8,
               "Peinture dynamique : 4 zones et les segments d'un rectangle coupé par une croix",
               "%d zones, %d segments" % (nf, x.count('livepaint="edge')))
        ok_f = lcmd("livepaint-fill:100:100:#ff0000")
        p1 = rgba_at(vl2, 100, 100); p2 = rgba_at(vl2, 200, 100)
        report(ok_f and p1[:3] == (255, 0, 0) and p1[3] == 255 and p2[3] == 0,
               "Peinture dynamique : le pot remplit une seule zone", "%s / %s" % (p1, p2))
        ok_s = lcmd("livepaint-stroke:150:100:#0000ff")
        report(ok_s and 'color="0 0 1 1"' in vxml(vl2), "Peinture dynamique : peindre un segment")

        # la ligne verticale bouge (-30 px) : les zones suivent, le rouge reste à sa zone
        x = vxml(vl2)
        src = x.index('livepaint="sources"')
        # le sous-chemin vertical x = 150 passe à x = 120 (dans le groupe masqué des tracés)
        def mv(m):
            d = m.group(0)
            return re.sub(r'M 150 50 C 150 50 150 250 150 250', 'M 120 50 C 120 50 120 250 120 250', d)
        x2 = x[:src] + re.sub(r' d="[^"]*"', mv, x[src:])
        report(x2 != x, "Peinture dynamique : tracé vertical trouvé pour le déplacer")
        run("chopgimp-vobjects-set-xml", layer=vl2, xml=x2)
        x3 = vxml(vl2)
        q1 = rgba_at(vl2, 80, 100); q2 = rgba_at(vl2, 135, 100)
        report(x3.count('livepaint="face"') == 4 and q1[:3] == (255, 0, 0) and q1[3] == 255 and q2[3] == 0,
               "Peinture dynamique : les zones suivent un tracé déplacé", "%s / %s" % (q1, q2))
        lcmd("livepaint-select:80:100")
        ok_g = lcmd("livepaint-gap:5")
        report(ok_g and "gap=5" in vxml(vl2), "Peinture dynamique : options d'écarts")

        xcf = os.path.join(TMP, "peinture-dynamique.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, iml, Gio.File.new_for_path(xcf), None)
        imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        vx = [l for l in imx.get_layers() if l.is_vector_layer()]
        xx = vxml(vx[0]) if vx else ""
        report(xx.count('livepaint="face"') == 4 and 'color="1 0 0 1"' in xx,
               "Peinture dynamique : aller-retour XCF")
        imx.delete()

        lcmd("livepaint-select:80:100")
        ok_e = lcmd("livepaint-expand")
        xe = vxml(vl2)
        report(ok_e and "livepaint" not in xe and 'color="1 0 0 1"' in xe,
               "Peinture dynamique : décomposer", "%d objets" % xe.count("<path "))
        iml.delete()

        # Symboles
        ims = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bgs = Gimp.Layer.new(ims, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(bgs, None, 0)
        ps = Gimp.Path.new(ims, "Fleur")
        ims.insert_path(ps, None, 0)
        ps.bezier_stroke_new_ellipse(60, 60, 30, 20, 0)
        ps.bezier_stroke_new_ellipse(120, 60, 20, 30, 0)
        vs = Gimp.VectorLayer.new(ims, ps)
        ims.insert_layer(vs, None, 0)
        vs.set_enable_fill(True); vs.set_enable_stroke(False)
        vs.refresh()
        ims.set_selected_layers([vs])

        scmd = functools.partial(vcmd, ims)

        scmd("split-new"); scmd("select-all")
        ok_n = scmd("symbol-new:Fleur")
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        report(ok_n and 'name="Fleur"' in ptxt and 'symbol="s1"' in vxml(vs),
               "Symboles : nouveau symbole (définition dans l'image, première occurrence)")
        ok_p = scmd("symbol-place:s1")
        xs = vxml(vs)
        report(ok_p and xs.count('symbol="s1"') == 2, "Symboles : placer une occurrence",
               "%d occurrence(s)" % xs.count('symbol="s1"'))
        # modifier une occurrence hors de « Modifier le symbole » : elle seule quitte le symbole
        m = re.search(r'<fill type="color" color="[^"]*"', xs)
        xs_out = xs[:m.start()] + '<fill type="color" color="0 0 1 1"' + xs[m.end():] if m else xs
        run("chopgimp-vobjects-set-xml", layer=vs, xml=xs_out)
        xo = vxml(vs)
        report(xo.count('symbol="s1"') == 1 and xo.count('color="0 0 1 1"') == 1,
               "Symboles : une occurrence modifiée hors du mode « Modifier le symbole » quitte le symbole",
               "%d occurrence(s)" % xo.count('symbol="s1"'))
        run("chopgimp-vobjects-set-xml", layer=vs, xml=xs)
        # dans « Modifier le symbole » (occurrence ouverte, ses objets sélectionnés) : un
        # alignement de ses objets change le symbole et l'autre occurrence suit
        par = ims.get_parasite("chopgimp-symbols")
        p_before = bytes(par.get_data()).decode() if par else ""
        ok_ed = scmd("symbol-edit:s1")
        ok_al = scmd("align-left")
        xs3 = vxml(vs)
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        occs = re.findall(r'<group [^>]*symbol="s1"[^>]*>(.*?)</group>', xs3, re.S)
        occs = [re.sub(r' id="[0-9]+"', "", o) for o in occs]
        report(ok_ed and ok_al and len(occs) == 2 and occs[0] == occs[1] and ptxt != p_before,
               "Symboles : modifier le symbole met à jour toutes les occurrences",
               "%d occurrence(s), symbole %s" % (len(occs), "modifié" if ptxt != p_before else "inchangé"))
        xcf = os.path.join(TMP, "symboles.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, ims, Gio.File.new_for_path(xcf), None)
        imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        px2 = imx.get_parasite("chopgimp-symbols")
        vx = [l for l in imx.get_layers() if l.is_vector_layer()]
        report(px2 is not None and vx and vxml(vx[0]).count('symbol="s1"') == 2,
               "Symboles : aller-retour XCF")
        imx.delete()
        run("chopgimp-vobjects-set-xml", layer=vs, xml=vxml(vs))   # sort de l'occurrence ouverte
        scmd("select-all")
        ok_b = scmd("symbol-break")
        report(ok_b and vxml(vs).count('symbol="s1"') == 0, "Symboles : rompre le lien")
        # import SVG : <symbol> / <use> → symbole et occurrences
        svgp = os.path.join(TMP, "symboles.svg")
        open(svgp, "w").write('<svg xmlns="http://www.w3.org/2000/svg" '
                              'xmlns:xlink="http://www.w3.org/1999/xlink" width="200" height="100">'
                              '<defs><symbol id="carre"><rect x="0" y="0" width="30" height="30" '
                              'fill="#00ff00"/></symbol></defs>'
                              '<use xlink:href="#carre" x="10" y="10"/>'
                              '<use xlink:href="#carre" x="120" y="40"/></svg>')
        imsv = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(svgp))
        psv = imsv.get_parasite("chopgimp-symbols")
        tsv = bytes(psv.get_data()).decode() if psv else ""
        vsv = [l for l in imsv.get_layers() if l.is_vector_layer()]
        nsv = sum(vxml(l).count('symbol="svg-carre"') for l in vsv)
        report('id="svg-carre"' in tsv and nsv == 2, "Symboles : import SVG <symbol> / <use>",
               "%d occurrence(s)" % nsv)
        imsv.delete()
        ok_d = scmd("symbol-delete:s1")
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        report(ok_d and "<symbol " not in ptxt, "Symboles : supprimer")
        ims.delete()
    except Exception:
        report(False, "3.28.1", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.2 : petits défauts (contours à l'échelle, sélection d'objets
    # dans le XCF, convertir en maille, décomposer seulement la
    # distorsion, ombre en mode Produit pixellisée en calque)
    try:
        import re

        im3 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        bg3 = Gimp.Layer.new(im3, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im3.insert_layer(bg3, None, 0)
        p3 = Gimp.Path.new(im3, "Rect")
        im3.insert_path(p3, None, 0)
        s3 = p3.bezier_stroke_new_moveto(50, 50)
        for x, y in [(150, 50), (150, 150), (50, 150)]:
            p3.bezier_stroke_lineto(s3, x, y)
        p3.stroke_close(s3)
        vl3 = Gimp.VectorLayer.new(im3, p3)
        im3.insert_layer(vl3, None, 0)
        vl3.set_enable_fill(True); vl3.set_enable_stroke(True); vl3.set_stroke_width(4)
        vl3.refresh()
        im3.set_selected_layers([vl3])

        c3 = functools.partial(vcmd, im3)

        c3("split-new"); c3("select-all")
        ws = lambda: [float(v) for v in re.findall(r'<stroke[^>]*?\swidth="([0-9.]+)"', vxml(vl3))]
        w0 = ws()
        c3("scale-strokes:0"); ok_sc = c3("scale-objects:2")
        w1 = ws()
        c3("scale-strokes:1"); c3("scale-objects:0.5")
        w2 = ws()
        report(ok_sc and w0 and w1 and abs(w1[0] - w0[0] / 2) < 1e-6 and abs(w2[0] - w1[0]) < 1e-6,
               "Contours à l'échelle : option décochée, épaisseur conservée",
               "%s → %s → %s" % (w0[:1], w1[:1], w2[:1]))

        # sélection d'objets gardée par le XCF
        x3p = os.path.join(TMP, "sel328.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im3, Gio.File.new_for_path(x3p), None)
        im3b = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(x3p))
        lb = [l for l in im3b.get_layers() if l.is_vector_layer()][0]
        pb = lb.get_parasite("chopgimp-vobjects")
        tb = bytes(pb.get_data()).decode() if pb else ""
        msel = re.search(r'selection="([0-9 ]*)"', tb)
        report(bool(msel and msel.group(1).strip()), "Sélection d'objets gardée par le XCF",
               msel.group(0) if msel else "aucune")
        im3b.delete()

        # Déformation → Convertir en maille
        c3("select-all")
        ok_w = c3("distort-warp:arc:50")
        ok_m = c3("distort-to-mesh")
        xm = vxml(vl3)
        report(ok_w and ok_m and "mode=mesh" in xm and "mode=warp" not in xm,
               "Convertir la déformation en maille")

        # Décomposer : la distorsion seulement, les autres effets restent
        c3("distort-release")
        o_lpe = run("chopgimp-vobjects-command", image=im3, command="distort-warp:flag:40")
        xs = vxml(vl3)
        # un effet vivant ajouté à la main (zigzag) sous la distorsion
        xs2 = xs.replace("<lpe>", "<lpe>[9]\ntype=roughen\nsize=2\nseed=1\n", 1)
        ok_set = run("chopgimp-vobjects-set-xml", layer=vl3, xml=xs2) if xs2 != xs else None
        c3("select-all")
        ok_e = c3("distort-expand")
        xe = vxml(vl3)
        report(ok_e and "distort" not in xe and ("roughen" in xe or xs2 == xs),
               "Décomposer : seulement la distorsion",
               "effet restant : %s" % ("roughen" in xe))
        im3.delete()

        # Ombre portée en mode Produit : pixelliser → un calque en Produit
        im4 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        b4 = Gimp.Layer.new(im4, "Fond", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im4.insert_layer(b4, None, 0)
        l4 = Gimp.Layer.new(im4, "Forme", 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im4.insert_layer(l4, None, 0)
        l4.fill(Gimp.FillType.TRANSPARENT)
        im4.select_rectangle(Gimp.ChannelOps.REPLACE, 60, 60, 60, 60)
        Gimp.context_set_foreground(Gegl.Color.new("red"))
        l4.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im4)
        f4 = Gimp.DrawableFilter.new(l4, "gegl:dropshadow", "Ombre portée")
        cf = f4.get_config()
        cf.set_property("x", 10.0); cf.set_property("y", 10.0)
        try:
            cf.set_property("blend-mode", "multiply")
        except Exception:
            pass
        f4.set_blend_mode(Gimp.LayerMode.REPLACE)
        f4.update()
        l4.append_filter(f4)
        l4.merge_filters()
        modes = [(l.get_name(), l.get_mode()) for l in im4.get_layers()]
        report(len(modes) == 3 and any(m == Gimp.LayerMode.MULTIPLY for _, m in modes),
               "Pixelliser : l'ombre en Produit devient un calque en Produit",
               ", ".join("%s/%s" % (n, m.value_nick if hasattr(m, "value_nick") else m) for n, m in modes))
        im4.delete()
    except Exception:
        report(False, "3.28.2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.3 : croix de la brosse, Sélection rapide, Lasso magnétique,
    # boîte à outils par familles
    try:
        try:
            v = Gimp.gimprc_query("brush-crosshair")
        except Exception as e:
            v = "erreur : %s" % e
        report(str(v).strip() in ("0", "always"),
               "Croix au centre de la brosse : Toujours par défaut", "valeur : %s" % v)
        # l'opération doit exister dans le cœur de GIMP (outil enregistré
        # seulement si gegl_has_operation) : un filtre inconnu est refusé
        imq = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
        lq = Gimp.Layer.new(imq, "q", 64, 64, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imq.insert_layer(lq, None, 0)
        try:
            fq = Gimp.DrawableFilter.new(lq, "gegl:paint-select", "test")
            okq = fq is not None
        except Exception as e:
            okq = False
        imq.delete()
        report(okq, "Sélection rapide : opération gegl:paint-select présente")
        rc = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        order = [rc.find('"gimp-%s-tool"' % t) for t in
                 ("move", "magnetic-lasso", "paint-select", "paintbrush", "eraser",
                  "heal", "clone", "path", "shape", "live-paint-bucket", "width", "zoom")]
        report(all(p >= 0 for p in order) and order == sorted(order),
               "Boîte à outils par familles (Lasso magnétique, Sélection rapide, Gomme sous le pinceau…)",
               "positions : %s" % order)
        report('(active-tool "gimp-magnetic-lasso-tool")' in rc,
               "Lasso magnétique : outil affiché du groupe L")
    except Exception:
        report(False, "3.28.3", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.0 (vectoriel « complet », blocs 1 et 2) : angles dynamiques,
    # Ciseaux, Jonction, Cutter, objet clé, Aligner sur, Répéter la
    # transformation, Transformer chaque, panneau Transformation
    try:
        import re

        im9 = Gimp.Image.new(320, 320, Gimp.ImageBaseType.RGB)
        b9 = Gimp.Layer.new(im9, "Fond", 320, 320, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im9.insert_layer(b9, None, 0)
        p9 = Gimp.Path.new(im9, "Formes")
        im9.insert_path(p9, None, 0)
        for pts9, closed in [([(50, 50), (150, 50), (150, 150), (50, 150)], True),
                             ([(200, 50), (280, 50), (280, 130), (200, 130)], True),
                             ([(20, 250), (100, 250)], False),
                             ([(103, 250), (180, 250)], False)]:
            st9 = p9.bezier_stroke_new_moveto(*pts9[0])
            for x, y in pts9[1:]:
                p9.bezier_stroke_lineto(st9, x, y)
            if closed:
                p9.stroke_close(st9)
        vl9 = Gimp.VectorLayer.new(im9, p9)
        im9.insert_layer(vl9, None, 0)
        vl9.set_enable_fill(True); vl9.set_enable_stroke(True); vl9.set_stroke_width(2)
        vl9.refresh()
        im9.set_selected_layers([vl9])

        c9 = functools.partial(vcmd, im9)

        n9 = lambda: vxml(vl9).count("<path ")
        c9("split-new")
        n0 = n9()

        c9("select-all")
        ok_c = c9("corners:8:round")
        x_c = vxml(vl9)
        ok_c0 = c9("corners:0")
        report(ok_c and "type=corners" in x_c and "type=corners" not in vxml(vl9),
               "Angles dynamiques : ajoutés puis retirés", "%d objets" % n0)

        ok_cut = c9("cut-at:60:250")
        n_cut = n9()
        ok_join = c9("join-at:101.5:250:6")
        n_join = n9()
        report(ok_cut and n_cut == n0 + 1 and ok_join and n_join == n0,
               "Ciseaux puis Jonction", "%d → %d → %d objets" % (n0, n_cut, n_join))

        c9("select-none")
        ok_k = c9("knife:100:30:100:170")
        report(ok_k and n9() == n0 + 1, "Cutter : le carré tranché en deux", "%d objets" % n9())

        c9("select-all")
        ok_key = c9("key:0")
        ok_al = c9("align-left")
        ok_to = c9("align-to:artboard") and c9("key-none") and c9("align-top")
        c9("align-to:selection")
        report(ok_key and ok_al and ok_to, "Objet clé et « Aligner sur le plan de travail »")

        c9("select-all")
        n_sel = n9()
        ok_rec = c9("transform-record:1:0:0:1:10:0:1")
        ok_again = c9("transform-again")
        report(ok_rec and ok_again and n9() == 2 * n_sel,
               "Répéter la transformation (copie)", "%d → %d objets" % (n_sel, n9()))

        ok_each = c9("transform-each:150:150:0:0:30:0:0:4:1")
        report(ok_each and n9() > 2 * n_sel, "Transformer chaque (copie)", "%d objets" % n9())

        c9("select-all")
        ok_box = c9("box:0:10:10:120:120:15:0")
        ok_flip = c9("flip-h:4")
        report(ok_box and ok_flip, "Panneau Transformation : taille, angle, retournement")
        im9.delete()

        sysconf = Gimp.sysconf_directory()
        toolrc = os.path.join(sysconf, "toolrc")
        tr = open(toolrc).read() if os.path.exists(toolrc) else ""
        report(all(t in tr for t in ["gimp-curvature-tool", "gimp-vpencil-tool", "gimp-vsmooth-tool",
                                     "gimp-vscissors-tool", "gimp-vknife-tool", "gimp-vjoin-tool"]),
               "Outils Courbure, Crayon, Lissage, Ciseaux, Cutter, Jonction dans la boîte à outils")
    except Exception:
        report(False, "3.29.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.1 (vectoriel « complet », bloc 3 « couleur et matière ») :
    # Transition, filet de dégradé, dégradé libre, dégradé du contour,
    # masque d'opacité, motifs vectoriels
    try:
        im10 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b10 = Gimp.Layer.new(im10, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im10.insert_layer(b10, None, 0)
        p10 = Gimp.Path.new(im10, "Formes")
        im10.insert_path(p10, None, 0)
        for pts10 in [[(20, 20), (80, 20), (80, 80), (20, 80)],
                      [(300, 20), (380, 20), (380, 100), (300, 100)],
                      [(20, 180), (140, 180), (140, 280), (20, 280)],
                      [(60, 200), (200, 200), (200, 260), (60, 260)]]:
            st10 = p10.bezier_stroke_new_moveto(*pts10[0])
            for x, y in pts10[1:]:
                p10.bezier_stroke_lineto(st10, x, y)
            p10.stroke_close(st10)
        vl10 = Gimp.VectorLayer.new(im10, p10)
        im10.insert_layer(vl10, None, 0)
        vl10.set_enable_fill(True); vl10.set_enable_stroke(True); vl10.set_stroke_width(2)
        vl10.refresh()
        im10.set_selected_layers([vl10])

        c10 = functools.partial(vcmd, im10)

        c10("split-new")

        # Transition entre les quatre carrés (objets clés, dans l'ordre)
        ok_s = c10("select-at:50:50")
        c10("select-all")
        n_all = vxml(vl10).count("<path ")
        ok_b = c10("blend-make")
        x_b = vxml(vl10)
        ok_st = c10("blend-steps:5")
        x_s = vxml(vl10)
        report(ok_s and ok_b and 'blend="blend' in x_b and ok_st and
               x_s.count('blend="step"') == 5 * (n_all - 1),
               "Transition : étapes générées puis 5 étapes par paire",
               "%d objets clés, %d étapes" % (n_all, x_s.count('blend="step"')))
        ok_rv = c10("blend-reverse")
        ok_ex = c10("blend-expand")
        x_e = vxml(vl10)
        report(ok_rv and ok_ex and "blend=" not in x_e and x_e.count("<path ") == n_all + 5 * (n_all - 1),
               "Transition : inverser puis décomposer", "%d objets" % x_e.count("<path "))
        im10.delete()

        # Filet, dégradé libre, dégradé du contour, masque d'opacité, motif
        im11 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b11 = Gimp.Layer.new(im11, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im11.insert_layer(b11, None, 0)
        p11 = Gimp.Path.new(im11, "Formes")
        im11.insert_path(p11, None, 0)
        for pts11 in [[(20, 20), (120, 20), (120, 120), (20, 120)],
                      [(60, 60), (180, 60), (180, 180), (60, 180)],
                      [(250, 20), (380, 20), (380, 150), (250, 150)],
                      [(250, 200), (300, 200), (300, 250), (250, 250)]]:
            st11 = p11.bezier_stroke_new_moveto(*pts11[0])
            for x, y in pts11[1:]:
                p11.bezier_stroke_lineto(st11, x, y)
            p11.stroke_close(st11)
        vl11 = Gimp.VectorLayer.new(im11, p11)
        im11.insert_layer(vl11, None, 0)
        vl11.set_enable_fill(True); vl11.set_enable_stroke(True); vl11.set_stroke_width(3)
        vl11.refresh()
        im11.set_selected_layers([vl11])

        c11 = functools.partial(vcmd, im11)

        c11("split-new")

        ok_sel = c11("select-at:300:80")
        ok_m = c11("mesh-make:2:3:1:0.8")
        ok_mi = c11("mesh-insert:0.5:0.5:#ff0000")
        x_m = vxml(vl11)
        report(ok_sel and ok_m and 'type="mesh"' in x_m and ok_mi and 'material="3 4;' in x_m,
               "Filet de dégradé : créé (2 × 3) puis une rangée et une colonne ajoutées")

        c11("select-at:275:225")
        ok_f = c11("freeform-make")
        ok_g = c11("stroke-gradient:1")
        x_f = vxml(vl11)
        report(ok_f and 'type="freeform"' in x_f and ok_g and 'stroke-gradient="1"' in x_f,
               "Dégradé libre et dégradé le long du contour")

        # masque d'opacité : les deux carrés qui se chevauchent
        c11("select-none")
        c11("select-all")
        ok_om = c11("opmask-make")
        x_o = vxml(vl11)
        ok_ot = c11("opmask-toggle:4")
        x_o2 = vxml(vl11)
        ok_or = c11("opmask-release")
        report(ok_om and 'opmask="3"' in x_o and ok_ot and 'opmask="7"' in x_o2 and ok_or and
               "opmask=" not in vxml(vl11),
               "Masque d'opacité : créé (découpe), inversé, libéré")

        # motif : le petit carré devient un motif, appliqué au grand
        c11("select-at:275:225")
        ok_pm = c11("pattern-make:Damier")
        c11("select-at:300:80")
        ok_pa = c11("pattern-apply:Damier")
        ok_pt = c11("pattern-type:hex")
        x_p = vxml(vl11)
        report(ok_pm and ok_pa and 'type="vpattern"' in x_p and ok_pt and "type=hex" in x_p,
               "Motif vectoriel : créé, appliqué, pavage hexagonal")

        # rendu : le calque n'est pas vide après tout ça
        vl11.refresh() if hasattr(vl11, "refresh") else None
        report(vl11.get_width() > 0 and vl11.get_height() > 0, "Rendu des matières (calque non vide)")
        im11.delete()

        # finition 3.29.1 : transition qui suit un tracé de base, Cutter
        # sur un tracé ouvert
        import re as re12
        im12 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b12 = Gimp.Layer.new(im12, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im12.insert_layer(b12, None, 0)
        p12 = Gimp.Path.new(im12, "Formes")
        im12.insert_path(p12, None, 0)
        for pts12, closed12 in [([(20, 100), (60, 100), (60, 140), (20, 140)], True),
                                ([(320, 100), (360, 100), (360, 140), (320, 140)], True),
                                ([(40, 120), (190, 20), (340, 120)], False)]:
            st12 = p12.bezier_stroke_new_moveto(*pts12[0])
            for x, y in pts12[1:]:
                p12.bezier_stroke_lineto(st12, x, y)
            if closed12:
                p12.stroke_close(st12)
        vl12 = Gimp.VectorLayer.new(im12, p12)
        im12.insert_layer(vl12, None, 0)
        vl12.set_enable_fill(True); vl12.set_enable_stroke(True); vl12.set_stroke_width(2)
        vl12.refresh()
        im12.set_selected_layers([vl12])

        c12 = functools.partial(vcmd, im12)

        c12("split-new")
        ok12 = c12("select-at:25:105") and c12("select-add-at:355:105") and c12("blend-make")
        c12("blend-steps:3")
        ok12s = c12("select-at:25:105") and c12("select-add-at:190:20") and c12("blend-spine")
        x12 = vxml(vl12)
        ys12 = []
        for blk in re12.findall(r'blend="step"[^>]*d="([^"]*)"', x12):
            nums = [float(t) for t in re12.findall(r'-?[0-9.]+', blk)]
            ys12 += nums[1::2]
        report(ok12 and ok12s and "spine=" in x12 and ys12 and min(ys12) < 80,
               "Transition : remplacer le tracé de base (les étapes suivent la courbe)",
               "y min des étapes : %s" % (min(ys12) if ys12 else "—"))
        im12.delete()

        im13 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        b13 = Gimp.Layer.new(im13, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im13.insert_layer(b13, None, 0)
        p13 = Gimp.Path.new(im13, "Trait")
        im13.insert_path(p13, None, 0)
        st13 = p13.bezier_stroke_new_moveto(20, 150)
        p13.bezier_stroke_lineto(st13, 280, 150)
        vl13 = Gimp.VectorLayer.new(im13, p13)
        im13.insert_layer(vl13, None, 0)
        vl13.set_enable_fill(False); vl13.set_enable_stroke(True); vl13.set_stroke_width(4)
        vl13.refresh()
        im13.set_selected_layers([vl13])
        run("chopgimp-vobjects-command", image=im13, command="split-new")
        run("chopgimp-vobjects-command", image=im13, command="select-all")
        r13 = run("chopgimp-vobjects-command", image=im13, command="knife:150:50:150:250")
        x13 = vxml(vl13)
        report(r13 is not None and r13.index(0) == Gimp.PDBStatusType.SUCCESS and
               x13.count("<path ") == 2,
               "Cutter : un tracé ouvert tranché en deux", "%d objets" % x13.count("<path "))
        im13.delete()

        sysconf = Gimp.sysconf_directory()
        toolrc = os.path.join(sysconf, "toolrc")
        tr = open(toolrc).read() if os.path.exists(toolrc) else ""
        report("gimp-vmesh-tool" in tr and "gimp-vblend-tool" in tr,
               "Outils Filet et Transition dans la boîte à outils")
    except Exception:
        report(False, "3.29.1", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.2 (vectoriel rapide) : glisser par caches, annulation par copie
    # de l'arbre, ouverture XCF sans rendu de l'ancien tracé ; le rendu
    # doit rester identique au pixel près
    try:
        import random as _r

        imf = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        pf = Gimp.Path.new(imf, "Formes")
        imf.insert_path(pf, None, 0)
        rnd = _r.Random(3)
        for i in range(40):
            x, y = rnd.uniform(10, 300), rnd.uniform(10, 300)
            sid = pf.bezier_stroke_new_moveto(x, y)
            pf.bezier_stroke_lineto(sid, x + rnd.uniform(10, 80), y + rnd.uniform(-5, 5))
            pf.bezier_stroke_lineto(sid, x + rnd.uniform(0, 40), y + rnd.uniform(10, 80))
            pf.stroke_close(sid)
        vf = Gimp.VectorLayer.new(imf, pf)
        imf.insert_layer(vf, None, 0)
        vf.refresh()
        imf.set_selected_layers([vf])
        vcmd(imf, "split-new")
        p0 = layer_bytes(vf)
        vcmd(imf, "select-all")
        moved = vcmd(imf, "drag-sim:1.3:0.7:30")
        p1 = layer_bytes(vf)
        x1 = vxml(vf)
        u = vcmd(imf, "bench-undo")
        p2 = layer_bytes(vf)
        report(u and p2 == p0, "3.29.2 annuler (copie de l'arbre) : pixels d'origine",
               "annulé=%s" % u)
        rr = vcmd(imf, "bench-redo")
        p3 = layer_bytes(vf)
        report(rr and p3 == p1, "3.29.2 rétablir : pixels après le glisser", "rétabli=%s" % rr)
        run("chopgimp-vobjects-set-xml", layer=vf, xml=x1)
        p1b = layer_bytes(vf)
        report(moved and p1 == p1b and p1 != p0,
               "3.29.2 glisser par caches : rendu final identique à un rendu complet",
               "déplacé=%s identique=%s" % (moved, p1 == p1b))
        pathf = os.path.join(TMP, "perf-3292.xcf")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imf, Gio.File.new_for_path(pathf), None)
        imf2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(pathf))
        lf2 = [l for l in imf2.get_layers() if l.get_name() == vf.get_name()]
        report(bool(lf2) and layer_bytes(lf2[0]) == p3 and vxml(lf2[0]).count("<path") == x1.count("<path"),
               "3.29.2 XCF rouvert sans rendu de l'ancien tracé : mêmes pixels, mêmes objets")
        imf2.delete()
        imf.delete()
    except Exception:
        report(False, "3.29.2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.3 : nettoyage et sélection par couleur (Illustrator)
    try:
        im14 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        b14 = Gimp.Layer.new(im14, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im14.insert_layer(b14, None, 0)
        p14 = Gimp.Path.new(im14, "Formes")
        im14.insert_path(p14, None, 0)
        for x0, y0, w in ((20, 20, 80), (120, 20, 80), (20, 150, 80), (250, 250, 4)):
            st = p14.bezier_stroke_new_moveto(x0, y0)
            for x, y in ((x0 + w, y0), (x0 + w, y0 + w), (x0, y0 + w)):
                p14.bezier_stroke_lineto(st, x, y)
            p14.stroke_close(st)
        vl14 = Gimp.VectorLayer.new(im14, p14)
        im14.insert_layer(vl14, None, 0)
        vl14.set_enable_fill(True); vl14.set_enable_stroke(False)
        vl14.refresh()
        im14.set_selected_layers([vl14])
        run("chopgimp-vobjects-command", image=im14, command="split-new")

        n0 = vxml(vl14).count("<path ")
        r = run("chopgimp-vobjects-command", image=im14, command="delete-smaller:100")
        n1 = vxml(vl14).count("<path ")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and n0 == 4 and n1 == 3,
               "Supprimer les petits objets (côté < 10 px)", "%d → %d objets" % (n0, n1))
        run("chopgimp-vobjects-command", image=im14, command="select-at:60:60")
        r = run("chopgimp-vobjects-command", image=im14, command="select-same-fill")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Sélectionner > Même couleur de fond")
        r = run("chopgimp-vobjects-command", image=im14, command="select-next-above")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Objet suivant dessus (Ctrl+Alt+])")
        r = run("chopgimp-vobjects-command", image=im14, command="simplify:1.5")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and
               vxml(vl14).count("<path ") == 3, "Simplifier (sans perte d'objet)")
        r = run("chopgimp-vobjects-command", image=im14, command="fill-holes:100")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Remplir les petits trous")
        # 3.29.3 (suite) : aperçu de Simplifier annulé, Couleurs du dessin
        import re
        x_before = vxml(vl14)
        r = run("chopgimp-vobjects-command", image=im14, command="simplify-preview:30")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and vxml(vl14) == x_before,
               "Simplifier : aperçu en direct puis Annuler (tracés d'origine rendus)")
        xr = re.sub(r'<fill type="color" color="[^"]*"', '<fill type="color" color="1 0 0 1"', vxml(vl14))
        run("chopgimp-vobjects-set-xml", layer=vl14, xml=xr)
        r = run("chopgimp-vobjects-command", image=im14, command="replace-color:ff0000ff:00ff00")
        xr2 = vxml(vl14)
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1) and
               'color="0 1 0 1"' in xr2 and 'color="1 0 0 1"' not in xr2,
               "Couleurs du dessin : une couleur remplacée partout")
        r = run("chopgimp-vobjects-command", image=im14, command="merge-same-color")
        n2 = vxml(vl14).count("<path ")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and n2 == 1,
               "Fusionner les formes de même couleur", "%d objet(s)" % n2)
        im14.delete()

        # filet : tangentes (lignes courbes) et export SVG en <meshgradient>
        im15 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        p15 = Gimp.Path.new(im15, "Carré")
        im15.insert_path(p15, None, 0)
        st = p15.bezier_stroke_new_moveto(20, 20)
        for x, y in ((180, 20), (180, 180), (20, 180)):
            p15.bezier_stroke_lineto(st, x, y)
        p15.stroke_close(st)
        st = p15.bezier_stroke_new_moveto(185, 185)
        for x, y in ((195, 185), (195, 195), (185, 195)):
            p15.bezier_stroke_lineto(st, x, y)
        p15.stroke_close(st)
        vl15 = Gimp.VectorLayer.new(im15, p15)
        im15.insert_layer(vl15, None, 0)
        vl15.set_enable_fill(True); vl15.set_enable_stroke(False)
        vl15.refresh()
        im15.set_selected_layers([vl15])

        c15 = functools.partial(vcmd, im15)

        def px15():
            b = vl15.get_buffer()
            e = b.get_extent()
            return bytes(b.get(e, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))

        c15("split-new")
        c15("select-at:100:100")
        c15("mesh-make:2:2:1:0.9")
        x15 = run("chopgimp-vobjects-get-xml", layer=vl15).index(1)
        m15 = re.search(r'material="([^"]*)"', x15)
        ok_t = False
        if m15:
            nodes = m15.group(1).split(";")
            if len(nodes) == 10:
                # nœud central rouge : la courbure des lignes se voit
                nodes[5] = ",".join(nodes[5].split(",")[:2] + ["#ff0000ff"])
                x15a = x15.replace(m15.group(1), ";".join(nodes))
                run("chopgimp-vobjects-set-xml", layer=vl15, xml=x15a)
                q0 = px15()
                x15, m15 = x15a, re.search(r'material="([^"]*)"', x15a)
                nodes[5] = ",".join(nodes[5].split(",")[:3] + ["0.15", "0.1", "0", "0"])
                x15b = x15.replace(m15.group(1), ";".join(nodes))
                run("chopgimp-vobjects-set-xml", layer=vl15, xml=x15b)
                x15c = run("chopgimp-vobjects-get-xml", layer=vl15).index(1)
                ok_t = px15() != q0 and ",0.15,0.1,0,0" in x15c
        report(ok_t, "Filet : tangentes d'un nœud (lignes courbes, gardées dans le XML)")
        out15 = os.path.join(TMP, "filet-3293.svg")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im15, Gio.File.new_for_path(out15), None)
        t15 = open(out15, encoding="utf-8").read()
        report("<meshgradient" in t15 and t15.count("<meshpatch>") == 4 and "url(#" in t15,
               "Export SVG du filet en <meshgradient> (couleur de repli)",
               "%d meshpatch" % t15.count("<meshpatch>"))
        im15.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        # 4.3.0 : 7 cases (tracer, forme, construire et colorier, modifier
        # les tracés, plan de travail et perspective, texte)
        pos = [tr.find('"gimp-%s-tool"' % t) for t in ("direct-select", "path", "vpencil", "shape",
                                                       "shape-builder", "vmesh", "width", "vscissors",
                                                       "artboard", "perspective-grid", "text")]
        report(all(p >= 0 for p in pos) and pos == sorted(pos) and
               '"gimp-cage-tool"\n            (icon-name "gimp-tool-cage")\n            (visible no)' in tr,
               "Boîte à outils : bloc vectoriel rangé par intention, outils rares masqués",
               "positions : %s" % pos)
    except Exception:
        report(False, "3.29.3", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.5 : finitions vectorielles (objet clé automatique, transitions
    # de groupes / orientées / tracé de base, dégradé libre en lignes,
    # dégradé en travers d'un contour à profil, peinture dynamique incrémentale)
    try:
        import re as re16

        def pixels16(layer):
            b = layer.get_buffer()
            return bytes(b.get(b.get_extent(), 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))

        # objet clé automatique : « Aligner sur : l'objet clé » sans objet
        # clé = l'objet du dessus (ici le second carré, à x = 100)
        im, vl, c = scene(300, 200, [square(20, 20, 40), square(100, 100, 60)])
        c("select-all"); c("key-none"); c("align-to:key")
        ok_al = c("align-left")
        c("align-to:selection")
        report(ok_al and alpha_at(vl, 30, 40) == 0 and alpha_at(vl, 110, 40) > 0,
               "Aligner sur l'objet clé sans objet clé : l'objet du dessus sert de clé",
               "alpha (30,40)=%d (110,40)=%d" % (alpha_at(vl, 30, 40), alpha_at(vl, 110, 40)))
        im.delete()

        # transition entre deux groupes (2 formes chacun) : étapes = groupes
        im, vl, c = scene(400, 300, [square(20, 20, 30), square(60, 20, 30),
                                       square(300, 200, 30), square(340, 200, 30)])
        c("select-at:35:35"); c("select-add-at:75:35"); c("group")
        c("select-at:315:215"); c("select-add-at:355:215"); c("group")
        c("select-at:35:35"); c("select-add-at:315:215")
        ok_bm = c("blend-make")
        ok_bs = c("blend-steps:3")
        x = vxml(vl)
        steps = re16.findall(r'<group [^>]*blend="step"', x)
        report(ok_bm and ok_bs and len(steps) == 3 and x.count("<path ") == 4 + 3 * 2,
               "Transition : un groupe sert d'objet clé (étapes = groupes interpolés)",
               "%d étapes-groupes, %d tracés" % (len(steps), x.count("<path ")))
        im.delete()

        # tracé de base : les objets clés vont sur le tracé ; orienter le
        # long du tracé fait tourner les étapes
        im, vl, c = scene(400, 300, [square(20, 100, 40), square(320, 100, 40),
                                       ([(100, 250), (200, 60), (300, 250)], False)])
        c("select-at:25:105"); c("select-add-at:355:105"); c("blend-make")
        c("blend-steps:3")
        c("select-at:25:105"); c("select-add-at:200:60")
        ok_sp = c("blend-spine")
        a_old, a_new = alpha_at(vl, 40, 120), alpha_at(vl, 100, 250)
        report(ok_sp and a_old == 0 and a_new > 0,
               "Transition : le tracé de base déplace les objets clés",
               "alpha ancien centre %d, début du tracé %d" % (a_old, a_new))
        c("select-at:100:250")
        x0 = vxml(vl)
        ok_or = c("blend-steps:3:1")
        x1 = vxml(vl)
        d0 = re16.findall(r'blend="step"[^>]*d="([^"]*)"', x0)
        d1 = re16.findall(r'blend="step"[^>]*d="([^"]*)"', x1)
        report(ok_or and "orient=path" in x1 and len(d1) == 3 and d0 != d1,
               "Transition : « orienter le long du tracé » fait tourner les étapes")
        im.delete()

        # dégradé libre : mode Lignes (couleurs le long de la ligne)
        im, vl, c = scene(200, 200, [square(20, 20, 160)], stroke=False)
        c("select-all"); c("freeform-make")
        x = vxml(vl)
        pts = "points;0.1,0.5,#ff0000ff;0.9,0.5,#0000ffff;0.5,0.15,#00ff00ff"
        xa = re16.sub(r'material="points[^"]*"', 'material="%s"' % pts, x)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        qa = pixels16(vl)
        xb = re16.sub(r'material="points[^"]*"', 'material="%s"' % pts.replace("#0000ffff", "#0000ffff,l"), x)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xb)
        qb = pixels16(vl)
        report("#0000ffff,l" in vxml(vl) and qa != qb,
               "Dégradé libre : mode Lignes (gardé dans le XML, rendu différent)")
        im.delete()

        # dégradé en travers d'un contour à profil : épaisseur locale
        im, vl, c = scene(300, 120, [([(20, 60), (280, 60)], False)], fill=False, sw=40)
        c("select-all"); c("stroke-gradient:2"); c("width-profile:taper-end")
        x = vxml(vl)
        m = re16.search(r'<stroke ([^>]*?)/>', x)
        ok_x = False
        if m:
            attrs = re16.sub(r'(type|color)="[^"]*"\s*', '', m.group(1))
            xs = x.replace(m.group(0), '<stroke type="linear" x1="0" y1="0" x2="1" y2="0" %s>'
                           '<stop offset="0" color="0 0 0 1"/><stop offset="1" color="1 1 1 1"/>'
                           '</stroke>' % attrs)
            run("chopgimp-vobjects-set-xml", layer=vl, xml=xs)
            # à x = 150 (~20 px d'épaisseur sur 40), le dégradé suivant
            # l'épaisseur locale va du blanc au noir (écart ~230) ; sur la
            # largeur nominale il n'en couvrirait que la moitié (~120)
            b = vl.get_buffer()
            ox, oy = vl.get_offsets()[1:]
            col = bytes(b.get(Gegl.Rectangle.new(150 - ox, 30 - oy, 1, 60), 1.0,
                              "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            lum = [col[i] for i in range(0, len(col), 4) if col[i + 3] > 200]
            spread = (max(lum) - min(lum)) if lum else 0
            ok_x = 'stroke-gradient="2"' in xs and spread > 200
        report(ok_x, "Dégradé en travers d'un contour à profil : il suit l'épaisseur locale",
               "écart %d sur la colonne x = 150" % (spread if m else -1))
        im.delete()

        # peinture dynamique : recalcul incrémental (zones retrouvées par
        # leur forme), couleurs gardées, plus rapide
        lines = [([(10 + 12 * i, 5), (10 + 12 * i, 395)], False) for i in range(30)] + \
                [([(5, 10 + 12 * i), (395, 10 + 12 * i)], False) for i in range(30)]
        im, vl, c = scene(400, 400, lines, fill=False, sw=1)
        c("select-all")
        t0 = time.time(); ok_lm = c("livepaint-make"); t_full = time.time() - t0
        c("livepaint-fill:16:16:#ff0000")
        t0 = time.time(); c("livepaint-gap:0.5"); t_inc = time.time() - t0
        x_inc = vxml(vl)
        # le gain se mesure en relançant ChopGimp avec CHOPGIMP_LP_NO_INCREMENTAL=1
        # (variable lue par le cœur, pas par ce greffon) : 0,25 s au lieu de
        # 0,38 s en 3.99.0 ; ici, couleur gardée et temps raisonnable
        report(ok_lm and x_inc.count('color="1 0 0 1"') >= 1 and t_inc < 1.0,
               "Peinture dynamique : recalcul incrémental (couleur gardée, rapide)",
               "%.2f s (création %.2f s), %d zones" % (t_inc, t_full, x_inc.count('livepaint="face"')))
        im.delete()
    except Exception:
        report(False, "3.29.5", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.6 : performance complète (calques 16 / 32 bits en flottant,
    # rastérisation parallèle étendue, annulation partielle)
    try:
        import random as _r

        def scene17(w, h, n, precision=None, closed=True, seed=5):
            if precision is None:
                im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
            else:
                im = Gimp.Image.new_with_precision(w, h, Gimp.ImageBaseType.RGB, precision)
            pa = Gimp.Path.new(im, "Formes")
            im.insert_path(pa, None, 0)
            rnd = _r.Random(seed)
            for i in range(n):
                x, y = rnd.uniform(10, w - 90), rnd.uniform(10, h - 90)
                sid = pa.bezier_stroke_new_moveto(x, y)
                pa.bezier_stroke_lineto(sid, x + rnd.uniform(20, 80), y + rnd.uniform(-5, 5))
                pa.bezier_stroke_lineto(sid, x + rnd.uniform(0, 40), y + rnd.uniform(20, 80))
                if closed:
                    pa.stroke_close(sid)
            vl = Gimp.VectorLayer.new(im, pa)
            im.insert_layer(vl, None, 0)
            vl.set_enable_fill(closed); vl.set_enable_stroke(True); vl.set_stroke_width(3)
            vl.refresh()
            im.set_selected_layers([vl])
            c = functools.partial(vcmd, im)
            c("split-new")
            return im, vl, c

        # calque 16 bits : même rendu (à 1 près en 8 bits) que le calque 8 bits
        im8, v8, c8 = scene17(300, 300, 30)
        x8 = vxml(v8)
        im16, v16, c16 = scene17(300, 300, 30, Gimp.Precision.U16_NON_LINEAR)
        run("chopgimp-vobjects-set-xml", layer=v16, xml=x8)
        a, b = layer_bytes(v8), layer_bytes(v16)
        dmax = max((abs(p - q) for p, q in zip(a[3], b[3])), default=999) if a[:3] == b[:3] else 999
        report(dmax <= 1 and any(a[3][3::4]),
               "3.29.6 calque 16 bits (conversion en flottant) : même rendu que 8 bits",
               "écart max %d" % dmax)
        im16.delete()
        im32, v32, c32 = scene17(300, 300, 30, Gimp.Precision.FLOAT_LINEAR)
        run("chopgimp-vobjects-set-xml", layer=v32, xml=x8)
        b = layer_bytes(v32)
        dmax = max((abs(p - q) for p, q in zip(a[3], b[3])), default=999) if a[:3] == b[:3] else 999
        report(dmax <= 1, "3.29.6 calque 32 bits linéaire : même rendu que 8 bits",
               "écart max %d" % dmax)
        im32.delete()
        im8.delete()

        # rastérisation parallèle étendue : flèches + profil + dégradé libre
        # sur 30 objets ; deux rendus complets identiques, rien de vide
        im, vl, c = scene17(400, 400, 30, closed=False)
        c("select-all"); c("width-profile:taper-end")
        x = vxml(vl)
        xa = x.replace("<stroke ", '<stroke arrow-end="triangle" ') if 'arrow-end=' not in x else x
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        q1 = layer_bytes(vl)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        q2 = layer_bytes(vl)
        report(q1 == q2 and any(q1[3][3::4]),
               "3.29.6 rastérisation parallèle (profils, flèches) : rendu stable",
               "%d x %d" % (q1[1], q1[2]))
        im.delete()
        im, vl, c = scene17(400, 400, 20)
        c("select-all"); ok_ff = c("freeform-make")
        q1 = layer_bytes(vl)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=vxml(vl))
        q2 = layer_bytes(vl)
        report(ok_ff and q1 == q2,
               "3.29.6 rastérisation parallèle (dégradés libres) : identique à un rendu complet")
        im.delete()

        # annulation partielle : deux changements, annuler / rétablir ;
        # objets et pixels exacts à chaque étape
        im, vl, c = scene17(400, 400, 40)
        x0, p0 = vxml(vl), layer_bytes(vl)
        c("select-all"); c("drag-sim:5:3:4")
        x1, p1 = vxml(vl), layer_bytes(vl)
        c("select-all"); c("hide")
        x2, p2 = vxml(vl), layer_bytes(vl)
        u1 = c("bench-undo"); xu1, pu1 = vxml(vl), layer_bytes(vl)
        u2 = c("bench-undo"); xu2, pu2 = vxml(vl), layer_bytes(vl)
        r1 = c("bench-redo"); xr1, pr1 = vxml(vl), layer_bytes(vl)
        r2 = c("bench-redo"); xr2, pr2 = vxml(vl), layer_bytes(vl)
        ok = (u1 and u2 and r1 and r2 and x0 != x1 != x2 and
              xu1 == x1 and pu1 == p1 and xu2 == x0 and pu2 == p0 and
              xr1 == x1 and pr1 == p1 and xr2 == x2 and pr2 == p2)
        report(ok, "3.29.6 annulation partielle : annuler / rétablir exacts (objets et pixels)",
               "annulé %s %s, rétabli %s %s" % (u1, u2, r1, r2))
        # un nouveau changement après une annulation, puis annuler
        c("bench-undo"); c("bench-undo")
        c("select-all"); c("drag-sim:-7:2:3")
        x3 = vxml(vl)
        u3 = c("bench-undo")
        report(u3 and vxml(vl) == x0 and layer_bytes(vl) == p0 and x3 != x0,
               "3.29.6 annulation partielle : nouveau changement après annuler")
        im.delete()
    except Exception:
        report(False, "3.29.6", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.30.0 : blocs vectoriels 4 et 5 (Pinceau goutte, formes de pinceau,
    # répétitions modifiables)
    try:
        import re as re18
        # scènes de ce bloc : sans contour, épaisseur 4 par défaut
        scene18 = functools.partial(scene, stroke=False, sw=4)

        # répétition radiale : 6 exemplaires autour d'un centre, puis grille,
        # miroir (la même répétition, modifiée), décomposer
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all")
        ok_r = c("repeat-radial:6")
        x = vxml(vl)
        n_r = x.count('blend="rinst"')
        report(ok_r and 'blend="repeat type=radial' in x and n_r == 5 and alpha_at(vl, 200, 180) > 0,
               "3.30.0 Répétition radiale (6 exemplaires, l'opposé dessiné)",
               "%d instances, alpha (200,180)=%d" % (n_r, alpha_at(vl, 200, 180)))
        # la source change (couleur) : les instances suivent
        xr = re18.sub(r'(<fill type="color" color=")[^"]*"', r'\g<1>1 0 0 1"', x, count=1)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xr)
        x = vxml(vl)
        report(x.count('color="1 0 0 1"') >= 6,
               "3.30.0 Répétition modifiable : les instances suivent la source",
               "%d fonds rouges" % x.count('color="1 0 0 1"'))
        c("select-all")
        ok_g = c("repeat-grid:2:3")
        x = vxml(vl)
        ok_g = ok_g and 'type=grid' in x and x.count('blend="rinst"') == 5
        c("select-all")
        ok_m = c("repeat-mirror")
        x = vxml(vl)
        ok_m = ok_m and 'type=mirror' in x and x.count('blend="rinst"') == 1
        c("select-all")
        ok_e = c("repeat-expand")
        x = vxml(vl)
        report(ok_g and ok_m and ok_e and "repeat " not in x and "rinst" not in x and
               x.count("<path ") == 2,
               "3.30.0 Répétition en grille, miroir, décomposer",
               "grille %s miroir %s décomposer %s" % (ok_g, ok_m, ok_e))
        im.delete()

        # libérer : la source seule reprend sa place
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all"); c("repeat-radial:4"); c("select-all")
        ok_l = c("repeat-release")
        x = vxml(vl)
        report(ok_l and "repeat" not in x and "rinst" not in x and x.count("<path ") == 1,
               "3.30.0 Répétition : libérer")
        im.delete()

        # formes de pinceau : calligraphique (plume ronde de 20 px)
        im, vl, c = scene18(400, 200, [([(50, 100), (350, 100)], False)], fill=False, stroke=True)
        c("select-all")
        ok_c = c("brush-callig:0:100:20")
        x = vxml(vl)
        report(ok_c and 'blend="brush type=calligraphic' in x and 'blend="bpart"' in x and
               alpha_at(vl, 200, 108) > 0 and alpha_at(vl, 200, 116) == 0,
               "3.30.0 Forme calligraphique (plume ronde de 20 px)",
               "alpha (200,108)=%d (200,116)=%d" % (alpha_at(vl, 200, 108), alpha_at(vl, 200, 116)))
        # le contour du tracé change de couleur : la forme suit
        xr = re18.sub(r'(<stroke type="color" color=")[^"]*"', r'\g<1>1 0 0 1"', x, count=1)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xr)
        x = vxml(vl)
        report(x.count('color="1 0 0 1"') >= 2,
               "3.30.0 Forme de pinceau modifiable : suit la couleur du contour")
        oks = []
        for cmd, t in (("brush-art", "art"), ("brush-pattern", "pattern"), ("brush-scatter:150", "scatter")):
            c("select-all")
            ok = c(cmd)
            x = vxml(vl)
            oks.append(ok and ('type=%s' % t) in x and x.count('blend="bpart"') == 1 and
                       alpha_at(vl, 200, 100) + alpha_at(vl, 120, 100) + alpha_at(vl, 280, 100) > 0)
        report(all(oks), "3.30.0 Formes Art, Motif et Dispersion", "%s" % oks)
        c("select-all")
        ok_rel = c("brush-release")
        x = vxml(vl)
        report(ok_rel and "brush" not in x and "bpart" not in x and x.count("<path ") == 1 and
               alpha_at(vl, 200, 100) > 0,
               "3.30.0 Retirer la forme : le contour ordinaire revient")
        c("select-all"); c("brush-callig:45:30:12"); c("select-all")
        ok_ex = c("brush-expand")
        x = vxml(vl)
        report(ok_ex and "brush" not in x and "bpart" not in x and x.count("<path ") == 1,
               "3.30.0 Décomposer l'aspect (forme calligraphique)")
        im.delete()

        # illustration définie : un triangle sert de forme Art
        im, vl, c = scene18(400, 300, [([(50, 200), (350, 200)], False),
                                       ([(20, 20), (60, 20), (40, 40)], True)],
                            fill=True, stroke=True)
        c("select-at:40:25")
        ok_d = c("brush-define")
        c("select-at:200:200")
        ok_a = c("brush-art")
        x = vxml(vl)
        report(ok_d and ok_a and " art=" in x and 'type=art' in x,
               "3.30.0 Définir l'illustration d'une forme Art")
        # export SVG : la spec du groupe dynamique est gardée
        out18 = os.path.join(TMP, "formes-3300.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out18), None)
        t18 = open(out18, encoding="utf-8").read()
        report('chopgimp:dynamic="brush type=art' in t18,
               "3.30.0 Export SVG : forme de pinceau (chopgimp:dynamic)")
        im.delete()

        # Pinceau goutte : fusion avec la forme de même couleur, pas avec
        # une forme éloignée
        im, vl, c = scene18(400, 400, [square(100, 100, 60), square(20, 360, 10)])
        x = vxml(vl)
        m = re18.search(r'<fill type="color" color="([^"]+)"', x)
        rgb = [float(v) for v in m.group(1).split()[:3]] if m else [0, 0, 0]
        hexc = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in rgb)
        ok_b1 = c("blob:20:120,130;220,130:%s" % hexc)
        x1 = vxml(vl)
        ok_b2 = c("blob:10:320,320;340,330:%s" % hexc)
        x2 = vxml(vl)
        report(ok_b1 and ok_b2 and x1.count("<path ") == 2 and x2.count("<path ") == 3 and
               alpha_at(vl, 215, 130) > 0,
               "3.30.0 Pinceau goutte : fusionne avec la forme touchée, pas avec l'autre",
               "%d puis %d objets" % (x1.count("<path "), x2.count("<path ")))
        im.delete()

        # 4.0.0 : calque d'un seul objet jamais modifié : clic de sélection
        # et Pinceau goutte acceptés par la PDB, comme par les outils
        im, vl, c = scene18(400, 400, [square(100, 100, 60)])
        x = vxml(vl)
        m = re18.search(r'<fill type="color" color="([^"]+)"', x)
        rgb = [float(v) for v in m.group(1).split()[:3]] if m else [0, 0, 0]
        hexc = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in rgb)
        ok_s = c("select-at:100:100")
        ok_b = c("blob:20:120,130;220,130:%s" % hexc)
        x1 = vxml(vl)
        report(ok_s and ok_b and x1.count("<path ") == 1 and alpha_at(vl, 215, 130) > 0,
               "4.0.0 Calque d'un seul objet jamais modifié : sélection au clic et Pinceau goutte",
               "sélection %s, goutte %s, %d objet(s)" % (ok_s, ok_b, x1.count("<path ")))
        im.delete()

        # répétitions : poignées (espacement de grille, nombre d'instances)
        im, vl, c = scene18(400, 400, [square(20, 20, 40)])
        c("select-all"); c("repeat-grid:2:1")
        ok_h = c("repeat-handle:3:160:40")
        report(ok_h and alpha_at(vl, 180, 40) > 0 and alpha_at(vl, 90, 40) == 0,
               "3.30.0 Répétition : poignée d'espacement de la grille",
               "alpha (180,40)=%d (90,40)=%d" % (alpha_at(vl, 180, 40), alpha_at(vl, 90, 40)))
        im.delete()
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all"); c("repeat-radial")
        ok_n = c("repeat-handle:2:260:120")
        x = vxml(vl)
        report(ok_n and x.count('blend="rinst"') == 3,
               "3.30.0 Répétition radiale : poignée du nombre d'instances (8 → 4)",
               "%d instances" % x.count('blend="rinst"'))
        im.delete()

        # calligraphique : variation aléatoire de l'angle et du diamètre
        im, vl, c = scene18(400, 200, [([(50, 100), (350, 100)], False)], fill=False, stroke=True)
        c("select-all")
        ok_cr = c("brush-callig-random:30:6")
        x = vxml(vl)
        report(ok_cr and "am=1" in x and "dm=1" in x and alpha_at(vl, 200, 100) > 0,
               "3.30.0 Forme calligraphique : variation aléatoire")
        im.delete()

        # panneau Formes : motif avec tuiles d'angle, de début et de fin ;
        # bibliothèque persistante (fichier) et gardée dans l'image ;
        # modifier la forme : les tracés suivent
        im, vl, c = scene18(400, 400, [([(50, 300), (300, 300), (300, 80)], False),
                                       square(20, 20, 10),
                                       ([(60, 20), (70, 25), (60, 30)], True)],
                            fill=True, stroke=True)
        c("select-at:25:25")
        ok_la = c("brush-lib-add:2")
        c("select-at:63:25")
        ok_t = all(c("brush-lib-tile:%d" % t) for t in (1, 2, 3, 4))
        c("select-at:150:300")
        ok_ap = c("brush-lib-apply")
        x = vxml(vl)
        report(ok_la and ok_t and ok_ap and "art-outer=" in x and "art-end=" in x and
               " def=" in x and x.count("<path ") == 7,
               "3.30.0 Motif : tuiles de côté, d'angle, de début et de fin",
               "%d tracés" % x.count("<path "))
        ok_sz = c("brush-lib-size:200")
        x = vxml(vl)
        report(ok_sz and "size=200" in x, "3.30.0 Formes : modifier la forme, les tracés suivent")
        par = im.get_parasite("chopgimp-brushes")
        report(par is not None and
               os.path.exists(os.path.join(Gimp.directory(), "chopgimp-brushes")),
               "3.30.0 Formes : bibliothèque enregistrée (dossier GIMP et XCF)")
        c("brush-lib-remove")
        im.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        report('"gimp-vblob-tool"' in tr, "3.30.0 Pinceau goutte dans la boîte à outils")
    except Exception:
        report(False, "3.30.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.31.0 (lot 4a) : plans de travail, grille de perspective
    try:
        def ab(im, cmd):
            r = run("chopgimp-artboards-command", image=im, command=cmd)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        def pg(im, cmd, item=None):
            kw = {"image": im, "command": cmd}
            if item is not None:
                kw["item"] = item
            r = run("chopgimp-perspective-command", **kw)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        im = test_image()
        ok1, _ = ab(im, "add:0:0:200:150:Couverture")
        ok2, _ = ab(im, "add:200:150:200:150:Page 2")
        _, lst = ab(im, "list")
        report(ok1 and ok2 and lst.splitlines() == ["0 0 200 150 Couverture", "200 150 200 150 Page 2"],
               "3.31.0 Plans de travail : créer, lister (nom et rectangle)", lst.replace("\n", " | "))
        ab(im, "rename:1:Dos"); ab(im, "duplicate:0"); ab(im, "move:2:0")
        _, lst = ab(im, "list")
        names = [l.split(" ", 4)[4] for l in lst.splitlines()]
        report(names == ["Couverture copie", "Couverture", "Dos"],
               "3.31.0 Plans de travail : renommer, dupliquer, réordonner", ", ".join(names))
        _, f = ab(im, "find:300:200")
        report(f == "2", "3.31.0 Plans de travail : plan sous un point", f)
        par = im.get_parasite("chopgimp-artboards")
        report(par is not None, "3.31.0 Plans de travail enregistrés (parasite XCF)")
        # la taille du canevas suit (décalage) : les plans suivent comme les repères
        im.resize(500, 400, 50, 20)
        _, lst = ab(im, "list")
        report(lst.splitlines()[1].startswith("50 20 200 150"),
               "3.31.0 Plans de travail : suivent Taille du canevas", lst.splitlines()[1])
        # un plan hors du canevas : le canevas s'agrandit
        ab(im, "add:-100:0:80:80")
        ab(im, "fit")
        _, lst = ab(im, "list")
        report(im.get_width() >= 600 and lst.splitlines()[-1].startswith("0 "),
               "3.31.0 Plans de travail : agrandir le canevas", "%d px" % im.get_width())
        # exportation PNG, un fichier par plan
        d = os.path.join(TMP, "artboards")
        os.makedirs(d, exist_ok=True)
        for fn in os.listdir(d):
            os.remove(os.path.join(d, fn))
        ok_e, n_e = ab(im, "export|%s|png|t-|1-2" % d)
        files = sorted(os.listdir(d))
        report(ok_e and n_e == "2" and files == ["t-Couverture copie.png", "t-Couverture.png"],
               "3.31.0 Exporter les plans de travail (PNG, plage 1-2)", ", ".join(files))
        if files:
            ex = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(d, files[1])))
            report(ex.get_width() == 200 and ex.get_height() == 150,
                   "3.31.0 Exporter : taille du plan", "%dx%d" % (ex.get_width(), ex.get_height()))
            ex.delete()
        # XCF : les plans reviennent
        xcf = os.path.join(TMP, "artboards.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        _, lst2 = ab(im2, "list")
        report(lst2 == lst, "3.31.0 Plans de travail relus du XCF")
        im2.delete()
        im.delete()

        # grille de perspective
        im = Gimp.Image.new(800, 600, Gimp.ImageBaseType.RGB)
        pg(im, "set:type=2;visible=1;snap=0;active=2;origin=400,480;vl=-200,270;vr=1000,270;cell=40")
        ok_p, xy = pg(im, "project:2:0:0")
        report(ok_p and xy == "400.000 480.000", "3.31.0 Grille de perspective : origine", xy)
        ok_f, xy = pg(im, "project:2:100000:0")
        x, y = (float(v) for v in xy.split()) if ok_f else (0, 0)
        report(ok_f and abs(x - 1000) < 10 and abs(y - 270) < 3,
               "3.31.0 Grille de perspective : point de fuite droit", xy)
        ok_u, uv = pg(im, "unproject:1:300:400")
        ok_b, xy = pg(im, "project:1:%s:%s" % tuple(uv.split())) if ok_u else (False, "")
        report(ok_b and xy == "300.000 400.000", "3.31.0 Grille : aller-retour plan gauche", xy)
        for t in (1, 3):
            ok_t, _ = pg(im, "type:%d" % t)
            _, gs = pg(im, "get")
            report(ok_t and "type=%d" % t in gs, "3.31.0 Grille à %d point(s) de fuite" % t)
        pg(im, "type:2")
        # un calque posé sur le plan droit (Sélection de perspective)
        ly = Gimp.Layer.new(im, "Carré", 100, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ly, None, 0)
        Gimp.context_set_foreground(color(1, 0, 0))
        ly.edit_fill(Gimp.FillType.FOREGROUND)
        ok_d, _ = pg(im, "drag:0:0:400:470", ly)
        _, pl = pg(im, "item-plane", ly)
        report(ok_d and pl == "2" and ly.get_width() != 100,
               "3.31.0 Sélection de perspective : calque posé sur le plan droit",
               "plan %s, %dx%d" % (pl, ly.get_width(), ly.get_height()))
        # une forme dessinée sur le plan actif s'y colle
        pa = Gimp.Path.new(im, "v")
        im.insert_path(pa, None, 0)
        st = pa.bezier_stroke_new_moveto(10, 10)
        pa.bezier_stroke_lineto(st, 20, 10)
        vl = Gimp.VectorLayer.new(im, pa)
        im.insert_layer(vl, None, 0)
        vl.refresh()
        ok_r, oid = pg(im, "rect:420:300:600:440", vl)
        _, pl = pg(im, "item-plane:%s" % oid, vl) if ok_r else (False, "")
        x = run("chopgimp-vobjects-get-xml", layer=vl).index(1) if ok_r else ""
        report(ok_r and pl == "2" and "Rectangle" in x,
               "3.31.0 Forme dessinée sur le plan actif (attachée au plan)", "objet %s plan %s" % (oid, pl))
        report(im.get_parasite("chopgimp-perspective-grid") is not None,
               "3.31.0 Grille de perspective enregistrée (parasite XCF)")
        im.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        report(all(t in tr for t in ('"gimp-artboard-tool"', '"gimp-perspective-grid-tool"',
                                     '"gimp-perspective-select-tool"')),
               "3.31.0 Outils Plan de travail, Grille et Sélection de perspective dans la boîte")
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc")).read()
        report('(action "tools-artboard" "<Shift>o")' in sc, "3.31.0 Raccourci Maj+O : Plan de travail")
    except Exception:
        report(False, "3.31.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.31.0 partie 2 (lot 4b) : restes du lot 4a, exports PDF / EPS
    # vectoriels et calques PDF, export PSD façon Photoshop (relu par
    # psd-tools hors du paquet : tools/dev/check_psd_tools.py)
    try:
        def cmd2(proc, im, c, item=None):
            kw = {"image": im, "command": c}
            if item is not None:
                kw["item"] = item
            r = run(proc, **kw)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        def streams(data):
            out = []
            for m in re.finditer(rb"stream\r?\n", data):
                end = data.find(b"endstream", m.end())
                try:
                    out.append(zlib.decompress(data[m.end():end]))
                except zlib.error:
                    out.append(data[m.end():end])
            return out

        # Sélection de perspective : deux déplacements, l'original gardé
        im = Gimp.Image.new(800, 600, Gimp.ImageBaseType.RGB)
        cmd2("chopgimp-perspective-command", im,
             "set:type=2;visible=1;snap=0;active=2;origin=400,480;vl=-200,270;vr=1000,270;cell=40")
        ly = Gimp.Layer.new(im, "Carré", 100, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ly, None, 0)
        Gimp.context_set_foreground(color(1, 0, 0))
        ly.edit_fill(Gimp.FillType.FOREGROUND)
        ok1, _ = cmd2("chopgimp-perspective-command", im, "drag:0:0:400:470", ly)
        ok2, _ = cmd2("chopgimp-perspective-command", im, "drag:450:420:520:430", ly)
        par = ly.get_parasite("chopgimp-persp-source")
        head = bytes(v & 255 for v in par.get_data()).split(b"\n")[0] if par else b""
        report(ok1 and ok2 and head.startswith(b"1|100|100|0|0|"),
               "3.31.0 Sélection de perspective : recalcul depuis l'original (source gardée)",
               head[:60].decode("latin-1"))
        im.delete()

        # document de test : fond, calque vectoriel (objets), texte, 2 plans
        im = Gimp.Image.new(600, 400, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 600, 400, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(1, 1, 1))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        pa = Gimp.Path.new(im, "Ellipse")
        im.insert_path(pa, None, 0)
        pa.bezier_stroke_new_ellipse(150, 200, 100, 80, 0)
        vl = Gimp.VectorLayer.new(im, pa)
        im.insert_layer(vl, None, 0)
        vl.set_name("Ellipse")
        vl.set_enable_fill(True)
        vl.set_fill_color(color(0.9, 0.2, 0.2))
        vl.refresh()
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()
        tl = Gimp.TextLayer.new(im, "Titre ChopGimp", font, 40.0, Gimp.Unit.pixel())
        im.insert_layer(tl, None, 0)
        tl.set_name("Titre")
        tl.set_offsets(320, 50)
        cmd2("chopgimp-artboards-command", im, "add:0:0:300:400:Gauche")
        cmd2("chopgimp-artboards-command", im, "add:300:0:300:400:Droite")

        # PDF : une page par plan, calques PDF
        pdf = os.path.join(TMP, "vec.pdf")
        r = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(pdf)})
        data = open(pdf, "rb").read() if os.path.exists(pdf) else b""
        pages = len(re.findall(rb"/Type /Page[^s]", data))
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and data.startswith(b"%PDF-1.5") and pages == 2,
               "3.31.0 Export PDF : une page par plan de travail", "%d page(s)" % pages)
        report(b"/OCProperties" in data and b"(Ellipse)" in data and b"(Titre)" in data
               and b"/UseOC" in data,
               "3.31.0 Export PDF : calques PDF (OCG) nommés comme les calques")
        st = streams(data)
        report(any(b" c\n" in x or b" c " in x for x in st) and any(b"BT" in x for x in st),
               "3.31.0 Export PDF : tracés et texte en vecteurs (courbes, BT)")

        # PDF : un fichier par plan ; sans calques PDF
        pdf2 = os.path.join(TMP, "vec2.pdf")
        r = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(pdf2), "artboards": "files",
                                      "pdf-layers": False})
        f1, f2 = (os.path.join(TMP, "vec2-0%d-%s.pdf" % (i + 1, n)) for i, n in enumerate(("Gauche", "Droite")))
        report(os.path.exists(f1) and os.path.exists(f2) and b"/OCProperties" not in open(f1, "rb").read(),
               "3.31.0 Export PDF : un fichier par plan de travail", os.path.basename(f1))

        # EPS vectoriel : un fichier par plan
        eps = os.path.join(TMP, "vec.eps")
        r = run("file-chopgimp-eps-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                               "file": Gio.File.new_for_path(eps)})
        e1 = os.path.join(TMP, "vec-01-Gauche.eps")
        head = open(e1, "rb").read(40) if os.path.exists(e1) else b""
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and head.startswith(b"%!PS-Adobe-3.0 EPSF"),
               "3.31.0 Export EPS vectoriel (un fichier par plan)", head[:24].decode("latin-1"))

        # PSD : styles de calque, forme, texte, filtre fusionné
        sq = Gimp.Layer.new(im, "Forme", 600, 400, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(sq, None, 0)
        sq.fill(Gimp.FillType.TRANSPARENT)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 400, 200, 120, 120)
        Gimp.context_set_foreground(color(0.2, 0.6, 0.2))
        sq.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        for op, name, props in (("gegl:dropshadow", "Ombre portée",
                                 {"x": 6.0, "y": 6.0, "radius": 4.0, "opacity": 0.8, "blend-mode": "multiply"}),
                                ("chopgimp:stroke", "Contour", {"width": 4.0, "color": color(0, 0, 1)})):
            f = Gimp.DrawableFilter.new(sq, op, name)
            cfg = f.get_config()
            for k, v in props.items():
                try:
                    cfg.set_property(k, v)
                except Exception:
                    pass
            f.update()
            sq.append_filter(f)
        fl = Gimp.Layer.new(im, "Flou", 200, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(fl, None, 0)
        fl.set_offsets(20, 20)
        Gimp.context_set_foreground(color(0.1, 0.1, 0.8))
        fl.edit_fill(Gimp.FillType.FOREGROUND)
        fb = Gimp.DrawableFilter.new(fl, "gegl:gaussian-blur", "Flou")
        fb.update()
        fl.append_filter(fb)
        psd = os.path.join(TMP, "psd-tools.psd")       # relu par tools/dev/check_psd_tools.py
        r = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(psd)})
        raw = open(psd, "rb").read() if os.path.exists(psd) else b""
        keys = [k for k in (b"lfx2", b"DrSh", b"FrFX", b"TySh", b"vmsk", b"vscg", b"cgFX", b"cgVX", b"cgTX")
                if k not in raw]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not keys,
               "3.31.0 Export PSD : styles, calque de forme, texte modifiable", "manque %s" % keys)
        rp = im.get_parasite("chopgimp-psd-export-report")
        rtext = bytes(v & 255 for v in rp.get_data()).decode("utf-8", "replace") if rp else ""
        report("Flou" in rtext and "fusionn" in rtext, "3.31.0 Export PSD : rapport (filtre fusionné)",
               rtext.replace("\n", " | ")[:120])

        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd))
        every = list(walk_all(im2.get_layers()))
        by = {l.get_name(): l for l in every}
        ops = [f.get_operation_name() for f in (by["Forme"].get_filters() or [])] if "Forme" in by else []
        report("gegl:dropshadow" in ops and "chopgimp:stroke" in ops,
               "3.31.0 PSD relu : styles de calque repris", ", ".join(ops))
        report(isinstance(by.get("Titre"), Gimp.TextLayer) and isinstance(by.get("Ellipse"), Gimp.VectorLayer),
               "3.31.0 PSD relu : texte et calque vectoriel modifiables")
        fops = [f.get_operation_name() for f in (by["Flou"].get_filters() or [])] if "Flou" in by else []
        report("gegl:gaussian-blur" in fops and not any("original" in n for n in by),
               "3.31.0 PSD relu : calque d'origine et filtre repris", ", ".join(fops))
        im2.delete()
        im.delete()
    except Exception:
        report(False, "3.31.0 partie 2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.32.0 (lot 5) : Satin, Incrustation de motif (rendu, PSD aller-retour),
    # menus sans doublon façon Photoshop, icônes de la boîte à outils
    try:
        import base64
        import struct
        import sys as _sys

        def pat_b64(w, h, rgba, name="Test"):
            nm = name.encode() + b"\x00"
            head = struct.pack(">5I", 24 + len(nm), 1, w, h, 4) + b"GPAT" + nm
            return base64.b64encode(zlib.compress(head + rgba)).decode("ascii")

        def styled(im, op, name, props, mode=None):
            l = Gimp.Layer.new(im, name, 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 100, 100)
            Gimp.context_set_foreground(color(1, 1, 1))
            l.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(im)
            f = Gimp.DrawableFilter.new(l, op, name)
            cfg = f.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            if mode is not None:
                f.set_blend_mode(mode)
            f.update()
            l.append_filter(f)
            return l

        im = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        sat = styled(im, "chopgimp:satin", "Satin",
                     {"color": color(0, 0, 0), "opacity": 1.0, "mode": Gimp.LayerMode.NORMAL,
                      "distance": 20.0, "size": 10.0, "invert": False, "contour": "linear"})
        sat_copy = sat.copy()
        im.insert_layer(sat_copy, None, 0)
        sat_copy.merge_filters()
        centre, bord, dehors = rgba_at(sat_copy, 100, 100), rgba_at(sat_copy, 55, 100), rgba_at(sat_copy, 20, 20)
        report(centre[:3] == (255, 255, 255) and bord[0] < 250 and bord[3] == 255 and dehors[3] == 0,
               "3.32.0 Satin : ombré près des bords, centre intact, alpha du calque gardé",
               "centre %s bord %s dehors %s" % (centre, bord, dehors))
        im.remove_layer(sat_copy)

        checker = bytes([255, 0, 0, 255, 0, 0, 255, 255, 0, 0, 255, 255, 255, 0, 0, 255])
        pov = styled(im, "chopgimp:pattern-overlay", "Incrustation de motif",
                     {"fill-type": "pattern", "pattern": pat_b64(2, 2, checker), "opacity": 1.0})
        pov_copy = pov.copy()
        im.insert_layer(pov_copy, None, 0)
        pov_copy.merge_filters()
        a, b, out = rgba_at(pov_copy, 60, 60), rgba_at(pov_copy, 61, 60), rgba_at(pov_copy, 20, 20)
        report({a[:3], b[:3]} == {(255, 0, 0), (0, 0, 255)} and out[3] == 0,
               "3.32.0 Incrustation de motif : le motif couvre le calque, rien autour",
               "%s %s %s" % (a, b, out))
        im.remove_layer(pov_copy)

        psd = os.path.join(TMP, "styles-332.psd")
        r = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(psd)})
        raw = open(psd, "rb").read() if os.path.exists(psd) else b""
        miss = [k for k in (b"ChFX", b"MpgS", b"patternFill", b"Patt", b"8BIMPatt") if k not in raw]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not miss,
               "3.32.0 Export PSD : satin (ChFX) et incrustation de motif (patternFill + Patt)",
               "manque %s" % miss)
        for d in ("/app/lib/gimp/3.0/plug-ins/chopgimp_psd",):
            if d not in _sys.path:
                _sys.path.insert(0, d)
        import psdparse
        pd = psdparse.parse(psd)
        pats = psdparse.document_patterns(pd)
        ok_pat = any(w == 2 and h == 2 and rgba == checker for _, w, h, rgba in pats.values())
        fxs = [L.effects() or {} for L in pd.layers]
        report(ok_pat and any("ChFX" in e for e in fxs) and any("patternFill" in e for e in fxs),
               "3.32.0 PSD relu (psdparse) : effets et motif du document", "%d motif(s)" % len(pats))
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd))
        ops = sorted(f.get_operation_name() for l in walk_all(im2.get_layers())
                     for f in (l.get_filters() or []))
        report("chopgimp:satin" in ops and "chopgimp:pattern-overlay" in ops,
               "3.32.0 PSD relu dans ChopGimp : satin et incrustation de motif", ", ".join(ops))
        im2.delete()
        im.delete()
    except Exception:
        report(False, "3.32.0 styles", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.1.1 : UNE sélection d'objets, toute modification de style va à tous les objets sélectionnés
    try:
        im41, v41, c41 = scene(320, 120, [square(20, 20, 60), square(120, 20, 60), square(220, 20, 60)])

        def n41(cmd):
            r = run("chopgimp-vobjects-command", image=im41, command=cmd)
            return (bool(r.index(1)), r.index(2)) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else (False, -1)

        def px(x):
            return rgba_at(v41, x, 50)[:3]

        RED, GREEN, BLUE, YEL = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)
        n41("select-at:50:50"); n41("fill-color:ff0000")
        n41("select-at:150:50"); n41("fill-color:00ff00")
        n41("select-at:250:50"); n41("fill-color:0000ff")
        report((px(50), px(150), px(250)) == (RED, GREEN, BLUE),
               "4.1.1 Sélection : chaque forme recolorée seule (la sélection, pas l'objet n° 1)",
               "%s %s %s" % (px(50), px(150), px(250)))
        ok_all, n_all = n41("select-all")
        n41("fill-color:ffff00")
        report(n_all == 3 and (px(50), px(150), px(250)) == (YEL, YEL, YEL),
               "4.1.1 Sélection : les 3 formes sélectionnées prennent toutes la couleur",
               "%d sélectionnées, %s %s %s" % (n_all, px(50), px(150), px(250)))
        n41("select-at:50:50"); n41("select-add-at:250:50")
        n41("stroke-color:00ff00")
        x = vxml(v41)
        report(rgba_at(v41, 20, 50)[:3] == GREEN and rgba_at(v41, 220, 50)[:3] == GREEN and
               rgba_at(v41, 120, 50)[:3] != GREEN,
               "4.1.1 Sélection : Maj+clic ajoute, le contour va aux deux objets seulement",
               "%s %s %s" % (rgba_at(v41, 20, 50)[:3], rgba_at(v41, 120, 50)[:3], rgba_at(v41, 220, 50)[:3]))
        # objet verrouillé ou masqué : jamais modifié sans être vu
        n41("select-at:50:50"); n41("lock")
        n41("select-all"); n41("fill-color:ff0000")
        report(px(50) == YEL and px(150) == RED and px(250) == RED,
               "4.1.1 Sélection : un objet verrouillé n'est pas recoloré", "%s %s %s" % (px(50), px(150), px(250)))
        n41("unlock-all")
        n41("select-at:150:50"); n41("hide")
        n41("select-all"); n41("fill-color:0000ff")
        n41("show-all")
        report(px(50) == BLUE and px(150) == RED and px(250) == BLUE,
               "4.1.1 Sélection : un objet masqué n'est pas recoloré", "%s %s %s" % (px(50), px(150), px(250)))
        # groupe : la couleur va à toutes ses formes
        n41("select-at:50:50"); n41("select-add-at:150:50"); n41("group")
        n41("select-none"); n41("select-at:50:50"); n41("fill-color:00ff00")
        report(px(50) == GREEN and px(150) == GREEN and px(250) == BLUE,
               "4.1.1 Sélection : un groupe sélectionné recolore toutes ses formes",
               "%s %s %s" % (px(50), px(150), px(250)))
        n41("ungroup")
        # rien de sélectionné : rien ne change
        ok_none, n_none = n41("select-none")
        ok_fill, _ = n41("fill-color:ff00ff")
        report(n_none == 0 and not ok_fill and px(50) == GREEN,
               "4.1.1 Sélection : rien de sélectionné, aucune forme modifiée")
        # tout objet créé devient la sélection (duplication, Pathfinder)
        n41("select-at:250:50")
        _, n_dup = n41("duplicate")
        n41("fill-color:ff0000")
        report(n_dup == 1 and px(250) == RED and px(50) == GREEN,
               "4.1.1 Sélection : la copie (dupliquer) devient la sélection", "%d" % n_dup)
        n41("select-at:50:50"); n41("select-add-at:150:50")
        rp = run("chopgimp-vobjects-pathfinder", image=im41, operation=0)
        n41("fill-color:0000ff")
        report(rp is not None and bool(rp.index(1)) and px(50) == BLUE and px(150) == BLUE and
               px(250) == RED,
               "4.1.1 Sélection : le résultat du Pathfinder devient la sélection",
               "%s %s %s" % (px(50), px(150), px(250)))
        im41.delete()
    except Exception:
        report(False, "4.1.1 sélection", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.1.1 : PSD CMJN aplati avec un profil d'entrée sans table B2A (plantage du sélecteur CMJN)
    try:
        import struct as _st
        import tempfile as _tf

        def _icc_cmyk_input():
            """Profil CMJN de classe « scnr » avec seulement A2B0 (mft2, grille 2) : lcms
            l'ouvre mais ne sait pas convertir vers le CMJN (comme le profil du fichier signalé)."""
            def tag_xyz(x, y, z):
                return b"XYZ \0\0\0\0" + _st.pack(">iii", *(int(v * 65536) for v in (x, y, z)))
            desc = b"desc\0\0\0\0" + _st.pack(">I", 5) + b"CMJN\0" + b"\0" * 79
            clut = bytearray()
            for c in (0, 1):
                for m in (0, 1):
                    for y in (0, 1):
                        for k in (0, 1):
                            L = max(0.0, 100.0 - 30 * (c + m + y) - 60 * k)
                            clut += _st.pack(">HHH", int(L / 100 * 65280), 32768, 32768)
            mft2 = (b"mft2\0\0\0\0" + bytes([4, 3, 2, 0]) +
                    _st.pack(">9i", 65536, 0, 0, 0, 65536, 0, 0, 0, 65536) +
                    _st.pack(">HH", 2, 2) + _st.pack(">HH", 0, 65535) * 4 + bytes(clut) +
                    _st.pack(">HH", 0, 65535) * 3)
            tags = [(b"desc", desc), (b"wtpt", tag_xyz(0.9642, 1.0, 0.8249)), (b"A2B0", mft2)]
            off, table, body = 128 + 4 + 12 * len(tags), b"", b""
            for sig, data in tags:
                data += b"\0" * (-len(data) % 4)
                table += sig + _st.pack(">II", off + len(body), len(data))
                body += data
            size = off + len(body)
            head = (_st.pack(">I", size) + b"lcms" + bytes([2, 0x10, 0, 0]) + b"scnrCMYKLab " +
                    b"\0" * 12 + b"acsp" + b"\0" * 28 + _st.pack(">iii", 63190, 65536, 54061) +
                    b"\0" * 48)
            return head + _st.pack(">I", len(tags)) + table + body

        def _psd_cmyk(path, w, h, icc):
            res = b"8BIM" + _st.pack(">H", 1039) + b"\0\0" + _st.pack(">I", len(icc)) + icc
            res += b"\0" * (len(icc) & 1)
            data = b"".join(bytes([v]) * (w * h) for v in (255 - 200, 255 - 30, 255 - 30, 255 - 0))
            with open(path, "wb") as f:
                f.write(b"8BPS" + _st.pack(">H", 1) + b"\0" * 6 + _st.pack(">HIIHH", 4, h, w, 8, 4))
                f.write(_st.pack(">I", 0) + _st.pack(">I", len(res)) + res + _st.pack(">I", 0))
                f.write(_st.pack(">H", 0) + data)

        icc = _icc_cmyk_input()
        cpath = os.path.join(_tf.gettempdir(), "chopgimp-smoke-cmjn.psd")
        _psd_cmyk(cpath, 64, 40, icc)
        imc = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(cpath))
        prof = Gimp.ColorProfile.new_from_icc_profile(icc)
        okc = imc is not None and imc.get_width() == 64 and len(imc.get_layers()) >= 1
        # la conversion CMJN qui plantait (babl → lcms sans transformation B2A)
        conv = "non testée"
        try:
            space = prof.get_space(Gimp.ColorRenderingIntent.RELATIVE_COLORIMETRIC)
            col = Gegl.Color.new("red")
            cmyk = col.get_cmyk(space)
            conv = "C %.2f M %.2f J %.2f N %.2f" % tuple(cmyk[:4])
        except (AttributeError, TypeError) as e:
            conv = "API absente (%s)" % e
        report(okc and prof is not None, "4.1.1 PSD CMJN aplati avec profil d'entrée sans B2A : ouvert, "
               "conversion CMJN sans plantage", conv)
        if imc is not None:
            imc.delete()
        os.unlink(cpath)
    except Exception:
        report(False, "4.1.1 PSD CMJN", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.2.0 : CMJN façon Photoshop
    def cmyk(image, command):
        r = run("chopgimp-cmyk-command", image=image, command=command)
        return (bool(r.index(1)), r.index(2) or "") if r is not None and \
            r.index(0) == Gimp.PDBStatusType.SUCCESS else (False, "procédure absente")

    try:
        _ok, listing = cmyk(None, "list")
        iso = next((p_ for p_ in listing.split("\n") if p_.endswith("ISOcoated_v2_eci.icc")), "")
        lic = os.path.join(Gimp.data_directory(), "color", "LICENSE-ISOcoated_v2_eci.txt")
        report(bool(iso) and os.path.exists(iso) and os.path.exists(lic),
               "4.2.0 Profil ISO Coated v2 (FOGRA39) fourni avec sa licence", iso)
        okp, pref = cmyk(None, "preferred")
        report(okp and pref.startswith(("ISO Coated v2", "PSO Coated v3")),
               "4.2.0 Profil CMJN de travail par défaut (PSO v3 si téléchargé, sinon ISO v2)", pref)

        imk = Gimp.Image.new(120, 80, Gimp.ImageBaseType.RGB)
        lk = Gimp.Layer.new(imk, "Fond", 120, 80, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imk.insert_layer(lk, None, 0)
        Gimp.context_set_foreground(color(0.1, 0.6, 0.9))
        lk.edit_fill(Gimp.FillType.FOREGROUND)
        ok1, _ = cmyk(imk, "set-cmyk")
        _o, isk = cmyk(imk, "is-cmyk")
        _o, sim = cmyk(imk, "simulation")
        report(ok1 and isk == "1" and sim == pref, "4.2.0 Image > Mode > CMJN : profil de travail en "
               "simulation, mode enregistré", sim)
        ok2, _ = cmyk(imk, "set-rgb")
        _o, isk2 = cmyk(imk, "is-cmyk")
        report(ok2 and isk2 == "0" and imk.get_simulation_profile() is not None,
               "4.2.0 Retour en RVB (le profil de simulation reste)")

        # robustesse : profil illisible, profil d'entrée sans B2A, fichier absent
        junk = os.path.join(TMP, "faux.icc")
        open(junk, "wb").write(b"pas un profil ICC" * 20)
        okj, msgj = cmyk(None, "check|" + junk)
        bad = os.path.join(TMP, "scnr.icc")
        open(bad, "wb").write(_icc_cmyk_input())
        okb, msgb = cmyk(None, "check|" + bad)
        oks, msgs = cmyk(imk, "set-cmyk|" + bad)
        okm, msgm = cmyk(imk, "convert|/nulle/part.icc")
        _o, isk3 = cmyk(imk, "is-cmyk")
        report(not okj and not okb and "convertir" in msgb and not oks and not okm and isk3 == "0",
               "4.2.0 Profil invalide ou sans table de conversion : message, aucun changement",
               "%s | %s" % (msgj[:60], msgb[:70]))

        # conversion CMJN → CMJN (mode de rendu, point noir)
        cmyk(imk, "set-cmyk")
        before = layer_bytes(lk)
        okc, msgc = cmyk(imk, "convert|%s|0|1" % iso)
        report(okc and imk.get_simulation_intent() == Gimp.ColorRenderingIntent.PERCEPTUAL and
               imk.get_simulation_bpc() and layer_bytes(lk)[1:3] == before[1:3],
               "4.2.0 Convertir en profil CMJN (perception, compensation du point noir)", msgc)

        # couleurs sRGB → CMJN du profil (export PDF/X-4)
        okr, txt = cmyk(None, "rgb2cmyk|%s|1|1|0,0,0;1,1,1;1,0,0" % iso)
        try:
            vals = [tuple(float(v) for v in t.split(",")) for t in txt.split(";")] if okr else []
        except ValueError:
            vals = []
        report(len(vals) == 3 and max(vals[1]) < 0.01 and vals[0][3] > 0.6 and vals[2][1] > 0.8,
               "4.2.0 Conversion des couleurs vers le CMJN du profil", txt[:80])

        # PSD CMJN au profil sans B2A : ouvert en mode CMJN, profil de travail à la place
        cpath = os.path.join(TMP, "cmjn-mauvais-profil.psd")
        _psd_cmyk(cpath, 32, 20, _icc_cmyk_input())
        imp = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(cpath))
        if imp is not None:     # ce que fait l'ouverture (gimp-file-load ne l'applique pas)
            run("gimp-image-policy-color-profile", image=imp, interactive=False)
        _o, ispk = cmyk(imp, "is-cmyk") if imp else (False, "")
        _o, simp = cmyk(imp, "simulation") if imp else (False, "")
        report(imp is not None and ispk == "1" and simp == pref,
               "4.2.0 Fichier CMJN à profil inutilisable : ouvert en CMJN, profil de travail", simp)
        if imp is not None:
            imp.delete()

        # Exporter pour l'imprimeur : PDF/X-4 vectoriel, PDF/X-1a, TIFF, plans de travail
        imx, vx, _c = scene(300, 200, [square(20, 20, 80), square(150, 60, 80)])
        imx.set_resolution(150.0, 150.0)
        cmyk(imx, "set-cmyk")
        bgx = Gimp.Layer.new(imx, "Photo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imx.insert_layer(bgx, None, 1)
        Gimp.context_set_foreground(color(0.95, 0.85, 0.2))
        bgx.edit_fill(Gimp.FillType.FOREGROUND)

        def pexport(name, **kw):
            path = os.path.join(TMP, name)
            args = {"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": imx,
                    "file": Gio.File.new_for_path(path)}
            args.update(kw)
            r = run("file-chopgimp-print-export", **args)
            okx = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            return okx, (open(path, "rb").read() if os.path.exists(path) else b""), \
                ("" if okx or r is None else str(r.index(1)))

        okx4, d4, e4 = pexport("imprimeur-x4.pdf", format="pdf-x4", profile="iso-coated",
                               bleed=3.0, **{"crop-marks": True, "artboards": "image"})
        report(okx4 and d4.startswith(b"%PDF-1.6") and b"/GTS_PDFX" in d4 and b"FOGRA39" in d4
               and b"pdfxid:GTS_PDFXVersion>PDF/X-4" in d4 and b"/TrimBox" in d4 and
               b"/BleedBox" in d4 and b"/All" in d4,
               "4.2.0 Export pour l'imprimeur : PDF/X-4, intention de sortie, boîtes, traits de coupe",
               e4 or "%d octets" % len(d4))
        st4 = b"".join(zlib.decompress(m_.group(1)) for m_ in
                       re.finditer(rb"stream\n(x.*?)\nendstream", d4, re.S)
                       if m_.group(1)[:1] == b"x")
        report(b" k" in st4 and not re.search(rb"[\d.]+ [\d.]+ [\d.]+ rg\b", st4) and b"/ICCBased" in d4,
               "4.2.0 PDF/X-4 vectoriel : couleurs des tracés en CMJN, images en RVB balisé")
        okx1, d1, e1 = pexport("imprimeur-x1a.pdf", format="pdf-x1a", profile="image",
                               bleed=2.0, **{"crop-marks": False, "artboards": "image"})
        report(okx1 and d1.startswith(b"%PDF-1.3") and b"/DeviceCMYK" in d1 and
               b"PDF/X-1a:2001" in d1 and b"/DestOutputProfile" in d1,
               "4.2.0 Export pour l'imprimeur : PDF/X-1a (image CMJN, profil intégré)",
               e1 or "%d octets" % len(d1))
        m1 = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", d1)
        exp_w = 300 * 72 / 150.0 + 2 * round(2.0 / 25.4 * 150) * 72 / 150.0
        report(m1 is not None and abs(float(m1.group(1)) - exp_w) < 0.5,
               "4.2.0 Fond perdu ajouté autour de la page", m1.group(1).decode() if m1 else "")
        okt, dt, et = pexport("imprimeur.tif", format="tiff", profile="iso-coated", bleed=0.0,
                              **{"crop-marks": False, "artboards": "image"})
        imt = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(os.path.join(TMP, "imprimeur.tif"))) if okt else None
        if imt is not None:
            run("gimp-image-policy-color-profile", image=imt, interactive=False)
        _o, ist = cmyk(imt, "is-cmyk") if imt else (False, "")
        report(okt and dt[:2] in (b"II", b"MM") and ist == "1",
               "4.2.0 Export pour l'imprimeur : TIFF CMJN relu en mode CMJN", et)
        if imt is not None:
            imt.delete()
        run("chopgimp-artboards-command", image=imx, command="add:0:0:150:200:Gauche")
        run("chopgimp-artboards-command", image=imx, command="add:150:0:150:200:Droite")
        oka, _da, ea = pexport("plans.pdf", format="pdf-x1a", profile="image", bleed=0.0,
                               **{"crop-marks": True, "artboards": "files"})
        fa = [os.path.join(TMP, "plans-0%d-%s.pdf" % (i + 1, n)) for i, n in enumerate(("Gauche", "Droite"))]
        report(oka and all(os.path.exists(f_) for f_ in fa),
               "4.2.0 Export pour l'imprimeur : un fichier par plan de travail", ea)

        # copier-coller d'objets ; la vectorisation sélectionne ses objets
        imx.set_selected_layers([vx])
        n_ok = vcmd(imx, "select-at:60:60")
        rc = run("chopgimp-vobjects-command", image=imx, command="copy-objects")
        pth = Gimp.Path.new(imx, "Cible")
        imx.insert_path(pth, None, 0)
        st_ = pth.bezier_stroke_new_moveto(250, 150)
        pth.bezier_stroke_lineto(st_, 290, 150); pth.bezier_stroke_lineto(st_, 290, 190)
        pth.stroke_close(st_)
        vx2 = Gimp.VectorLayer.new(imx, pth)
        imx.insert_layer(vx2, None, 0)
        vx2.refresh()
        imx.set_selected_layers([vx2])
        vcmd(imx, "split-new")
        n_before = vxml(vx2).count("<path")
        rp = run("chopgimp-vobjects-command", image=imx, command="paste-objects")
        n_after = vxml(vx2).count("<path")
        report(n_ok and rc is not None and bool(rc.index(1)) and rp is not None and bool(rp.index(1))
               and n_after == n_before + 1 and rp.index(2) == 1,
               "4.2.0 Coller des objets dans un calque vectoriel : objets créés et sélectionnés",
               "%d → %d, %d sélectionné(s)" % (n_before, n_after, rp.index(2) if rp else -1))
        imx.delete()

        imv = Gimp.Image.new(120, 80, Gimp.ImageBaseType.RGB)
        lv = Gimp.Layer.new(imv, "Logo", 120, 80, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imv.insert_layer(lv, None, 0)
        Gimp.context_set_foreground(color(1, 1, 1)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        imv.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 20, 40, 40)
        Gimp.context_set_foreground(color(0.8, 0.1, 0.1)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        imv.select_ellipse(Gimp.ChannelOps.REPLACE, 70, 20, 40, 40)
        Gimp.context_set_foreground(color(0.1, 0.2, 0.8)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imv)
        rt = run("chopgimp-image-trace", drawable=lv, options="3-colors", **{"selection-only": False,
                                                                            "live": False})
        tl = rt.index(1) if rt is not None and rt.index(0) == Gimp.PDBStatusType.SUCCESS else None
        rn = run("chopgimp-vobjects-command", image=imv, command="noop") if tl else None
        n_leaves = vxml(tl).count("<path") if tl else 0
        report(tl is not None and rn is not None and rn.index(2) >= 2 and n_leaves >= 2,
               "4.2.0 Le calque vectorisé sélectionne ses objets",
               "%s sélectionné(s) / %d" % (rn.index(2) if rn else "?", n_leaves))
        imv.delete()
        imk.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc"), encoding="utf-8").read()
        mn = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        prn = pdb.lookup_procedure("file-chopgimp-print-export")
        report('"gimp-direct-lasso-tool"' in tr and "app.image-convert-cmyk" in mn and
               "app.chopgimp-cmyk-convert-profile" in mn and prn is not None and
               "<Image>/File/Export" in (prn.get_menu_paths() or []) and
               pdb.lookup_procedure("plug-in-chopgimp-cmyk-download") is not None,
               "4.2.0 Lasso direct, Image > Mode > CMJN, Convertir en profil CMJN, Exporter pour "
               "l'imprimeur, téléchargement PSO v3 présents")
    except Exception:
        report(False, "4.2.0 CMJN", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.2.1 : coller un SVG copié depuis Inkscape / Illustrator
    try:
        svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape='
               '"http://www.inkscape.org/namespaces/inkscape" width="100" height="60" '
               'viewBox="0 0 100 60"><g inkscape:groupmode="layer" inkscape:label="Calque 1">'
               '<rect x="5" y="5" width="30" height="20" fill="#cc2020"/>'
               '<circle cx="60" cy="20" r="12" fill="#2040cc" stroke="#000" stroke-width="2"/>'
               '<path d="M 10 40 L 90 40 L 50 58 Z" fill="#20a040"/></g></svg>')
        ims = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(ims, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(bg, None, 0)
        ims.set_selected_layers([bg])
        n_layers = len(ims.get_layers())
        r1 = run("chopgimp-vobjects-command", image=ims, command="paste-svg:" + svg)
        sel = ims.get_selected_layers()
        vl_ = sel[0] if len(sel) == 1 and isinstance(sel[0], Gimp.VectorLayer) else None
        x1 = vxml(vl_) if vl_ else ""
        report(r1 is not None and bool(r1.index(1)) and r1.index(2) == 3 and vl_ is not None and
               len(ims.get_layers()) == n_layers + 1 and x1.count("<path") == 3,
               "4.2.1 SVG collé sans calque vectoriel actif : nouveau calque, un objet par forme, "
               "sélectionnés", "%s sélectionné(s), %d objets" % (r1.index(2) if r1 else "?",
                                                               x1.count("<path")))
        # centré sur l'image (Ctrl+V) : boîte des formes 5..90 × 5..58 → centre
        # (47,5 ; 31,5) amené en (150 ; 100) : décalage (102,5 ; 68,5)
        tfs = [tuple(map(float, m_.split())) for m_ in
               re.findall(r'<path[^>]*?transform="([^"]+)"', x1)]
        moved = (len(tfs) == 3 and all(abs(t_[4] - 102.5) < 1 and abs(t_[5] - 68.5) < 1 for t_ in tfs)) \
            or re.search(r'd="M ?107\.5[ ,]73\.5', x1) is not None
        report(moved, "4.2.1 SVG collé centré sur l'image (Ctrl+V)", x1[x1.find("<path"):][:200])
        # texte contenant du SVG, collé dans le calque vectoriel actif, sur place
        r2 = run("chopgimp-vobjects-command", image=ims,
                 command="paste-svg-in-place:Copié depuis Illustrator\n" + svg + "\nfin")
        x2 = vxml(vl_) if vl_ else ""
        report(r2 is not None and bool(r2.index(1)) and r2.index(2) == 3 and
               len(ims.get_layers()) == n_layers + 1 and x2.count("<path") == 6,
               "4.2.1 Texte contenant du SVG collé dans le calque vectoriel actif : objets "
               "ajoutés et sélectionnés", "%s sélectionné(s), %d objets" %
               (r2.index(2) if r2 else "?", x2.count("<path")))
        r3 = run("chopgimp-vobjects-command", image=ims, command="paste-svg:pas de SVG ici")
        report(r3 is not None and not r3.index(1) and vxml(vl_).count("<path") == 6,
               "4.2.1 Texte sans SVG : rien collé")
        ims.delete()
        report(pdb.lookup_procedure("plug-in-chopgimp-svg-to-vobjects") is not None,
               "4.2.1 Import SVG du presse-papiers (plug-in-chopgimp-svg-to-vobjects) présent")
    except Exception:
        report(False, "4.2.1 Coller un SVG", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        menus = os.path.join(Gimp.data_directory(), "menus", "image-menu.ui")
        txt = open(menus, encoding="utf-8").read()
        acts_ = re.findall(r'name="action">app\.([^<]+)<', txt)
        dups = sorted(set(a for a in acts_ if acts_.count(a) > 1))
        report(not dups, "3.32.0 Menus : une seule place par commande", ", ".join(dups[:8]))

        def menu_actions(label):
            i = txt.index(">%s</attribute>" % label)
            j = txt.find("\n    </submenu>", i)
            return re.findall(r'name="action">app\.([^<]+)<', txt[i:j])
        fic, edi, sel = menu_actions("_File"), menu_actions("_Edit"), menu_actions("_Select")
        tex, cal = menu_actions("_Texte"), menu_actions("_Layer")
        report("file-export-artboards" in fic and "chopgimp-batch" in fic and
               "dialogs-action-search" in edi and "windows-edit-toolbar" in edi and
               "python-fu-select-and-mask" in sel and "chopgimp-ia-select-subject" in sel and
               not any(a.startswith("dialogs-") for a in tex) and "layers-text-to-path" not in cal and
               "filters-chopgimp-satin" in cal and "filters-chopgimp-pattern-overlay" in cal,
               "3.32.0 Menus Fichier / Édition / Sélection / Texte / Calque façon Photoshop")

        # 4.3.0 : menus allégés (au plus 30 entrées de premier niveau par
        # menu, Débogage dans Aide, plus de liste d'outils, apparence dans
        # Fenêtres > Interface)
        import xml.etree.ElementTree as _ET
        _bar = [m for m in _ET.fromstring(txt).iter("menu")][0]

        def _first_level(node):
            n = 0
            for c in node:
                if c.tag == "section":
                    n += _first_level(c)
                elif c.tag in ("item", "submenu"):
                    n += 1
            return n
        _big = [(t.find("attribute").text, _first_level(t)) for t in _bar
                if t.tag == "submenu" and _first_level(t) > 30]
        aid, fen = menu_actions("_Help"), menu_actions("_Windows")
        report(not _big and "debug-gtk-inspector" in aid and "debug-gtk-inspector" not in fic and
               "tools-rect-select" not in acts_ and "windows-appearance-sombre" in fen and
               "view-zoom-16-1" not in acts_,
               "4.3.0 Menus allégés (premier niveau ≤ 30, Débogage dans Aide, apparence dans "
               "Fenêtres)", str(_big))
        stray = []
        for proc in ("chopgimp-text-outline", "chopgimp-content-aware-fill", "python-fu-command-search",
                     "python-fu-select-and-mask", "chopgimp-export-web", "chopgimp-ia-select-subject"):
            pr = pdb.lookup_procedure(proc)
            if pr is not None:
                stray += [p_ for p_ in (pr.get_menu_paths() or []) if p_.startswith("<Image>")]
        report(not stray, "3.32.0 Plug-ins placés par les menus (plus de chemin en double)",
               ", ".join(stray))
        icons = os.path.join(Gimp.data_directory(), "icons", "PS-Line", "scalable", "apps")
        miss = [n for n in ("gimp-tool-hand", "gimp-tool-rotate-view", "gimp-tool-shape",
                            "gimp-tool-levels", "gimp-tool-curves", "gimp-tool-threshold",
                            "gimp-tool-brightness-contrast")
                if not os.path.exists(os.path.join(icons, n + ".svg"))]
        report(not miss, "3.32.0 Icônes de la boîte à outils (Main, Rotation, Forme, réglages)",
               ", ".join(miss))
    except Exception:
        report(False, "3.32.0 menus", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.4.0 : animation (calques animés, clés, mouvement, export) et mode BD
    try:
        def acmd(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        ima = Gimp.Image.new(64, 48, Gimp.ImageBaseType.RGB)
        bga = Gimp.Layer.new(ima, "Fond", 64, 48, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ima.insert_layer(bga, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        bga.fill(Gimp.FillType.BACKGROUND)
        gid = acmd(ima, "new")
        grp = Gimp.Item.get_by_id(int(gid)) if gid else None
        report(isinstance(grp, Gimp.GroupLayer), "4.4.0 Animation : nouveau calque animé", str(gid))
        acmd(ima, "settings:8:0:5:0")
        k1 = acmd(ima, "key:3", grp)
        info = (acmd(ima, "info") or "").split()
        report(k1 and len(info) >= 3 and float(info[0]) == 8 and info[1:3] == ["0", "5"], "4.4.0 Animation : clé à l'image 4, réglages",
               " ".join(info))
        keys = grp.get_children()            # du haut : la clé de l'image 4 en premier
        acmd(ima, "frame:0")
        v0 = [k.get_visible() for k in keys]
        acmd(ima, "frame:4")
        v4 = [k.get_visible() for k in keys]
        report(v0 == [False, True] and v4 == [True, False],
               "4.4.0 Animation : la bonne clé visible à chaque image", "%s %s" % (v0, v4))
        # une image différente par clé (rouge à l'image 4)
        Gimp.context_set_foreground(color(1, 0, 0))
        keys[0].edit_fill(Gimp.FillType.FOREGROUND)
        tmpd = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim")
        os.makedirs(tmpd, exist_ok=True)
        outs = {}
        for fmt, ext in (("gif", ".gif"), ("webp", ".webp"), ("apng", ".png"), ("png", ".png"),
                         ("mp4", ".mp4"), ("mp4av1", ".mp4"), ("webm", ".webm"), ("webmav1", ".webm")):
            path = os.path.join(tmpd, "anim-" + fmt + ext)
            for f in os.listdir(tmpd):
                if f.startswith("anim-" + fmt):
                    os.remove(os.path.join(tmpd, f))
            r = run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ima,
                    format=fmt, path=path, whole=False, scale=100)
            okr = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            if fmt == "png":
                files = sorted(f for f in os.listdir(tmpd) if f.startswith("anim-png_"))
                outs[fmt] = okr and len(files) == 6
            else:
                outs[fmt] = okr and os.path.exists(path) and os.path.getsize(path) > 0
        apng = os.path.join(tmpd, "anim-apng.png")
        is_apng = os.path.exists(apng) and b"acTL" in open(apng, "rb").read(200)
        report(all(outs[k] for k in ("gif", "webp", "apng", "png")) and is_apng,
               "4.4.0 Animation : export GIF, WebP, APNG, séquence PNG", str(outs))
        report(all(outs[k] for k in ("mp4", "mp4av1", "webm", "webmav1")),
               "4.4.0 Animation : export vidéo MP4 (H.264, AV1), WebM (VP9, AV1)",
               str({k: outs[k] for k in ("mp4", "mp4av1", "webm", "webmav1")}))
        gif = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(os.path.join(tmpd, "anim-gif.gif")))
        report(gif is not None and len(gif.get_layers()) == 2,
               "4.4.0 Animation : GIF à 2 images (images identiques fusionnées)",
               str(len(gif.get_layers())) if gif else "")
        if gif:
            gif.delete()
        # mouvement : la clé de mouvement décale le calque à l'image 4
        mv = Gimp.Layer.new(ima, "Balle", 10, 10, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ima.insert_layer(mv, None, 0)
        mv.fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(ima)
        okm = acmd(ima, "tween:0:0:0:0:1:1:0", mv) is not None and \
            acmd(ima, "tween:4:30:0:0:1:1:0", mv) is not None
        acmd(ima, "frame:4")
        ima.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 64, 48)
        vis = Gimp.Layer.new_from_visible(ima, ima, "v")
        ima.insert_layer(vis, None, 0)
        px_moved = rgba_at(vis, 35, 5)
        report(okm and px_moved[0] > 230 and px_moved[1] < 25,
               "4.4.0 Animation : mouvement interpolé (décalage de 30 px)", str(px_moved))
        ima.delete()
    except Exception:
        report(False, "4.4.0 Animation", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        # Cutteur avec gouttière : deux cases séparées par 20 px
        imk, vlk, ck = scene(300, 300, [square(50, 50, 200), square(270, 270, 20)])
        ck("select-none")
        okk = ck("knife-gap:20:150:20:150:280")
        xk = vxml(vlk)
        report(okk and xk.count("<path ") == 3 and "M 140 50" in xk and "M 160 50" in xk,
               "4.4.0 Cutteur : gouttière de BD (2 cases à 20 px)",
               "%d objets" % xk.count("<path "))
        imk.delete()

        before = set(i.get_id() for i in Gimp.get_images())
        r = run("chopgimp-bd-new-page", run_mode=Gimp.RunMode.NONINTERACTIVE, image=None)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        imb = new[0] if new else None
        boards = run("chopgimp-artboards-command", image=imb, command="list") if imb else None
        names = [l.get_name() for l in imb.get_layers()] if imb else []
        report(imb is not None and boards is not None and boards.index(2).count("Planche") == 1 and
               "Encrage" in names and "Lettrage" in names and any(n.startswith("Cases") for n in names),
               "4.4.0 BD : nouvelle planche (plan de travail, cases, calques)", ", ".join(names))
        if imb:
            imb.set_selected_layers([l for l in imb.get_layers() if l.get_name() == "Lettrage"])
            imb.select_rectangle(Gimp.ChannelOps.REPLACE, 600, 600, 1200, 600)
            rb = run("chopgimp-comic-balloon", run_mode=Gimp.RunMode.NONINTERACTIVE, image=imb,
                     drawables=imb.get_selected_drawables())
            grp_b = [l for l in all_layers(imb.get_layers()) if l.get_name().startswith("Bulle")]
            report(rb is not None and rb.index(0) == Gimp.PDBStatusType.SUCCESS and grp_b,
                   "4.4.0 BD : bulle (forme + texte)", str(len(grp_b)))
            ro = run("chopgimp-bd-onomatopoeia", run_mode=Gimp.RunMode.NONINTERACTIVE, image=imb,
                     drawables=imb.get_selected_drawables())
            report(ro is not None and ro.index(0) == Gimp.PDBStatusType.SUCCESS and
                   any(isinstance(l, Gimp.TextLayer) and l.get_name() == "BOUM !"
                       for l in all_layers(imb.get_layers())),
                   "4.4.0 BD : onomatopée")
            imb.delete()
        report(os.path.exists("/app/share/fonts/chopgimp-bd/Bangers-Regular.ttf") or
               os.path.exists("/app/share/fonts/chopgimp-bd/bangers-Bangers-Regular.ttf"),
               "4.4.0 BD : polices de lettrage (Bangers, Comic Neue)")
    except Exception:
        report(False, "4.4.0 BD", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        tops = re.findall(r'^    <submenu>\n      <attribute name="label" translatable="no">([^<]+)<', ui, re.M)
        stray = []
        # 4.6.0 : le menu Animation est de retour ; seule la BD reste masquée
        for proc in ("chopgimp-bd-new-page", "chopgimp-comic-balloon", "chopgimp-screentone"):
            pr = pdb.lookup_procedure(proc)
            if pr is not None:
                stray += [p_ for p_ in (pr.get_menu_paths() or []) if p_.startswith("<Image>")]
        # chaque entrée de menu d'un greffon a sa procédure (sinon : plantage
        # au démarrage de la fenêtre, 4.4.0)
        missing = sorted(set(n for n in re.findall(r'app\.((?:chopgimp|photogimp|python-fu|plug-in)-[\w-]+)', ui)
                             if pdb.lookup_procedure(n) is None and n not in
                             ("chopgimp-cmyk-convert-profile", "plug-in-reset-all")))  # actions du cœur
        report(not missing, "4.4.0 Menus : chaque entrée de greffon existe", ", ".join(missing))
        report("_BD" not in tops and not stray,
               "4.6.0 Menu BD masqué (pour l'instant)", " ".join(stray))
    except Exception:
        report(False, "4.4.0 menus", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.4.0 (suite) : pantin, os, tracé, effets, substitution, caméra, scènes,
    # poses, brouillons, son, sprites, formats, APNG, BD
    try:
        def acmd2(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def world(im, layer, f):
            v = (acmd2(im, "world:%d" % f, layer) or "1 0 0 1 0 0").split()
            return [float(x) for x in v]

        def solid(im, name, w, h, x, y, rgb):
            l = Gimp.Layer.new(im, name, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.set_offsets(x, y)
            Gimp.context_set_foreground(color(*rgb))
            l.fill(Gimp.FillType.FOREGROUND)
            return l

        imr = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(imr, "Fond", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr.insert_layer(bg, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        bg.fill(Gimp.FillType.BACKGROUND)
        acmd2(imr, "settings:10:0:9:0")

        # rotation réelle (la 1re version n'appliquait que la translation)
        bar = solid(imr, "Barre", 80, 10, 60, 95, (1, 0, 0))
        acmd2(imr, "pivot:40:5", bar)
        acmd2(imr, "tween:0:0:0:90:1:1:0", bar)
        acmd2(imr, "frame:0")
        vis = Gimp.Layer.new_from_visible(imr, imr, "v")
        imr.insert_layer(vis, None, 0)
        top = rgba_at(vis, 100, 65)       # la barre debout : du rouge au-dessus du centre
        side = rgba_at(vis, 65, 100)      # plus rien à gauche
        imr.remove_layer(vis)
        report(top[0] > 200 and top[1] < 60 and side[1] > 200,
               "4.4.0 Mouvement : rotation de 90° autour du pivot", "%s %s" % (top, side))

        # pantin : l'enfant suit le parent
        arm = solid(imr, "Avant-bras", 20, 20, 150, 90, (0, 0, 1))
        acmd2(imr, "parent:%d:-1" % bar.get_tattoo(), arm)
        acmd2(imr, "tween:0:0:0:0:1:1:0", bar)
        acmd2(imr, "tween:5:30:0:0:1:1:0", bar)
        wa = world(imr, arm, 5)
        report(abs(wa[4] - 30) < 0.5 and abs(wa[5]) < 0.5, "4.4.0 Pantin : l'enfant suit le parent",
               str(wa))
        acmd2(imr, "unparent", arm)

        # os : une barre pliée à 90° au milieu
        rod = solid(imr, "Tige", 100, 10, 50, 150, (0, 0.6, 0))
        acmd2(imr, "bones:0.2:0:5:50:5:100:5", rod)
        acmd2(imr, "joints:0:90", rod)
        acmd2(imr, "frame:0")
        vis = Gimp.Layer.new_from_visible(imr, imr, "v")
        imr.insert_layer(vis, None, 0)
        bent = rgba_at(vis, 100, 185)     # la 2e moitié pend vers le bas
        gone = rgba_at(vis, 140, 155)     # plus à droite
        imr.remove_layer(vis)
        report(bent[1] > 100 and bent[0] < 60 and gone[0] > 200,
               "4.4.0 Os : la tige se plie à l'articulation", "%s %s" % (bent, gone))

        # suivre un tracé
        pth = Gimp.Path.new(imr, "Chemin")
        imr.insert_path(pth, None, 0)
        st = pth.bezier_stroke_new_moveto(20, 20)
        pth.bezier_stroke_lineto(st, 180, 20)
        dot = solid(imr, "Point", 10, 10, 0, 0, (0, 0, 0))
        acmd2(imr, "tween:0:0:0:0:1:1:0", dot)
        acmd2(imr, "tween:8:0:0:0:1:1:0", dot)
        acmd2(imr, "path:%d:0" % pth.get_tattoo(), dot)
        w0, w8 = world(imr, dot, 0), world(imr, dot, 8)
        report(abs(w0[4] - 15) < 1 and abs(w8[4] - 175) < 1 and abs(w8[5] - 15) < 1,
               "4.4.0 Suivre un tracé (début et fin)", "%s %s" % (w0[4:], w8[4:]))

        # courbe de vitesse personnalisée : « ralentit » fort, la moitié du
        # temps fait plus de la moitié du chemin
        slow = solid(imr, "Lent", 10, 10, 0, 180, (0, 0, 0))
        ok_b = acmd2(imr, "tween:0:0:0:0:1:1:6", slow) is not None
        acmd2(imr, "tween:8:80:0:0:1:1:0", slow)
        wq, wm = world(imr, slow, 2), world(imr, slow, 4)
        report(ok_b and 0 < wq[4] < 20 and abs(wm[4] - 40) < 1,
               "4.4.0 Courbe de vitesse (Bézier : départ lent, milieu au milieu)",
               "%.1f %.1f" % (wq[4], wm[4]))

        # effets animés
        fx = Gimp.DrawableFilter.new(dot, "gegl:gaussian-blur", "Flou animé")
        dot.append_filter(fx)
        lst = acmd2(imr, "fx-list", dot) or ""
        okfx = acmd2(imr, "fx-key|0|0|0|Flou animé|std-dev-x", dot) is not None and \
            acmd2(imr, "fx-key|6|12|0|Flou animé|std-dev-x", dot) is not None
        report("Flou animé\tstd-dev-x" in lst and okfx, "4.4.0 Effets animés (clés sur un réglage)",
               str(len(lst.splitlines())))

        # substitution
        grp = Gimp.GroupLayer.new(imr, "Bouche")
        imr.insert_layer(grp, None, 0)
        ma = Gimp.Layer.new(imr, "A", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        mo = Gimp.Layer.new(imr, "O", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr.insert_layer(ma, grp, 0)
        imr.insert_layer(mo, grp, 0)
        acmd2(imr, "switch-make", grp)
        acmd2(imr, "switch-set:3:%d" % ma.get_tattoo(), grp)
        acmd2(imr, "frame:0")
        v0 = (ma.get_visible(), mo.get_visible())
        acmd2(imr, "frame:4")
        v4 = (ma.get_visible(), mo.get_visible())
        report(v0 == (False, True) and v4 == (True, False), "4.4.0 Calque de substitution",
               "%s %s" % (v0, v4))

        # caméra
        acmd2(imr, "camera-size:100:60")
        acmd2(imr, "camera-key:0:50:50:1:0:1")
        cm = (acmd2(imr, "camera-matrix:0") or "").split()
        report(len(cm) == 8 and cm[6:] == ["100", "60"], "4.4.0 Caméra (cadre 100 × 60)", " ".join(cm))

        # scènes
        acmd2(imr, "scene-add|0|4|Intro")
        acmd2(imr, "scene-add|5|9|Fin")
        sc1 = acmd2(imr, "scenes") or ""
        okm = acmd2(imr, "scene-move:0:1") is not None
        sc2 = acmd2(imr, "scenes") or ""
        report("Intro" in sc1 and okm and sc2.splitlines()[0].endswith("Fin"),
               "4.4.0 Scènes : ajouter, échanger", sc2.replace("\n", " | "))

        # poses en miroir
        lg = solid(imr, "bras gauche", 10, 10, 0, 0, (0, 0, 0))
        ld = solid(imr, "bras droit", 10, 10, 20, 0, (0, 0, 0))
        acmd2(imr, "tween:0:0:0:30:1:1:0", lg)
        acmd2(imr, "tween:0:0:0:0:1:1:0", ld)
        nc = acmd2(imr, "pose-copy:0", lg)
        acmd2(imr, "pose-paste:7:1")
        wd = world(imr, ld, 7)
        ang = math.degrees(math.atan2(wd[1], wd[0]))
        report(nc and abs(ang + 30) < 1, "4.4.0 Pose collée en miroir (gauche → droit)", "%.1f°" % ang)
        imr.delete()

        # frames : exposer en 2, inverser, répéter ; brouillon non exporté
        ime = Gimp.Image.new(40, 40, Gimp.ImageBaseType.RGB)
        b2 = Gimp.Layer.new(ime, "Fond", 40, 40, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ime.insert_layer(b2, None, 0)
        b2.fill(Gimp.FillType.BACKGROUND)
        g = Gimp.Item.get_by_id(int(acmd2(ime, "new")))
        acmd2(ime, "key:1", g)
        acmd2(ime, "key:2", g)
        acmd2(ime, "expose:0:2:2")
        keys = sorted(int(bytes(b & 0xFF for b in k.get_parasite("chopgimp-anim-start").get_data())
                          .decode().strip("\x00")) for k in g.get_children())
        acmd2(ime, "repeat:0:5:1:0")
        n_rep = len(g.get_children())
        report(keys == [0, 2, 4] and n_rep == 6, "4.4.0 Exposer en 2, répéter",
               "%s, %d clés" % (keys, n_rep))
        sk = Gimp.Item.get_by_id(int(acmd2(ime, "sketch")))
        skey = sk.get_children()[0]
        Gimp.context_set_foreground(color(1, 0, 0))
        skey.edit_fill(Gimp.FillType.FOREGROUND)
        tmpd2 = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim2")
        os.makedirs(tmpd2, exist_ok=True)
        for f_ in os.listdir(tmpd2):
            os.remove(os.path.join(tmpd2, f_))
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="png",
            path=os.path.join(tmpd2, "s.png"), whole=False, scale=100, range="play", aspect="orig")
        firsts = sorted(f_ for f_ in os.listdir(tmpd2) if f_.startswith("s_"))
        im_s = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(tmpd2, firsts[0]))) if firsts else None
        px_s = rgba_at(im_s.get_layers()[0], 20, 20) if im_s else (0, 0, 0, 0)
        report(firsts and px_s[1] > 200, "4.4.0 Brouillon d'animation jamais exporté", str(px_s))
        if im_s:
            im_s.delete()

        # sprites + formats réseaux
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="sheet",
            path=os.path.join(tmpd2, "sheet.png"), whole=False, scale=100, range="play", aspect="orig")
        js = os.path.join(tmpd2, "sheet.json")
        meta = json.load(open(js)) if os.path.exists(js) else {}
        report(os.path.exists(os.path.join(tmpd2, "sheet.png")) and len(meta.get("frames", [])) >= 1,
               "4.4.0 Planche de sprites (PNG + JSON)", str(len(meta.get("frames", []))))
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="apng",
            path=os.path.join(tmpd2, "v916.png"), whole=False, scale=100, range="play", aspect="9:16")
        v916 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(tmpd2, "v916.png")))
        report(v916 is not None and abs(v916.get_width() / v916.get_height() - 9 / 16) < 0.02,
               "4.4.0 Format réseaux 9:16", "%dx%d" % ((v916.get_width(), v916.get_height()) if v916 else (0, 0)))
        if v916:
            v916.delete()

        # import d'un PNG animé (celui du premier test)
        apng_in = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim", "anim-apng.png")
        before = set(i.get_id() for i in Gimp.get_images())
        run("chopgimp-anim-import", run_mode=Gimp.RunMode.NONINTERACTIVE, image=None, files=apng_in, fps=8)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        n_ap = len(new[0].get_layers()[0].get_children()) if new and new[0].get_layers() else 0
        report(n_ap == 2, "4.4.0 Import d'un PNG animé (2 images)", str(n_ap))
        for i in new:
            i.delete()

        # son : un WAV d'une seconde, la vidéo MP4 avec le son
        import gi
        import wave, struct as _st
        wav = os.path.join(tmpd2, "bip.wav")
        with wave.open(wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(b"".join(_st.pack("<h", int(8000 * math.sin(i * 0.12))) for i in range(22050)))
        rs = run("chopgimp-anim-sound-import", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, file=wav)
        has_snd = ime.get_parasite("chopgimp-anim-sound") is not None
        mp4 = os.path.join(tmpd2, "son.mp4")
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="mp4",
            path=mp4, whole=False, scale=100, range="play", aspect="orig")
        audio_ok = False
        try:
            gi.require_version("GstPbutils", "1.0")
            from gi.repository import Gst, GstPbutils
            Gst.init(None)
            info = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(Gst.filename_to_uri(mp4))
            audio_ok = len(info.get_audio_streams()) == 1 and len(info.get_video_streams()) == 1
        except Exception:
            audio_ok = False
        report(has_snd and audio_ok, "4.4.0 Son : import, vidéo MP4 avec la piste son",
               "%s %s" % (has_snd, audio_ok))
        ime.delete()
    except Exception:
        report(False, "4.4.0 Animation (suite)", traceback.format_exc().replace("\n", " | ")[:500])

    try:
        sys.path.insert(0, os.path.join(Gimp.PlugIn.directory() if hasattr(Gimp.PlugIn, "directory")
                                        else "/app/lib/gimp/3.0", "plug-ins", "chopgimp_atelier"))
        sys.path.insert(0, "/app/lib/gimp/3.0/plug-ins/chopgimp_atelier")
        import bd as _bd
        before = set(i.get_id() for i in Gimp.get_images())
        _bd.new_cover("fb", 150, 48, 0.1, True)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        cov = new[0] if new else None
        meta = _bd.page_meta(cov) if cov else {}
        report(cov is not None and meta.get("spine", 0) > 0 and len(_bd.artboards(cov)) == 1,
               "4.4.0 BD : couverture (4e, dos, 1re)", str(meta))
        if cov:
            cov.delete()

        before = set(i.get_id() for i in Gimp.get_images())
        _bd.new_page("a5", 2, 150, "2,2", 4, True, 12800)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        imp = new[0]
        boards = _bd.artboards(imp)
        # une bulle dans chaque planche, l'ordre de lecture
        for nm, bx in (("A", boards[0][0] + 100), ("B", boards[1][0] + 100)):
            imp.select_rectangle(Gimp.ChannelOps.REPLACE, bx, 100, 200, 100)
            _bd.balloon(imp, "parole", "bg", "Salut " + nm, 150)
        msg = _bd.reading_order(imp)
        og = [l for l in imp.get_layers() if l.get_name() == _bd.ORDER_GROUP]
        report(og and len(og[0].get_children()) == 2, "4.4.0 BD : ordre de lecture des bulles", msg)
        # chemin de fer : les deux planches échangées, la bulle suit
        def bx_of(name):
            for l in _bd._all_layers(imp.get_layers()):
                if l.get_name().startswith("Bulle") and l.get_name().endswith(name):
                    return min(c.get_offsets()[1] for c in l.get_children())
            return None
        a0, b0 = bx_of("A"), bx_of("B")
        _bd.reorder_pages(imp, [1, 0])
        a1, b1 = bx_of("A"), bx_of("B")
        report(a0 is not None and abs(a1 - b0) < 2 and abs(b1 - a0) < 2,
               "4.4.0 BD : chemin de fer (planches échangées, les bulles suivent)",
               "A %s→%s, B %s→%s" % (a0, a1, b0, b1))
        imp.delete()
    except Exception:
        report(False, "4.4.0 BD (suite)", traceback.format_exc().replace("\n", " | ")[:500])

    for label, path in [("4.4.0 Préréglage BD — Plume G",
                         os.path.join(Gimp.data_directory(), "tool-presets", "PhotoGIMP", "BD-Plume-G.gtp")),
                        ("4.4.0 Espace de travail Animation",
                         os.path.join(Gimp.sysconf_directory(), "workspaces", "animation.sessionrc")),
                        ("4.4.0 Espace de travail BD",
                         os.path.join(Gimp.sysconf_directory(), "workspaces", "bd.sessionrc"))]:
        report(os.path.exists(path), label, path)
    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("windows-workspace-animation" in ui and "windows-workspace-bd" not in ui,
               "4.6.1 Espace Animation dans le menu, espace BD masqué")
    except Exception:
        report(False, "4.5.3 Espaces masqués", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.5.4 — Fichier > Aplatir des affiches PDF… (plug-in chopgimp_aplatir)
    try:
        import hashlib
        gi_ = __import__("gi")
        gi_.require_version("Poppler", "0.18")
        from gi.repository import Poppler
        import cairo
        adir = os.path.join(TMP, "aplatir")
        import shutil
        shutil.rmtree(adir, ignore_errors=True)
        os.makedirs(os.path.join(adir, "sous"))
        # A4, rectangle bleu visible, rectangle rouge dans un calque OCG masqué, texte Helvetica
        cont = (b"q 0 0 1 rg 50 50 200 200 re f Q\n"
                b"/OC /L1 BDC q 1 0 0 rg 300 500 200 200 re f Q EMC\n"
                b"BT /F1 24 Tf 0 0 0 rg 50 750 Td (Affiche) Tj ET\n")
        objs = [b"<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [5 0 R] "
                b"/D << /Order [5 0 R] /OFF [5 0 R] >> >> >>",
                b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.276 841.89] /Contents 4 0 R "
                b"/Resources << /Font << /F1 6 0 R >> /Properties << /L1 5 0 R >> >> >>",
                b"<< /Length %d >>\nstream\n" % len(cont) + cont + b"endstream",
                b"<< /Type /OCG /Name (Masque) >>",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        pdf, offs = b"%PDF-1.5\n", []
        for i, o in enumerate(objs, 1):
            offs.append(len(pdf))
            pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
        x = len(pdf)
        pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        pdf += b"".join(b"%010d 00000 n \n" % o for o in offs)
        pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
        src = os.path.join(adir, "sous", "affiche.pdf")
        open(src, "wb").write(pdf)
        h0 = hashlib.sha256(pdf).hexdigest()

        def flatten():
            return run("chopgimp-pdf-flatten", **{"run-mode": Gimp.RunMode.NONINTERACTIVE,
                       "folder": Gio.File.new_for_path(adir), "scale": 50.0, "margin": 10.0,
                       "suffix": "-plat"})
        res = flatten()
        st, out, nok = res.index(0), res.index(1), res.index(2)
        dest = os.path.join(out or "", "sous", "affiche-plat.pdf")
        report(st == Gimp.PDBStatusType.SUCCESS and nok == 1 and os.path.isfile(dest),
               "4.5.4 Aplatir des affiches : PDF aplati (non interactif, sous-dossier, suffixe)",
               "%s %s %s" % (st, out, nok))
        doc = Poppler.Document.new_from_file(Gio.File.new_for_path(dest).get_uri(), None)
        pg = doc.get_page(0)
        wmm, hmm = [v * 25.4 / 72 for v in pg.get_size()]
        report(abs(wmm - 125) < 0.2 and abs(hmm - 168.5) < 0.2,
               "4.5.4 Aplatir : A4 à 50 % + marge 10 mm → 125 × 168,5 mm", "%.2f × %.2f" % (wmm, hmm))
        pw, ph = pg.get_size()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(pw) + 1, int(ph) + 1)
        cr = cairo.Context(surf)
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        pg.render_for_printing(cr)
        surf.flush()
        data, stride = surf.get_data(), surf.get_stride()

        def bgr(px, py):   # coordonnées PDF (origine en bas)
            i = int(ph - py) * stride + int(px) * 4
            return tuple(data[i:i + 3])
        m = 10 * 72 / 25.4
        blue, hidden = bgr(m + 75, m + 75), bgr(m + 200, m + 300)
        raw = open(dest, "rb").read()
        flux = b"".join(zlib.decompress(mm_.group(1)) for mm_ in
                        re.finditer(rb"stream\r?\n(x.*?)endstream", raw, re.S))
        # le contenu masqué doit être supprimé, pas seulement recopié dans un calque éteint
        report(blue[0] > 200 and blue[2] < 60 and min(hidden) > 240 and b"0 0 1 rg" in flux and
               b"1 0 0 rg" not in flux and b"BDC" not in flux,
               "4.5.4 Aplatir : calque masqué supprimé, visible gardé", "bleu %s, masqué %s" % (blue, hidden))
        rap = open(os.path.join(out, "rapport.txt"), encoding="utf-8").read()
        report(rap.startswith("Aplatissement : traces · photos : impression · échelle : 50 % · marge : 10 mm"
                              " · suffixe : -plat") and "OK     sous/affiche.pdf  (210 × 297 mm → 125 × 168 mm)"
               in rap and "remplacées : Helvetica" in rap and "Terminé : 1 aplatie(s), 0 échec(s), 1 avec" in rap,
               "4.5.4 Aplatir : rapport.txt (même contenu que le script)", rap.replace("\n", " | ")[:300])
        res2 = flatten()
        report(res2.index(1) == out + "-2" and res2.index(2) == 1 and
               hashlib.sha256(open(src, "rb").read()).hexdigest() == h0 and
               os.path.exists(os.path.join(out, ".aplatir-affiches")),
               "4.5.4 Aplatir : sortie jamais écrasée (-2), ancienne sortie ignorée, original intact",
               "%s %s" % (res2.index(1), res2.index(2)))
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.chopgimp-pdf-prepare" in ui and "app.chopgimp-pdf-flatten" not in ui and
               pdb.lookup_procedure("chopgimp-pdf-flatten") is not None,
               "4.5.8 Menu Fichier > Préparer des PDF… (chopgimp-pdf-flatten gardé hors menu)")
    except Exception:
        report(False, "4.5.4 Aplatir des affiches PDF", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.8 — Fichier > Préparer des PDF… (chopgimp_aplatir) : formats, fond perdu,
    # traits de coupe, gris / CMJN, PNG, PDF regroupé, planche contact, préréglages
    try:
        import hashlib
        import struct as struct_
        gi_ = __import__("gi")
        gi_.require_version("Poppler", "0.18")
        from gi.repository import Poppler
        import cairo
        import shutil
        pdir = os.path.join(TMP, "preparer")
        shutil.rmtree(pdir, ignore_errors=True)
        os.makedirs(os.path.join(pdir, "p"))
        os.makedirs(os.path.join(pdir, "l"))
        # A4 portrait (bleu en bas à gauche, texte en haut) et la même page en paysage
        cont = (b"q 0 0 1 rg 50 50 200 200 re f Q\n"
                b"BT /F1 24 Tf 0 0 0 rg 50 750 Td (Affiche) Tj ET\n")

        def mkpdf(box):
            objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
                    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %s] /Contents 4 0 R "
                    b"/Resources << /Font << /F1 5 0 R >> >> >>" % box,
                    b"<< /Length %d >>\nstream\n" % len(cont) + cont + b"endstream",
                    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
            pdf, offs = b"%PDF-1.5\n", []
            for i, o in enumerate(objs, 1):
                offs.append(len(pdf))
                pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
            x = len(pdf)
            pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
            pdf += b"".join(b"%010d 00000 n \n" % o for o in offs)
            pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
            return pdf
        srcs = {os.path.join(pdir, "p", "affiche.pdf"): mkpdf(b"595.276 841.89"),
                os.path.join(pdir, "l", "paysage.pdf"): mkpdf(b"841.89 595.276")}
        for pth, data in srcs.items():
            open(pth, "wb").write(data)
        h0 = {pth: hashlib.sha256(d).hexdigest() for pth, d in srcs.items()}

        def prep(**kw):
            kw2 = {"run-mode": Gimp.RunMode.NONINTERACTIVE, "folder": Gio.File.new_for_path(pdir)}
            kw2.update(kw)
            r = run("chopgimp-pdf-prepare", **kw2)
            return r.index(0), r.index(1) or "", r.index(2)

        def taille(pth, n=0):
            pg = Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_page(n)
            return tuple(round(v * 25.4 / 72, 1) for v in pg.get_size())

        def npages(pth):
            return Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_n_pages()

        def pixel(pth, xmm, ymm):   # mm depuis le coin haut gauche
            pg = Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_page(0)
            pw, ph = pg.get_size()
            k = 2.0
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(pw * k) + 1, int(ph * k) + 1)
            cr = cairo.Context(surf)
            cr.set_source_rgb(1, 1, 1)
            cr.paint()
            cr.scale(k, k)
            pg.render_for_printing(cr)
            surf.flush()
            i = int(ymm * 72 / 25.4 * k) * surf.get_stride() + int(xmm * 72 / 25.4 * k) * 4
            b_, g_, r_ = surf.get_data()[i:i + 3]
            return (r_, g_, b_)

        def flux(pth):
            raw = open(pth, "rb").read()
            return raw + b"".join(zlib.decompress(m_.group(1)) for m_ in
                                  re.finditer(rb"stream\r?\n(x.*?)endstream", raw, re.S))

        # format A3, ajuster, orientation auto : portrait → 297 × 420, paysage → 420 × 297
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "A3", "fit": "ajuster"})
        tp, tl = taille(os.path.join(out, "p", "affiche.pdf")), taille(os.path.join(out, "l", "paysage.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and nok == 2 and tp == (297.0, 420.0) and tl == (420.0, 297.0),
               "4.5.8 Préparer des PDF : A4 → A3 ajuster, orientation auto (297 × 420 et 420 × 297 mm)",
               "%s %s %s %s" % (st, nok, tp, tl))
        rap = open(os.path.join(out, "rapport.txt"), encoding="utf-8").read()
        report(os.path.basename(out) == "prepares" and "Préparation : format A3" in rap and
               "OK     p/affiche.pdf  (210 × 297 mm → 297 × 420 mm)" in rap and
               "Terminé : 2 préparé(s), 0 échec(s)" in rap and os.path.exists(os.path.join(out, ".aplatir-affiches")),
               "4.5.8 Préparer : rapport.txt, sortie « prepares » marquée", rap.replace("\n", " | ")[:300])
        # 40 × 60 cm : ajuster → bandes noires en haut et en bas ; remplir (haut) → pleine page, rognée
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "40x60", "fit": "ajuster",
                               "orientation": "portrait", "band-color": "#000000"})
        st2, out2, _n = prep(**{"size-mode": "format", "paper-format": "40x60", "fit": "remplir",
                                "orientation": "portrait", "position": "haut", "band-color": "#000000"})
        fa, fr = os.path.join(out, "p", "affiche.pdf"), os.path.join(out2, "p", "affiche.pdf")
        ta, tr = taille(fa), taille(fr)
        band, haut_r = pixel(fa, 200, 3), pixel(fr, 200, 3)
        report(ta == (400.0, 600.0) and tr == (400.0, 600.0) and band == (0, 0, 0) and haut_r != (0, 0, 0)
               and pixel(fr, 3, 590) == (255, 255, 255) and pixel(fa, 200, 300) == (255, 255, 255),
               "4.5.8 Préparer : 40 × 60 ajuster (bandes noires) et remplir haut (rogné, sans bande)",
               "%s %s bande %s remplir %s" % (ta, tr, band, haut_r))
        # fond perdu 3 mm + traits de coupe : 400 + 2 × (3 + 7) mm, bandes prolongées dans le fond
        # perdu ; fond perdu seul en A3 : 303 × 426
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "40x60", "orientation": "portrait",
                               "band-color": "#000000", "bleed": 3.0, "crop-marks": True})
        st2, out2, _n = prep(**{"size-mode": "format", "paper-format": "A3", "bleed": 3.0})
        f3 = os.path.join(out, "p", "affiche.pdf")
        tb, tb2 = taille(f3), taille(os.path.join(out2, "p", "affiche.pdf"))
        px = (pixel(f3, 210, 8.5), pixel(f3, 210, 5), pixel(f3, 1, 10))
        report(tb == (420.0, 620.0) and tb2 == (303.0, 426.0) and px[0] == (0, 0, 0) and
               px[1] == (255, 255, 255) and px[2] != (255, 255, 255),
               "4.5.8 Préparer : fond perdu 3 mm + traits de coupe (40 × 60 → 420 × 620 mm), "
               "fond perdu seul (A3 → 303 × 426)", "%s %s fond perdu/marge/trait %s" % (tb, tb2, px))
        # niveaux de gris
        st, out, nok = prep(**{"colors": "gris"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and re.search(rb"\n[\d.]+ g\n", fl) is not None and
               re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ rg\n", fl) is None and b"DeviceRGB" not in fl,
               "4.5.8 Préparer : niveaux de gris (opérateurs g, aucun RVB)", "%s" % st)
        # CMJN (profil par défaut de Ghostscript), vectoriel et image
        st, out, nok = prep(**{"colors": "cmjn"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        st2, out2, _n = prep(**{"colors": "cmjn", "mode": "image", "dpi": 72})
        fl2 = flux(os.path.join(out2, "p", "affiche.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ [\d.]+ k\n", fl)
               is not None and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ rg\n", fl) is None and
               b"/DeviceCMYK" in fl2 and b"/DeviceRGB" not in fl2,
               "4.5.8 Préparer : CMJN (opérateurs k ; image en DeviceCMYK)", "%s %s" % (st, st2))
        # profil ICC introuvable → refusé proprement
        bad = prep(**{"colors": "cmjn", "icc-profile": os.path.join(pdir, "absent.icc")})
        report(bad[0] != Gimp.PDBStatusType.SUCCESS,
               "4.5.8 Préparer : profil ICC introuvable refusé proprement", "%s" % bad[0])
        # PNG seul, 500 px de grand côté ; pas de PDF
        st, out, nok = prep(**{"output-pdf": False, "image-format": "png", "image-px": 500})
        png = os.path.join(out, "p", "affiche.png")
        wh = struct_.unpack(">II", open(png, "rb").read()[16:24]) if os.path.isfile(png) else None
        report(st == Gimp.PDBStatusType.SUCCESS and wh is not None and max(wh) == 500 and
               not os.path.exists(os.path.join(out, "p", "affiche.pdf")),
               "4.5.8 Préparer : PNG seul (500 px), aucun PDF", "%s %s" % (st, wh))
        # PDF regroupé (2 pages) + planche contact A4
        st, out, nok = prep(**{"group": True, "contact-sheet": True, "output-name": "lot"})
        grp = os.path.join(out, "lot.pdf")
        pc = os.path.join(out, "planche-contact.pdf")
        report(st == Gimp.PDBStatusType.SUCCESS and os.path.isfile(grp) and npages(grp) == 2 and
               not os.path.exists(os.path.join(out, "p")),
               "4.5.8 Préparer : PDF regroupé (2 pages, pas de PDF séparés)",
               "%s %s" % (st, npages(grp) if os.path.isfile(grp) else "absent"))
        report(os.path.isfile(pc) and taille(pc) == (210.0, 297.0) and npages(pc) == 1,
               "4.5.8 Préparer : planche contact A4", "%s" % ((taille(pc),) if os.path.isfile(pc) else "absente"))
        # préréglages : enregistré, relu (A5 gris), préréglage fourni « Affiches A3 imprimeur »
        jp = os.path.join(Gimp.directory(), "chopgimp-pdf-preparer.json")
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "A5", "colors": "gris",
                               "save-preset": "Essai smoke"})
        js = json.load(open(jp, encoding="utf-8")) if os.path.isfile(jp) else {}
        st2, out2, _n = prep(**{"preset": "Essai smoke"})
        t5 = taille(os.path.join(out2, "p", "affiche.pdf"))
        fl = flux(os.path.join(out2, "p", "affiche.pdf"))
        report(js.get("Essai smoke", {}).get("paper-format") == "A5" and t5 == (148.0, 210.0) and
               re.search(rb"\n[\d.]+ g\n", fl) is not None,
               "4.5.8 Préparer : préréglage enregistré puis relu (A5, gris)", "%s %s" % (sorted(js), t5))
        st, out, nok = prep(**{"preset": "Affiches A3 imprimeur"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        report(os.path.basename(out) == "imprimeur" and taille(os.path.join(out, "p", "affiche.pdf")) ==
               (317.0, 440.0) and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ [\d.]+ k\n", fl) is not None,
               "4.5.8 Préparer : préréglage « Affiches A3 imprimeur » (A3 + 3 mm + traits, CMJN)", out)
        report(all(hashlib.sha256(open(p_, "rb").read()).hexdigest() == h for p_, h in h0.items()),
               "4.5.8 Préparer : originaux intacts")
    except Exception:
        report(False, "4.5.8 Préparer des PDF", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — calques et objets (lot 1)
    def nobj(l):
        x = vxml(l)
        return x.count("<path ")
    try:
        im, va, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40), square(200, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        st = pb.bezier_stroke_new_moveto(10, 120)
        for x, y in ((60, 120), (60, 170)):
            pb.bezier_stroke_lineto(st, x, y)
        pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.refresh()
        # A5 : envoyer la sélection vers un autre calque
        im.set_selected_layers([va])
        c("select-at:30:30")
        n0a, n0b = nobj(va), nobj(vb)
        ok = c("send-to-layer:%d" % vb.get_tattoo())
        sel = im.get_selected_layers()
        report(ok and nobj(va) == n0a - 1 and nobj(vb) == n0b + 1 and len(sel) == 1 and sel[0] == vb
               and not va.is_rasterized() and not vb.is_rasterized(),
               "4.5.0 Envoyer vers le calque (objet déplacé, calque cible actif, rien de pixellisé)",
               "%d→%d, %d→%d" % (n0a, nobj(va), n0b, nobj(vb)))
        r = run("chopgimp-vobjects-command", image=im, command="select-none")
        nsel = run("chopgimp-vobjects-command", image=im, command="select-at:30:30").index(2)
        report(nsel == 1 and alpha_at(vb, 30, 30) > 0 and alpha_at(va, 30, 30) == 0,
               "4.5.0 Envoyer vers le calque : même place, sélectionné dans le calque cible",
               "%d %d %d" % (nsel, alpha_at(vb, 30, 30), alpha_at(va, 30, 30)))
        # une seule étape d'annulation : tout revient
        u = c("bench-undo")
        report(u and nobj(va) == n0a and nobj(vb) == n0b,
               "4.5.0 Envoyer vers le calque : une seule étape d'annulation",
               "%s %d %d" % (u, nobj(va), nobj(vb)))
        im.set_selected_layers([va])
        rr = c("bench-redo")
        report(rr and nobj(va) == n0a - 1 and nobj(vb) == n0b + 1, "4.5.0 Envoyer vers le calque : refaire", "%s %d %d" % (rr, nobj(va), nobj(vb)))
        # Nouveau calque avec la sélection
        im.set_selected_layers([va])
        c("select-at:120:30")
        nl0 = len(im.get_layers())
        ok = c("new-layer-from-selection")
        sel = im.get_selected_layers()
        report(ok and len(im.get_layers()) == nl0 + 1 and sel and sel[0] not in (va, vb)
               and nobj(sel[0]) == 1 and nobj(va) == 1 and alpha_at(sel[0], 120, 30) > 0,
               "4.5.0 Nouveau calque avec la sélection", "%d calques" % len(im.get_layers()))
        u = c("bench-undo")
        report(u and len(im.get_layers()) == nl0 and nobj(va) == 2,
               "4.5.0 Nouveau calque avec la sélection : une seule étape d'annulation",
               "%s %d %d" % (u, len(im.get_layers()), nobj(va)))
        im.set_selected_layers([va])
        c("bench-redo")
        # groupe transformé : l'objet envoyé garde sa place vue (transformations des groupes)
        im2, v2, c2 = scene(300, 200, [square(10, 10, 20), square(60, 10, 20)])
        c2("select-all"); c2("group"); c2("scale-objects:2")
        a_before = alpha_at(v2, 130, 40)
        pc = Gimp.Path.new(im2, "C")
        im2.insert_path(pc, None, 0)
        st = pc.bezier_stroke_new_moveto(200, 150)
        pc.bezier_stroke_lineto(st, 220, 150); pc.bezier_stroke_lineto(st, 220, 170); pc.stroke_close(st)
        v3 = Gimp.VectorLayer.new(im2, pc)
        im2.insert_layer(v3, None, 0); v3.refresh()
        im2.set_selected_layers([v2])
        c2("select-all")
        ok = c2("send-to-layer:%d" % v3.get_tattoo())
        report(ok and a_before > 0 and alpha_at(v3, 130, 40) > 0 and alpha_at(v2, 130, 40) == 0,
               "4.5.0 Envoyer un groupe agrandi : il reste à sa place", "%s %d" % (ok, a_before))
        # A6 : Ctrl+X d'objets (copie + suppression), Ctrl+V les recolle, rien de pixellisé
        im3, v4, c3 = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        c3("select-at:30:30")
        ok = c3("cut-objects")
        n_after = nobj(v4)
        okp = c3("paste-objects")
        report(ok and n_after == 1 and okp and nobj(v4) == 2 and alpha_at(v4, 30, 30) > 0
               and not v4.is_rasterized(),
               "4.5.0 Couper / coller des objets (pas de pixellisation)", "%d %d" % (n_after, nobj(v4)))
        # copie d'un objet d'un groupe agrandi : collé où on le voyait (4.2.0 : transformation perdue)
        im4, v5, c4 = scene(300, 200, [square(10, 10, 20), square(60, 10, 20)])
        c4("select-all"); c4("group"); c4("scale-objects:2")
        pe = Gimp.Path.new(im4, "E")
        im4.insert_path(pe, None, 0)
        st = pe.bezier_stroke_new_moveto(250, 150)
        pe.bezier_stroke_lineto(st, 280, 150); pe.bezier_stroke_lineto(st, 280, 180); pe.stroke_close(st)
        v7 = Gimp.VectorLayer.new(im4, pe)
        im4.insert_layer(v7, None, 0); v7.refresh()
        im4.set_selected_layers([v5])
        okc = c4("select-leaf-at:30:30")
        c4("copy-objects")
        im4.set_selected_layers([v7])
        okp = c4("paste-objects")
        report(okc and okp and alpha_at(v7, 50, 50) > 0 and alpha_at(v7, 15, 15) == 0,
               "4.5.0 Copier un objet d'un groupe agrandi : collé où on le voyait",
               "%s %s %d %d" % (okc, okp, alpha_at(v7, 50, 50), alpha_at(v7, 15, 15)))
        # A1 : objets dès la création (« adopt »), calque non pixellisé
        im5 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        pd = Gimp.Path.new(im5, "D")
        im5.insert_path(pd, None, 0)
        st = pd.bezier_stroke_new_moveto(10, 10)
        pd.bezier_stroke_lineto(st, 60, 10); pd.bezier_stroke_lineto(st, 60, 60); pd.stroke_close(st)
        v6 = Gimp.VectorLayer.new(im5, pd)
        im5.insert_layer(v6, None, 0); v6.refresh()
        im5.set_selected_layers([v6])
        # un calque « ancien » (un seul objet jamais modifié) refuse les commandes d'objets
        before = vcmd(im5, "select-inverse")
        oka = vcmd(im5, "adopt")
        vcmd(im5, "select-none")
        after = vcmd(im5, "select-inverse")
        report(not before and oka and after and alpha_at(v6, 50, 20) > 0 and not v6.is_rasterized(),
               "4.5.0 Calque vectoriel en objets dès sa création", "%s %s %s" % (before, oka, after))
        for i in (im, im2, im3, im4, im5):
            i.delete()
    except Exception:
        report(False, "4.5.0 Calques et objets", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — effets par objet, aspect, styles graphiques (lot 2)
    def vq(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    try:
        im, vl, c = scene(320, 200, [square(20, 20, 60), square(180, 20, 60)])
        out_a, out_b = alpha_at(vl, 50, 14), alpha_at(vl, 210, 14)
        c("select-at:50:50")
        # C1 : Zigzag sur l'objet sélectionné seulement (effet vivant, rien de pixellisé)
        ok = c("lpe-add:type=zigzag;size=8;ridges=12")
        x = vxml(vl)
        report(ok and x.count("<lpe>") == 1 and "type=zigzag" in x and not vl.is_rasterized()
               and alpha_at(vl, 210, 14) == out_b and vq(im, "lpe-count") == "1",
               "4.5.0 Zigzag sur l'objet sélectionné seul",
               "%s lpe=%d hors B %d→%d" % (ok, x.count("<lpe>"), out_b, alpha_at(vl, 210, 14)))
        u = c("bench-undo")
        report(u and "<lpe>" not in vxml(vl), "4.5.0 Effet vivant : une étape d'annulation", str(u))
        c("bench-redo")
        # C2 : afficher / masquer, modifier, ordre, supprimer (verbes du panneau Aspect)
        ok1 = c("lpe-add:type=twist;angle=30")
        ok2 = c("lpe-move:1:-1")
        g = vq(im, "lpe-get") or ""
        ok3 = c("lpe-enable:0:0")
        ok4 = c("lpe-edit:1:size=4")
        g2 = vq(im, "lpe-get") or ""
        ok5 = c("lpe-remove:0")
        report(ok1 and ok2 and ok3 and ok4 and ok5 and g.index("twist") < g.index("zigzag")
               and "enabled=0" in g2 and "size=4" in g2 and vq(im, "lpe-count") == "1",
               "4.5.0 Panneau Aspect : masquer, modifier, réordonner, supprimer un effet",
               g2.replace("\n", " ")[:120])
        # C3 : Décomposer l'aspect (le tracé devient celui de l'effet, une étape)
        def nseg(xml):   # segments des tracés (attributs d, sans d-effective)
            return sum(d.count(" C ") for d in re.findall(r' d="([^"]*)"', xml))
        a_zig = alpha_at(vl, 50, 14)
        n_before = nseg(vxml(vl))
        ok = c("expand-appearance")
        x = vxml(vl)
        report(ok and "<lpe>" not in x and "d-effective" not in x and nseg(x) > n_before
               and alpha_at(vl, 50, 14) == a_zig,
               "4.5.0 Décomposer l'aspect", "%s %d→%d" % (ok, n_before, nseg(x)))
        u = c("bench-undo")
        report(u and "<lpe>" in vxml(vl), "4.5.0 Décomposer l'aspect : une étape d'annulation", str(u))
        # E1 : ombre portée = pixels hors de l'objet, dans le XML, relue du XCF
        c("select-none"); c("select-at:210:50")
        before = alpha_at(vl, 250, 88)
        ok = c("rfx-add:type=shadow;dx=8;dy=8;blur=4;opacity=100")
        after = alpha_at(vl, 250, 88)
        report(ok and before == 0 and after > 0 and "<rfx>" in vxml(vl) and alpha_at(vl, 50, 88) == 0,
               "4.5.0 Ombre portée par objet (pixels hors de l'objet)", "%d→%d" % (before, after))
        okg = all(c("fx-add:type=" + t) for t in ("outer-glow", "inner-glow", "blur", "bevel"))
        report(okg and vq(im, "rfx-count") == "5", "4.5.0 Lueurs, flou, biseau par objet", vq(im, "rfx-count"))
        xcf = os.path.join(TMP, "lot2-rfx.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        v2 = [l for l in im2.get_layers() if isinstance(l, Gimp.VectorLayer)][0]
        report(vxml(v2).count("type=shadow") == 1 and alpha_at(v2, 250, 88) > 0,
               "4.5.0 Effets d'objet relus du XCF", str(alpha_at(v2, 250, 88)))
        im2.delete()
        # E2 : styles graphiques (enregistrer, appliquer en un clic, renommer, supprimer)
        ok = c("style-save:Essai lot 2")
        names = (vq(im, "styles") or "").split("\n")
        c("select-none"); c("select-at:50:50")
        oka = c("style-apply:Essai lot 2")
        report(ok and "Essai lot 2" in names and oka and vq(im, "rfx-count") == "5"
               and os.path.exists(os.path.join(Gimp.directory(), "chopgimp-graphic-styles.xml")),
               "4.5.0 Style graphique enregistré puis appliqué", ", ".join(names[:8]))
        report(c("style-rename:Essai lot 2|Essai 2") and c("style-delete:Essai 2")
               and "Essai 2" not in (vq(im, "styles") or ""), "4.5.0 Style graphique renommé, supprimé")
        # ancien parasite de calque « chopgimp-lpe » : lu, puis passé dans les objets
        im3, v3, c3 = scene(320, 200, [square(20, 20, 60), square(180, 20, 60)])
        v3.attach_parasite(Gimp.Parasite.new("chopgimp-lpe", 3, b"[0]\ntype=twist\nangle=45\n"))
        v3.refresh()
        c3("select-at:50:50")
        old_get = vq(im3, "lpe-get") or ""
        ok = c3("lpe-add:type=zigzag")
        x = vxml(v3)
        report("twist" in old_get and ok and x.count("type=twist") == 2 and x.count("type=zigzag") == 1
               and v3.get_parasite("chopgimp-lpe") is None,
               "4.5.0 Ancien effet de calque (chopgimp-lpe) passé dans les objets", old_get.replace("\n", " "))
        u = c3("bench-undo")
        report(u and v3.get_parasite("chopgimp-lpe") is not None and "type=twist" not in vxml(v3),
               "4.5.0 Ancien effet de calque : une étape d'annulation", str(u))
        # menus : un seul sous-menu « Effets » d'effets par objet, panneau Styles graphiques
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.layers-vobjects-fx-zigzag" in ui and "app.layers-vobjects-fx-shadow" in ui
               and "app.layers-vobjects-expand-appearance" in ui and "app.dialogs-graphic-styles" in ui
               and "app.chopgimp-fx-zigzag<" not in ui and "app.chopgimp-fx-width<" not in ui,
               "4.5.0 Menu Vecteur > Effets (par objet), Fenêtres > Styles graphiques")
        for i in (im, im3):
            i.delete()
    except Exception:
        report(False, "4.5.0 Effets par objet", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — sélection sur plusieurs calques, isolation, Sélectionner > Même (lot 3)
    def vq3(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    def nsel3(image, cmd):
        r = run("chopgimp-vobjects-command", image=image, command=cmd)
        return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else -1
    try:
        im, va, c = scene(300, 260, [square(10, 10, 40), square(100, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        for (x, y) in ((10, 120), (100, 120)):
            st = pb.bezier_stroke_new_moveto(x, y)
            for px, py in ((x + 40, y), (x + 40, y + 40), (x, y + 40)):
                pb.bezier_stroke_lineto(st, px, py)
            pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.set_enable_fill(True); vb.set_enable_stroke(True); vb.set_stroke_width(2)
        vb.refresh()
        im.set_selected_layers([vb]); c("split-new")
        # B1 : clic puis Maj+clic sur un objet d'un autre calque → deux calques sélectionnés
        im.set_selected_layers([va])
        ok1 = c("vsel-click:30:30")
        ok2 = c("vsel-click:30:140:1")
        report(ok1 and ok2 and len(im.get_selected_layers()) == 2 and vq3(im, "multi") == "2 2",
               "4.5.0 Sélection d'objets sur deux calques (Maj+clic)",
               "%d calques, %s" % (len(im.get_selected_layers()), vq3(im, "multi")))
        a0, b0 = alpha_at(va, 55, 35), alpha_at(vb, 55, 145)
        ok = c("multi-move:10:0")
        report(ok and a0 == 0 and b0 == 0 and alpha_at(va, 55, 35) > 0 and alpha_at(vb, 55, 145) > 0
               and not va.is_rasterized() and not vb.is_rasterized(),
               "4.5.0 Déplacer des objets de deux calques ensemble",
               "%d %d" % (alpha_at(va, 55, 35), alpha_at(vb, 55, 145)))
        u = c("bench-undo")
        report(u and alpha_at(va, 55, 35) == 0 and alpha_at(vb, 55, 145) == 0,
               "4.5.0 Déplacer sur deux calques : une seule étape d'annulation", str(u))
        c("bench-redo")
        ok = c("vsel-rect:0:0:300:260")
        report(ok and vq3(im, "multi") == "2 4", "4.5.0 Rectangle de sélection à travers les calques",
               vq3(im, "multi"))
        ok = c("deselect-all")
        report(ok and vq3(im, "multi") == "0 0" and len(im.get_selected_layers()) == 1,
               "4.5.0 Clic dans le vide : tout désélectionné, le calque reste", vq3(im, "multi"))
        # D2 : Même épaisseur de contour, à travers les calques
        im.set_selected_layers([vb]); c("vsel-click:120:140")
        okw = c("stroke-align:center:6")
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        oks = c("select-same-width")
        report(okw and oks and vq3(im, "multi") == "2 3",
               "4.5.0 Sélectionner > Même épaisseur de contour (tous les calques)", vq3(im, "multi"))
        # aligner à gauche sur deux calques, une étape
        c("vsel-click:30:30"); c("vsel-click:120:140:1")
        oka = c("align-left")
        report(oka and alpha_at(vb, 135, 145) == 0, "4.5.0 Aligner des objets de deux calques",
               "%s %d" % (oka, alpha_at(vb, 135, 145)))
        u = c("bench-undo")
        report(u and alpha_at(vb, 135, 145) > 0,
               "4.5.0 Aligner sur deux calques : une seule étape d'annulation", str(u))
        # grouper à travers les calques : dans le calque du dessus
        c("vsel-click:30:30"); c("vsel-click:120:140:1")
        na, nb = nobj(va), nobj(vb)
        okg = c("group")
        x = vxml(vb)
        report(okg and nobj(va) == na - 1 and "<group" in x and x.count("<path ") == nb + 1,
               "4.5.0 Grouper des objets de deux calques (dans celui du dessus)",
               "%d %d" % (nobj(va), x.count("<path ")))
        u = c("bench-undo")
        report(u and nobj(va) == na and nobj(vb) == nb,
               "4.5.0 Grouper sur deux calques : une seule étape d'annulation", "%d %d" % (nobj(va), nobj(vb)))
        # Ctrl+Alt+clic : l'objet du dessous, d'un calque à l'autre ; objet suivant au-dessus
        im2, v1, c2 = scene(200, 200, [square(10, 10, 60)])
        p2 = Gimp.Path.new(im2, "B2"); im2.insert_path(p2, None, 0)
        st = p2.bezier_stroke_new_moveto(20, 20)
        for px, py in ((60, 20), (60, 60), (20, 60)):
            p2.bezier_stroke_lineto(st, px, py)
        p2.stroke_close(st)
        v2 = Gimp.VectorLayer.new(im2, p2); im2.insert_layer(v2, None, 0); v2.refresh()
        im2.set_selected_layers([v2]); c2("adopt")
        c2("vsel-click:40:40")
        p1 = vq3(im2, "primary")
        u1 = c2("select-under:40:40"); pu = vq3(im2, "primary")
        u2 = c2("select-under:40:40"); pw = vq3(im2, "primary")
        report(u1 and u2 and p1 == v2.get_name() and pu == v1.get_name() and pw == p1,
               "4.5.0 Ctrl+Alt+clic : objet du dessous à travers les calques", "%s %s %s" % (p1, pu, pw))
        im2.set_selected_layers([v1]); c2("vsel-click:15:15")
        okn = c2("select-next-above")
        report(okn and vq3(im2, "primary") == v2.get_name(),
               "4.5.0 Objet suivant au-dessus à travers les calques", vq3(im2, "primary"))
        # D1 : mode isolation (double-clic), Échap
        oki = c2("isolate-at:15:15")
        lab = vq3(im2, "isolation") or ""
        oke = c2("isolation-exit")
        report(oki and lab.startswith("Isolation") and oke and vq3(im2, "isolation") == "",
               "4.5.0 Mode isolation : entrer, sortir", lab)
        # D2 : même aspect / opacité / mode ; un effet distingue l'aspect
        im3, v3, c3 = scene(300, 100, [square(10, 10, 30), square(60, 10, 30), square(110, 10, 30)])
        c3("vsel-click:20:20")
        oka = c3("select-same-appearance")
        no = nsel3(im3, "select-same-opacity")
        nm = nsel3(im3, "select-same-mode")
        c3("vsel-click:20:20"); c3("lpe-add:type=zigzag"); c3("vsel-click:20:20")
        nl = nsel3(im3, "select-same-appearance")
        report(oka and no == 3 and nm == 3 and nl == 1,
               "4.5.0 Sélectionner > Même aspect, opacité, mode de fusion", "%d %d %d" % (no, nm, nl))
        # F2 : Vue tracés dans le menu Affichage ; Même … dans Vecteur > Sélectionner
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.view-outline" in ui and "app.layers-vobjects-select-same-appearance" in ui,
               "4.5.0 Menus : Affichage > Vue tracés, Sélectionner > Même aspect")
        for i in (im, im2, im3):
            i.delete()
    except Exception:
        report(False, "4.5.0 Sélection sur plusieurs calques", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — style sur plusieurs calques, modes de dessin, modification globale, glisser entre documents (lot 4)
    def vq4(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    def names4(l):
        return re.findall(r'<(path|group) id="\d+" name="([^"]*)"', vxml(l))
    try:
        # 1. un changement de style touche les objets sélectionnés de TOUS les calques
        im, va, c = scene(300, 260, [square(10, 10, 40), square(100, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        for (x, y) in ((10, 120), (100, 120)):
            st = pb.bezier_stroke_new_moveto(x, y)
            for px, py in ((x + 40, y), (x + 40, y + 40), (x, y + 40)):
                pb.bezier_stroke_lineto(st, px, py)
            pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.set_enable_fill(True); vb.set_enable_stroke(True); vb.set_stroke_width(2)
        vb.refresh()
        im.set_selected_layers([vb]); c("split-new")
        im.set_selected_layers([va])
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        multi0 = vq4(im, "multi")
        okf = c("fill-color:ff0000")
        ra, rb, rc = rgba_at(va, 30, 30), rgba_at(vb, 30, 140), rgba_at(vb, 120, 140)
        report(multi0 == "2 2" and okf and ra[:3] == (255, 0, 0) and rb[:3] == (255, 0, 0)
               and rc[:3] != (255, 0, 0),
               "4.5.0 Couleur de fond sur deux calques (objets sélectionnés seulement)",
               "%s %s %s %s" % (multi0, ra, rb, rc))
        u = c("bench-undo")
        report(u and rgba_at(va, 30, 30)[:3] != (255, 0, 0) and rgba_at(vb, 30, 140)[:3] != (255, 0, 0),
               "4.5.0 Couleur sur deux calques : une seule étape d'annulation", str(u))
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        okz = c("lpe-add:type=zigzag;size=6;ridges=10")
        xa, xb = vxml(va), vxml(vb)
        report(okz and xa.count("<lpe>") == 1 and xb.count("<lpe>") == 1,
               "4.5.0 Effet vivant ajouté sur deux calques", "%d %d" % (xa.count("<lpe>"), xb.count("<lpe>")))
        u = c("bench-undo")
        report(u and "<lpe>" not in vxml(va) and "<lpe>" not in vxml(vb),
               "4.5.0 Effet sur deux calques : une seule étape d'annulation", str(u))
        c("vsel-click:120:30")
        c("lpe-add:type=twist;angle=20")
        oks = c("style-save:Essai lot 4")
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        oka = c("style-apply:Essai lot 4")
        report(oks and oka and "type=twist" in vxml(vb) and vxml(va).count("type=twist") == 2,
               "4.5.0 Style graphique appliqué sur deux calques",
               "%d %d" % (vxml(va).count("type=twist"), vxml(vb).count("type=twist")))
        c("style-delete:Essai lot 4")
        oksw = c("swap-fill-stroke")
        u = c("bench-undo")
        report(oksw and u, "4.5.0 Permuter fond et contour sur deux calques (une étape)")
        im.delete()

        # 2. D3 : dessiner derrière / à l'intérieur
        im, vl, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        c("select-at:120:30")
        okm = c("draw-mode:1")
        okr = c("add-rect:110:20:20:20")
        nm = [n for _, n in names4(vl)]
        report(okm and okr and nm[1:] == ["Formes 1", "Rectangle", "Formes 2"],
               "4.5.0 Dessiner derrière : juste derrière l'objet sélectionné", " ".join(nm))
        c("select-none")
        c("add-rect:200:100:20:20")
        nm = [n for _, n in names4(vl)]
        report(nm[1] == "Rectangle" and len(nm) == 5,
               "4.5.0 Dessiner derrière sans sélection : tout en bas du calque", " ".join(nm))
        u = c("bench-undo")
        c("select-at:30:30")
        c("draw-mode:2")
        n0 = vxml(vl).count("<path ")
        oki = c("add-rect:40:40:30:30")
        x = vxml(vl)
        report(oki and 'clip="1"' in x and alpha_at(vl, 65, 65) == 0 and alpha_at(vl, 45, 45) > 0
               and x.count("<path ") == n0 + 2,
               "4.5.0 Dessiner à l'intérieur : groupe d'écrêtage, rien hors de l'objet",
               "%d %d" % (alpha_at(vl, 65, 65), alpha_at(vl, 45, 45)))
        oki2 = c("add-rect:15:15:5:5")
        x2 = vxml(vl)
        report(oki2 and x2.count('clip="1"') == 1 and x2.count("<path ") == n0 + 3,
               "4.5.0 Dessiner à l'intérieur : l'objet suivant va dans le même groupe")
        c("bench-undo")
        u = c("bench-undo")
        report(u and 'clip="1"' not in vxml(vl) and vxml(vl).count("<path ") == n0,
               "4.5.0 Dessiner à l'intérieur : une étape d'annulation par objet", str(u))
        c("draw-mode:0")
        okc = c("draw-mode-cycle")
        c("select-none"); c("add-rect:200:150:10:10")
        nm = [n for _, n in names4(vl)]
        c("draw-mode:0")
        report(okc and nm[1] == "Rectangle", "4.5.0 Maj+D : mode de dessin suivant (normal → derrière)",
               " ".join(nm))
        im.delete()

        # 3. D4 : modification globale (même forme, même taille, même aspect ; calque / document)
        im, va, c = scene(400, 300, [square(10, 10, 30), square(60, 10, 30), square(110, 10, 30),
                                     square(10, 80, 60), ([(200, 10), (260, 10), (230, 60)], True)])
        c("select-at:20:20")
        n_shape = vcmd(im, "global-edit:1:0:0.5") and run("chopgimp-vobjects-command", image=im,
                                                          command="global-edit:1:0:0.5").index(2)
        n_size = run("chopgimp-vobjects-command", image=im, command="global-edit:3:0:0.5").index(2)
        report(n_shape == 4 and n_size == 3,
               "4.5.0 Modification globale : même forme (4), même forme et taille (3)",
               "%s %s" % (n_shape, n_size))
        okf = c("fill-color:00ff00")
        report(okf and rgba_at(va, 125, 25)[:3] == (0, 255, 0) and rgba_at(va, 40, 110)[:3] != (0, 255, 0),
               "4.5.0 Modification globale : la couleur change sur les objets identiques",
               "%s %s" % (rgba_at(va, 125, 25), rgba_at(va, 40, 110)))
        c("select-at:40:110")
        n_look = run("chopgimp-vobjects-command", image=im, command="global-edit:4:0:0.5").index(2)
        report(n_look == 2, "4.5.0 Modification globale : même aspect", str(n_look))
        pc = Gimp.Path.new(im, "C"); im.insert_path(pc, None, 0)
        st = pc.bezier_stroke_new_moveto(300, 200)
        for px, py in ((330, 200), (330, 230), (300, 230)):
            pc.bezier_stroke_lineto(st, px, py)
        pc.stroke_close(st)
        vc = Gimp.VectorLayer.new(im, pc); im.insert_layer(vc, None, 0); vc.refresh()
        im.set_selected_layers([vc]); c("adopt")
        im.set_selected_layers([va]); c("select-at:20:20")
        okd = c("global-edit:3:1:0.5")
        report(okd and vq4(im, "multi") == "2 4",
               "4.5.0 Modification globale dans tout le document (deux calques)", vq4(im, "multi"))
        im.delete()

        # 4. G1 : objets glissés d'un document à l'autre ; SVG collé dans le calque actif
        im, va, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        im2 = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im2, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im2.insert_layer(bg, None, 0)
        im2.set_selected_layers([bg])
        c("select-at:30:30")
        n2 = len(im2.get_layers())
        okg = c("drag-copy-to:%d:200:150" % im2.get_id())
        sel2 = im2.get_selected_layers()
        v2 = sel2[0] if len(sel2) == 1 and isinstance(sel2[0], Gimp.VectorLayer) else None
        report(okg and v2 is not None and len(im2.get_layers()) == n2 + 1 and nobj(v2) == 1
               and alpha_at(v2, 200, 150) > 0 and nobj(va) == 2,
               "4.5.0 Objet glissé sur le canevas d'un autre document (nouveau calque vectoriel, copie)",
               "%s %d" % (okg, len(im2.get_layers())))
        okg2 = c("drag-copy-to:%d" % im2.get_id())
        report(okg2 and len(im2.get_layers()) == n2 + 1 and nobj(v2) == 2 and alpha_at(v2, 30, 30) > 0,
               "4.5.0 Objet glissé vers le calque vectoriel actif d'un autre document, même place")
        u = vcmd(im2, "bench-undo")
        report(u and nobj(v2) == 1, "4.5.0 Glisser entre documents : une étape d'annulation", str(u))
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
               '<rect x="2" y="2" width="30" height="20" fill="#cc2020"/></svg>')
        im2.set_selected_layers([v2])
        nl = len(im2.get_layers())
        r = run("chopgimp-vobjects-command", image=im2, command="paste-svg:" + svg)
        report(r is not None and bool(r.index(1)) and len(im2.get_layers()) == nl and nobj(v2) == 2,
               "4.5.0 SVG (Illustrator / Inkscape) collé dans le calque vectoriel actif",
               "%d calques, %d objets" % (len(im2.get_layers()), nobj(v2)))
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        rc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc"), encoding="utf-8").read()
        report("app.layers-vobjects-draw-inside" in ui and "app.layers-vobjects-global-edit" in ui
               and '"layers-vobjects-draw-mode-cycle" "<Shift>d"' in rc,
               "4.5.0 Menus Vecteur > Mode de dessin, Sélectionner > Modification globale ; Maj+D")
        for i in (im, im2):
            i.delete()
    except Exception:
        report(False, "4.5.0 Lot 4", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 : brosses libres (GPS, CC-BY-SA 3.0 ; David Revoy, CC-BY 3.0)
    try:
        bdir = os.path.join(Gimp.data_directory(), "brushes")
        cats = sorted(d for d in os.listdir(bdir) if d.startswith("ChopGimp-"))
        nb = sum(len(os.listdir(os.path.join(bdir, d))) for d in cats)
        found = [n for n in ("O_Oils 1", "A - 15 Speed Blocking Knife", "P_Graphite Pencil",
                             "A-4 Fairy Dust", "L_Foliage 1") if Gimp.Brush.get_by_name(n)]
        presets = [f for f in os.listdir(os.path.join(Gimp.data_directory(), "tool-presets", "PhotoGIMP"))
                   if f.startswith("Libre-")]
        credits = os.path.exists("/app/share/licenses/chopgimp-brushes/CREDITS.txt")
        report(len(cats) == 8 and nb == 57 and len(found) == 5 and len(presets) == 11 and credits,
               "4.5.0 Brosses libres (8 catégories, 57 brosses, 11 préréglages, crédits)",
               "%d cat., %d brosses, %d trouvées, %d préréglages" % (len(cats), nb, len(found), len(presets)))
    except Exception:
        report(False, "4.5.0 Brosses libres", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        img = Gimp.Image.new(120, 120, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(img, "bg", 120, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        img.insert_layer(bg, None, 0)
        made = vcmd(img, "new-empty-layer")
        vl = img.get_selected_layers()[0]
        empty = vl.is_vector_layer() and "<path " not in vxml(vl)
        vcmd(img, 'paste-svg:<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
                  '<rect width="20" height="20" fill="red"/></svg>')
        inside = len(img.get_layers()) == 2 and vxml(vl).count("<path ") == 1
        report(made and empty and inside, "4.5.0 Nouveau calque vectoriel vide (puis objet ajouté dedans)",
               "créé=%s vide=%s ajout=%s" % (made, empty, inside))
        img.delete()
    except Exception:
        report(False, "4.5.0 Nouveau calque vectoriel vide", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        lui = open(os.path.join(Gimp.data_directory(), "menus", "layers-menu.ui"), encoding="utf-8").read()
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc"), encoding="utf-8").read()
        m = re.search(r'\(action "view-snap-enabled"[^)]*\)', sc)
        icon = os.path.exists("/app/share/gimp/3.0/icons/Default/scalable/apps/chopgimp-magnet-symbolic.svg") or \
            any(os.path.exists(os.path.join(Gimp.data_directory(), "icons", t, "scalable", "apps",
                                            "chopgimp-magnet-symbolic.svg"))
                for t in os.listdir(os.path.join(Gimp.data_directory(), "icons")))
        report("app.view-snap-enabled" in ui and bool(m and "semicolon" in m.group(0)) and icon,
               "4.5.0 Magnétisme : interrupteur général (menu, Ctrl+Maj+;, icône aimant)",
               "menu=%s raccourci=%s icône=%s" % ("app.view-snap-enabled" in ui, bool(m), icon))
        report("app.layers-new-vector-layer" in ui and "app.layers-new-vector-layer" in lui,
               "4.5.0 Menus : Calque > Nouveau calque vectoriel (et clic droit du panneau)")
    except Exception:
        report(False, "4.5.0 Magnétisme / menus", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — animation (lot 1 : ligne de temps en bas, menu Animation)
    try:
        ws = open(os.path.join(Gimp.sysconf_directory(), "workspaces", "animation.sessionrc"),
                  encoding="utf-8").read()
        bottom = ws.split("(side bottom)", 1)
        report(len(bottom) == 2 and "chopgimp-animation" in bottom[1] and "bottom-docks-height" in ws,
               "4.6.0 Espace Animation : ligne de temps dans la zone d'ancrage du bas",
               "side bottom=%s" % (len(bottom) == 2))
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report(">_Animation<" in ui and ">_BD<" not in ui,
               "4.6.0 Menus : Animation affiché, BD masqué",
               "animation=%s bd=%s" % (">_Animation<" in ui, ">_BD<" in ui))
    except Exception:
        report(False, "4.6.0 Espace Animation / menus", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — lot 2 : images clés par propriété (2.7 : les clés 4.4 donnent
    # exactement le même mouvement ; valeurs relevées avec le binaire 4.4/lot 1)
    try:
        def acmd3(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def tween_text(layer):
            p = layer.get_parasite("chopgimp-anim-tween")
            return bytes(b & 0xFF for b in p.get_data()).decode() if p else ""

        legacy = ("pivot 20.00 10.00\n"
                  "key 0 0.00 0.00 0.000 1.0000 1.0000 1\n"
                  "key 5 40.00 10.00 30.000 1.5000 0.5000 0 sm=1\n"
                  "key 9 60.00 -20.00 -45.000 0.8000 0.8000 6 bez=0.2000,1.4000,0.4000,1.0000 sm=1 "
                  "tin=-5.00,3.00 tout=8.00,-2.00\n"
                  "key 14 10.00 30.00 90.000 1.2000 0.3000 4 sx=-1.0000 sy=1.3000\n"
                  "key 18 0.00 0.00 0.000 1.0000 1.0000 5\n"
                  "key 22 5.00 5.00 10.000 1.0000 0.6000 2\n"
                  "key 25 0.00 0.00 0.000 1.0000 1.0000 3\n")
        ref44 = {
            0: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            1: ("1.050441 0.057258 -0.057258 1.050441 4.734 -6.305", 94.8),
            2: ("1.156083 0.215520 -0.215520 1.156083 19.043 -20.886", 82.4),
            3: ("1.248519 0.440653 -0.440653 1.248519 40.847 -38.806", 67.6),
            4: ("1.291551 0.654675 -0.654675 1.291551 62.094 -55.606", 55.2),
            5: ("1.299038 0.750000 -0.750000 1.299038 71.567 -63.433", 50.0),
            6: ("1.299540 0.258495 -0.258495 1.299540 43.767 -34.734", 57.5),
            7: ("1.140162 -0.150105 0.150105 1.140162 31.556 -4.429", 65.0),
            8: ("0.874451 -0.431231 0.431231 0.874451 34.774 24.459", 72.5),
            9: ("0.565685 -0.565685 0.565685 0.565685 50.804 50.000", 80.0),
            10: ("-0.273609 -0.757519 -1.347915 0.486854 200.088 114.838", 37.355),
            11: ("0.135121 -1.316164 -1.590078 -0.163241 180.767 203.728", 27.829),
            12: ("0.134732 -1.315874 -1.590020 -0.162802 180.792 203.678", 27.829),
            13: ("0.039529 -1.237464 -1.571147 -0.050188 186.828 190.246", 29.322),
            14: ("-0.000000 -1.200000 -1.560000 0.000000 189.200 184.000", 30.0),
            15: ("-0.040873 -0.044544 -0.943389 0.865640 144.172 28.344", 63.086),
            16: ("0.518886 0.200156 -0.403256 1.045403 64.250 -10.158", 83.594),
            17: ("0.949606 0.040812 -0.043527 1.012782 6.848 -2.931", 98.086),
            18: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            19: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            20: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            21: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            22: ("0.984808 0.173648 -0.173648 0.984808 18.219 -6.092", 60.0),
            23: ("0.987990 0.154519 -0.154519 0.987990 16.101 -5.531", 64.444),
            24: ("0.995303 0.096811 -0.096811 0.995303 9.883 -3.670", 77.778),
            25: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            26: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
            27: ("1.000000 0.000000 0.000000 1.000000 0.000 0.000", 100.0),
        }
        iml = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        ll = Gimp.Layer.new(iml, "L", 40, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        iml.insert_layer(ll, None, 0)
        ll.set_offsets(50, 60)
        ll.attach_parasite(Gimp.Parasite.new("chopgimp-anim-tween", 1, list(legacy.encode())))
        bad = []
        for f, (w, o) in sorted(ref44.items()):
            acmd3(iml, "frame:%d" % f)
            got = acmd3(iml, "world:%d" % f, ll)
            if got != w or abs(round(ll.get_opacity(), 3) - o) > 1e-6:
                bad.append("%d:%s/%s" % (f, got, round(ll.get_opacity(), 3)))
        report(not bad, "4.6.0 Clés 4.4 : mouvement identique (28 images, courbes, trajectoire, miroir)",
               " ".join(bad[:3]))

        # une clé complète posée sur un ancien calque reste au format 4.4 (pas de « p= »)
        acmd3(iml, "tween:3:12:0:0:1:1:1", ll)
        report(" p=" not in tween_text(ll) and "key 3 12.00" in tween_text(ll),
               "4.6.0 Clé complète : format 4.4 conservé", tween_text(ll)[:80].replace("\n", " | "))

        # pistes séparées : position 0→10 (linéaire), rotation 0→20 (linéaire)
        L, ROT, POS, PIV, MODE = 0, 4, 1, 32, 64
        imp = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "P", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        acmd3(imp, "settings:10:0:30:0")
        ok1 = acmd3(imp, "tween-prop:0:%d:%d:0:0:0:1:1" % (POS, L), lp) is not None and \
            acmd3(imp, "tween-prop:10:%d:%d:100:0:0:1:1" % (POS, L), lp) is not None and \
            acmd3(imp, "tween-prop:0:%d:%d:0:0:0:1:1" % (ROT, L), lp) is not None and \
            acmd3(imp, "tween-prop:20:%d:%d:0:0:90:1:1" % (ROT, L), lp) is not None
        import math
        def wv(f):
            return [float(x) for x in (acmd3(imp, "world:%d" % f, lp) or "1 0 0 1 0 0").split()]
        w5, w15 = wv(5), wv(15)
        a5 = math.degrees(math.atan2(w5[1], w5[0]))
        a15 = math.degrees(math.atan2(w15[1], w15[0]))
        # position : translation du pivot (10, 10) = x de la clé
        px5 = w5[0] * 10 + w5[2] * 10 + w5[4]
        px15 = w15[0] * 10 + w15[2] * 10 + w15[4]
        txt = tween_text(lp)
        report(ok1 and abs(a5 - 22.5) < 0.01 and abs(a15 - 67.5) < 0.01 and
               abs(px5 - 60) < 0.01 and abs(px15 - 110) < 0.01 and " p=1" in txt and " p=4" in txt,
               "4.6.0 Pistes par propriété : position et rotation indépendantes",
               "rot5=%.2f rot15=%.2f x5=%.2f x15=%.2f" % (a5, a15, px5, px15))

        # pivot animé : la rotation tourne autour du pivot de l'image
        acmd3(imp, "tween-prop:0:%d:%d:0:0:0:1:1:0:0" % (PIV, L), lp)
        acmd3(imp, "tween-prop:20:%d:%d:0:0:0:1:1:20:20" % (PIV, L), lp)
        w20 = wv(20)
        # à l'image 20 : rotation 90° autour de (20, 20) + décalage 100 → le coin (0,0) va en (140, 0)
        report(abs(w20[4] - 140) < 0.05 and abs(w20[5] - 0) < 0.05 and " pv=20.00,20.00" in tween_text(lp),
               "4.6.0 Pivot animé (clés de pivot)", "e=%.2f f=%.2f" % (w20[4], w20[5]))

        # mode de fusion maintenu : Normal puis Produit à l'image 8
        mult = int(Gimp.LayerMode.MULTIPLY)
        acmd3(imp, "tween-prop:0:%d:%d:0:0:0:1:1:0:0:%d" % (MODE, L, int(Gimp.LayerMode.NORMAL)), lp)
        acmd3(imp, "tween-prop:8:%d:%d:0:0:0:1:1:0:0:%d" % (MODE, L, mult), lp)
        acmd3(imp, "frame:7")
        m7 = lp.get_mode()
        acmd3(imp, "frame:8")
        m8 = lp.get_mode()
        report(m7 == Gimp.LayerMode.NORMAL and m8 == Gimp.LayerMode.MULTIPLY,
               "4.6.0 Mode de fusion animé (maintenu d'une clé à l'autre)", "%s / %s" % (m7, m8))

        # enregistrement : une translation = une clé de position seule ;
        # une rotation pure = une clé de rotation seule
        imr2 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        lr = Gimp.Layer.new(imr2, "R", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr2.insert_layer(lr, None, 0)
        lr.set_offsets(40, 40)
        r1 = acmd3(imr2, "record-affine:4:1:0:0:1:15:-5", lr)
        t1 = tween_text(lr)
        c, s_ = math.cos(math.radians(30)), math.sin(math.radians(30))
        cx, cy = 65.0, 45.0   # le pivot à l'image 9 : centre + décalage + clé (15, -5)
        r2 = acmd3(imr2, "record-affine:9:%f:%f:%f:%f:%f:%f" % (c, s_, -s_, c, cx - (c * cx - s_ * cy),
                                                              cy - (s_ * cx + c * cy)), lr)
        t2 = tween_text(lr)
        wr = [float(x) for x in acmd3(imr2, "world:9", lr).split()]
        report(r1 == "1" and "key 4 15.00 -5.00" in t1 and " p=1" in t1 and r2 == "4" and " p=4" in t2 and
               abs(math.degrees(math.atan2(wr[1], wr[0])) - 30) < 0.01,
               "4.6.0 Enregistrement : la clé de la propriété touchée (position, rotation)",
               "r1=%s r2=%s" % (r1, r2))
    except Exception:
        report(False, "4.6.0 Clés par propriété", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.0 — lot 3 (image par image) et lot 10 (animations longues)
    try:
        def acmd10(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def ptext(it, name):
            p = it.get_parasite(name)
            return bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0") if p else ""

        def starts(group):
            return sorted(int(ptext(k, "chopgimp-anim-start") or -1) for k in group.get_children())

        def shown(im, f):
            acmd10(im, "frame:%d" % f)
            tmp = Gimp.Image.new(im.get_width(), im.get_height(), Gimp.ImageBaseType.RGB)
            l = Gimp.Layer.new_from_visible(im, tmp, "v")
            tmp.insert_layer(l, None, 0)
            data = bytes(l.get_buffer().get(Gegl.Rectangle.new(0, 0, im.get_width(), im.get_height()),
                                            1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            tmp.delete()
            return data

        im3 = Gimp.Image.new(200, 150, Gimp.ImageBaseType.RGB)
        bg3 = Gimp.Layer.new(im3, "Fond", 200, 150, Gimp.ImageType.RGBA_IMAGE, 100,
                             Gimp.LayerMode.NORMAL)
        im3.insert_layer(bg3, None, 0)
        bg3.fill(Gimp.FillType.WHITE)
        g3 = Gimp.Item.get_by_id(int(acmd10(im3, "new")))
        k0 = g3.get_children()[0]
        Gimp.context_push()
        Gimp.context_set_foreground(color(200, 30, 30))
        im3.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 30, 40, 25)
        k0.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im3)
        k8 = Gimp.Item.get_by_id(int(acmd10(im3, "key:8:1", g3)))   # Maj+Alt+N : dupliquer
        acmd10(im3, "key:4", g3)                       # Alt+N : image vide
        e0, e4, e8 = (acmd10(im3, "key-empty:%d" % f, g3) for f in (0, 4, 8))
        report(starts(g3) == [0, 4, 8] and (e0, e4, e8) == ("0", "1", "0"),
               "4.6.0 Image par image : nouvelle image, dupliquer, cellule vide détectée",
               "%s %s" % (starts(g3), (e0, e4, e8)))

        # exposition en 2 (aux deux images), inverser, répéter en aller-retour
        acmd10(im3, "expose:0:11:2", g3)
        s_exp = starts(g3)
        acmd10(im3, "reverse:0:11", g3)
        s_rev = starts(g3)
        acmd10(im3, "repeat:0:11:2:1", g3)
        s_rep = starts(g3)
        # inverser : chaque cellule garde sa durée (l'image 4 tenue 8 images
        # passe en tête), l'image 12 montre toujours le même dessin
        report(s_exp == [0, 2, 4] and s_rev == [0, 8, 10, 12] and len(s_rep) > len(s_rev),
               "4.6.0 Exposition en 2, inverser, répéter (aller-retour)",
               "%s / %s / %s" % (s_exp, s_rev, s_rep))
        acmd10(im3, "key-type:0:2", g3)
        kt = [k for k in g3.get_children() if ptext(k, "chopgimp-anim-start") == "0"][0]
        report(ptext(kt, "chopgimp-anim-type").strip("\0 ") in ("2", "breakdown"),
               "4.6.0 Type d'image (rupture)", ptext(kt, "chopgimp-anim-type"))

        # 10.5 : rognage au dessin, rendu identique, la peinture agrandit
        im5 = Gimp.Image.new(240, 160, Gimp.ImageBaseType.RGB)
        g5 = Gimp.Item.get_by_id(int(acmd10(im5, "new")))
        a0 = g5.get_children()[0]
        im5.select_rectangle(Gimp.ChannelOps.REPLACE, 100, 60, 30, 20)
        a0.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im5)
        ref0 = shown(im5, 0)
        acmd10(im5, "key:6:1", g5)     # l'image quittée (0) est rognée, la copie aussi
        acmd10(im5, "key:3", g5)       # image vide (née à 1 px)
        # 4.6.2 : la cellule neuve naît rognée ; un remplissage PDB (ici
        # transparent) l'agrandit à toute l'image, « crop-keys » la rogne
        by3 = {int(ptext(k, "chopgimp-anim-start")): k for k in g5.get_children()}[3]
        by3.edit_fill(Gimp.FillType.TRANSPARENT)
        grown3 = (by3.get_width(), by3.get_height()) == (240, 160)
        blank = shown(im5, 3)
        n_crop = acmd10(im5, "crop-keys", g5)                        # l'image 3 (vide)
        after = [shown(im5, f) for f in (0, 3, 6)]
        by_start = {int(ptext(k, "chopgimp-anim-start")): k for k in g5.get_children()}
        sz = {f: (k.get_width(), k.get_height()) for f, k in by_start.items()}
        report(after == [ref0, blank, ref0] and grown3 and n_crop == "1" and sz.get(0) == (30, 20) and
               sz.get(3) == (1, 1) and sz.get(6) == (30, 20),
               "4.6.0 Images économes : rognées à leur dessin, rendu identique",
               "agrandie=%s n=%s %s" % (grown3, n_crop, sz))
        Gimp.pencil(by_start[0], [5.0, 5.0, 230.0, 150.0])
        report(by_start[0].get_width() > 30 and by_start[0].get_height() > 20,
               "4.6.0 Images économes : peindre hors du dessin agrandit l'image",
               "%dx%d" % (by_start[0].get_width(), by_start[0].get_height()))
        Gimp.context_pop()

        # 10.1 : réglage d'aperçu ½ / ¼ enregistré dans l'image
        acmd10(im5, "set:prev=2")
        report("prev=2" in ptext(im5, "chopgimp-animation"),
               "4.6.0 Aperçu de lecture ¼ enregistré", ptext(im5, "chopgimp-animation")[-40:])

        # 10.3 : copie d'export fidèle (mêmes tatouages)
        cp = Gimp.Image.get_by_id(int(acmd10(im3, "export-copy") or 0))
        t_a = [l.get_tattoo() for l in all_layers(im3.get_layers())]
        t_b = [l.get_tattoo() for l in all_layers(cp.get_layers())] if cp else []
        report(cp is not None and t_a == t_b and acmd10(cp, "layers") not in (None, ""),
               "4.6.0 Export en arrière-plan : copie fidèle (tatouages, calques animés)",
               "%s / %s" % (t_a[:4], t_b[:4]))
        if cp:
            cp.delete()

        # 10.4 : montage de scènes en fichiers séparés, assemblées à l'export
        repo10 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        for d in (os.path.join(repo10, "plug-ins", "_common"),
                  os.path.join(repo10, "plug-ins", "chopgimp_animation")):
            if d not in sys.path:
                sys.path.insert(0, d)
        import chopgimp_animation as cga
        acmd10(im3, "settings:12:0:5:0")
        sc2 = os.path.join(TMP, "scene-2.xcf")
        acmd10(im5, "settings:12:0:6:0")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im5, Gio.File.new_for_path(sc2), None)
        cga.set_reel(im3, [".", sc2])
        apng = os.path.join(TMP, "montage.png")
        msg = cga.export(im3, "apng", apng, "reel", 100, True, 85, Gegl.Color.new("white"), False,
                         None, True, False)
        fr = (cga.apng_frames(apng) or []) if os.path.exists(apng) else []
        n_fr = round(sum(f[3] for f in fr) * 12 / 1000)
        report(msg is None and n_fr == 13 and cga.reel(im3) == [".", sc2] and len(im3.get_layers()) == 2,
               "4.6.0 Montage : scènes en fichiers séparés assemblées à l'export",
               "msg=%s images=%s" % (msg, n_fr))
        # R3 : une scène à 24 i/s dans un montage à 12 i/s garde sa durée
        acmd10(im5, "settings:24:0:5:0")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im5, Gio.File.new_for_path(sc2), None)
        msg = cga.export(im3, "apng", apng, "reel", 100, True, 85, Gegl.Color.new("white"), False,
                         None, True, False)
        fr = (cga.apng_frames(apng) or []) if os.path.exists(apng) else []
        n_fr = round(sum(f[3] for f in fr) * 12 / 1000)
        report(msg is None and n_fr == 9,
               "4.6.0 R3 Montage : cadence propre à chaque scène (24 → 12 i/s)",
               "msg=%s images=%s" % (msg, n_fr))
        im3.delete()
        im5.delete()
    except Exception:
        report(False, "4.6.0 Image par image / animations longues",
               traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.0 — lot 4 : animation vectorielle (objets, forme, tracé progressif,
    # netteté du mouvement d'un calque vectoriel)
    try:
        import re as _re4

        def acmd4(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def vq46(im, q):
            r = run("chopgimp-vobjects-query", image=im, query=q)
            return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else ""

        def ev46(im, oid, f):
            return [float(x) for x in vq46(im, "anim-eval:%d:%d" % (oid, f)).split()]

        def shown46(im, oid):
            t = vq46(im, "anim-shown:%d" % oid)
            return [int(x) / 100.0 for x in t.split()] if t else [0, 0, 0, 0]

        def ids46(layer):
            return [int(x) for x in _re4.findall(r'<path id="(\d+)"', vxml(layer))]

        POS, SCA, ROT, OPA, FIL, STR, WID, TRI, SHA = 1, 2, 4, 8, 128, 256, 512, 1024, 2048

        im4, vl4, c4 = scene(240, 120, [square(20, 30, 40), square(140, 30, 40)], sw=4)
        b0 = layer_bytes(vl4)
        x0 = vxml(vl4)
        A, B = ids46(vl4)[:2]
        acmd4(im4, "frame:0")
        ok = c4("anim-set:%d:0:%d:0:0" % (A, POS)) and c4("anim-set:%d:10:%d:60:0" % (A, POS))
        e5 = ev46(im4, A, 5)
        acmd4(im4, "frame:10")
        sb = shown46(im4, A)
        a_old, a_new = alpha_at(vl4, 40, 50), alpha_at(vl4, 100, 50)
        report(ok and abs(e5[1] - 30) < 0.01 and abs(sb[0] - 80) < 1 and a_old == 0 and a_new > 200 and
               vxml(vl4) == x0 and vq46(im4, "anim-objects") == str(A),
               "4.6.0 Objet vectoriel animé : position par objet, objets de base intacts",
               "x5=%.2f shown=%s alpha=%d/%d" % (e5[1], sb, a_old, a_new))

        # rotation et opacité de B ; couleur de fond de A
        c4("anim-set:%d:0:%d:0" % (B, ROT)); c4("anim-set:%d:10:%d:90" % (B, ROT))
        c4("anim-set:%d:0:%d:1" % (B, OPA)); c4("anim-set:%d:10:%d:0.5" % (B, OPA))
        c4("anim-set:%d:0:%d:1:0:0:1" % (A, FIL)); c4("anim-set:%d:10:%d:0:0:1:1" % (A, FIL))
        acmd4(im4, "frame:5")
        # à 45° le carré B devient un losange : un coin du carré est vide,
        # la pointe gauche du losange est pleine
        corner, tip = alpha_at(vl4, 142, 32), alpha_at(vl4, 133, 50)
        px = rgba_at(vl4, 70, 50)
        acmd4(im4, "frame:10")
        ab = alpha_at(vl4, 160, 50)
        report(corner == 0 and tip > 100 and abs(ab - 128) < 6 and
               abs(px[0] - 128) < 12 and abs(px[2] - 128) < 12 and px[1] < 10,
               "4.6.0 Objet vectoriel : rotation, opacité, couleur de fond animées",
               "coin=%d pointe=%d alpha10=%d fond5=%s" % (corner, tip, ab, px))

        # tracé progressif : la moitié du contour (haut et droite) seulement
        acmd4(im4, "frame:0")
        c4("anim-set:%d:0:%d:0:0.5" % (A, TRI))
        bl, tr = alpha_at(vl4, 24, 66), alpha_at(vl4, 56, 34)
        report(bl == 0 and tr > 200, "4.6.0 Tracé progressif (début / fin du contour)",
               "bas-gauche=%d haut-droite=%d" % (bl, tr))

        # tout retirer : le calque redevient identique au pixel près
        c4("anim-clear")
        acmd4(im4, "frame:3")
        report(layer_bytes(vl4) == b0 and vxml(vl4) == x0 and not vq46(im4, "anim-objects"),
               "4.6.0 Sans animation : calque vectoriel inchangé (pixels, objets)")

        # interpolation de forme : carré (image 0) → rectangle large (image 10)
        im5, vl5, c5 = scene(200, 120, [square(20, 30, 40)], sw=2)
        S = ids46(vl5)[0]
        acmd4(im5, "frame:0")
        k0 = c5("anim-key:%d:0:%d" % (S, SHA))
        xs = vxml(vl5)
        xs2 = _re4.sub(r'(<path id="%d"[^>]*? d=")[^"]*"' % S, r'\1M 20 30 L 100 30 L 100 70 L 20 70 Z"', xs, 1)
        run("chopgimp-vobjects-set-xml", layer=vl5, xml=xs2)
        k1 = c5("anim-key:%d:10:%d" % (S, SHA))
        widths = []
        for f in (0, 5, 10):
            acmd4(im5, "frame:%d" % f)
            b = shown46(im5, S)
            widths.append(round(b[2] - b[0], 1))
        h1 = c5("anim-hints:%d:0:20:30" % S) and c5("anim-hints:%d:10:20:30" % S)
        acmd4(im5, "frame:4")
        acmd4(im5, "frame:5")
        wh = shown46(im5, S)
        report(k0 and k1 and xs2 != xs and abs(widths[0] - 40) < 1 and abs(widths[1] - 60) < 2 and
               abs(widths[2] - 80) < 1 and h1 and abs((wh[2] - wh[0]) - 60) < 2,
               "4.6.0 Interpolation de forme entre deux clés (+ indices de forme)",
               "largeurs=%s indices=%s" % (widths, h1))

        # enregistrement automatique : un geste = la clé, l'objet de base reste
        im6, vl6, c6 = scene(200, 120, [square(20, 30, 40)], sw=2)
        R = ids46(vl6)[0]
        x6 = vxml(vl6)
        acmd4(im6, "frame:4")
        c6("vsel-click:40:50")
        r1 = c6("anim-record:30:0")
        e = ev46(im6, R, 4)
        r2 = c6("anim-record:0:0:90")
        e2 = ev46(im6, R, 4)
        sb6 = shown46(im6, R)
        report(r1 and r2 and vxml(vl6) == x6 and abs(e[1] - 30) < 0.01 and int(e[0]) & POS and
               abs(e2[3] - 90) < 0.01 and abs(e2[1] - 30) < 0.01 and abs(sb6[0] - 50) < 1,
               "4.6.0 Enregistrement : un geste de Sélection d'objets crée la clé",
               "e=%s e2=%s" % (e[:4], e2[:4]))

        # XCF : les clés des objets sont gardées, l'image 0 affichée à l'ouverture
        im8, vl8, c8 = scene(200, 120, [square(20, 30, 40)], sw=2)
        Q = ids46(vl8)[0]
        c8("anim-set:%d:0:%d:10:0" % (Q, POS)); c8("anim-set:%d:8:%d:50:0" % (Q, POS))
        acmd4(im8, "frame:8")
        f8 = os.path.join(TMP, "vanim.xcf")
        run("gimp-xcf-save", image=im8, file=Gio.File.new_for_path(f8))
        r8 = run("gimp-xcf-load", file=Gio.File.new_for_path(f8))
        im9 = r8.index(1)
        vl9 = im9.get_layers()[0]
        im9.set_selected_layers([vl9])
        e9 = ev46(im9, Q, 4)
        report(vq46(im9, "anim-objects") == str(Q) and abs(e9[1] - 30) < 0.01 and
               alpha_at(vl9, 70, 50) > 200 and alpha_at(vl9, 25, 35) == 0,
               "4.6.0 XCF : clés des objets conservées, image 0 affichée à l'ouverture",
               "x4=%.2f" % e9[1])

        # 4.4 : un calque vectoriel en mouvement (×3) reste net, pas rééchantillonné
        im7, vl7, c7 = scene(200, 200, [square(20, 20, 20)], sw=2)
        acmd4(im7, "tween-prop:0:2:0:0:0:0:1:1", vl7)
        acmd4(im7, "tween-prop:10:2:0:0:0:0:3:1", vl7)
        acmd4(im7, "frame:10")
        w7 = vl7.get_width()
        ox7, oy7 = vl7.get_offsets()[1:]
        row = [alpha_at(vl7, x, oy7 + vl7.get_height() // 2) for x in range(ox7, ox7 + 12)]
        soft = sum(1 for a in row if 0 < a < 255)
        report(w7 > 60 and soft <= 2 and acmd4(im7, "frame:0") is not None and vl7.get_width() < 30,
               "4.6.0 Calque vectoriel en mouvement : rendu net (vectoriel), pas de pixellisation",
               "largeur=%d bord=%s" % (w7, row))
    except Exception:
        report(False, "4.6.0 Animation vectorielle", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.0 — lot 5 (1re moitié) : cinématique inverse, points fixes, limites,
    # contraintes, mouvements secondaires, étirement, bibliothèque de poses,
    # pantin 4.4 (pivot, parents, os, poses, substitution, automatique)
    try:
        def acmd5(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def lay5(im, name, w, h, x, y, parent=None):
            l = Gimp.Layer.new(im, name, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, parent, 0)
            l.set_offsets(x, y)
            l.fill(Gimp.FillType.WHITE)
            return l

        def piv5(im, l, f=0):
            return [float(v) for v in acmd5(im, "pivot-at:%d" % f, l).split()]

        def world5(im, l, f=0):
            return [float(v) for v in acmd5(im, "world:%d" % f, l).split()]

        def ang5(im, l, f=0):
            w = world5(im, l, f)
            return math.degrees(math.atan2(w[1], w[0]))

        def tt5(l):
            p = l.get_parasite("chopgimp-anim-tween")
            return bytes(b & 0xFF for b in p.get_data()).decode() if p else ""

        im5 = Gimp.Image.new(500, 500, Gimp.ImageBaseType.RGB)
        corps = lay5(im5, "corps", 40, 40, 80, 180)
        bras = lay5(im5, "bras", 100, 20, 100, 190)
        avb = lay5(im5, "avant-bras", 100, 20, 200, 190)
        main = lay5(im5, "main", 30, 20, 300, 190)
        acmd5(im5, "pivot:20:20", corps)
        for l in (bras, avb, main):
            acmd5(im5, "pivot:0:10", l)
        acmd5(im5, "parent:%d" % corps.get_tattoo(), bras)
        acmd5(im5, "parent:%d" % bras.get_tattoo(), avb)
        acmd5(im5, "parent:%d" % avb.get_tattoo(), main)

        # 5.1 : tirer la main, l'avant-bras et le bras suivent (clés de rotation seules)
        r1 = acmd5(im5, "ik:0:250:300:2", main)
        p1 = piv5(im5, main)
        report(r1 is not None and math.hypot(p1[0] - 250, p1[1] - 300) < 0.5 and
               "p=4" in tt5(bras) and "p=4" in tt5(avb) and "key" not in tt5(main),
               "4.6.0 Cinématique inverse : la main tirée, la chaîne suit (clés de rotation)",
               "angles=%s main=(%.1f, %.1f)" % (r1, p1[0], p1[1]))

        # 5.3 : limite de l'avant-bras respectée par l'IK
        acmd5(im5, "limit:0:-10:10", avb)
        r3 = acmd5(im5, "ik:0:160:330:2", main)
        a3 = [float(x) for x in (r3 or "99 99").split()]
        report(r3 is not None and -10.001 <= a3[0] <= 10.001 and "limits r=-10.000,10.000" in tt5(avb),
               "4.6.0 Limites d'angle : l'IK reste entre min et max", "angles=%s" % r3)
        acmd5(im5, "limit:0:off", avb)
        acmd5(im5, "ik:0:250:300:2", main)

        # 5.2 : main épinglée ; le corps bouge, l'IK la garde en place
        pm = piv5(im5, main)
        acmd5(im5, "pin:%f:%f" % (pm[0], pm[1]), main)
        acmd5(im5, "tween-prop:0:1:0:30:-10:0:1:1", corps)
        moved = piv5(im5, main)
        held = acmd5(im5, "hold-pins:0:2:%d" % corps.get_tattoo())
        ph = piv5(im5, main)
        report(held == "1" and math.hypot(moved[0] - pm[0], moved[1] - pm[1]) > 20 and
               math.hypot(ph[0] - pm[0], ph[1] - pm[1]) < 0.5 and "pin " in tt5(main),
               "4.6.0 Point fixe : la main épinglée reste en place quand le corps bouge",
               "avant=(%.1f, %.1f) après=(%.1f, %.1f)" % (moved[0], moved[1], ph[0], ph[1]))

        # 5.12 : bibliothèque de poses (enregistrer, appliquer, mélanger)
        rot_a = ang5(im5, bras)
        n_a = acmd5(im5, "pose-save:0:lot5_a", main)
        acmd5(im5, "tween-prop:0:4:0:0:0:%f:1:1" % (rot_a + 40), bras)
        n_b = acmd5(im5, "pose-save:0:lot5_b", main)
        lst = (acmd5(im5, "pose-list") or "").split("|")
        acmd5(im5, "pose-apply:0:lot5_a", main)
        back = ang5(im5, bras)
        acmd5(im5, "pose-apply:0:lot5_a:lot5_b:0.5", main)
        mid = ang5(im5, bras)
        dl = acmd5(im5, "pose-delete:lot5_a") is not None and acmd5(im5, "pose-delete:lot5_b") is not None
        report(n_a == "4" and n_b == "4" and "lot5_a" in lst and "lot5_b" in lst and
               abs(back - rot_a) < 0.01 and abs(mid - (rot_a + 20)) < 0.01 and dl,
               "4.6.0 Bibliothèque de poses : enregistrer, appliquer, mélanger 50 %",
               "a=%.2f retour=%.2f mélange=%.2f" % (rot_a, back, mid))

        # 5.1 : os d'un calque, tirer le bout plie toutes les articulations
        tige = lay5(im5, "tige", 150, 20, 100, 400)
        acmd5(im5, "pivot:0:10", tige)
        acmd5(im5, "bones:0.35:0:10:50:10:100:10:150:10", tige)
        rb = acmd5(im5, "ik-bones:0:180:470", tige)
        ab = [float(x) for x in (rb or "0 0").split()]   # [articulation 2, articulation 1]
        j1x, j1y = 150.0, 410.0
        a1 = math.radians(ab[1])
        j2x, j2y = j1x + 50 * math.cos(a1), j1y + 50 * math.sin(a1)
        a12 = math.radians(ab[1] + ab[0])
        ex, ey = j2x + 50 * math.cos(a12), j2y + 50 * math.sin(a12)
        report(rb is not None and math.hypot(ex - 180, ey - 470) < 0.5 and " j=" in tt5(tige),
               "4.6.0 Cinématique inverse des os : le bout atteint la cible",
               "angles=%s bout=(%.1f, %.1f)" % (rb, ex, ey))

        # 5.4 : contraintes (regarder vers, entre deux objets, distance fixe)
        im6 = Gimp.Image.new(500, 500, Gimp.ImageBaseType.RGB)
        cible = lay5(im6, "cible", 20, 20, 300, 30)      # pivot (310, 40)
        cible2 = lay5(im6, "cible2", 20, 20, 10, 410)    # pivot (20, 420)
        oeil = lay5(im6, "oeil", 20, 10, 40, 40)         # pivot (50, 45)
        milieu = lay5(im6, "milieu", 10, 10, 0, 0)
        sat = lay5(im6, "satellite", 10, 10, 200, 200)
        acmd5(im6, "rig-set:look:0 50 345 0", oeil)
        a_pt = ang5(im6, oeil)
        acmd5(im6, "rig-set:look:%d 0 0 0" % cible.get_tattoo(), oeil)
        a_ly = ang5(im6, oeil)
        acmd5(im6, "rig-set:between:%d %d 0.25" % (cible.get_tattoo(), cible2.get_tattoo()), milieu)
        pmid = piv5(im6, milieu)
        acmd5(im6, "rig-set:distance:%d 50" % cible.get_tattoo(), sat)
        psat = piv5(im6, sat)
        # boucle : deux calques qui se regardent, sans blocage
        acmd5(im6, "rig-set:look:%d 0 0 0" % oeil.get_tattoo(), cible)
        loop_ok = acmd5(im6, "world:0", oeil) is not None and acmd5(im6, "world:0", cible) is not None
        report(abs(a_pt - 90) < 0.01 and abs(a_ly - math.degrees(math.atan2(-5, 260))) < 0.01 and
               math.hypot(pmid[0] - 237.5, pmid[1] - 135) < 0.01 and
               abs(math.hypot(psat[0] - 310, psat[1] - 40) - 50) < 0.01 and loop_ok,
               "4.6.0 Contraintes : regarder vers (point, calque), entre deux, distance fixe",
               "%.2f° %.2f° entre=(%.1f, %.1f) dist=%.2f" %
               (a_pt, a_ly, pmid[0], pmid[1], math.hypot(psat[0] - 310, psat[1] - 40)))

        # 5.5 : retard et rebond (ressort), déterministe, sans clés
        im7 = Gimp.Image.new(500, 500, Gimp.ImageBaseType.RGB)
        tete = lay5(im7, "tete", 40, 40, 100, 100)
        queue = lay5(im7, "queue", 10, 60, 115, 140)
        acmd5(im7, "tween-prop:0:1:0:0:0:0:1:1", tete)
        acmd5(im7, "tween-prop:10:1:0:150:0:0:1:1", tete)
        acmd5(im7, "tween-prop:40:1:0:150:0:0:1:1", tete)
        acmd5(im7, "pivot:5:0", queue)
        acmd5(im7, "parent:%d" % tete.get_tattoo(), queue)
        acmd5(im7, "rig-set:spring:0.3 0.2", queue)
        q5 = ang5(im7, queue, 5)
        w20 = world5(im7, queue, 20)
        q90 = ang5(im7, queue, 90)
        w20b = world5(im7, queue, 20)
        pq = piv5(im7, queue, 5)
        pt = piv5(im7, tete, 5)
        report(abs(q5) > 2 and abs(q90) < 0.5 and w20 == w20b and
               abs(pq[0] - pt[0]) < 0.01 and abs(pq[1] - (pt[1] + 20)) < 0.01 and "key" not in tt5(queue),
               "4.6.0 Mouvement secondaire : retard et rebond, attaché, déterministe",
               "image5=%.2f° image90=%.3f°" % (q5, q90))

        # 5.11 : étirement selon la vitesse, volume conservé
        balle = lay5(im7, "balle", 20, 20, 0, 300)
        acmd5(im7, "tween-prop:0:1:0:0:0:0:1:1", balle)
        acmd5(im7, "tween-prop:10:1:0:200:0:0:1:1", balle)
        acmd5(im7, "rig-set:squash:1", balle)
        wb = world5(im7, balle, 5)
        wst = world5(im7, balle, 30)
        report(abs(wb[0] * wb[3] - wb[1] * wb[2] - 1) < 1e-3 and abs(wb[0] - 1.5) < 0.01 and
               abs(wst[0] - 1) < 1e-6,
               "4.6.0 Étirement / écrasement : selon la vitesse, sx·sy = 1",
               "a=%.3f d=%.3f arrêt=%.3f" % (wb[0], wb[3], wst[0]))

        # 5.16 : pantin 4.4 (pivot, os, pose copier/miroir, pantin automatique)
        im9 = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        g9 = Gimp.GroupLayer.new(im9, "perso")
        im9.insert_layer(g9, None, 0)
        tronc = lay5(im9, "tronc", 60, 120, 170, 100, g9)
        bg_ = lay5(im9, "bras gauche", 80, 20, 100, 120, g9)
        bd_ = lay5(im9, "bras droit", 80, 20, 220, 120, g9)
        n_auto = acmd5(im9, "auto-rig", g9)
        par_ok = "parent %d" % tronc.get_tattoo() in tt5(bg_)
        acmd5(im9, "tween-prop:3:4:0:0:0:30:1:1", bg_)
        acmd5(im9, "pose-copy:3", bg_)
        np_ = acmd5(im9, "pose-paste:6:1")
        a_m = ang5(im9, bd_, 6) - ang5(im9, tronc, 6)
        # os : une articulation pliée de 90° tourne le segment suivant
        os9 = lay5(im9, "os", 100, 10, 50, 300)
        acmd5(im9, "pivot:0:5", os9)
        acmd5(im9, "bones:0.35:0:5:50:5:100:5", os9)
        acmd5(im9, "joints:0:90", os9)
        jt = "j=90.000" in tt5(os9)
        # pivot : une rotation de 90° autour du pivot (0, 5) → (50, 305) fixe
        acmd5(im9, "tween-prop:0:4:0:0:0:90:1:1", os9)
        po = piv5(im9, os9)
        report(n_auto is not None and int(n_auto) >= 2 and par_ok and np_ is not None and
               abs(a_m + 30) < 0.5 and jt and math.hypot(po[0] - 50, po[1] - 305) < 0.01,
               "4.6.0 Pantin 4.4 : automatique, pose en miroir, os, pivot",
               "auto=%s miroir=%.1f° pivot=(%.1f, %.1f)" % (n_auto, a_m, po[0], po[1]))
        for im_ in (im5, im6, im7, im9):
            im_.delete()
    except Exception:
        report(False, "4.6.0 Pantin avancé (lot 5)", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.0 — lot 5 (2de moitié) : maillage, os intelligents, influence peinte,
    # vues automatiques, contrôleurs, pantins, profondeur, reprise
    try:
        def acmd6(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def lay6(im, name, w, h, x, y, parent=None, fill=True):
            l = Gimp.Layer.new(im, name, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, parent, 0)
            l.set_offsets(x, y)
            if fill:
                l.fill(Gimp.FillType.WHITE)
            return l

        def world6(im, l, f=0):
            return [float(v) for v in acmd6(im, "world:%d" % f, l).split()]

        def flat6(im, x, y):
            acmd6(im, "frame:0")
            vis = Gimp.Layer.new_from_visible(im, im, "v")
            im.insert_layer(vis, None, 0)
            c = vis.get_pixel(x, y).get_rgba()
            im.remove_layer(vis)
            return round(c[0] * 255), round(c[3] * 255)

        # 5.6 : maillage 3×3, point central déplacé de 20 px → la bande noire suit
        im6 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        toile = lay6(im6, "toile", 101, 101, 50, 50)
        im6.select_rectangle(Gimp.ChannelOps.REPLACE, 98, 50, 5, 101)
        Gimp.context_set_foreground(Gegl.Color.new("black"))
        toile.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im6)
        acmd6(im6, "mesh:3:3:0", toile)
        k1 = acmd6(im6, "mesh-key:0:4:20:0", toile)
        pts = [float(v) for v in (acmd6(im6, "mesh-points:0", toile) or "").split()]
        moved = flat6(im6, 120, 100)
        before = flat6(im6, 100, 100)
        report(k1 is not None and len(pts) == 18 and abs(pts[8] - 120.5) < 0.6 and moved[0] < 60 and before[0] > 200,
               "4.6.0 Maillage : le point déplacé déforme le dessin (rendu)",
               "pt4=(%.1f,%.1f) px120=%s px100=%s" % (pts[8] if pts else -1, pts[9] if pts else -1, moved, before))
        acmd6(im6, "mesh-key:10:4:0:0", toile)
        p5 = [float(v) for v in acmd6(im6, "mesh-points:5", toile).split()]
        report(abs(p5[8] - 110.5) < 0.6, "4.6.0 Maillage : points animés par clés (interpolés)", "x5=%.2f" % p5[8])
        acmd6(im6, "mesh:3:3:1", toile)
        moved_b = flat6(im6, 120, 100)
        report(moved_b[0] < 60, "4.6.0 Maillage en courbes (Bézier)", "px120=%s" % (moved_b,))

        # 5.7 : os intelligent — forme corrective mémorisée à 90°, mélangée à 45°
        bras6 = lay6(im6, "bras", 20, 20, 0, 0)
        acmd6(im6, "tween-prop:0:4:0:0:0:0:1:1", bras6)
        acmd6(im6, "tween-prop:20:4:0:0:0:90:1:1", bras6)
        coude = lay6(im6, "coude", 41, 41, 150, 150)
        acmd6(im6, "mesh:2:2:0", coude)
        acmd6(im6, "smart:%d:0" % bras6.get_tattoo(), coude)
        acmd6(im6, "mesh-key:20:0:16:0", coude)
        ns = acmd6(im6, "smart-store:20", coude)
        q20 = [float(v) for v in acmd6(im6, "mesh-points:20", coude).split()]
        q10 = [float(v) for v in acmd6(im6, "mesh-points:10", coude).split()]
        q0 = [float(v) for v in acmd6(im6, "mesh-points:0", coude).split()]
        report(ns == "1" and abs(q20[0] - 166) < 0.1 and abs(q10[0] - 158) < 0.1 and abs(q0[0] - 150) < 0.1,
               "4.6.0 Os intelligent : forme corrective selon l'angle (0° / 45° / 90°)",
               "x0=%.2f x10=%.2f x20=%.2f" % (q0[0], q10[0], q20[0]))

        # 5.8 : influence des os peinte
        os6 = lay6(im6, "queue", 100, 20, 0, 170)
        acmd6(im6, "rig-set:bones:3 0 10 50 10 100 10", os6)
        acmd6(im6, "weights-paint:1:25:10:15:1", os6)
        w1 = float(acmd6(im6, "weights-at:1:25:10", os6))
        w0 = float(acmd6(im6, "weights-at:0:25:10", os6))
        wf = float(acmd6(im6, "weights-at:1:80:10", os6))
        report(w1 > 0.9 and w0 < 0.1 and wf > 0.99 and
               os6.get_parasite("chopgimp-bone-weights") is not None,
               "4.6.0 Influence des os peinte (carte de poids par os)", "w1=%.2f w0=%.2f loin=%.2f" % (w1, w0, wf))

        # l'opération os utilise la carte : tout peint sur le 1er os → pas de pliure
        acmd6(im6, "joints:0:90", os6)
        bent_auto = flat6(im6, 80, 180)
        for xx in range(0, 101, 20):
            acmd6(im6, "weights-paint:0:%d:10:60:1" % xx, os6)
        bent_w = flat6(im6, 80, 180)
        report(bent_auto[1] < 128 and bent_w[1] > 200,
               "4.6.0 Influence peinte : utilisée par l'opération os (rendu)",
               "auto=%s peinte=%s" % (bent_auto, bent_w))

        # 5.10 : contrôleur « sourire » : rotation 0…40°, animé
        acmd6(im6, "ctrl-add:sourire")
        bouche = lay6(im6, "bouche", 20, 10, 80, 120)
        acmd6(im6, "ctrl-target:sourire:rotation:0:40", bouche)
        acmd6(im6, "ctrl-target:sourire:y:0:-10", bouche)
        acmd6(im6, "ctrl-value:sourire:0:0.5")
        a_half = math.degrees(math.atan2(world6(im6, bouche)[1], world6(im6, bouche)[0]))
        acmd6(im6, "ctrl-value:sourire:0:0:1")
        acmd6(im6, "ctrl-value:sourire:10:1:1")
        v5 = float(acmd6(im6, "ctrl-get:sourire:5"))
        w10 = world6(im6, bouche, 10)
        a10 = math.degrees(math.atan2(w10[1], w10[0]))
        report(abs(a_half - 20) < 0.01 and abs(v5 - 0.5) < 1e-3 and abs(a10 - 40) < 0.01,
               "4.6.0 Contrôleur : plusieurs propriétés, valeur animée par clés",
               "50%%=%.2f° v5=%.3f a10=%.2f°" % (a_half, v5, a10))

        # 5.9 : changement de vue par le contrôleur, puis par l'angle d'un os
        tete = Gimp.GroupLayer.new(im6, "tête")
        im6.insert_layer(tete, None, 0)
        for nm in ("profil", "trois-quarts", "face"):
            lay6(im6, nm, 10, 10, 0, 0, tete)
        acmd6(im6, "switch-make", tete)
        acmd6(im6, "view-drive:ctrl:sourire", tete)
        s0, s5, s10 = [acmd6(im6, "switch-at:%d" % f, tete) for f in (0, 5, 10)]
        acmd6(im6, "view-drive:bone:%d:0" % bras6.get_tattoo(), tete)
        b0, b20 = acmd6(im6, "switch-at:0", tete), acmd6(im6, "switch-at:20", tete)
        report((s0, s5, s10) == ("face", "trois-quarts", "profil") and (b0, b20) == ("trois-quarts", "profil"),
               "4.6.0 Changement de vue automatique (curseur, angle d'os)",
               "%s/%s/%s %s/%s" % (s0, s5, s10, b0, b20))

        # 5.14 : profondeur — parallaxe de caméra, tête tournée
        im7 = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        decor = lay6(im7, "décor", 50, 50, 0, 0)
        acmd6(im7, "depth:1000", decor)
        acmd6(im7, "camera-size:400:400")
        acmd6(im7, "camera-key:0:200:200:1:0:0")
        acmd6(im7, "camera-key:10:300:200:1:0:0")
        e10 = world6(im7, decor, 10)[4]
        tt = lay6(im7, "tête", 40, 40, 100, 100)
        nez = lay6(im7, "nez", 10, 10, 115, 120)
        acmd6(im7, "pivot:20:20", tt)
        acmd6(im7, "parent:%d" % tt.get_tattoo(), nez)
        acmd6(im7, "depth:-20", nez)
        acmd6(im7, "turn:30", tt)
        en = world6(im7, nez, 0)[4]
        report(abs(e10 - 50) < 0.01 and abs(en - 10) < 0.01,
               "4.6.0 Profondeur 2,5D : parallaxe de caméra, tête tournée",
               "décor=%.2f nez=%.2f" % (e10, en))

        # 5.13 : bibliothèque de pantins
        g1 = acmd6(im7, "puppet:0")
        names = [l.get_name() for l in im7.get_layer_by_tattoo(int(g1)).get_children()] if g1 else []
        main = [l for l in im7.get_layer_by_tattoo(int(g1)).get_children() if l.get_name() == "Main gauche"][0]
        pm = main.get_parasite("chopgimp-anim-tween")
        tm = bytes(b & 0xFF for b in pm.get_data()).decode() if pm else ""
        report(len(names) == 14 and "parent " in tm and "limits r=" in tm,
               "4.6.0 Bibliothèque de pantins : humain (14 parties, parents, limites)",
               "%d parties" % len(names))
        others = [acmd6(im7, "puppet:%d" % k) for k in (1, 2, 3)]
        report(all(others), "4.6.0 Pantins quadrupède, oiseau, visage", str(others))

        # 5.15 : reprise d'animation entre deux pantins humains
        g2 = acmd6(im7, "puppet:0")
        t1 = [l for l in im7.get_layer_by_tattoo(int(g1)).get_children() if l.get_name() == "Tête"][0]
        t2 = [l for l in im7.get_layer_by_tattoo(int(g2)).get_children() if l.get_name().startswith("Tête")][0]
        acmd6(im7, "tween-prop:5:4:0:0:0:30:1:1", t1)
        nr = acmd6(im7, "retarget:%s" % g1, im7.get_layer_by_tattoo(int(g2)))
        w2 = world6(im7, t2, 5)
        a2 = math.degrees(math.atan2(w2[1], w2[0]))
        report(nr is not None and int(nr) >= 1 and abs(a2 - 30) < 0.01,
               "4.6.0 Reprise d'animation d'un pantin à l'autre (par nom)", "n=%s angle=%.2f" % (nr, a2))

    except Exception:
        report(False, "4.6.0 Pantin avancé (2de moitié)", traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — lots 6 et 7 : cycles, physique, synchro labiale, tremblement,
    # préréglages, texte animé, symboles animés (occurrences)
    try:
        def acmd7(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def ev7(im, l, f):
            return [float(v) for v in acmd7(im, "tween-eval:%d" % f, l).split()]

        def lay7(im, name, w, h, x, y, rgb=(1, 1, 1), parent=None):
            l = Gimp.Layer.new(im, name, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, parent, 0)
            l.set_offsets(x, y)
            Gimp.context_set_foreground(color(*rgb))
            l.fill(Gimp.FillType.FOREGROUND)
            return l

        def vis7(im, f, x, y):
            acmd7(im, "frame:%d" % f)
            v = Gimp.Layer.new_from_visible(im, im, "v")
            im.insert_layer(v, None, 0)
            c = v.get_pixel(x, y).get_rgba()
            im.remove_layer(v)
            return [round(c[i] * 255) for i in range(4)]

        def cover7(im, f, l):
            # part des pixels opaques du calque (rendu, filtres compris)
            acmd7(im, "frame:%d" % f)
            v = Gimp.Layer.new_from_visible(im, im, "v")
            im.insert_layer(v, None, 0)
            r = v.histogram(Gimp.HistogramChannel.ALPHA, 0.5, 1.0)
            im.remove_layer(v)
            return r[6]

        # 6.1 : cycle de marche sur le pantin humain (14 parties), une boucle
        im8 = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        acmd7(im8, "settings:24:0:47:0")
        g8 = im8.get_layer_by_tattoo(int(acmd7(im8, "puppet:0")))
        parts = {l.get_name(): l for l in g8.get_children()}
        n8 = acmd7(im8, "cycle:0:0:24:1:1:25:20:0:0:1", g8)
        th = parts["Cuisse gauche"]
        r6, r18, r0, r24 = (ev7(im8, th, f)[2] for f in (6, 18, 0, 24))
        ar6 = ev7(im8, parts["Bras gauche"], 6)[2]
        report(n8 == "14" and abs(r6 + 25) < 0.5 and abs(r18 - 25) < 0.5 and abs(r0) < 0.01 and
               abs(r24) < 0.01 and ar6 * r6 < 0,
               "4.6.0 Cycle de marche : 14 parties, jambes en opposition, boucle fermée",
               "n=%s cuisse 0/6/18/24=%.1f/%.1f/%.1f/%.1f bras6=%.1f" % (n8, r0, r6, r18, r24, ar6))
        tk = parts["Torse"].get_parasite("chopgimp-anim-tween")
        ttxt = bytes(b & 0xFF for b in tk.get_data()).decode() if tk else ""
        report(ttxt.count("\n") >= 9, "4.6.0 Cycle : clés posées (retouchables) sur le torse",
               "%d lignes" % ttxt.count("\n"))
        # R6 : le pantin humain est de face → vue de face automatique :
        # pas de ciseaux (cuisses presque verticales), jambe levée raccourcie,
        # pied de taille constante
        imf = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        acmd7(imf, "settings:24:0:47:0")
        gf = imf.get_layer_by_tattoo(int(acmd7(imf, "puppet:0")))
        pf = {l.get_name(): l for l in gf.get_children()}
        nf = acmd7(imf, "cycle:0:0:24:1:1:25:20", gf)
        rot_f = max(abs(ev7(imf, pf[n], f)[2]) for n in ("Cuisse gauche", "Cuisse droite") for f in range(0, 25, 3))
        shin_d = [world6(imf, pf["Jambe gauche"], f)[3] for f in range(0, 25, 3)]
        foot_d = [world6(imf, pf["Pied gauche"], f)[3] for f in range(0, 25, 3)]
        report(nf == "14" and rot_f < 3.0 and min(shin_d) < 0.9 and max(shin_d) > 0.97 and
               all(abs(d - 1) < 0.02 for d in foot_d),
               "4.6.0 R6 Cycle de marche de face : sans ciseaux, jambes raccourcies, pieds intacts",
               "n=%s rot=%.2f jambe=%.2f..%.2f pied=%.3f..%.3f" % (nf, rot_f, min(shin_d), max(shin_d),
                                                                  min(foot_d), max(foot_d)))
        ok_kinds = [acmd7(im8, "cycle:%d:%d:12:1" % (k, 24 * k), g8) for k in (1, 2, 3)]
        y_jump = min(ev7(im8, parts["Torse"], f)[1] for f in range(48, 61))
        report(all(o == "14" for o in ok_kinds) and y_jump < -10,
               "4.6.0 Cycles course, saut (le corps monte), respiration", "%s saut=%.1f" % (ok_kinds, y_jump))
        solo = lay7(im8, "ballon", 20, 20, 10, 10)
        acmd7(im8, "cycle:3:0:24:1", solo)
        sy = ev7(im8, solo, 6)
        report(abs(sy[1]) > 0.01, "4.6.0 Cycle sur un calque seul (respiration)", "dy=%.3f" % sy[1])

        # 6.2 : physique, chute et rebonds sur le sol (y = 200)
        im9 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        acmd7(im9, "settings:24:0:47:0")
        ball = lay7(im9, "balle", 20, 20, 90, 0)
        nk = acmd7(im9, "physics:0:48:0:0:0:2000:0.5:0:200:1", ball)
        ys = [ev7(im9, ball, f)[1] for f in range(49)]
        low = max(ys)
        hit = next(i for i in range(48) if ys[i + 1] < ys[i])      # premier contact
        report(nk == "49" and abs(low - 180) < 1e-3 and ys[hit] > 170 and min(ys[hit:hit + 8]) < ys[hit] - 30,
               "4.6.0 Physique : chute, contact avec le sol, rebond",
               "n=%s bas=%.1f contact image %d remontée=%.1f" % (nk, low, hit, ys[hit] - min(ys[hit:hit + 8])))

        # 6.4 : tremblement (déterministe, sans clés)
        wl = lay7(im9, "trembleur", 10, 10, 10, 10)
        acmd7(im9, "wiggle:position:n:10:2:7", wl)
        a = [ev7(im9, wl, f)[:2] for f in range(24)]
        b = [ev7(im9, wl, f)[:2] for f in range(24)]
        moved = max(abs(x) + abs(y) for x, y in a)
        inside = all(abs(x) <= 10.001 and abs(y) <= 10.001 for x, y in a)
        acmd7(im9, "wiggle:rotation:s:30:1:0", wl)
        rot = [ev7(im9, wl, f)[2] for f in (0, 6, 12)]
        acmd7(im9, "wiggle:position:n:0:2:7", wl)
        gone = ev7(im9, wl, 5)[:2]
        report(a == b and moved > 1 and inside and abs(rot[1] - 30) < 0.01 and abs(rot[2]) < 0.01 and
               gone == [0.0, 0.0],
               "4.6.0 Tremblement / oscillation sans clés (déterministe, retirable)",
               "max=%.2f rot=%s retiré=%s" % (moved, rot, gone))

        # 6.3 : synchronisation labiale → clés de la substitution « Bouche »
        im10 = Gimp.Image.new(100, 100, Gimp.ImageBaseType.RGB)
        acmd7(im10, "settings:24:0:95:0")
        mouth = Gimp.GroupLayer.new(im10, "Bouche")
        im10.insert_layer(mouth, None, 0)
        for nm in ("Bouche X", "MBP", "B", "C", "D", "E", "F"):
            lay7(im10, nm, 10, 10, 0, 0, parent=mouth)
        acmd7(im10, "switch-make", mouth)
        guess = (acmd7(im10, "lipsync-guess", mouth) or "").split("|")
        nl = acmd7(im10, "lipsync-cues:10:0.00=X,0.50=A,1.00=D,1.25=G", mouth)
        at = [acmd7(im10, "switch-at:%d" % f, mouth) for f in (10, 22, 34, 40)]
        report(guess[0] == "MBP" and guess[8] == "Bouche X" and guess[6] == "" and
               at == ["Bouche X", "MBP", "D", "B"],
               "4.6.0 Synchro labiale : bouches trouvées par nom, clés posées (G → B)",
               "%s %s %s" % (guess, nl, at))
        # une « voix » synthétique (voyelles, souffles, silences) pour Rhubarb
        import random
        import struct
        import wave
        rnd = random.Random(1)
        voice, rate = [], 16000

        def vowel7(f1, f2, dur, f0=120):
            n = int(dur * rate)
            for i in range(n):
                t, s = i / rate, 0.0
                for h in range(1, 30):
                    f = h * f0
                    s += (math.exp(-((f - f1) / 150) ** 2) * 3 + math.exp(-((f - f2) / 200) ** 2) * 2 +
                          0.05) / h * math.sin(2 * math.pi * f * t)
                voice.append(min(1, i / 400, (n - i) / 400) * s * 0.15)
        voice += [0.0] * int(0.4 * rate)
        for f1, f2, d in ((730, 1090, .25), (270, 2290, .2), (570, 840, .3), (300, 870, .2),
                          (660, 1720, .25), (390, 1990, .2), (730, 1090, .3), (440, 1020, .2)):
            vowel7(f1, f2, d)
            n = int(0.08 * rate)
            voice += [rnd.uniform(-.2, .2) * min(1, i / 200, (n - i) / 200) for i in range(n)]
        voice += [0.0] * int(0.4 * rate)
        wav = os.path.join(TMP, "voix-4.6.wav")
        w = wave.open(wav, "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in voice))
        w.close()
        has_rh = bool(os.environ.get("CHOPGIMP_RHUBARB")) or os.path.exists("/app/lib/rhubarb/rhubarb")
        rh = acmd7(im10, "lipsync-run:0:" + wav, mouth) if has_rh else None
        report(rh is not None and int(rh.split()[0]) >= 5,
               "4.6.0 Synchro labiale : Rhubarb Lip Sync (voix WAV → phonèmes → clés)",
               str(rh) if has_rh else "Rhubarb absent (/app/lib/rhubarb, CHOPGIMP_RHUBARB)")

        # 7.1 : préréglages
        im11 = Gimp.Image.new(200, 100, Gimp.ImageBaseType.RGB)
        acmd7(im11, "settings:24:0:47:0")
        pl = lay7(im11, "logo", 40, 20, 80, 40)
        acmd7(im11, "preset:fade-in:0:10", pl)
        acmd7(im11, "preset:slide-left:0:12", pl)
        acmd7(im11, "preset:spin:20:10", pl)
        e0, e10, e12, e25, e30 = (ev7(im11, pl, f) for f in (0, 10, 12, 25, 30))
        report(e0[4] < 0.01 and abs(e10[4] - 1) < 0.01 and e0[0] < -110 and abs(e12[0]) < 0.01 and
               abs(e25[2] - 180) < 0.5 and abs(e30[2] - 360) < 0.01,
               "4.6.0 Préréglages : fondu, glissement, rotation (clés retouchables)",
               "op=%.2f/%.2f x=%.1f/%.1f rot=%.1f/%.1f" % (e0[4], e10[4], e0[0], e12[0], e25[2], e30[2]))
        sh = lay7(im11, "secoue", 20, 20, 10, 10)
        acmd7(im11, "preset:shake:0:12", sh)
        sx = [ev7(im11, sh, f)[0] for f in range(13)]
        okp = [acmd7(im11, "preset:%s:0:0" % p, lay7(im11, p, 10, 10, 5, 5)) is not None
               for p in ("fade-out", "slide-right", "slide-top", "slide-bottom", "slide-out-left",
                         "slide-out-right", "zoom-in", "zoom-out", "pop", "bounce-in", "pulse",
                         "wobble", "blink")]
        report(max(map(abs, sx)) > 1 and abs(sx[0]) < 0.01 and abs(sx[12]) < 0.01 and all(okp),
               "4.6.0 Préréglages : secousse amortie, les 17 préréglages s'appliquent",
               "max=%.1f %s" % (max(map(abs, sx)), okp))
        acmd7(im11, "preset-save:smoke-test:0:12", pl)
        lst = acmd7(im11, "preset-list") or ""
        pu = lay7(im11, "copie", 40, 20, 80, 40)
        okv = acmd7(im11, "preset:user:smoke-test:0:24", pu) is not None
        u0, u24 = ev7(im11, pu, 0), ev7(im11, pu, 24)
        dele = acmd7(im11, "preset-delete:user:smoke-test") is not None
        report("user:smoke-test" in lst and okv and u0[4] < 0.01 and abs(u24[0]) < 0.01 and u0[0] < -110 and dele,
               "4.6.0 Préréglages enregistrés (bibliothèque) : enregistrer, appliquer étiré, supprimer",
               "%s op0=%.2f x0=%.1f" % (okv, u0[4], u0[0]))

        # 7.2 : texte animé (lettre par lettre, machine à écrire)
        im12 = Gimp.Image.new(400, 100, Gimp.ImageBaseType.RGB)
        acmd7(im12, "settings:24:0:47:0")
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()
        Gimp.context_set_foreground(color(0, 0, 0))
        tl = Gimp.TextLayer.new(im12, "Bonjour le monde", font, 40.0, Gimp.Unit.pixel())
        im12.insert_layer(tl, None, 0)
        acmd7(im12, "textanim:1:0:14", tl)
        v0, v5, v40 = (int(acmd7(im12, "textanim-visible:%d" % f, tl)) for f in (0, 5, 40))
        c0, c40 = cover7(im12, 0, tl), cover7(im12, 40, tl)
        acmd7(im12, "textanim:3:0:14", tl)
        w7 = int(acmd7(im12, "textanim-visible:7", tl))
        c7 = cover7(im12, 7, tl)
        acmd7(im12, "textanim:4:0:14", tl)
        d40 = cover7(im12, 40, tl)
        report(v0 == 0 and 0 < v5 < 14 and v40 == 14 and c0 < 1e-4 and c40 > 0.01 and w7 == 8 and
               0 < c7 < c40 and abs(d40 - c40) < 1e-4 and tl.is_text_layer(),
               "4.6.0 Texte animé : lettre par lettre, machine à écrire, chute (calque texte intact)",
               "visibles 0/5/40=%d/%d/%d couverture 0/7/40=%.4f/%.4f/%.4f chute=%.4f" % (v0, v5, v40, c0, c7, c40, d40))
        acmd7(im12, "textanim:0:0:14", tl)
        report(abs(cover7(im12, 0, tl) - c40) < 1e-4, "4.6.0 Texte animé : retiré, texte entier", "")

        # 7.3 : symboles animés (occurrences d'un calque animé)
        im13 = Gimp.Image.new(100, 100, Gimp.ImageBaseType.RGB)
        acmd7(im13, "settings:24:0:23:0")
        src = Gimp.Item.get_by_id(int(acmd7(im13, "new")))
        # images pleines (une image vide serait rognée à 1 px)
        for f, rgb in ((0, (1, 0, 0)), (2, (0, 1, 0)), (4, (0, 0, 1))):
            if f:
                acmd7(im13, "key:%d:1" % f, src)
            acmd7(im13, "frame:%d" % f)
            Gimp.context_set_foreground(color(*rgb))
            [k for k in src.get_children() if k.get_visible()][0].edit_fill(Gimp.FillType.FOREGROUND)
        ks = src.get_children()                 # du haut : image 4, 2, 0
        src.set_visible(False)
        it = acmd7(im13, "instance-make:0", src)
        inst = im13.get_layer_by_tattoo(int(it)) if it else None
        ox, oy = inst.get_offsets()[1:] if inst else (0, 0)
        p0, p2, p7 = (vis7(im13, f, ox + 5, oy + 5) for f in (0, 2, 7))
        acmd7(im13, "instance:2:1:6", inst)
        q2 = vis7(im13, 2, ox + 5, oy + 5)
        sf = acmd7(im13, "instance-frame:9", inst)
        Gimp.context_set_foreground(color(1, 1, 0))
        ks[2].edit_fill(Gimp.FillType.FOREGROUND)
        q2b = vis7(im13, 2, ox + 5, oy + 5)
        report(inst is not None and p0[:3] == [255, 0, 0] and p2[:3] == [0, 255, 0] and p7[:3] == [255, 0, 0] and
               q2[:3] == [255, 0, 0] and sf == "1" and q2b[:3] == [255, 255, 0],
               "4.6.0 Symboles animés : occurrence en boucle, décalage, la source modifiée suit",
               "%s %s %s décalée=%s src(9)=%s modifiée=%s" % (p0, p2, p7, q2, sf, q2b))
        acmd7(im13, "tween:0:30:0:0:1:1:0", inst)
        r0 = vis7(im13, 2, ox + 35, oy + 5)
        report(r0[:3] == [255, 255, 0], "4.6.0 Symboles animés : mouvement propre de l'occurrence", str(r0))

    except Exception:
        report(False, "4.6.0 Lots 6 et 7", traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — lot 8 : son et export (exports réels relus par ffprobe)
    try:
        import subprocess as _sp
        import wave as _wave
        import struct as _st

        def acmd8(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def probe(path):
            try:
                out = _sp.run(["ffprobe", "-v", "error", "-count_frames", "-show_streams",
                               "-show_format", "-of", "json", path],
                              capture_output=True, timeout=60).stdout
                return json.loads(out or b"{}")
            except Exception:
                return {}

        def vstream(info):
            return next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})

        def has_audio(info):
            return any(s.get("codec_type") == "audio" for s in info.get("streams", []))

        repo8 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        for d in (os.path.join(repo8, "plug-ins", "_common"),
                  os.path.join(repo8, "plug-ins", "chopgimp_animation")):
            if d not in sys.path:
                sys.path.insert(0, d)
        import chopgimp_animation as cga8
        white = Gegl.Color.new("white")

        # une balle rouge qui traverse l'image en 12 images (12 i/s)
        im8 = Gimp.Image.new(96, 64, Gimp.ImageBaseType.RGB)
        bg8 = Gimp.Layer.new(im8, "Fond", 96, 64, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im8.insert_layer(bg8, None, 0)
        bg8.fill(Gimp.FillType.TRANSPARENT)
        ball = Gimp.Layer.new(im8, "Balle", 16, 16, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im8.insert_layer(ball, None, 0)
        Gimp.context_push()
        Gimp.context_set_foreground(Gegl.Color.new("red"))
        ball.fill(Gimp.FillType.FOREGROUND)
        Gimp.context_pop()
        ball.set_offsets(0, 24)
        acmd8(im8, "settings:12:0:11:0")
        acmd8(im8, "tween:0:0:0:0:1:1:0", ball)
        acmd8(im8, "tween:11:77:0:0:1:1:0", ball)

        # 8.1 : un son d'une seconde (440 Hz), décalé, volume, muet
        wav = os.path.join(TMP, "la440.wav")
        w = _wave.open(wav, "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"".join(_st.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / 22050)))
                               for i in range(22050)))
        w.close()
        msg = cga8.sound_import(im8, wav)
        si = cga8.sound_info(im8)
        p8 = im8.get_parasite("chopgimp-anim-sound")
        txt8 = bytes(b & 0xFF for b in p8.get_data()).decode() if p8 else ""
        report(msg is None and si is not None and "peaks " in txt8 and len(txt8) > 150,
               "4.6.0 Son : import WAV, forme d'onde enregistrée", "msg=%s %d car." % (msg, len(txt8)))
        acmd8(im8, "sound-start:-3")
        acmd8(im8, "sound-volume:0.5:0")
        si = cga8.sound_info(im8)
        report(si is not None and si[1] == -3 and abs(si[2] - 0.5) < 1e-3 and not si[3],
               "4.6.0 Son : décalage (avant l'image 1) et volume", str(si))
        acmd8(im8, "sound-start:0")
        acmd8(im8, "sound-volume:1:0")

        # 8.3 : MP4 H.264 avec le son
        mp4 = os.path.join(TMP, "lot8.mp4")
        msg = cga8.export(im8, "mp4", mp4, "play", 100, True, 85, white, False, None, True, True)
        inf = probe(mp4)
        vs = vstream(inf)
        dur = float(inf.get("format", {}).get("duration", 0) or 0)
        report(msg is None and vs.get("codec_name") == "h264" and (vs.get("width"), vs.get("height")) == (96, 64)
               and vs.get("nb_read_frames") == "12" and has_audio(inf) and abs(dur - 1.0) < 0.15,
               "4.6.0 Export MP4 H.264 : 12 images, 96×64, 1 s, piste audio",
               "msg=%s %s %sx%s n=%s audio=%s d=%.2f" % (msg, vs.get("codec_name"), vs.get("width"),
                                                         vs.get("height"), vs.get("nb_read_frames"),
                                                         has_audio(inf), dur))

        # muet : pas de piste audio
        acmd8(im8, "sound-volume:1:1")
        mp4m = os.path.join(TMP, "lot8-muet.mp4")
        msg = cga8.export(im8, "mp4", mp4m, "play", 100, True, 85, white, False, None, True, True)
        inf = probe(mp4m)
        report(msg is None and vstream(inf) and not has_audio(inf), "4.6.0 Son muet : non exporté",
               "msg=%s" % msg)
        acmd8(im8, "sound-volume:1:0")

        # WebM VP9 avec transparence (ffmpeg)
        webm = os.path.join(TMP, "lot8.webm")
        msg = cga8.export(im8, "webm", webm, "play", 100, True, 85, white, False, None, True, True,
                          alpha=True)
        inf = probe(webm)
        vs = vstream(inf)
        alpha = str(vs.get("tags", {}).get("alpha_mode", vs.get("tags", {}).get("ALPHA_MODE", "")))
        report(msg is None and vs.get("codec_name") == "vp9" and alpha == "1" and has_audio(inf)
               and (vs.get("width"), vs.get("height")) == (96, 64),
               "4.6.0 Export WebM VP9 transparent (+ son)",
               "msg=%s %s alpha=%s audio=%s" % (msg, vs.get("codec_name"), alpha, has_audio(inf)))

        # formats réseaux : 9:16 rempli (recadré) et ajusté (bandes)
        r916 = os.path.join(TMP, "lot8-916.mp4")
        msg = cga8.export(im8, "mp4", r916, "play", 100, True, 85, white, False, 9 / 16, True, False,
                          fit="fill")
        vf = vstream(probe(r916))
        r169 = os.path.join(TMP, "lot8-916b.mp4")
        msg2 = cga8.export(im8, "mp4", r169, "play", 100, True, 85, white, False, 9 / 16, True, False,
                           fit="fit")
        vb = vstream(probe(r169))
        report(msg is None and msg2 is None and (vf.get("width"), vf.get("height")) == (36, 64)
               and (vb.get("width"), vb.get("height")) == (96, 172),
               "4.6.0 Formats réseaux 9:16 : rempli 36×64, ajusté 96×172",
               "%sx%s / %sx%s" % (vf.get("width"), vf.get("height"), vb.get("width"), vb.get("height")))

        # GIF, WebP, APNG : réimportés en calque animé, durées respectées
        counts = {}
        for fm, ext in (("gif", ".gif"), ("webp", ".webp"), ("apng", ".png")):
            pth = os.path.join(TMP, "lot8-" + fm + ext)
            msg = cga8.export(im8, fm, pth, "play", 100, True, 85, white, True, None, True, False)
            imp, m2 = cga8.import_files([pth], 12) if msg is None else (None, msg)
            if imp is not None:
                info = (acmd8(imp, "info") or "").split()
                grp = imp.get_layers()[0]
                counts[fm] = (len(grp.get_children()), info[3] if len(info) > 3 else "?",
                              info[0] if info else "?")
                imp.delete()
            else:
                counts[fm] = (0, m2, "")
        report(all(c[0] == 12 and c[1] == "12" for c in counts.values()),
               "4.6.0 GIF, WebP, APNG exportés puis réimportés : 12 images, 12 de long", str(counts))

        # 8.4 : durées variables → exposition (1, 2, 3 images à 12 i/s)
        apv = os.path.join(TMP, "lot8-var.png")
        sq = lambda c: bytes(c) * (8 * 8)
        cga8.write_apng(apv, [(sq((255, 0, 0, 255)), 1), (sq((0, 255, 0, 255)), 2),
                              (sq((0, 0, 255, 255)), 3)], 8, 8, 12, 0)
        imv, m2 = cga8.import_files([apv], 12)
        st = sorted(int(bytes(b & 0xFF for b in k.get_parasite("chopgimp-anim-start").get_data())
                        .decode().rstrip("\0")) for k in imv.get_layers()[0].get_children()) if imv else []
        infov = (acmd8(imv, "info") or "").split() if imv else []
        report(st == [0, 1, 3] and infov[:1] == ["12.000"] and infov[3:4] == ["6"],
               "4.6.0 Import APNG : durées 1 / 2 / 3 → exposition", "%s %s" % (st, infov))
        if imv:
            imv.delete()

        # suite PNG, planche de sprites + JSON TexturePacker
        seqd = os.path.join(TMP, "lot8-seq")
        os.makedirs(seqd, exist_ok=True)
        for f in os.listdir(seqd):
            os.remove(os.path.join(seqd, f))
        msg = cga8.export(im8, "png", os.path.join(seqd, "b.png"), "play", 50, True, 85, white,
                          False, None, True, False)
        files = sorted(os.listdir(seqd))
        sh = os.path.join(TMP, "lot8-sheet.png")
        msg2 = cga8.export(im8, "sheet", sh, "play", 100, True, 85, white, False, None, True, False)
        meta = json.load(open(os.path.join(TMP, "lot8-sheet.json"))) if msg2 is None else {}
        fr0 = meta.get("frames", {}).get("lot8-sheet_0000.png", {})
        report(msg is None and len(files) == 12 and files[0] == "b_0001.png" and msg2 is None
               and len(meta.get("frames", {})) == 12 and fr0.get("frame", {}).get("w") == 96
               and meta.get("meta", {}).get("size") == {"w": 384, "h": 192}
               and len(meta.get("animations", {}).get("lot8-sheet", [])) == 12,
               "4.6.0 Suite PNG (12 fichiers) et planche + JSON TexturePacker",
               "%d fichiers, %s %s" % (len(files), len(meta.get("frames", {})), meta.get("meta", {}).get("size")))

        # 8.2 : flou de mouvement — la balle s'étale (plus de pixels touchés)
        def covered(path, n):
            fr = cga8.apng_frames(path) or []
            imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(fr[n][0]))
            l = imx.get_layers()[0]
            data = bytes(l.get_buffer().get(Gegl.Rectangle.new(0, 0, l.get_width(), l.get_height()),
                                            1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            imx.delete()
            for f in fr:
                try:
                    os.remove(f[0])
                except OSError:
                    pass
            return sum(1 for i in range(3, len(data), 4) if data[i] > 8), \
                sum(1 for i in range(3, len(data), 4) if data[i] == 255)
        sharp = os.path.join(TMP, "lot8-net.png")
        blurp = os.path.join(TMP, "lot8-flou.png")
        cga8.export(im8, "apng", sharp, "play", 100, True, 85, white, False, None, True, False)
        msg = cga8.export(im8, "apng", blurp, "play", 100, True, 85, white, False, None, True, False,
                          blur=8, shutter=180)
        cs, cb = covered(sharp, 5), covered(blurp, 5)
        report(msg is None and cb[0] > cs[0] + 16 and cb[1] < cs[1] and cs[0] == 256,
               "4.6.0 Flou de mouvement : la balle s'étale (8 sous-images, 180°)", "net=%s flou=%s" % (cs, cb))
        im8.delete()
    except Exception:
        report(False, "4.6.0 Lot 8 (son et export)", traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — lot 11 : fluidité (cache de l'empilement sous le calque
    # sélectionné) : l'image affichée reste identique au pixel près à
    # celle recalculée sans aucun cache (copie de l'image, sans sélection)
    try:
        def visible_bytes(im, select=None):
            if select is not None:
                im.set_selected_layers(select)
            v = Gimp.Layer.new_from_visible(im, im, "vis")
            data = layer_bytes(v)
            v.delete()
            return data

        def reference_bytes(im):
            d = im.duplicate()
            d.set_selected_layers([])
            data = visible_bytes(d)
            d.delete()
            return data

        im11 = Gimp.Image.new(320, 240, Gimp.ImageBaseType.RGB)
        rnd11 = [0.15, 0.8, 0.35, 0.6, 0.9, 0.25, 0.5, 0.7]
        modes11 = [Gimp.LayerMode.NORMAL, Gimp.LayerMode.MULTIPLY, Gimp.LayerMode.SCREEN,
                   Gimp.LayerMode.OVERLAY, Gimp.LayerMode.NORMAL, Gimp.LayerMode.DIFFERENCE,
                   Gimp.LayerMode.NORMAL]
        bg11 = Gimp.Layer.new(im11, "Fond", 320, 240, Gimp.ImageType.RGB_IMAGE, 100,
                              Gimp.LayerMode.NORMAL)
        im11.insert_layer(bg11, None, 0)
        Gimp.context_set_foreground(color(0.3, 0.5, 0.7)); bg11.edit_fill(Gimp.FillType.FOREGROUND)
        grp11 = Gimp.GroupLayer.new(im11, "Groupe")
        ls11 = []
        for i, m in enumerate(modes11):
            l = Gimp.Layer.new(im11, "C%d" % i, 200, 150, Gimp.ImageType.RGBA_IMAGE, 85, m)
            if i == 4:
                im11.insert_layer(grp11, None, 0)
            im11.insert_layer(l, grp11 if i >= 4 else None, 0)
            l.set_offsets(15 * i, 10 * i)
            l.fill(Gimp.FillType.TRANSPARENT)
            im11.select_ellipse(Gimp.ChannelOps.REPLACE, 15 * i + 20, 10 * i + 15, 150, 110)
            Gimp.context_set_foreground(color(rnd11[i], rnd11[(i + 3) % 8], rnd11[(i + 5) % 8]))
            l.edit_fill(Gimp.FillType.FOREGROUND)
            ls11.append(l)
        Gimp.Selection.none(im11)
        for l, op in ((ls11[1], "gegl:dropshadow"), (ls11[3], "gegl:bevel"),
                      (ls11[5], "gegl:gaussian-blur")):
            f = Gimp.DrawableFilter.new(l, op, op)
            f.update(); l.append_filter(f)
        target = ls11[2]
        steps11 = []

        def check11(name):
            steps11.append((name, visible_bytes(im11) == reference_bytes(im11)))

        visible_bytes(im11, [target]); check11("départ")
        im11.select_rectangle(Gimp.ChannelOps.REPLACE, 40, 30, 60, 40)
        Gimp.context_set_foreground(color(1, 0, 0)); target.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im11); check11("peindre le calque")
        target.set_offsets(37, 29); check11("déplacer le calque")
        im11.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 50, 50)
        Gimp.context_set_foreground(color(0, 1, 0)); ls11[1].edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im11); check11("peindre dessous")
        ls11[0].set_visible(False); check11("masquer dessous")
        ls11[0].set_visible(True); check11("afficher dessous")
        ls11[1].set_mode(Gimp.LayerMode.HARDLIGHT); ls11[1].set_opacity(55.0); check11("mode dessous")
        im11.raise_item(ls11[1]); check11("réordonner")
        im11.lower_item(ls11[1]); check11("réordonner (retour)")
        nl = Gimp.Layer.new(im11, "Nouveau", 120, 90, Gimp.ImageType.RGBA_IMAGE, 100,
                            Gimp.LayerMode.SCREEN)
        im11.insert_layer(nl, None, im11.get_item_position(target) + 1)
        nl.fill(Gimp.FillType.WHITE); check11("calque ajouté dessous")
        im11.remove_layer(nl); check11("calque retiré dessous")
        f1 = ls11[1].get_filters()[0]
        f1.get_config().set_property("x", 12.0); f1.update(); check11("effet dessous modifié")
        # R11 : masquer un effet par la PDB met l'affichage à jour (4.6.0)
        f1.set_visible(False); check11("effet dessous masqué (PDB)")
        f1.set_visible(True); check11("effet dessous réaffiché (PDB)")
        ls11[3].get_filters()[0].delete(); check11("effet dessous retiré")
        visible_bytes(im11, [ls11[6]])
        im11.select_rectangle(Gimp.ChannelOps.REPLACE, 100, 80, 50, 50)
        Gimp.context_set_foreground(color(0, 0, 1)); ls11[6].edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im11); check11("calque du groupe peint")
        ls11[4].set_offsets(70, 50); check11("calque sous lui dans le groupe déplacé")
        grp11.set_mode(Gimp.LayerMode.MULTIPLY); check11("mode du groupe")
        visible_bytes(im11, [target]); im11.remove_layer(target); check11("calque supprimé")
        bad11 = [n for n, ok in steps11 if not ok]
        report(not bad11 and len(steps11) == 19,
               "4.6.0 Cache de l'empilement : rendu identique au pixel près (19 étapes)",
               "écarts : %s" % bad11 if bad11 else "")
        im11.delete()
    except Exception:
        report(False, "4.6.0 Lot 11 (cache de l'empilement)",
               traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — lot 12 : mémoire. 12.3 copies partagées (copie à l'écriture) :
    # modifier la copie ne touche jamais l'original ; 12.10 enregistrement
    # sûr (fichier temporaire relu, remplacement atomique, « .xcf~ ») ;
    # 12.12 une modification est visible à toutes les réductions (½ ¼ ⅛)
    try:
        def vis12(im):
            v = Gimp.Layer.new_from_visible(im, im, "vis")
            data = layer_bytes(v)
            v.delete()
            return data

        im12 = Gimp.Image.new(240, 180, Gimp.ImageBaseType.RGB)
        l12 = Gimp.Layer.new(im12, "Original", 240, 180, Gimp.ImageType.RGBA_IMAGE,
                             100, Gimp.LayerMode.NORMAL)
        im12.insert_layer(l12, None, 0)
        Gimp.context_set_foreground(color(0.2, 0.6, 0.3)); l12.edit_fill(Gimp.FillType.FOREGROUND)
        ref_l = layer_bytes(l12)
        cow = []
        # calque dupliqué
        c12 = l12.copy(); im12.insert_layer(c12, None, 0)
        Gimp.context_set_foreground(color(1, 0, 0)); c12.edit_fill(Gimp.FillType.FOREGROUND)
        cow.append(("calque dupliqué", layer_bytes(l12) == ref_l and layer_bytes(c12) != ref_l))
        im12.remove_layer(c12)
        # image dupliquée
        ref_v = vis12(im12)
        d12 = im12.duplicate()
        dl = d12.get_layers()[0]
        Gimp.context_set_foreground(color(0, 0, 1)); dl.edit_fill(Gimp.FillType.FOREGROUND)
        cow.append(("image dupliquée", vis12(im12) == ref_v and layer_bytes(dl) != ref_l))
        d12.delete()
        # effet : un filtre ajouté à la copie seulement
        g12 = Gimp.GroupLayer.new(im12, "Images")
        im12.insert_layer(g12, None, 0)
        f1 = Gimp.Layer.new(im12, "Image 1", 120, 90, Gimp.ImageType.RGBA_IMAGE, 100,
                            Gimp.LayerMode.NORMAL)
        im12.insert_layer(f1, g12, 0)
        Gimp.context_set_foreground(color(0.9, 0.8, 0.1)); f1.edit_fill(Gimp.FillType.FOREGROUND)
        fx = Gimp.DrawableFilter.new(f1, "gegl:gaussian-blur", "flou")
        fx.update(); f1.append_filter(fx)
        ref_v = vis12(im12)
        ref_f1 = layer_bytes(f1)
        n_f1 = len(f1.get_filters())
        g2 = g12.copy(); im12.insert_layer(g2, None, 0)
        f2 = g2.get_children()[0]
        fx2 = Gimp.DrawableFilter.new(f2, "gegl:invert", "inv")
        fx2.update(); f2.append_filter(fx2)
        Gimp.context_set_foreground(color(0.1, 0.1, 0.1)); f2.edit_fill(Gimp.FillType.FOREGROUND)
        g2.set_visible(False)
        cow.append(("groupe d'images d'animation + effet", layer_bytes(f1) == ref_f1 and
                    len(f1.get_filters()) == n_f1 and vis12(im12) == ref_v))
        im12.remove_layer(g2)
        # presse-papiers : coller, puis modifier ce qui est collé
        Gimp.edit_copy([l12])
        fl = Gimp.edit_paste(l12, False)[0]
        Gimp.floating_sel_to_layer(fl)
        Gimp.context_set_foreground(color(1, 1, 1)); fl.edit_fill(Gimp.FillType.FOREGROUND)
        cow.append(("copier / coller", layer_bytes(l12) == ref_l))
        im12.remove_layer(fl)
        bad = [n for n, ok in cow if not ok]
        report(not bad and len(cow) == 4,
               "4.6.0 Copie à l'écriture : modifier la copie ne touche pas l'original (4 cas)",
               "écarts : %s" % bad if bad else "")

        # 12.10 enregistrement sûr
        sd = os.path.join(TMP, "l12save")
        if os.path.isdir(sd):
            for f in os.listdir(sd):
                os.unlink(os.path.join(sd, f))
        os.makedirs(sd, exist_ok=True)
        sp = os.path.join(sd, "image.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im12, Gio.File.new_for_path(sp), None)
        first = open(sp, "rb").read()
        os.chmod(sp, 0o640)
        Gimp.context_set_foreground(color(0.5, 0.1, 0.7)); l12.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im12, Gio.File.new_for_path(sp), None)
        back = open(sp + "~", "rb").read() if os.path.exists(sp + "~") else b""
        left = [f for f in os.listdir(sd) if f.endswith(".tmp")]
        re12 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(sp))
        same = (vis12(re12) == vis12(im12) and
                layer_bytes(re12.get_layers()[-1]) == layer_bytes(im12.get_layers()[-1]))
        re12.delete()
        mode = os.stat(sp).st_mode & 0o777
        report(back == first and not left and same and mode == 0o640,
               "4.6.0 Enregistrement sûr : relu à l'identique, ancienne version en .xcf~, droits gardés",
               "~ %s, temporaires %s, relu %s, droits %o" % (back == first, left, same, mode))
        # par un lien symbolique : le lien reste un lien
        lk = os.path.join(sd, "lien.xcf")
        os.symlink(sp, lk)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im12, Gio.File.new_for_path(lk), None)
        ok_link = os.path.islink(lk) and os.path.getsize(sp) > 0
        # dossier absent : erreur, rien d'écrit
        try:
            okmiss = not Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im12,
                                        Gio.File.new_for_path(os.path.join(sd, "absent", "x.xcf")), None)
        except Exception:
            okmiss = True
        report(ok_link and okmiss and not os.path.exists(os.path.join(sd, "absent")),
               "4.6.0 Enregistrement sûr : lien symbolique gardé, dossier absent refusé",
               "lien %s, absent %s" % (ok_link, okmiss))
        im12.delete()

        # 12.12 pyramide : une petite modification visible à ½ ¼ ⅛
        imp = Gimp.Image.new(800, 800, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "Fond", 800, 800, Gimp.ImageType.RGB_IMAGE, 100,
                            Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        Gimp.context_set_foreground(color(1, 1, 1)); lp.edit_fill(Gimp.FillType.FOREGROUND)

        def thumb_px(size, x, y):
            r = imp.get_thumbnail_data(size, size)
            data, w, h, bpp = r[0].get_data(), r[1], r[2], r[3]
            o = (y * w + x) * bpp
            return tuple(data[o:o + 3])

        before = [thumb_px(800 // k, 400 // k + 1, 400 // k + 1) for k in (2, 4, 8)]
        imp.select_rectangle(Gimp.ChannelOps.REPLACE, 400, 400, 24, 24)
        Gimp.context_set_foreground(color(1, 0, 0)); lp.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imp)
        after = [thumb_px(800 // k, 400 // k + 1, 400 // k + 1) for k in (2, 4, 8)]
        okp = all(b[1] > 200 and a[1] < 60 and a[0] > 200 for a, b in zip(after, before))
        report(okp, "4.6.0 Pyramide : modification visible à ½, ¼ et ⅛",
               "avant %s après %s" % (before, after))
        imp.delete()
    except Exception:
        report(False, "4.6.0 Lot 12 (mémoire)",
               traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — lot 13 : effets de calque. 13.1 la chaîne fusionnée (ombre,
    # lueurs) rend comme les filtres un par un (fusion des filtres dans les
    # pixels = graphes des filtres, sans fusion) ; régler un autre filtre
    # (flou au-dessus) garde les plans de l'ombre, régler l'ombre les refait ;
    # déplacer un calque à effets = rendu d'une image neuve ; flou gaussien
    # IIR (passes par blocs, patch GEGL 0008) : coin flou cohérent, somme de
    # contrôle dans le détail (identique à l'ancien module GEGL)
    try:
        def vis13(im):
            v = Gimp.Layer.new_from_visible(im, im, "vis")
            data = layer_bytes(v)
            v.delete()
            return data

        def diff13(a, b):
            if a[:3] != b[:3]:
                return "géométrie %s / %s" % (a[:3], b[:3])
            n = sum(1 for x, y in zip(a[3], b[3]) if x != y)
            m = max((abs(x - y) for x, y in zip(a[3], b[3])), default=0)
            return "" if n == 0 else "%d octets différents (max %d)" % (n, m)

        def fx13(l, op, name, **props):
            f = Gimp.DrawableFilter.new(l, op, name)
            cfg = f.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            f.update()
            l.append_filter(f)
            return f

        def img13(radius=8.0):
            im = Gimp.Image.new(260, 200, Gimp.ImageBaseType.RGB)
            bg = Gimp.Layer.new(im, "Fond", 260, 200, Gimp.ImageType.RGB_IMAGE, 100,
                                Gimp.LayerMode.NORMAL)
            im.insert_layer(bg, None, 0)
            Gimp.context_set_foreground(color(0.85, 0.8, 0.7)); bg.edit_fill(Gimp.FillType.FOREGROUND)
            l = Gimp.Layer.new(im, "Forme", 260, 200, Gimp.ImageType.RGBA_IMAGE, 100,
                               Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            im.select_ellipse(Gimp.ChannelOps.REPLACE, 70, 50, 120, 90)
            Gimp.context_set_foreground(color(0.2, 0.4, 0.9)); l.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(im)
            fs = [fx13(l, "gegl:dropshadow", "Ombre portée", x=6.0, y=5.0, radius=radius, opacity=0.8),
                  fx13(l, "gegl:dropshadow", "Lueur externe", x=0.0, y=0.0, radius=10.0,
                       grow_radius=4, color=color(1.0, 0.9, 0.3), opacity=1.0),
                  fx13(l, "gegl:inner-glow", "Lueur interne", radius=6.0, value=color(1.0, 1.0, 1.0),
                       opacity=0.7)]
            return im, l, fs

        bad13 = []
        im13, l13, fs13 = img13()
        ref13 = vis13(im13)
        # fusion ↔ filtres un par un
        d13 = im13.duplicate()
        d13.get_layers()[0].merge_filters()
        e = diff13(vis13(d13), ref13)
        d13.delete()
        report(e == "", "4.6.0 Fusion des effets : rendu identique aux filtres un par un", e)
        # régler un autre filtre, puis l'ôter : rendu inchangé
        blur = fx13(l13, "gegl:gaussian-blur", "Flou", std_dev_x=3.0, std_dev_y=3.0)
        for sd in (5.0, 9.0):
            blur.get_config().set_property("std-dev-x", sd); blur.update()
        vis13(im13)
        blur.delete()
        e = diff13(vis13(im13), ref13)
        if e:
            bad13.append("flou ôté : " + e)
        # régler l'ombre : nouvel instantané (= image neuve avec ce réglage)
        fs13[0].get_config().set_property("radius", 14.0); fs13[0].update()
        im_b, _, _ = img13(radius=14.0)
        e = diff13(vis13(im13), vis13(im_b))
        if e:
            bad13.append("rayon de l'ombre : " + e)
        im_b.delete()
        # déplacer le calque à effets
        l13.set_offsets(-23, 17)
        d13 = im13.duplicate()
        e = diff13(vis13(im13), vis13(d13))
        if e:
            bad13.append("déplacement : " + e)
        d13.delete()
        report(not bad13, "4.6.0 Effets fusionnés : réglage d'un autre filtre, de l'ombre, déplacement",
               "; ".join(bad13))
        im13.delete()

        # flou gaussien IIR (grand rayon) d'un coin noir sur blanc
        imb = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        lb = Gimp.Layer.new(imb, "Coin", 300, 200, Gimp.ImageType.RGBA_IMAGE, 100,
                            Gimp.LayerMode.NORMAL)
        imb.insert_layer(lb, None, 0)
        lb.fill(Gimp.FillType.WHITE)
        imb.select_rectangle(Gimp.ChannelOps.REPLACE, 150, 100, 150, 100)
        Gimp.context_set_foreground(color(0, 0, 0)); lb.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imb)
        fx13(lb, "gegl:gaussian-blur", "Flou", std_dev_x=20.0, std_dev_y=20.0)
        lb.merge_filters()
        row = [rgba_at(lb, x, 199)[0] for x in (60, 140, 150, 160, 240)]
        col = [rgba_at(lb, 299, y)[0] for y in (10, 90, 100, 110, 190)]
        report(row[0] > 245 and row[4] < 20 and row[1] > row[2] > row[3] and
               col[0] > 245 and col[4] < 20 and col[1] > col[2] > col[3] and
               abs(row[2] - col[2]) <= 1,
               "4.6.0 Flou gaussien IIR par blocs : coin flou cohérent (lignes / colonnes)",
               "%s %s crc %08x" % (row, col, zlib.crc32(layer_bytes(lb)[3])))
        imb.delete()
    except Exception:
        report(False, "4.6.0 Lot 13 (effets)",
               traceback.format_exc().replace("\n", " | ")[:600])

    # 4.6.0 — restes R3–R13 (partie 2)
    def acmdr(im, c, item=None):
        r = run("chopgimp-animation-command", image=im, item=item, command=c)
        return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

    def visr(im):
        v = Gimp.Layer.new_from_visible(im, im, "vis")
        data = layer_bytes(v)
        v.delete()
        return data

    try:
        # R5b : à l'ouverture d'un XCF, les os sont rendus sans changer d'image
        imr5 = Gimp.Image.new(240, 240, Gimp.ImageBaseType.RGB)
        fond = Gimp.Layer.new(imr5, "fond", 240, 240, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr5.insert_layer(fond, None, 0); fond.fill(Gimp.FillType.WHITE)
        tige = Gimp.Layer.new(imr5, "tige", 100, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr5.insert_layer(tige, None, 0); tige.set_offsets(20, 100); tige.fill(Gimp.FillType.FOREGROUND)
        acmdr(imr5, "bones:0.35:0:10:50:10:100:10", tige)
        acmdr(imr5, "joints:0:90", tige)
        before = visr(imr5)
        fr5 = Gio.File.new_for_path(os.path.join(GLib.get_tmp_dir(), "chopgimp-r5b.xcf"))
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imr5, fr5, None)
        im2r5 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, fr5)
        loaded = visr(im2r5)
        report(loaded == before, "4.6.0 R5b Os rendus dès l'ouverture du XCF", "")
        im2r5.delete(); imr5.delete()
    except Exception:
        report(False, "4.6.0 R5b ouverture", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        # R4 : os sur un calque vectoriel : les nœuds sont pliés (net)
        imr4, vlr4, cr4 = scene(240, 240, [([(20, 95), (120, 95), (120, 105), (20, 105)], True)],
                                stroke=False)
        acmdr(imr4, "bones:0.35:0:5:50:5:100:5", vlr4)
        acmdr(imr4, "joints:0:90", vlr4)
        acmdr(imr4, "frame:1"); acmdr(imr4, "frame:0")
        v4 = Gimp.Layer.new_from_visible(imr4, imr4, "v")
        b4 = v4.get_buffer()
        row4 = [b4.get(Gegl.Rectangle.new(x, 135, 1, 1), 1.0, "R'G'B'A u8",
                       Gegl.AbyssPolicy.NONE)[3] for x in range(55, 85)]
        soft4 = sum(1 for a in row4 if 0 < a < 255)
        active4 = [f.get_name() for f in vlr4.get_filters() if f.get_visible()]
        report(vlr4.get_height() > 40 and sum(1 for a in row4 if a == 255) >= 8 and soft4 <= 2,
               "4.6.0 R4 Os sur calque vectoriel : nœuds pliés, bords nets",
               "h=%d ligne=%s filtres=%s" % (vlr4.get_height(), row4, active4))
        imr4.delete()
    except Exception:
        report(False, "4.6.0 R4 os vectoriels", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        # R6 : le début du texte animé suit l'insertion / la suppression d'images
        imr6 = Gimp.Image.new(400, 100, Gimp.ImageBaseType.RGB)
        acmdr(imr6, "settings:24:0:47:0")
        fontr6 = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()
        tlr6 = Gimp.TextLayer.new(imr6, "Bonjour", fontr6, 40.0, Gimp.Unit.pixel())
        imr6.insert_layer(tlr6, None, 0)
        acmdr(imr6, "textanim:1:10:14", tlr6)
        before6 = int(acmdr(imr6, "textanim-visible:12", tlr6))
        acmdr(imr6, "shift-frames:5:4")
        after6 = int(acmdr(imr6, "textanim-visible:16", tlr6))
        early6 = int(acmdr(imr6, "textanim-visible:13", tlr6))
        acmdr(imr6, "shift-frames:5:-4")
        back6 = int(acmdr(imr6, "textanim-visible:12", tlr6))
        report(before6 == after6 == back6 and early6 < after6,
               "4.6.0 R6 Texte animé : début décalé par l'insertion / suppression d'images",
               "avant=%d après=%d tôt=%d retour=%d" % (before6, after6, early6, back6))
        imr6.delete()
    except Exception:
        report(False, "4.6.0 R6 remap texte", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        # R8 : import d'une séquence dans l'image ouverte, à sa cadence
        repor8 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        for d in (os.path.join(repor8, "plug-ins", "_common"),
                  os.path.join(repor8, "plug-ins", "chopgimp_animation")):
            if d not in sys.path:
                sys.path.insert(0, d)
        import chopgimp_animation as cgar8
        os.makedirs(TMP, exist_ok=True)
        seq = []
        for i in range(2):
            ims = Gimp.Image.new(40, 30, Gimp.ImageBaseType.RGB)
            ls = Gimp.Layer.new(ims, "s", 40, 30, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            ims.insert_layer(ls, None, 0); ls.fill(Gimp.FillType.WHITE)
            p = os.path.join(TMP, "r8-seq-%d.png" % i)
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, ims, Gio.File.new_for_path(p), None)
            ims.delete(); seq.append(p)
        tgt = Gimp.Image.new(200, 100, Gimp.ImageBaseType.RGB)
        acmdr(tgt, "settings:24:0:23:0")
        res8, msg8 = cgar8.import_files(seq, 12, tgt)
        grp8 = [l for l in tgt.get_layers() if l.is_group()]
        starts8 = sorted(int(bytes(b & 0xFF for b in k.get_parasite("chopgimp-anim-start").get_data()).rstrip(b"\x00"))
                         for k in grp8[0].get_children()) if grp8 else []
        report(msg8 is None and res8 == tgt and starts8 == [0, 2] and
               grp8[0].get_children()[0].get_offsets()[1] == 80,
               "4.6.0 R8 Import dans l'image ouverte (séquence 12 → 24 i/s, centrée)",
               "msg=%s débuts=%s" % (msg8, starts8))
        tgt.delete()
    except Exception:
        report(False, "4.6.0 R8 import", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — une cellule d'un calque image par image ne bouge jamais seule :
    # l'enregistrement d'un déplacement pose la clé sur le calque animé parent
    try:
        def acmdc(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        imc = Gimp.Image.new(64, 48, Gimp.ImageBaseType.RGB)
        gidc = acmdc(imc, "new")
        grpc = Gimp.Item.get_by_id(int(gidc)) if gidc else None
        cell = grpc.get_children()[0] if grpc and grpc.get_children() else None
        rc_ = acmdc(imc, "record-affine:0:1:0:0:1:12:0", cell) if cell else None
        tw = lambda l: bytes(b & 0xFF for b in l.get_parasite("chopgimp-anim-tween").get_data()).decode() \
            if l.get_parasite("chopgimp-anim-tween") else ""
        report(cell is not None and rc_ not in (None, "0") and "key 0 12.00" in tw(grpc) and tw(cell) == "" and
               cell.get_parent() == grpc and len(grpc.get_children()) == 1,
               "4.6.0 Mouvement d'une cellule : clé sur le calque image par image, rien de sorti",
               "r=%s groupe=%r cellule=%r" % (rc_, tw(grpc)[:60], tw(cell)[:60] if cell else None))
        imc.delete()
    except Exception:
        report(False, "4.6.0 Mouvement d'une cellule", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — raccourcis d'animation (Alt+N, Maj+Alt+N, Alt+O…) : par défaut
    # dans les actions (un shortcutsrc personnel ancien ne les perd plus) et
    # prioritaires sur les mnémoniques de la barre de menus
    try:
        import re as _re
        repok = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src = os.path.join(repok, "build", "gimp-src", "app")
        rc = open(os.path.join(repok, "config", "shortcutsrc"), encoding="utf-8").read()
        want = dict(_re.findall(r'\(action "(layers-anim-[a-z-]+)" "([^"]+)"\)', rc))
        acts = open(os.path.join(src, "actions", "layers-actions.c"), encoding="utf-8").read()
        bad = [a for a, k in want.items()
               if not _re.search(r'\{ "%s",[^}]*?\{ "%s", NULL \}' % (_re.escape(a), _re.escape(k)), acts)]
        win = open(os.path.join(src, "widgets", "gimpwindow.c"), encoding="utf-8").read()
        report(len(want) >= 9 and not bad and "app.layers-anim-" in win,
               "4.6.0 Raccourcis d'animation par défaut, avant les mnémoniques",
               "raccourcis=%d manquants=%s" % (len(want), bad))
    except Exception:
        report(False, "4.6.0 Raccourcis d'animation", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — tour des fonctions au banc graphique (gestes réels) : défauts
    # corrigés ; les gestes eux-mêmes : tools/gui-test/scenarios/tour-4.6.sh
    try:
        import re as _ret

        def acmdt(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        # clé auto : un calque dont le ⏱ est actif est clé par l'outil
        # Déplacement / Transformation / flèches, même sans « ● Enreg. »
        imt = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        lt = Gimp.Layer.new(imt, "T", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imt.insert_layer(lt, None, 0)
        acmdt(imt, "settings:12:0:23:0")
        before = acmdt(imt, "record-check", lt)
        acmdt(imt, "tween-prop:0:1:0:0:0:0:1:1", lt)
        after = acmdt(imt, "record-check", lt)
        report((before or "").startswith("0 ") and (after or "").startswith("1 "),
               "4.6.0 (tour) Clé auto : ⏱ actif, le déplacement pose la clé sans « Enreg. »",
               "avant=%s après=%s" % (before, after))

        # première clé d'une propriété : elle part de sa valeur d'avant, posée
        # à la première clé du calque (rotation 0 → 90 entre les images 0 et 10)
        acmdt(imt, "tween-prop:10:1:0:100:0:0:1:1", lt)
        # un quart de tour à l'image 10 autour du pivot (110, 10), comme un geste
        acmdt(imt, "record-affine:10:0:1:-1:0:120:-100", lt)
        ev = (acmdt(imt, "tween-eval:5", lt) or "").split()
        rot = abs(float(ev[2])) if len(ev) >= 3 else -1
        report(10 < rot < 80,
               "4.6.0 (tour) Première clé d'une propriété : de sa valeur d'avant à la nouvelle",
               "rotation(5)=%s" % ev)

        # les effets animés restent sous le mouvement (comme à la réouverture)
        ft = Gimp.DrawableFilter.new(lt, "gegl:gaussian-blur", "Flou")
        lt.append_filter(ft)
        acmdt(imt, "frame:3")
        names = [f.get_name() for f in lt.get_filters()]
        report(len(names) >= 2 and names[0] == "Mouvement (animation)",
               "4.6.0 (tour) Effet ajouté après le mouvement : appliqué avant lui (identique à "
               "la réouverture)", "filtres=%s" % names)
        imt.delete()

        # une cellule : les gestes (outil Animation compris) clent son calque animé
        imc2 = Gimp.Image.new(64, 48, Gimp.ImageBaseType.RGB)
        gid2 = acmdt(imc2, "new")
        grp2 = Gimp.Item.get_by_id(int(gid2)) if gid2 else None
        cel2 = grp2.get_children()[0] if grp2 and grp2.get_children() else None
        rc2 = (acmdt(imc2, "record-check", cel2) or "").split() if cel2 else []
        report(len(rc2) == 3 and grp2 is not None and int(rc2[2]) == grp2.get_tattoo(),
               "4.6.0 (tour) Cellule : la clé va au calque animé parent (outil Animation compris)",
               "record-check=%s" % rc2)
        imc2.delete()

        # vectoriel : des objets animés sont clés par leurs gestes (et la forme
        # à la Sélection directe) sans « ● Enreg. »
        imv, vlv, cv = scene(200, 120, [square(20, 30, 40)], sw=2)
        idv = [int(x) for x in _ret.findall(r'<path id="(\d+)"', vxml(vlv))]
        r0 = (acmdt(imv, "record-check", vlv) or "").split()
        if idv:
            cv("anim-key:%d:0:%d" % (idv[0], 1 | 2048))
        r1 = (acmdt(imv, "record-check", vlv) or "").split()
        report(len(r0) == 3 and len(r1) == 3 and r0[1] == "0" and r1[1] == "1",
               "4.6.0 (tour) Vectoriel animé : les gestes sur ses objets posent leurs clés",
               "avant=%s après=%s" % (r0, r1))
        imv.delete()

        # gestes du banc (interrupteurs présents dans les sources)
        repot = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        srct = os.path.join(repot, "build", "gimp-src", "app")
        want = {"tools/gimppathtool.c": "CHOPGIMP_NO_ANIM_SHAPE_AUTOKEY",
                "tools/chopgimp-animtool.c": "CHOPGIMP_NO_ANIMTOOL_CELL_PARENT",
                "tools/gimpeditselectiontool.c": "chopgimp_anim_record_items",
                "widgets/chopgimp-timeline.c": "CHOPGIMP_NO_KEY_DCLICK_CURVE",
                "display/gimpdisplayshell-tool-events.c": "CHOPGIMP_NO_SPACE_TAP_PLAY",
                "core/chopgimp-animation-rig.c": "CHOPGIMP_NO_ANIM_MOTION_LAST"}
        miss = [f for f, k in want.items()
                if k not in open(os.path.join(srct, f), encoding="utf-8").read()]
        tl = open(os.path.join(srct, "widgets", "chopgimp-timeline.c"), encoding="utf-8").read()
        at = open(os.path.join(srct, "tools", "chopgimp-animtool.c"), encoding="utf-8").read()
        pa = open(os.path.join(repot, "plug-ins", "chopgimp_animation", "chopgimp_animation.py"),
                  encoding="utf-8").read()
        for k, txt in (("CHOPGIMP_NO_VALUE_ENTER_CLOSE", tl), ("CHOPGIMP_NO_MENU_AUTO_RIG", tl),
                       ("CHOPGIMP_NO_ANIM_SMALL_PART_MOVE", at), ("CHOPGIMP_NO_IMPORT_INTO_NAME", pa)):
            if k not in txt:
                miss.append(k)
        report(not miss, "4.6.0 (tour) Gestes : clé de forme, petite partie, double-clic courbe, "
               "Entrée, Espace sur le canevas, Pantin automatique au menu, nom de l'import",
               "manquants=%s" % miss)
    except Exception:
        report(False, "4.6.0 (tour) Gestes du banc", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.0 — mouvement en translation pure sur grande image : déplacement
    # au pixel entier (chemin rapide de GEGL, plus de rééchantillonnage de
    # tout le calque à chaque image), pixels de l'export = ceux du canevas
    try:
        def acmd5(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        imt = Gimp.Image.new(64, 48, Gimp.ImageBaseType.RGB)
        bgt = Gimp.Layer.new(imt, "Fond", 64, 48, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imt.insert_layer(bgt, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        bgt.fill(Gimp.FillType.BACKGROUND)
        gt = Gimp.Item.get_by_id(int(acmd5(imt, "new")))
        acmd5(imt, "settings:12:0:8:0")
        ct = gt.get_children()[0]
        Gimp.context_set_foreground(color(1, 0, 0))
        imt.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 12, 12)
        ct.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imt)
        acmd5(imt, "record-affine:0:1:0:0:1:0.5:0.25", gt)
        acmd5(imt, "record-affine:8:1:0:0:1:17.3:9.6", gt)
        acmd5(imt, "frame:3")

        def frame_pixels(im):
            Gimp.edit_copy_visible(im)          # la projection (le canevas)
            dup = Gimp.edit_paste_as_new_image()
            lay = dup.get_layers()[0]
            px = layer_bytes(lay)[3]
            if not lay.has_alpha():
                px = b"".join(px[i:i + 3] + b"\xff" for i in range(0, len(px), 3))
            dup.delete()
            return px

        cur = frame_pixels(imt)
        rgb = set(cur[i:i + 3] for i in range(0, len(cur), 4))
        sharp = rgb <= {b"\xff\x00\x00", b"\xff\xff\xff"} and len(rgb) == 2
        tmpt = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-snap")
        os.makedirs(tmpt, exist_ok=True)
        for f_ in os.listdir(tmpt):
            os.remove(os.path.join(tmpt, f_))
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=imt, format="png",
            path=os.path.join(tmpt, "t.png"), whole=False, scale=100)
        f3 = sorted(f_ for f_ in os.listdir(tmpt) if f_.startswith("t_"))
        same = False
        if len(f3) > 3:
            ie = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(tmpt, f3[3])))
            le = ie.get_layers()[0]
            be = layer_bytes(le)[3]
            if not le.has_alpha():
                be = b"".join(be[i:i + 3] + b"\xff" for i in range(0, len(be), 3))
            same = be == cur
            ie.delete()
        report(sharp and same, "4.6.0 Mouvement en translation : pixel entier, export identique",
               "couleurs=%d export=%s images=%d" % (len(rgb), same, len(f3)))
        imt.delete()
    except Exception:
        report(False, "4.6.0 Mouvement en translation", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.6.1 — défauts de la 4.6.0 : peinture sur un calque en mouvement,
    # lecture (fermeture), vitesse, coller une image (tenue, autre calque
    # animé), Alt+N / collage flottant sur une cellule
    try:
        def acmd6(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def ptext6(it, name):
            p = it.get_parasite(name)
            return bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0") if p else ""

        def starts6(group):
            return sorted(int(ptext6(k, "chopgimp-anim-start") or -1) for k in group.get_children())

        Gimp.context_push()
        im6 = Gimp.Image.new(200, 150, Gimp.ImageBaseType.RGB)
        bg6 = Gimp.Layer.new(im6, "Fond", 200, 150, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im6.insert_layer(bg6, None, 0)
        bg6.fill(Gimp.FillType.WHITE)
        g6 = Gimp.Item.get_by_id(int(acmd6(im6, "new")))
        k0 = g6.get_children()[0]
        Gimp.context_set_foreground(color(1, 0, 0))
        im6.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 60, 30, 30)
        k0.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im6)
        k10 = Gimp.Item.get_by_id(int(acmd6(im6, "key:10:1", g6)))
        acmd6(im6, "record-affine:0:1:0:0:1:0:0", g6)
        acmd6(im6, "record-affine:10:1:0:0:1:100:0", g6)
        acmd6(im6, "frame:5")                       # le calque est déplacé

        # 1. la peinture tombe sous le pinceau (coordonnées inverses du
        #    mouvement), la cellule grandit hors du cadre, aucune autre
        #    cellule ni aucun autre pixel ne bouge (octet par octet)
        xy1 = acmd6(im6, "paint-xy:60:75", k0)
        xy2 = acmd6(im6, "paint-xy:30:75", k0)
        before0 = layer_bytes(k0)
        before10 = layer_bytes(k10)
        Gimp.context_set_foreground(color(0, 0, 0))
        Gimp.context_set_brush_size(5.0)
        sx = 60.0 - float(xy1.split(":")[0]) if xy1 else 0.0
        x1, x2 = 60.0 - sx, 30.0 - sx                # sous le pinceau, hors cadre
        Gimp.pencil(k0, [x1, 75.0, x2, 75.0])
        after0 = layer_bytes(k0)
        (ox, oy), w0, h0, px0 = after0
        (bx, by), bw, bh, bpx = before0
        bad = 0
        for j in range(h0):
            for i in range(w0):
                x, y = i + ox, j + oy
                p = px0[4 * (j * w0 + i): 4 * (j * w0 + i) + 4]
                stroke = abs(y - 75) <= 4 and x2 - 5 <= x <= x1 + 5
                if stroke:
                    continue
                if bx <= x < bx + bw and by <= y < by + bh:
                    q = 4 * ((y - by) * bw + (x - bx))
                    if p != bpx[q:q + 4]:
                        bad += 1
                elif p[3] != 0:
                    bad += 1
        inked = rgba_at(k0, int((x1 + x2) / 2), 75)
        report(sx > 0 and xy2 == "%.2f:75.00" % x2 and ox < 0 and bad == 0 and
               layer_bytes(k10) == before10 and inked[3] == 255 and inked[:3] == (0, 0, 0),
               "4.6.1 Peinture sur un calque en mouvement : sous le pinceau, hors cadre, cellules intactes",
               "xy=%s %s off=%d bad=%d encre=%s" % (xy1, xy2, ox, bad, inked))

        # 2. lecture arrêtée par la fermeture de l'image (plus de minuterie
        #    sur une image détruite)
        im7 = im6.duplicate()
        ok_play = acmd6(im7, "play:1") == "1"
        time.sleep(0.6)
        im7.delete()
        time.sleep(0.4)
        alive = acmd6(im6, "draftable") is not None
        report(ok_play and alive, "4.6.1 Lecture puis fermeture de l'image : pas de plantage",
               "lecture=%s vivant=%s" % (ok_play, alive))

        # 3. vitesse : un calque en mouvement reste rendu en brouillon
        #    (niveaux de mipmap) pendant un geste et pour le précalcul
        report(acmd6(im6, "draftable") == "1",
               "4.6.1 Calque en mouvement : rendu par niveaux (glisser, précalcul de la lecture)",
               str(acmd6(im6, "draftable")))

        # 4. coller l'image dans la tenue de la cellule précédente : elle
        #    s'arrête juste avant, elle ne disparaît pas
        r4 = acmd6(im6, "paste-key:%d:4" % k10.get_id(), g6)
        acmd6(im6, "frame:3")
        v3 = [k.get_name() for k in g6.get_children() if k.get_visible()]
        acmd6(im6, "frame:4")
        v4 = [k.get_name() for k in g6.get_children() if k.get_visible()]
        report(r4 is not None and starts6(g6) == [0, 4, 10] and v3 == [k0.get_name()] and
               len(v4) == 1 and v4 != v3,
               "4.6.1 Coller l'image dans une tenue : la cellule précédente s'arrête juste avant",
               "%s 3=%s 4=%s" % (starts6(g6), v3, v4))

        # 5. coller une image dans un AUTRE calque animé : une copie, une
        #    seule étape d'annulation
        im6.set_selected_layers([bg6])
        g7 = Gimp.Item.get_by_id(int(acmd6(im6, "new")))
        s6 = starts6(g6)
        r5 = acmd6(im6, "paste-key:%d:6" % k0.get_id(), g7)
        k5 = Gimp.Item.get_by_id(int(r5)) if r5 else None
        report(k5 is not None and k5.get_parent().get_id() == g7.get_id() and
               6 in starts6(g7) and starts6(g6) == s6 and layer_bytes(k5)[3] == layer_bytes(k0)[3],
               "4.6.1 Coller l'image dans un autre calque animé (copie de la cellule)",
               "%s / %s" % (starts6(g7), starts6(g6)))

        # 6. Alt+N sur le calque animé sélectionné (il devient actif), et un
        #    collage flottant sur sa cellule : enregistré, relu dans le bon
        #    calque animé (le chargeur XCF le croyait au premier niveau)
        im6.set_selected_layers([g7])
        kn = acmd6(im6, "key:8", g7)
        sel = im6.get_selected_layers()
        Gimp.edit_copy([k0])
        fl = Gimp.edit_paste(Gimp.Item.get_by_id(int(kn)), False) if kn else None
        p6 = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-461.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im6, Gio.File.new_for_path(p6), None)
        ir = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(p6))

        def tree(im):
            return [(l.get_name(), sorted(c.get_name() for c in l.get_children()) if l.is_group() else None)
                    for l in im.get_layers()]
        same6 = tree(ir) == tree(im6)
        report(kn is not None and len(sel) == 1 and sel[0].get_id() == int(kn) and fl and same6,
               "4.6.1 Alt+N sur le calque animé choisi, collage flottant enregistré et relu en place",
               "sel=%s %s" % ([s.get_name() for s in sel], tree(ir)[:2]))
        ir.delete()
        os.remove(p6)
        im6.delete()
        Gimp.context_pop()
    except Exception:
        report(False, "4.6.1 Défauts de la 4.6.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.1 — ligne de temps, ergonomie (essais d'un débutant) : Animer ce
    # calque, ▸ des lignes image par image, durée des cellules, sans image,
    # infobulle courte, calque actif en évidence, aide de l'outil Déplacement
    try:
        def acmd7(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def ptext7(it, name):
            p = it.get_parasite(name)
            return bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0") if p else ""

        def starts7(group):
            return sorted(int(ptext7(k, "chopgimp-anim-start") or -1) for k in group.get_children())

        repo7 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src7 = os.path.join(repo7, "build", "gimp-src", "app")
        tl7 = open(os.path.join(src7, "widgets", "chopgimp-timeline.c"), encoding="utf-8").read()
        mv7 = open(os.path.join(src7, "tools", "gimpmovetool.c"), encoding="utf-8").read()

        im8 = Gimp.Image.new(200, 150, Gimp.ImageBaseType.RGB)
        bg8 = Gimp.Layer.new(im8, "Fond", 200, 150, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im8.insert_layer(bg8, None, 0)
        bg8.fill(Gimp.FillType.WHITE)
        ball = Gimp.Layer.new(im8, "Balle", 40, 40, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im8.insert_layer(ball, None, 0)
        ball.fill(Gimp.FillType.WHITE)
        acmd7(im8, "settings:24:0:23")

        # 1. « Animer ce calque » : une clé de mouvement, une étape
        #    d'annulation ; un calque déjà animé reste tel quel
        a1 = acmd7(im8, "animate-layer:0", ball)
        tw1 = ptext7(ball, "chopgimp-anim-tween") != ""
        a2 = acmd7(im8, "animate-layer:0", ball)
        u1 = acmd7(im8, "undo")
        tw0 = ptext7(ball, "chopgimp-anim-tween") == ""
        report(a1 == str(ball.get_id()) and tw1 and a2 == a1 and u1 == "1" and tw0 and
               "CHOPGIMP_NO_ANIMATE_LAYER" in tl7 and '"animate"' in tl7 and
               "M_ADD_PAGE" in tl7,
               "4.6.1 Animer ce calque : clé de mouvement en un geste, aussi au clic droit et dans + Calque",
               "id=%s/%s tween=%s annulé=%s" % (a1, a2, tw1, tw0))

        # 2. ▸ d'une ligne image par image : le ⏱ d'une propriété crée le
        #    mouvement du calque animé (pas de la cellule)
        im8.set_selected_layers([bg8])
        g8 = Gimp.Item.get_by_id(int(acmd7(im8, "new")))
        k80 = g8.get_children()[0]
        k80.fill(Gimp.FillType.FOREGROUND)
        a3 = acmd7(im8, "animate-layer:0", k80)
        report(a3 == str(g8.get_id()) and ptext7(g8, "chopgimp-anim-tween") != "" and
               ptext7(k80, "chopgimp-anim-tween") == "" and "CHOPGIMP_NO_ANIM_ROW_PROPS" in tl7 and
               "anim_row_props" in tl7,
               "4.6.1 ▸ des lignes image par image : Position, Rotation, Échelle, Opacité (⏱ = mouvement)",
               "cible=%s groupe=%s" % (a3, g8.get_id()))
        acmd7(im8, "undo")

        # 3. durée d'une cellule (poignée), « Prolonger jusqu'à la fin »,
        #    séquence allongée : la dernière image des calques suit
        acmd7(im8, "key:4:1", g8)
        d1 = acmd7(im8, "duration:0:6", g8)
        s1 = starts7(g8)
        acmd7(im8, "undo")
        s1u = starts7(g8)
        d2 = acmd7(im8, "duration:4:3", g8)
        s2 = starts7(g8)
        e1 = acmd7(im8, "extend-end:5", g8)
        s3 = starts7(g8)
        acmd7(im8, "key:24", g8)                    # fin du calque juste après la séquence
        n0 = acmd7(im8, "extend-last:23:47:0")
        n1 = acmd7(im8, "extend-last:23:47:1")
        s4 = starts7(g8)
        report(d1 == "1" and s1 == [0, 6] and s1u == [0, 4] and d2 == "1" and s2 == [0, 4, 7] and
               e1 == "1" and s3 == [0, 4] and n0 == "1" and n1 == "1" and s4 == [0, 4, 48] and
               "CHOPGIMP_NO_CELL_HANDLE" in open(os.path.join(src7, "core", "chopgimp-animation.c"),
                                                 encoding="utf-8").read() and
               "CHOPGIMP_NO_EXTEND_LAST_PROPOSE" in tl7,
               "4.6.1 Durée d'une cellule (poignée), prolonger jusqu'à la fin, séquence allongée",
               "%s %s %s %s %s n=%s/%s" % (s1, s1u, s2, s3, s4, n0, n1))
        im8.delete()

        # 4. à 7. : l'interface (vérifiée au banc graphique) et ses interrupteurs
        # 4.6.2 : le texte court est dans GRID_TIP (affiché les 3 premières fois)
        tip = re.search(r'#define GRID_TIP N_\(((?:\s*"[^"]*"\s*\\?)+)\)', tl7) or \
            re.search(r'CHOPGIMP_NO_SHORT_TIMELINE_TIP.*?_\(((?:\s*"[^"]*")+)\)', tl7, re.S)
        tip = "".join(re.findall(r'"([^"]*)"', tip.group(1))) if tip else ""
        report("Ouvrez ou créez une image pour animer" in tl7 and "CHOPGIMP_NO_TIMELINE_NO_IMAGE" in tl7
               and '"image-new"' in tl7,
               "4.6.1 Sans image : message centré et bouton Nouvelle image")
        report(tip.count("\\n") == 3 and "5 bis" in tip and len(tip) < 400,
               "4.6.1 Infobulle de la ligne de temps : 4 lignes et renvoi au guide", "%d car." % len(tip))
        report("CHOPGIMP_NO_ACTIVE_ROW_HIGHLIGHT" in tl7 and "Calque actif : « %s » (pas animé)" in tl7,
               "4.6.1 Calque actif mis en évidence (bandeau, gras ; nommé s'il n'est pas animé)")
        report("CHOPGIMP_NO_MOVE_ANIM_HINT" in mv7 and "chopgimp_move_anim_hint (tool" in mv7,
               "4.6.1 Outil Déplacement : aide quand la sélection automatique prend un autre calque")
    except Exception:
        report(False, "4.6.1 Ligne de temps (ergonomie)", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.2 — bouger un élément sans bouger tout le calque : « Animer la
    # sélection » (modèle A), « + Partie » (modèle C), noms, copie d'un
    # calque animé, pivot qui suit un rognage, interface (banc graphique)
    try:
        def acmd8(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def ptext8(it, name):
            p = it.get_parasite(name)
            return bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0") if p else ""

        def head8(it, what):
            for line in ptext8(it, "chopgimp-anim-tween").splitlines():
                w = line.split()
                if w and w[0] == what:
                    return w[1:]
            return None

        repo8 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src8 = os.path.join(repo8, "build", "gimp-src", "app")

        def src_text8(*parts):
            return open(os.path.join(src8, *parts), encoding="utf-8").read()

        el8 = src_text8("core", "chopgimp-animation-element.c")
        tl8 = src_text8("widgets", "chopgimp-timeline.c")
        mv8 = src_text8("tools", "gimpmovetool.c")
        ib8 = src_text8("display", "chopgimp-anim-infobar.c")
        lc8 = src_text8("actions", "layers-commands.c")

        Gimp.context_push()
        im9 = Gimp.Image.new(200, 150, Gimp.ImageBaseType.RGB)
        bg9 = Gimp.Layer.new(im9, "Fond", 200, 150, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im9.insert_layer(bg9, None, 0)
        bg9.fill(Gimp.FillType.WHITE)
        pe9 = Gimp.Layer.new(im9, "Personnage", 200, 150, Gimp.ImageType.RGBA_IMAGE, 100,
                             Gimp.LayerMode.NORMAL)
        im9.insert_layer(pe9, None, 0)
        pe9.fill(Gimp.FillType.TRANSPARENT)
        Gimp.context_set_foreground(color(0, 0, 1))
        im9.select_rectangle(Gimp.ChannelOps.REPLACE, 40, 40, 30, 80)       # le corps
        pe9.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.context_set_foreground(color(1, 0, 0))
        im9.select_rectangle(Gimp.ChannelOps.REPLACE, 120, 40, 20, 20)      # le ballon
        pe9.edit_fill(Gimp.FillType.FOREGROUND)

        # 1. Animer la sélection : un élément rogné au ballon, juste au-dessus,
        #    accroché au personnage, pivot au centre, ⏱ Position, ligne dépliée,
        #    sélection vidée, trou dans le dessin, une seule annulation
        im9.select_ellipse(Gimp.ChannelOps.REPLACE, 110, 30, 40, 40)
        im9.set_selected_layers([pe9])
        e1 = acmd8(im9, "detach", pe9)
        el = Gimp.Item.get_by_id(int(e1)) if e1 else None
        par = head8(el, "parent") if el else None
        piv = head8(el, "pivot") if el else None
        unf = acmd8(im9, "unfold")
        tw = ptext8(el, "chopgimp-anim-tween") if el else ""
        ok1 = (el is not None and el.get_name() == "Élément de Personnage" and
               el.get_width() == 20 and el.get_height() == 20 and el.get_offsets()[1:] == (120, 40) and
               par is not None and int(par[0]) == pe9.get_tattoo() and
               piv is not None and [float(v) for v in piv] == [10.0, 10.0] and
               unf == e1 and Gimp.Selection.is_empty(im9) and
               im9.get_selected_layers()[0].get_id() == el.get_id() and
               im9.get_item_position(el) == im9.get_item_position(pe9) - 1 and
               alpha_at(pe9, 130, 50) == 0 and alpha_at(pe9, 50, 50) > 0)
        u1 = acmd8(im9, "undo")
        ok1u = (u1 == "1" and not Gimp.Item.id_is_valid(int(e1 or 0)) and alpha_at(pe9, 130, 50) > 0)
        report(ok1 and ok1u and "CHOPGIMP_NO_ANIM_ELEMENT" in el8,
               "4.6.2 Animer la sélection : élément rogné, accroché, pivot au centre, une annulation",
               "id=%s parent=%s pivot=%s unfold=%s annulé=%s tween=%r" %
               (e1, par, piv, unf, ok1u, tw[:80]))

        # 2. sur une cellule d'un calque image par image : l'élément suit le
        #    calque animé ; nom saisi ; calque déplacé à l'image courante : la
        #    sélection dessinée sur le calque déplacé vise ses pixels
        im9.set_selected_layers([bg9])
        g9 = Gimp.Item.get_by_id(int(acmd8(im9, "new")))
        c9 = g9.get_children()[0]
        Gimp.context_set_foreground(color(0, 1, 0))
        im9.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 100, 16, 16)
        c9.edit_fill(Gimp.FillType.FOREGROUND)
        acmd8(im9, "record-affine:0:1:0:0:1:0:0", g9)
        acmd8(im9, "record-affine:10:1:0:0:1:50:0", g9)
        acmd8(im9, "frame:10")                                   # cellule montrée à x+50
        im9.select_rectangle(Gimp.ChannelOps.REPLACE, 66, 96, 24, 24)
        e2 = acmd8(im9, "detach|Ballon", c9)
        el2 = Gimp.Item.get_by_id(int(e2)) if e2 else None
        par2 = head8(el2, "parent") if el2 else None
        ok2 = (el2 is not None and el2.get_name() == "Ballon" and el2.get_offsets()[1:] == (20, 100) and
               el2.get_parent() == g9.get_parent() and
               par2 is not None and int(par2[0]) == g9.get_tattoo() and alpha_at(c9, 25, 105) == 0)
        report(ok2, "4.6.2 Animer la sélection sur une cellule (calque déplacé) : suit le calque animé",
               "id=%s off=%s parent=%s" % (e2, el2.get_offsets()[1:] if el2 else None, par2))
        acmd8(im9, "undo")
        acmd8(im9, "frame:0")

        # 3. + Partie : un calque vide accroché au calque animé, nommé
        p1 = acmd8(im9, "new-part|Bras", c9)
        pa = Gimp.Item.get_by_id(int(p1)) if p1 else None
        p2 = acmd8(im9, "new-part", pe9)
        pb = Gimp.Item.get_by_id(int(p2)) if p2 else None
        ok3 = (pa is not None and pa.get_name() == "Bras" and head8(pa, "parent") is not None and
               int(head8(pa, "parent")[0]) == g9.get_tattoo() and
               pb is not None and pb.get_name() == "Partie de Personnage" and
               "CHOPGIMP_NO_ANIM_PART" in el8 and '"new-part"' in tl8)
        report(ok3, "4.6.2 + Partie : partie vide accrochée au calque animé, nommée",
               "%s / %s" % (pa.get_name() if pa else None, pb.get_name() if pb else None))

        # 4. noms : jamais « Copie de … #3 »
        n1 = acmd8(im9, "rename|Bras", pb)
        n2 = acmd8(im9, "copy-name", pe9)
        im9.select_ellipse(Gimp.ChannelOps.REPLACE, 110, 30, 40, 40)
        e3 = acmd8(im9, "detach", pe9)
        im9.select_rectangle(Gimp.ChannelOps.REPLACE, 40, 40, 10, 10)
        e4 = acmd8(im9, "detach", pe9)
        n3 = Gimp.Item.get_by_id(int(e4)).get_name() if e4 else None
        report(n1 == "Bras 2" and n2 == "Personnage copie" and n3 == "Élément de Personnage 2" and
               "#" not in (n1 or "") + (n3 or ""),
               "4.6.2 Noms automatiques : saisi ou « Élément de <calque> », sans « #3 »",
               "%s | %s | %s" % (n1, n2, n3))

        # 5. copie d'un calque animé : nom propre, « Garder l'animation ? »
        acmd8(im9, "animate-layer:0", pe9)
        cp = pe9.copy()
        im9.insert_layer(cp, None, 0)
        s1 = acmd8(im9, "strip-motion", cp)
        report(s1 == "1" and ptext8(cp, "chopgimp-anim-tween") == "" and
               ptext8(pe9, "chopgimp-anim-tween") != "" and
               "CHOPGIMP_NO_ANIM_COPY_ASK" in el8 and "chopgimp_anim_copy_name" in lc8 and
               "Garder l'animation" in ib8,
               "4.6.2 Copie d'un calque animé : nommée « … copie », animation gardée ou retirée")

        # 6. pivot : un calque rogné garde son pivot sur le dessin
        im9.set_selected_layers([pe9])
        acmd8(im9, "pivot:100:75", pe9)
        pe9.resize(150, 100, -30, -20)
        pv = head8(pe9, "pivot")
        report(pv is not None and [float(v) for v in pv] == [70.0, 55.0] and
               "CHOPGIMP_NO_ANIM_PIVOT_FOLLOW" in el8,
               "4.6.2 Pivot d'un calque rogné : reste sur le dessin (audit point 14)", "%s" % pv)
        im9.delete()
        Gimp.context_pop()

        # 7. interface : bouton et menus, outil Déplacement, cadre affiché
        mn8 = open(os.path.join(repo8, "tools", "build_menus.py"), encoding="utf-8").read()
        report("layers-anim-animate-selection" in mn8 and '"animate-selection"' in tl8 and
               "CHOPGIMP_NO_ANIM_ELEMENT" in el8 and "Animer la sélection" in tl8 and
               "chopgimp_anim_take_unfold" in tl8,
               "4.6.2 Animer la sélection : barre, clic droit (canevas, ligne de temps), menu Sélection")
        report("CHOPGIMP_NO_MOVE_DETACH_ASK" in ib8 and "chopgimp_anim_ui_ask_detach" in mv8 and
               "Détacher cet objet" in ib8 and "chopgimp_rc_set_string" in ib8,
               "4.6.2 Outil Déplacement + sélection sur un calque animé : « Détacher cet objet ? »")
        cr8 = src_text8("display", "gimpcanvaslayerboundary.c")
        rg8 = src_text8("core", "chopgimp-animation-rig.c")
        report("CHOPGIMP_NO_ANIM_SHOWN_BOX" in rg8 and "chopgimp_rig_shown_bounds" in cr8 and
               "chopgimp_rig_shown_bounds" in mv8,
               "4.6.2 Cadre du calque et poignées suivent le mouvement affiché (audit point 14)")
    except Exception:
        report(False, "4.6.2 Élément animé", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.2 — lot 2 (audit 4.6.1, section 4, points 3 à 11, et section 6) :
    # clavier, pelure d'emblée, pantin, préréglages, boutons nommés, menu
    # Animation, clic droit, propriétés utiles, poignée, barre allégée
    try:
        def acmd12(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def ptext12(it, name):
            p = it.get_parasite(name)
            return bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0") if p else ""

        repo12 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src12 = os.path.join(repo12, "build", "gimp-src", "app")

        def src12_text(*parts):
            return open(os.path.join(src12, *parts), encoding="utf-8").read()

        tl12 = src12_text("widgets", "chopgimp-timeline.c")
        au12 = src12_text("widgets", "chopgimp-animauto.c")
        ev12 = src12_text("display", "gimpdisplayshell-tool-events.c")
        an12 = src12_text("core", "chopgimp-animation.c")
        wc12 = src12_text("actions", "windows-commands.c")

        # point 3 : clavier (M = son raccourci habituel, Maj+M = repère ;
        # ← → sur le canevas quand l'outil n'en fait rien)
        report("CHOPGIMP_NO_ANIM_KEY_M" in tl12 and "Repères (Maj+M)" in tl12 and
               "CHOPGIMP_NO_ANIM_CANVAS_ARROWS" in ev12 and "chopgimp_anim_step (image" in ev12,
               "4.6.2 Clavier : M comme sur le canevas (Maj+M : repère), ← → sur le canevas")

        # point 4 : pelure d'oignon active au premier calque image par image
        im12 = Gimp.Image.new(320, 240, Gimp.ImageBaseType.RGB)
        acmd12(im12, "new")
        st12 = ptext12(im12, "chopgimp-animation")
        report("onion=1" in st12 and "before=1" in st12 and "after=0" in st12 and
               "CHOPGIMP_NO_ANIM_ONION_START" in an12,
               "4.6.2 Pelure d'oignon active d'emblée (1 image avant)", st12[:60])
        im12.delete()

        # point 5 : pantin — « tronc », « _g », « _d », Cycle depuis une partie
        # (même rangée dans un sous-groupe), message non bloquant
        im12 = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        acmd12(im12, "settings:24:0:47:0")
        g12 = Gimp.GroupLayer.new(im12, "Bonhomme")
        im12.insert_layer(g12, None, 0)
        haut12 = Gimp.GroupLayer.new(im12, "Haut")
        im12.insert_layer(haut12, g12, 0)
        geo = {"tete": (170, 40, 60, 60), "tronc": (165, 100, 70, 120),
               "bras_g": (130, 105, 35, 100), "bras_d": (235, 105, 35, 100),
               "jambe_g": (170, 220, 30, 130), "jambe_d": (200, 220, 30, 130)}
        parts12 = {}
        for nm, (x, y, w, h) in geo.items():
            l = Gimp.Layer.new(im12, nm, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im12.insert_layer(l, haut12 if nm == "tronc" else g12, 0)
            l.set_offsets(x, y)
            l.fill(Gimp.FillType.WHITE)
            parts12[nm] = l
        n12 = acmd12(im12, "cycle:0:0:24:1:1:25:20:0:0:1", parts12["bras_g"])
        n12b = acmd12(im12, "cycle:0:0:24:1:1:25:20:0:0:1", parts12["tronc"])
        report(n12 is not None and int(n12) >= 5 and n12b is not None and int(n12b) >= 5,
               "4.6.2 Pantin : tronc, _g, _d reconnus ; Cycle depuis une partie (sous-groupe compris)",
               "bras_g=%s tronc=%s" % (n12, n12b))
        report("chopgimp_infobar_notice (display, text)" in tl12 and
               "CHOPGIMP_NO_ANIM_NOTICE" in tl12,
               "4.6.2 Messages de la ligne de temps (pantin…) dans la barre d'info, sans fenêtre")
        im12.delete()

        # point 6 : préréglages — un clic, durée réelle, « au début / ici »
        report("CHOPGIMP_NO_ANIM_PRESET_CLICK" in au12 and "Au début du calque" in au12 and
               '_("%d im.")' in au12 and "chopgimp_animauto_presets_at_start" in tl12,
               "4.6.2 Préréglages : un clic applique, durée en images, au début du calque / ici")

        # point 7 : boutons nommés, ligne « + Animer un calque… »
        report('_("Animer « %s »")' in tl12 and "+ Animer un calque…" in tl12 and
               "CHOPGIMP_NO_ANIM_NAMED_BUTTONS" in tl12 and "CHOPGIMP_NO_ANIM_ADD_ROW" in tl12,
               "4.6.2 Boutons « Animer « calque » » et ligne permanente « + Animer un calque… »")

        # point 8 : menu Animation (ligne de temps, espace en tête),
        # ajustement de l'image, panneau Calques plus haut
        import subprocess, tempfile
        out12 = tempfile.mkdtemp()
        raw12 = os.path.join(os.path.expanduser("~/.cache/chopgimp-dev/gimp-build/menus"))
        top12 = ""
        if os.path.isdir(raw12):
            subprocess.run(["python3", os.path.join(repo12, "tools", "build_menus.py"), raw12, out12],
                           capture_output=True)
            ui12 = open(os.path.join(out12, "image-menu.ui"), encoding="utf-8").read()
            a12 = ui12.find(">_Animation<")
            top12 = ui12[a12:a12 + 600]
        ws12 = open(os.path.join(repo12, "config", "workspaces", "animation.sessionrc"),
                    encoding="utf-8").read()
        report("app.dialogs-animation" in top12 and "app.windows-workspace-animation" in top12 and
               top12.find("dialogs-animation") < top12.find("layers-anim-onion"),
               "4.6.2 Menu Animation : Ligne de temps et Espace Animation en tête")
        report("chopgimp_workspace_fit" in wc12 and "(position 170)" in ws12 and
               "(preview-size 24)" in ws12,
               "4.6.2 Espace Animation : image ajustée, panneau Calques d'au moins 4 lignes")

        # point 9 : clic droit allégé (grisé masqué, menu selon la cible)
        report("menu_tidy (menu, TRUE)" in tl12 and "z_cell" in tl12 and "z_key" in tl12 and
               "Pantin automatique « %s »" in tl12 and "CHOPGIMP_NO_ANIM_MENU_SCOPE" in tl12,
               "4.6.2 Clic droit : entrées grisées masquées, menu selon la cible, Pantin en tête")

        # point 10 : propriétés utiles d'abord, « Toutes… »
        report("CHOPGIMP_NO_ANIM_USEFUL_PROPS" in tl12 and '_("Toutes…")' in tl12 and
               "prop_shown (p, &r" in tl12,
               "4.6.2 Propriétés : Position et propriétés animées d'abord, « Toutes… »")

        # point 11 : poignée visible au survol, zoom Ajuster par défaut
        report("CHOPGIMP_NO_ANIM_HANDLE_HOVER" in tl12 and "p->hover_row" in tl12 and
               "CHOPGIMP_NO_ANIM_AUTO_FIT" in tl12,
               "4.6.2 Poignée de durée au survol, zoom Ajuster pour une séquence courte")

        # section 6 : barre allégée, 1:1 automatique (½ au-delà de 4 Mpx),
        # bandes vides masquées, solo / laisse au survol, infobulle discrète
        im12 = Gimp.Image.new(320, 240, Gimp.ImageBaseType.RGB)
        acmd12(im12, "new")
        acmd12(im12, "set:prev=3")
        p3 = "prev=3" in ptext12(im12, "chopgimp-animation")
        acmd12(im12, "set:prev=0")
        p0 = "prev=" not in ptext12(im12, "chopgimp-animation")
        im12.delete()
        report(p3 and p0 and "CHOPGIMP_NO_ANIM_AUTO_PREVIEW" in an12 and "4e6" in an12,
               "4.6.2 Résolution de lecture automatique (½ au-delà de 4 Mpx), 1:1 au choix")
        report("CHOPGIMP_NO_ANIM_SLIM_BAR" in tl12 and "CHOPGIMP_NO_ANIM_HIDE_BANDS" in tl12 and
               "CHOPGIMP_NO_ANIM_ICONS_HOVER" in tl12 and "CHOPGIMP_NO_ANIM_TIP_FEW" in tl12,
               "4.6.2 Barre allégée (rares dans Affichage ▾), bandes vides masquées, S / laisse au survol")
    except Exception:
        report(False, "4.6.2 Lot 2 (ergonomie)", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.2 — lot 3 (audit 4.6.1 points 12 et 13, puis les nouveautés) :
    # export, A4 léger, formats de départ, image trop grande, premiers pas,
    # image suivante, aperçu de la règle, lecture courte, partage
    try:
        def acmd13(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        repo13 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        app13 = os.path.join(repo13, "build", "gimp-src", "app")

        def src13(*parts):
            return open(os.path.join(app13, *parts), encoding="utf-8").read()

        tl13 = src13("widgets", "chopgimp-timeline.c")
        tx13 = src13("widgets", "chopgimp-timeline-extras.c")
        an13 = src13("core", "chopgimp-animation.c")
        nd13 = src13("dialogs", "image-new-dialog.c")
        pc13 = src13("paint", "gimppaintcore.c")
        pl13 = os.path.join(repo13, "plug-ins", "chopgimp_animation")
        if pl13 not in sys.path:
            sys.path.insert(0, pl13)
        if os.path.join(repo13, "plug-ins", "_common") not in sys.path:
            sys.path.insert(0, os.path.join(repo13, "plug-ins", "_common"))
        import importlib
        ca13 = importlib.import_module("chopgimp_animation")
        py13 = open(os.path.join(pl13, "chopgimp_animation.py"), encoding="utf-8").read()

        # 1. export : GIF et « Web (WebP) », 50 % au-delà de 1000 px, poids
        # mesuré sur des images réelles, « Avancé » replié
        labels13 = [l for _k, l, _t, _v in ca13.PRESETS]
        im13 = Gimp.Image.new(120, 90, Gimp.ImageBaseType.RGB)
        g13 = acmd13(im13, "new")
        grp13 = Gimp.Item.get_by_id(int(g13)) if g13 else None
        m13 = ca13.measure_frames(im13, [0, 1, 2], False)
        e1 = ca13.estimate_size("gif", 1200, 900, 24, 24, 12, 85, False, m13)
        e2 = ca13.estimate_size("gif", 1200, 900, 24, 24, 12, 85, False)
        report("GIF" in labels13 and "Web (WebP)" in labels13 and m13 is not None and e1 > 0 and
               e1 != e2 and "Réduire à 50 %" in py13 and 'Gtk.Expander(label="Avancé")' in py13 and
               "CHOPGIMP_NO_EXPORT_ADVANCED" in py13 and "CHOPGIMP_NO_EXPORT_GIF_HALF" in py13 and
               "CHOPGIMP_NO_EXPORT_MEASURE" in py13,
               "4.6.2 Export : GIF, Web (WebP), 50 % au-delà de 1000 px, poids mesuré, « Avancé »",
               "mesure=%s gif=%d/%d" % (m13, e1, e2))

        # 2. A4 léger : nouvelle image et nouvelle partie rognées à leur
        # dessin (un pixel), la partie au centre (pivot gardé)
        k13 = acmd13(im13, "key:3", grp13) if grp13 else None
        key13 = Gimp.Item.get_by_id(int(k13)) if k13 else None
        first13 = grp13.get_children()[-1] if grp13 else None
        base13 = Gimp.Layer.new(im13, "Fond", 120, 90, Gimp.ImageType.RGBA_IMAGE, 100,
                                Gimp.LayerMode.NORMAL)
        im13.insert_layer(base13, None, 0)
        pt13 = acmd13(im13, "new-part", base13)
        part13 = Gimp.Item.get_by_id(int(pt13)) if pt13 else None
        sz = lambda l: (l.get_width(), l.get_height()) if l else None
        report(sz(key13) == (1, 1) and sz(first13) == (1, 1) and sz(part13) == (1, 1) and
               part13.get_offsets()[1:] == (60, 45) and
               "CHOPGIMP_NO_ANIM_NEW_CROPPED" in an13 and "chopgimp_anim_part_can_grow (layer)" in pc13,
               "4.6.2 A4 léger : nouvelle image et nouvelle partie rognées (un pixel), qui grandissent",
               "clé=%s première=%s partie=%s" % (sz(key13), sz(first13), sz(part13)))

        # 3. formats de départ : Nouvelle image et ligne de temps sans image
        report("chopgimp_anim_setup_new_image" in nd13 and "Vidéo 1080p" in an13 and
               "Story 9:16" in an13 and "Carré 1:1, GIF" in an13 and "Réseaux 4:5" in an13 and
               "Vidéo 720p" in an13 and "chopgimp_tlx_formats_button" in tl13 and
               "CHOPGIMP_NO_ANIM_START_FORMATS" in an13,
               "4.6.2 Formats de départ (1080p, 720p, 9:16, 1:1 GIF, 4:5 ; 12 ou 24 i/s)")

        # 4. image trop grande : barre d'info, copie réduite, choix retenu
        report("Réduire à %d px pour l'animation ?" in tx13 and "chopgimp_anim_scale_motion" in tx13 and
               '"big-image"' in tx13 and "CHOPGIMP_NO_ANIM_BIG_IMAGE" in tx13 and
               "chopgimp_tlx_big_image (image, p->context)" in tl13,
               "4.6.2 Image de plus de 4 Mpx : « Réduire à 1920 px ? » sur une copie, mémorisable")

        # 5. premiers pas : 3 bulles, une seule fois (chopgimprc)
        report('"first-steps-done"' in tx13 and "3/3 · Espace" in tx13 and
               "CHOPGIMP_NO_ANIM_FIRST_STEPS" in tx13 and "chopgimp_tlx_first_steps" in tl13,
               "4.6.2 Premiers pas : 3 bulles fermables, une seule fois")

        # 6. image suivante automatique (Affichage ▾ et clic droit)
        report('"stroke-done"' in an13 and "chopgimp_tlx_auto_next (image, key)" in tl13 and
               tl13.count("auto_next_toggled") >= 3 and "CHOPGIMP_NO_ANIM_AUTO_NEXT" in tx13,
               "4.6.2 Image suivante automatique après chaque trait (Affichage ▾, clic droit)")

        # 7. aperçu au survol de la règle, mis en cache
        report("chopgimp_tlx_thumbnail (p->image, p->context, frame, 160)" in tl13 and
               "THUMBS_KEY" in tx13 and "CHOPGIMP_NO_ANIM_RULER_THUMBS" in tx13,
               "4.6.2 Aperçu de l'image au survol de la règle (léger, en cache)")

        # 8. lecture courte : ±6 images en boucle
        report("chopgimp_anim_short_loop (p->image, 6)" in tl13 and "flip_loop" in an13 and
               "CHOPGIMP_NO_ANIM_SHORT_LOOP" in an13,
               "4.6.2 Lecture courte : les 6 images avant et après, en boucle")

        # 9. annulation par image : non faite (historique linéaire de GIMP)
        report("CHOPGIMP_NO_ANIM_FRAME_UNDO" not in an13,
               "4.6.2 Annulation par image : écartée (voir SUIVI), rien de branché")

        # 10. Partager : MP4 avec les réglages du dernier export
        import tempfile
        tmp13 = tempfile.mkdtemp()
        ca13.save_last_export(im13, dict(fmt="gif", folder=tmp13, name="essai.gif", range="all",
                                         scale=50, aspect="1:1", fit="fill", quality=70))
        a13, f13 = ca13.share_args(im13)
        report(a13[0] == "mp4" and a13[1] == os.path.join(tmp13, "essai.mp4") and a13[3] == 50 and
               a13[11] == "fill" and f13 == tmp13 and "chopgimp-anim-share" in tx13 and
               "CHOPGIMP_NO_ANIM_SHARE" in tx13,
               "4.6.2 Partager : MP4 avec les réglages du dernier export, en arrière-plan",
               str(a13[:4]))
        im13.delete()
    except Exception:
        report(False, "4.6.2 Lot 3", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.2 — correctifs avant livraison et tour en gestes réels (pot de
    # peinture / dégradé sur cellule rognée, une étape d'annulation, accrochage
    # aux pixels compatible 4.4, libellés, Monter / Descendre)
    try:
        repo14 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        app14 = os.path.join(repo14, "build", "gimp-src", "app")

        def src14(*parts):
            return open(os.path.join(app14, *parts), encoding="utf-8").read()

        def acmd14(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        bf14, gr14 = src14("tools", "gimpbucketfilltool.c"), src14("tools", "gimpgradienttool.c")
        lg14, un14 = src14("core", "chopgimp-layer-grow.c"), src14("core", "gimpimage-undo.c")
        tx14, tl14 = src14("widgets", "chopgimp-timeline-extras.c"), src14("widgets", "chopgimp-timeline.c")
        lc14, rg14 = src14("actions", "layers-commands.c"), src14("core", "chopgimp-animation-rig.c")
        mv14 = src14("tools", "gimpmovetool.c")

        # 1. cellule rognée : le pot de peinture accepte un clic hors du calque
        # (qui grandit d'abord), la source « calque au-dessus » est le calque
        # animé au-dessus à l'image courante ; le dégradé agrandit et annule
        report("chopgimp_layer_fill_anywhere" in bf14 and "CHOPGIMP_NO_ANIM_FILL_GROW" in lg14 and
               "CHOPGIMP_NO_ANIM_LINEART_FRAME" in bf14 and "chopgimp_gradient_grow" in gr14 and
               "chopgimp_image_undo_drop_last" in gr14,
               "4.6.2 Cellule rognée : pot de peinture (trait, calque au-dessus), dégradé, une étape")

        # 2. une étape d'annulation : trait + image créée (image suivante
        # automatique), la tête de lecture suit Ctrl+Z / Ctrl+Y
        report("chopgimp_image_undo_merge_since" in un14 and "CHOPGIMP_NO_UNDO_MERGE" in un14 and
               "chopgimp_image_undo_merge_since" in tx14 and "chopgimp-frame-before" in tl14,
               "4.6.2 Image suivante automatique : trait et image en une étape d'annulation")

        # 3. accrochage aux pixels : un fichier sans marque (4.4) garde ses
        # mouvements au sous-pixel ; une image 4.6.2 enregistrée porte la marque
        im14 = Gimp.Image.new(120, 90, Gimp.ImageBaseType.RGB)
        l14 = Gimp.Layer.new(im14, "Rond", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im14.insert_layer(l14, None, 0)
        acmd14(im14, "tween:0:0:0:0:1:1:0", l14); acmd14(im14, "tween:9:37:0:0:1:1:6", l14)
        import tempfile
        f14 = os.path.join(tempfile.mkdtemp(), "snap.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im14, Gio.File.new_for_path(f14), None)
        marked14 = im14.get_parasite("chopgimp-anim-snap") is not None
        im14.delete()
        report(marked14 and "chopgimp_anim_layer_snaps (layer)" in rg14,
               "4.6.2 Accrochage aux pixels : marque « chopgimp-anim-snap », fichiers 4.4 au sous-pixel",
               "marque=%s" % marked14)

        # 4. tour : libellé « Animer « Titre » » qui suit le texte, cadre de
        # Déplacement qui suit l'image, barre « image trop grande » aussi pour
        # un calque en mouvement, Monter / Descendre d'une cellule
        report("gimp_tree_handler_connect (gimp_image_get_layers (image)" in tl14 and
               "chopgimp_move_frame_changed" in mv14 and
               "chopgimp_anim_has_animation (image))" in tl14 and
               "chopgimp_anim_stack_dispatch" in lc14 and "CHOPGIMP_NO_ANIM_STACK_GROUP" in lc14,
               "4.6.2 Tour : libellé du texte, cadre de Déplacement, image trop grande, Monter / Descendre")
    except Exception:
        report(False, "4.6.2 Correctifs", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.3 — « Fusionner les calques sélectionnés » (Ctrl+E sur plusieurs
    # calques), Ctrl+G qui range les calques, « Supprimer les calques
    # masqués », fusion de calques animés image par image
    try:
        def acmd15(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def px15(layer, x, y):
            ox, oy = layer.get_offsets()[1:]
            if x < ox or y < oy or x >= ox + layer.get_width() or y >= oy + layer.get_height():
                return (0, 0, 0, 0)
            return tuple(bytes(layer.get_buffer().get(Gegl.Rectangle.new(x - ox, y - oy, 1, 1), 1.0,
                                                      "R'G'B'A u8", Gegl.AbyssPolicy.NONE))[:4])

        def lay15(im, name, parent=None, rect=None, rgb=None, opacity=100):
            l = Gimp.Layer.new(im, name, im.get_width(), im.get_height(), Gimp.ImageType.RGBA_IMAGE,
                               opacity, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, parent, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            if rect:
                Gimp.context_set_foreground(color(*rgb))
                im.select_rectangle(Gimp.ChannelOps.REPLACE, *rect)
                l.edit_fill(Gimp.FillType.FOREGROUND)
                Gimp.Selection.none(im)
            return l

        def track15(im, name, cells, durations):
            g = Gimp.GroupLayer.new(im, name)
            im.insert_layer(g, None, 0)
            for n, rect, rgb in cells:                  # du bas vers le haut
                lay15(im, n, g, rect, rgb)
            acmd15(im, "from-layers:" + durations, g)
            return g

        def start15(it):
            p = it.get_parasite("chopgimp-anim-start")
            return int(bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0")) if p else None

        def byid15(r):
            return Gimp.Item.get_by_id(int(r)) if r and r.isdigit() and r != "0" else None

        repo15 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        lc15 = open(os.path.join(repo15, "build", "gimp-src", "app", "actions", "layers-commands.c"),
                    encoding="utf-8").read()
        Gimp.context_push()

        # 1. deux calques visibles fusionnés à la place du plus haut, opacité
        #    gardée, le calque masqué de la sélection reste intact, une annulation
        im = Gimp.Image.new(100, 80, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond", rect=(0, 0, 100, 80), rgb=(1, 1, 1))
        a = lay15(im, "A", rect=(10, 10, 20, 20), rgb=(1, 0, 0))
        c = lay15(im, "C", rect=(40, 10, 20, 20), rgb=(0, 1, 0))
        c.set_visible(False)
        b = lay15(im, "B", rect=(60, 40, 20, 20), rgb=(0, 0, 1), opacity=50)
        im.set_selected_layers([a, c, b])
        r1 = acmd15(im, "merge-selected")
        m1 = byid15(r1)
        n1 = [l.get_name() for l in im.get_layers()]
        p1 = (px15(m1, 20, 20), px15(m1, 70, 50)) if m1 else None
        ok1 = (m1 is not None and n1 == ["B", "C", "Fond"] and Gimp.Item.id_is_valid(c.get_id()) and
               not c.get_visible() and px15(c, 50, 20) == (0, 255, 0, 255) and
               p1[0] == (255, 0, 0, 255) and p1[1][:3] == (0, 0, 255) and 120 <= p1[1][3] <= 135)
        u1 = acmd15(im, "undo")
        n1u = [l.get_name() for l in im.get_layers()]
        # mouvement sans calque image par image : refusé, rien ne bouge
        acmd15(im, "tween:0:0:0:0:1:1:0", a)
        acmd15(im, "tween:9:30:0:0:1:1:0", a)
        im.set_selected_layers([a, b])
        r1b = acmd15(im, "merge-selected") or ""
        n1b = [l.get_name() for l in im.get_layers()]
        im.delete()
        report(ok1 and u1 == "1" and n1u == ["B", "C", "A", "Fond"] and
               r1b.startswith("0:") and n1b == n1u and
               "layers_merge_selected_cmd_callback (action, value, data)" in lc15 and
               "CHOPGIMP_NO_MERGE_SELECTED" in lc15,
               "4.6.3 Fusionner les calques sélectionnés : 2 calques en un, le masqué gardé, Ctrl+E, une annulation",
               "res=%s noms=%s px=%s annulé=%s mouvement=%r" % (r1, n1, p1, n1u, r1b[:60]))

        # 2. Ctrl+G : un groupe à la place du plus haut, les calques rangés
        #    dans leur ordre ; une cellule range son calque animé entier
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond")
        x = lay15(im, "X")
        lay15(im, "Y")
        z = lay15(im, "Z")
        im.set_selected_layers([x, z])
        g2 = byid15(acmd15(im, "group-selected"))
        n2 = [l.get_name() for l in im.get_layers()]
        k2 = [l.get_name() for l in g2.get_children()] if g2 else None
        ok2 = g2 is not None and im.get_layers()[0].get_id() == g2.get_id() and \
            n2[1:] == ["Y", "Fond"] and k2 == ["Z", "X"]
        u2 = acmd15(im, "undo")
        n2u = [l.get_name() for l in im.get_layers()]
        t2 = track15(im, "Anim", [("i1", None, None), ("i2", None, None)], "1,1")
        im.set_selected_layers([t2.get_children()[0]])
        g2b = byid15(acmd15(im, "group-selected"))
        ok2b = (g2b is not None and [l.get_id() for l in g2b.get_children()] == [t2.get_id()] and
                t2.get_parasite("chopgimp-anim") is not None and len(t2.get_children()) == 2)
        im.delete()
        report(ok2 and u2 == "1" and n2u == ["Z", "Y", "X", "Fond"] and ok2b and
               "CHOPGIMP_NO_GROUP_SELECTED" in lc15,
               "4.6.3 Ctrl+G : les calques sélectionnés rangés dans un groupe (cellule : son calque animé)",
               "noms=%s enfants=%s annulé=%s cellule=%s" % (n2, k2, n2u, ok2b))

        # 3. supprimer les calques masqués : récursif, une annulation ; les
        #    cellules, un calque animé masqué et un calque en mouvement restent
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond")
        h1 = lay15(im, "H1")
        h1.set_visible(False)
        g3 = Gimp.GroupLayer.new(im, "G")
        im.insert_layer(g3, None, 0)
        h2 = lay15(im, "H2", g3)
        h2.set_visible(False)
        lay15(im, "V", g3)
        t3 = track15(im, "Anim", [("c1", None, None), ("c2", None, None)], "1,1")
        t3b = track15(im, "Anim masqué", [("d1", None, None)], "1")
        t3b.set_visible(False)
        p3 = lay15(im, "Pièce")
        acmd15(im, "tween:0:0:0:0:1:1:0", p3)
        p3.set_visible(False)
        acmd15(im, "frame:0")
        hidden_cell = [k for k in t3.get_children() if not k.get_visible()]
        d3 = acmd15(im, "delete-hidden")
        ok3 = (d3 == "2" and not Gimp.Item.id_is_valid(h1.get_id()) and
               not Gimp.Item.id_is_valid(h2.get_id()) and len(t3.get_children()) == 2 and
               len(hidden_cell) == 1 and Gimp.Item.id_is_valid(t3b.get_id()) and
               Gimp.Item.id_is_valid(p3.get_id()) and len(g3.get_children()) == 1)
        u3 = acmd15(im, "undo")
        ok3u = u3 == "1" and Gimp.Item.id_is_valid(h1.get_id()) and len(g3.get_children()) == 2
        im.delete()
        report(ok3 and ok3u,
               "4.6.3 Supprimer les calques masqués : récursif, épargne cellules, calque animé, mouvement",
               "supprimés=%s cellule masquée=%d annulé=%s" % (d3, len(hidden_cell), ok3u))

        # 4. deux calques animés fusionnés image par image : une cellule à
        #    chaque début de clé (0, 2, 3), composite des deux à cette image
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond", rect=(0, 0, 60, 40), rgb=(1, 1, 1))
        ta = track15(im, "Balle", [("r", (0, 0, 10, 10), (1, 0, 0)),
                                   ("v", (0, 0, 10, 10), (0, 1, 0))], "2,2")
        tb = track15(im, "Cube", [("b", (30, 0, 10, 10), (0, 0, 1)),
                                  ("j", (30, 0, 10, 10), (1, 1, 0))], "3,3")
        im.set_selected_layers([ta.get_children()[0], tb])
        m4 = byid15(acmd15(im, "merge-selected"))
        cells = sorted(m4.get_children(), key=start15) if m4 else []
        st4 = [start15(k) for k in cells]
        cols4 = [(px15(k, 5, 5)[:3], px15(k, 35, 5)[:3]) for k in cells]
        ok4 = (m4 is not None and m4.get_parasite("chopgimp-anim") is not None and st4 == [0, 2, 3] and
               cols4 == [((255, 0, 0), (0, 0, 255)), ((0, 255, 0), (0, 0, 255)),
                         ((0, 255, 0), (255, 255, 0))] and
               [l.get_name() for l in im.get_layers()] == ["Cube", "Fond"])
        u4 = acmd15(im, "undo")
        n4u = [l.get_name() for l in im.get_layers()]
        im.delete()
        Gimp.context_pop()
        report(ok4 and u4 == "1" and n4u == ["Cube", "Balle", "Fond"],
               "4.6.3 Fusion de 2 calques animés image par image (cellules 0, 2, 3), une annulation",
               "débuts=%s couleurs=%s annulé=%s" % (st4, cols4, n4u))
    except Exception:
        report(False, "4.6.3 Fusion / groupe / masqués", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.3 — « À propos » et --version : la version de ChopGimp (fichier
    # VERSION installé), puis « basé sur GIMP x.y.z »
    try:
        import subprocess
        repo16 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        ab16 = open(os.path.join(repo16, "build", "gimp-src", "app", "dialogs", "about-dialog.c"),
                    encoding="utf-8").read()
        want16 = open(os.path.join(repo16, "VERSION"), encoding="utf-8").read().strip()
        inst16 = open("/app/share/chopgimp/VERSION", encoding="utf-8").read().strip() \
            if os.path.exists("/app/share/chopgimp/VERSION") else ""
        out16 = ""
        for exe in ("/app/bin/gimp-console-3.2", "/app/bin/gimp-console"):
            if os.path.exists(exe):
                r16 = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60,
                                     env=dict(os.environ, CHOPGIMP_NO_SESSION_LOG="1"))
                out16 = (r16.stdout + "\n" + r16.stderr).strip()
                break
        line16 = [l for l in out16.splitlines() if "basé sur GIMP" in l]
        out16 = line16[0] if line16 else out16
        report(inst16 == want16 and out16.startswith("ChopGimp %s — basé sur GIMP 3." % want16) and
               "chopgimp_version (), GIMP_VERSION" in ab16 and "basé sur GIMP %s" in ab16,
               "4.6.3 À propos / --version : « ChopGimp %s », puis « basé sur GIMP »" % want16,
               "installé=%r sortie=%r" % (inst16, out16[:80]))
    except Exception:
        report(False, "4.6.3 À propos / --version", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.6 Texture de papier : grain sans quadrillage (jointures du motif,
    # cumul des touches), lissé quand il est agrandi
    try:
        def paper_profile(pat, vertical, strength=0.7, scale=1.0, period=1, passes=1):
            W6, H6 = (320, 512) if vertical else (512, 320)
            im6 = Gimp.Image.new(W6, H6, Gimp.ImageBaseType.RGB)
            l6 = Gimp.Layer.new(im6, "fond", W6, H6, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im6.insert_layer(l6, None, 0)
            Gimp.context_push()
            try:
                Gimp.context_set_defaults()
                Gimp.context_set_background(color(1, 1, 1)); l6.fill(Gimp.FillType.BACKGROUND)
                Gimp.context_set_foreground(color(0, 0, 0))
                Gimp.context_set_brush(Gimp.Brush.get_by_name("2. Hardness 100"))
                Gimp.context_set_brush_size(200.0)
                Gimp.context_set_pattern(Gimp.Pattern.get_by_name(pat))
                run("gimp-context-set-paper-texture", enabled=True, strength=strength, scale=scale)
                pts = [160.0, 20.0, 160.0, 492.0] if vertical else [20.0, 160.0, 492.0, 160.0]
                for k6 in range(1, passes):     # back and forth in the same stroke
                    pts += pts[0:2] if k6 % 2 else pts[2:4]
                Gimp.paintbrush(l6, 0.0, pts, Gimp.PaintApplicationMode.CONSTANT, 0.0)
            finally:
                Gimp.context_pop()
            d6 = bytes(l6.get_buffer().get(Gegl.Rectangle.new(0, 0, W6, H6), 1.0, "Y' u8", Gegl.AbyssPolicy.NONE))
            im6.delete()
            g6 = lambda a, b: d6[(b * W6 + a) if not vertical else (a * W6 + b)]
            # along the stroke: a = position (40..472), b = across (110..210)
            vals = [g6(a, b) for a in range(40, 472, 3) for b in range(110, 210, 3)]
            mean = sum(vals) / len(vals)
            sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
            # joins of the tile (canvas x = k × period): step there vs everywhere
            per = max(1, round(period * scale))
            dif = {a: sum(abs(g6(a, b) - g6(a - 1, b)) for b in range(110, 210)) for a in range(41, 472)}
            # mean step for each phase of the tile: a join (at the wrap or
            # inside the tile) repeats at the same phase
            ph = [[dif[a] for a in dif if a % per == f] for f in range(per)]
            seam = max(sum(v) / len(v) for v in ph if v) / (sum(dif.values()) / len(dif) + 1e-6)
            # staircase of a nearest-neighbour enlargement: equal neighbours
            same = sum(1 for a in range(41, 472) for b in range(110, 210, 7) if g6(a, b) == g6(a - 1, b))
            same /= 431.0 * len(range(110, 210, 7))
            return seam, mean, sd, same
        for pat in ["Pine", "Paper", "Crinkled Paper", "Burlap", "Leather", "Amethyst"]:
            if not Gimp.Pattern.get_by_name(pat):
                report(False, "4.5.6 Texture de papier « %s »" % pat, "motif absent"); continue
            p6 = Gimp.Pattern.get_by_name("Paper" if pat == "Pine" else pat)
            w6, h6 = p6.get_info()[1:3] if len(p6.get_info()) > 3 else p6.get_info()[0:2]
            r6 = [paper_profile(pat, v, period=(h6 if v else w6)) for v in (False, True)]
            seam6 = max(r[0] for r in r6)
            report(seam6 < 2.5 and all(40 < r[1] < 215 and r[2] > 10 for r in r6),
                   "4.5.6 Texture de papier « %s » : grain sans lignes ni quadrillage" % pat,
                   "jointure/moyenne=%.2f moy=%s écart=%s" % (seam6, ["%.0f" % r[1] for r in r6], ["%.1f" % r[2] for r in r6]))
        r6, r6b = paper_profile("Paper", False, 0.6, period=100), paper_profile("Paper", False, 0.6, period=100, passes=4)
        report(abs(r6[1] - r6b[1]) < 15 and r6b[2] > 20,
               "4.5.6 Texture de papier : le grain tient quand les touches se superposent (aller-retour)",
               "moyenne 1 passage=%.0f, 4 passages=%.0f, écart=%.1f" % (r6[1], r6b[1], r6b[2]))
        r6 = paper_profile("Burlap", False, 0.7, 3.0, 96)
        report(r6[3] < 0.35 and r6[2] > 10, "4.5.6 Texture de papier agrandie (×3) : lissée, sans marches",
               "voisins égaux=%.0f %% écart=%.1f" % (100 * r6[3], r6[2]))
    except Exception:
        report(False, "4.5.6 Texture de papier", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.6 Barre d'options du Pinceau : vignette du motif entre « Texture de
    # papier » et « Grain », puis « Échelle » ; Grain par défaut 40 %
    try:
        repo6 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src6 = os.path.join(repo6, "build", "gimp-src", "app")
        bar6 = open(os.path.join(src6, "display", "gimpoptionsbar.c"), encoding="utf-8").read()
        opt6 = open(os.path.join(src6, "paint", "gimppaintoptions.c"), encoding="utf-8").read()
        pat6 = bar6[bar6.index('if (! strcmp (prop, "pattern"))'):][:600]
        report('"paper-texture", "pattern", "paper-strength",\n                                     "paper-scale"' in bar6 and
               "gimp_prop_pattern_box_new" in pat6 and
               re.search(r'"paper-strength",[^;]*0\.0, 1\.0, 0\.4,', opt6) is not None,
               "4.5.6 Barre du Pinceau : Texture de papier, vignette du motif, Grain (40 %), Échelle")
    except Exception:
        report(False, "4.5.6 Barre du Pinceau (motif, échelle)", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.6.4 Ligne de version en français partout (tableau de bord, fenêtre d'erreur)
    try:
        repo7 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        gv7 = open(os.path.join(repo7, "build", "gimp-src", "app", "gimp-version.c"), encoding="utf-8").read()
        report("based on GIMP" not in gv7 and "basé sur GIMP %s" in gv7,
               "4.6.4 « basé sur GIMP » aussi dans le tableau de bord et la fenêtre d'erreur")
    except Exception:
        report(False, "4.6.4 Ligne de version en français", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.9 : exports JPG répétés d'un XCF multi-calques sans image orpheline ;
    # la copie de travail d'un export dont le greffon meurt est supprimée
    try:
        im = Gimp.Image.new(640, 480, Gimp.ImageBaseType.RGB)
        for i in range(12):
            l = Gimp.Layer.new(im, "c%d" % i, 640, 480, Gimp.ImageType.RGBA_IMAGE,
                               100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            if i == 0:
                l.fill(Gimp.FillType.WHITE)
        xcf = os.path.join(TMP, "orphelin-multi.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im.delete()
        im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))

        def ids():
            return sorted(i.get_id() for i in Gimp.get_images())

        avant = ids()
        jpgs = []
        for n in range(3):
            jpg = os.path.join(TMP, "orphelin-%d.jpg" % n)
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(jpg), None)
            jpgs.append(os.path.isfile(jpg) and os.path.getsize(jpg) > 0)
        apres = ids()
        report(all(jpgs) and apres == avant,
               "4.5.9 Trois exports JPG d'un XCF de 12 calques : aucune image orpheline",
               "%s %d -> %d images" % (jpgs, len(avant), len(apres)))

        if pdb.lookup_procedure("chopgimp-test-export-crash"):
            try:
                Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im,
                               Gio.File.new_for_path(os.path.join(TMP, "x.cgcrash")), None)
            except Exception:
                pass
            for _ in range(20):
                if ids() == avant:
                    break
                time.sleep(0.25)
            apres = ids()
            report(apres == avant and len(im.get_layers()) == 12,
                   "4.5.9 Greffon d'export mort : sa copie de travail est supprimée",
                   "%d -> %d images" % (len(avant), len(apres)))
        else:
            report(False, "4.5.9 Greffon de test chopgimp-test-export-crash absent")
        im.delete()
    except Exception:
        report(False, "4.5.9 Exports sans image orpheline", traceback.format_exc().replace("\n", " | ")[:400])

    # 4. Réglages d'usine présents (thème, icônes, menus, raccourcis)
    data = Gimp.data_directory()
    sysconf = Gimp.sysconf_directory()
    for label, path in [("Thème ChopGimp (sombre)", os.path.join(data, "themes", "ChopGimp", "gimp-dark.css")),
                        ("Thème ChopGimp (clair)", os.path.join(data, "themes", "ChopGimp", "gimp-light.css")),
                        ("Thème : palette Krita", os.path.join(data, "themes", "ChopGimp", "palette-krita.css")),
                        ("Ancien nom PS-Dark", os.path.join(data, "themes", "PS-Dark", "gimp-dark.css")),
                        ("Police Inter", "/app/share/fonts/chopgimp/Inter-Regular.ttf"),
                        ("Préréglage Aquarelle (texture de papier)",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Peinture-Aquarelle.gtp")),
                        ("Préréglage pinceau mélangeur",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Melangeur-Humide.gtp")),
                        ("Préréglage Gouache (mélange) MyPaint",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Peinture-Gouache-Melange.gtp")),
                        ("Brosses MyPaint par catégorie (4.2.12)",
                         os.path.join(sysconf, "mybrush-categories.ini")),
                        ("Espace de travail du mode Toile (4.2.12)",
                         os.path.join(sysconf, "workspaces", "toile.sessionrc")),
                        ("Icônes PS-Line", os.path.join(data, "icons", "PS-Line", "index.theme")),
                        ("Menus Photoshop", os.path.join(data, "menus", "layers-menu.ui")),
                        ("Raccourcis d'usine", os.path.join(sysconf, "shortcutsrc")),
                        ("Options d'outils d'usine", os.path.join(sysconf, "tool-options", "gimp-move-tool"))]:
        report(os.path.exists(path), label, path)
except Exception:
    report(False, "Exception", traceback.format_exc().replace("\n", " | ")[:400])

open(OUT, "w").write("\n".join(results) + "\n")
pdb.lookup_procedure("gimp-quit").run(pdb.lookup_procedure("gimp-quit").create_config())
