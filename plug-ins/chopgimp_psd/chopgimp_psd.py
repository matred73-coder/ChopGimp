#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — import PSD avancé (étape « PSD I »).

Remplace l'ouverture des .psd / .psb (priorité plus forte que file-psd-load) :

1. l'import de GIMP charge les pixels, groupes, masques, modes ;
2. psdparse relit la section « calques » du fichier ;
3. chaque calque est retrouvé par son identifiant Photoshop (tatouage) ;
4. il est remplacé par son équivalent modifiable :
     texte (TySh)          → calque de texte (styles, transformation, déformation)
     forme (vmsk + vscg)   → calque vectoriel (fond, contour)
     masque vectoriel      → masque de calque + chemin du même nom
     effets (lfx2)         → styles de calque ChopGimp
   L'original pixellisé est rangé, masqué, dans le groupe « ⟲ Originaux » :
   le résultat n'est jamais moins bon que l'import d'origine.
5. un rapport liste ce qui est repris, approximé ou ignoré ; les polices
   absentes peuvent être remplacées (correspondance mémorisée).
"""
import collections
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import urllib.parse

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gegl, Gimp, GimpUi, Gio, GLib, GObject, Gtk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import psdparse  # noqa: E402
from chopgimp_common import (pdb_run, srgb, walk_layers, set_parasite_text,  # noqa: E402
                             dialog_box, frame)

PROC = "file-chopgimp-psd-load"
PROC_THUMB = "file-chopgimp-psd-load-thumb"
ORIGINALS = "⟲ Originaux (pixels Photoshop)"
SETTINGS = "chopgimp-psd.json"
DEFAULT_FONT = "Sans-serif"


# ─── réglages mémorisés (correspondance des polices, rapport) ───────────

def settings_path():
    return os.path.join(Gimp.directory(), SETTINGS)


def settings_load():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def settings_save(data):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


# ─── styles de calque (module du plug-in chopgimp_fx) ───────────────────

def fx_module():
    for path in (os.path.join(os.path.dirname(HERE), "chopgimp_fx"),
                 os.path.join(sys.prefix, "lib", "gimp", "3.0", "plug-ins", "chopgimp_fx"),
                 "/app/lib/gimp/3.0/plug-ins/chopgimp_fx"):
        if os.path.isfile(os.path.join(path, "chopgimp_fx.py")):
            if path not in sys.path:
                sys.path.insert(0, path)
            break
    try:
        import chopgimp_fx
        return chopgimp_fx
    except Exception:          # plug-in absent ou incompatible : pas d'effets
        return None


def gegl_color(rgb, a=1.0):
    """Couleur Photoshop (r, g, b[, a ignoré]) 0..1, sRGB → Gegl.Color."""
    return srgb(rgb[0], rgb[1], rgb[2], a)


def cmyk_converter(psd):
    """Conversion CMJN → sRGB des couleurs du fichier : par le profil du
    document, sinon (document RVB) par le profil CMJN de ChopGimp ; un
    document CMJN sans profil garde la formule simple, comme ses pixels."""
    profile = None
    try:
        icc = psd.resources.get(1039)
        if psd.mode == 4:
            if icc:
                profile = Gimp.ColorProfile.new_from_icc_profile(icc)
        else:
            res = pdb_run("chopgimp-cmyk-command", image=None, command="list")
            paths = (res.index(2) or "").splitlines() if res is not None and res.length() > 2 else []
            if paths:
                profile = Gimp.ColorProfile.new_from_file(Gio.File.new_for_path(paths[0]))
        if profile is None or not profile.is_cmyk():
            return psdparse.cmyk_naive
        space = profile.get_space(Gimp.ColorRenderingIntent.RELATIVE_COLORIMETRIC)
    except Exception:           # profil illisible
        return psdparse.cmyk_naive

    def convert_color(c, m, y, k):
        col = Gegl.Color.new("black")
        col.set_cmyk(c, m, y, k, 1.0, space)
        return tuple(min(1.0, max(0.0, v)) for v in col.get_rgba_with_space(None)[:3])
    return convert_color


def pixel_color(drawable):
    """Couleur la plus présente du calque (r, g, b sRGB), ou None : celle des
    couleurs de nuancier (Pantone…), dont le fichier ne donne que le nom."""
    w, h = drawable.get_width(), drawable.get_height()
    scale = min(1.0, 256.0 / max(w, h))
    sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
    px = bytes(drawable.get_buffer().get(Gegl.Rectangle.new(0, 0, sw, sh), scale, "R'G'B'A u8",
                                         Gegl.AbyssPolicy.NONE))
    counts = collections.Counter(px[i:i + 3] for i in range(0, len(px), 4) if px[i + 3] > 250)
    return tuple(v / 255.0 for v in counts.most_common(1)[0][0]) if counts else None


# ─── polices ────────────────────────────────────────────────────────────

def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


class Fonts:
    """Retrouve une police installée à partir d'un nom PostScript."""

    STRIP = ("mt", "ps", "std", "pro", "lt", "com")
    REGULAR = ("", "regular", "book", "roman", "normal")

    def __init__(self, memory):
        self.memory = memory                 # nom PS → nom de police choisi
        self.index = {}
        for f in Gimp.fonts_get_list("") or []:
            name = f.get_name()
            self.index.setdefault(norm(name), name)
        self.ps = {}
        try:   # nom PostScript → « famille style » selon fontconfig
            out = subprocess.run(["fc-list", "--format", "%{postscriptname}\t%{family[0]}\t%{style[0]}\n"],
                                 capture_output=True, text=True, timeout=10).stdout
            for line in out.splitlines():
                p = line.split("\t")
                if len(p) == 3 and p[0]:
                    self.ps.setdefault(p[0], (p[1], p[2]))
        except (OSError, subprocess.SubprocessError):
            pass
        self.cache = {}

    def lookup(self, psname):
        """→ (nom de police, trouvée ?)"""
        if psname in self.cache:
            return self.cache[psname]
        res = self._lookup(psname)
        self.cache[psname] = res
        return res

    def _find(self, *names):
        for n in names:
            k = norm(n)
            if k in self.index:
                return self.index[k]
        return None

    def _lookup(self, psname):
        if psname in self.memory:
            chosen = self.memory[psname]
            hit = self._find(chosen)
            if hit or Gimp.Font.get_by_name(chosen):    # alias (Sans-serif…) compris
                return hit or chosen, True
        if psname in self.ps:
            fam, style = self.ps[psname]
            hit = self._find(fam + " " + style, *(fam + " " + r for r in self.REGULAR)
                             if norm(style) in self.REGULAR else ())
            if hit:
                return hit, True
        fam, _, style = psname.partition("-")
        cands = [psname, fam + style]
        for suffix in self.STRIP:
            if norm(fam).endswith(suffix):
                cands.append(norm(fam)[:-len(suffix)] + style)
        if norm(style) in self.REGULAR:
            cands += [fam + r for r in self.REGULAR]
        hit = self._find(*cands)
        if hit:
            return hit, True
        return DEFAULT_FONT, False


# ─── rapport ────────────────────────────────────────────────────────────

class Report:
    def __init__(self):
        self.done, self.approx, self.ignored = [], [], []
        self.missing = {}            # nom PS → calques

    def ok(self, layer, what):
        self.done.append("%s — %s" % (layer, what))

    def approximate(self, layer, what):
        self.approx.append("%s — %s" % (layer, what))

    def ignore(self, layer, what):
        self.ignored.append("%s — %s" % (layer, what))

    def text(self):
        out = []
        for title, items in (("Repris", self.done), ("Approximé", self.approx), ("Ignoré", self.ignored)):
            if items:
                out.append("%s (%d) :" % (title, len(items)))
                out += ["  • " + s for s in items]
        if self.missing:
            out.append("Polices absentes :")
            out += ["  • %s (%s)" % (k, ", ".join(v)) for k, v in self.missing.items()]
        return "\n".join(out)


# ─── conversion des textes ──────────────────────────────────────────────

def hex_color(c):
    return "#%02x%02x%02x" % tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in c[:3])


def esc(s):
    return GLib.markup_escape_text(s, -1)


def text_runs(t):
    """Découpe le texte selon les longueurs des styles : [(texte, style)]."""
    out, pos = [], 0
    for n, st in t.runs:
        out.append((t.text[pos:pos + n], st))
        pos += n
    if pos < len(t.text):
        out.append((t.text[pos:], t.runs[-1][1] if t.runs else {}))
    return out


def clean(s):
    return s.replace("\r", "\n").replace("\x03", "\n")


def build_text(image, L, t, fonts, report, res):
    xx, xy, yx, yy, tx, ty = t.transform
    s = math.hypot(yx, yy) or 1.0
    runs = [(clean(txt), st) for txt, st in text_runs(t)]
    # le dernier retour (fin de paragraphe) n'est pas du texte
    while runs and runs[-1][0].endswith("\n"):
        txt, st = runs[-1]
        runs[-1] = (txt[:-1], st)
        if not runs[-1][0]:
            runs.pop()
    if not runs:
        return None
    base = runs[0][1]

    def font_of(st):
        name, found = fonts.lookup(st.get("font", ""))
        if not found and st.get("font"):
            report.missing.setdefault(st["font"], [])
            if L.name not in report.missing[st["font"]]:
                report.missing[st["font"]].append(L.name)
        return name

    def px(st):
        return st.get("size", 12.0) * s

    font = Gimp.Font.get_by_name(font_of(base)) or Gimp.Font.get_by_name(DEFAULT_FONT)
    plain = "".join(r[0] for r in runs)
    layer = Gimp.TextLayer.new(image, plain, font, px(base), Gimp.Unit.pixel())
    layer.set_name(L.name)
    image.insert_layer(layer, L.gimp.get_parent(), image.get_item_position(L.gimp))
    layer.set_color(gegl_color(base.get("color", (0, 0, 0))))
    layer.set_justification({1: Gimp.TextJustification.RIGHT, 2: Gimp.TextJustification.CENTER}
                            .get(t.justification, Gimp.TextJustification.FILL
                                 if t.justification >= 3 else Gimp.TextJustification.LEFT))
    layer.set_letter_spacing(base.get("tracking", 0.0) / 1000.0 * px(base))
    if not base.get("autoleading", True) and base.get("leading"):
        layer.set_line_spacing(base["leading"] * s - 1.17 * px(base))
    if t.vertical:
        layer.set_base_direction(Gimp.TextDirection.TTB_RTL)
        report.approximate(L.name, "texte vertical (sens d'écriture approché)")

    # plusieurs styles : balises Pango, une propriété par <span> (format GIMP)
    def differs(st, key, default=None):
        return st.get(key, default) != base.get(key, default)

    if len(runs) > 1 or base.get("bold") or base.get("italic") or base.get("underline") or base.get("strike"):
        parts = []
        for txt, st in runs:
            m = esc(txt)
            if differs(st, "font"):
                m = '<span font="%s">%s</span>' % (esc(font_of(st)), m)
            if differs(st, "size"):
                m = '<span size="%d">%s</span>' % (round(px(st) * 72.0 / res * 1024), m)
            if differs(st, "color"):
                m = '<span foreground="%s">%s</span>' % (hex_color(st.get("color", (0, 0, 0))), m)
            if differs(st, "tracking", 0.0):
                m = '<span letter_spacing="%d">%s</span>' % (
                    round(st.get("tracking", 0.0) / 1000.0 * px(st) * 72.0 / res * 1024), m)
            if st.get("baseline"):
                m = '<span rise="%d">%s</span>' % (round(st["baseline"] * s * 72.0 / res * 1024), m)
            for flag, tag in (("bold", "b"), ("italic", "i"), ("underline", "u"), ("strike", "s")):
                if st.get(flag):
                    m = "<%s>%s</%s>" % (tag, m, tag)
            parts.append(m)
        layer.set_markup("<markup>%s</markup>" % "".join(parts))


    # cadre de paragraphe, sinon texte de point placé d'après ses limites
    if t.box:
        bl, bt, br, bb = t.box
        layer.resize((br - bl) * s, (bb - bt) * s)
        ox, oy = bl * s, bt * s
    else:
        bl, bt, br, bb = t.bounds or (0.0, -px(base), 0.0, 0.0)
        w = layer.get_width()
        if t.justification == 2:
            ox = (bl + br) / 2.0 * s - w / 2.0
        elif t.justification == 1:
            ox = br * s - w
        else:
            ox = bl * s
        oy = bt * s
    layer.set_offsets(int(round(tx + ox)), int(round(ty + oy)))

    # rotation / inclinaison / étirement : transformation modifiable
    a, b, c, d = xx / s, yx / s, xy / s, yy / s
    if max(abs(a - 1), abs(b), abs(c), abs(d - 1)) > 1e-3:
        # x' = a x + b y + e autour de l'origine du texte (tx, ty)
        e = tx - a * tx - b * ty
        f = ty - c * tx - d * ty
        layer.transform_matrix(a, b, e, c, d, f, 0.0, 0.0, 1.0)
        what = "rotation" if abs(a * d - b * c - 1) < 1e-2 and abs(a - d) < 1e-2 else "transformation"
        report.ok(L.name, "texte modifiable (%s)" % what)
    else:
        report.ok(L.name, "texte modifiable")

    if t.warp:
        style, bend, hd, vd, vertical = t.warp
        spec = "warp=%s;bend=%g;hdist=%g;vdist=%g" % (style, bend, hd, vd)
        pdb_run("chopgimp-text-fx-set", layer=layer, spec=spec, push_undo=False)
        if vertical:
            report.approximate(L.name, "déformation verticale traitée comme horizontale")
    return layer


# ─── conversion des formes et masques vectoriels ────────────────────────

def make_path(image, name, subs):
    path = Gimp.Path.new(image, name)
    for closed, pts in subs:
        if not pts:
            continue
        flat = []
        for cin, anchor, cout in pts:
            flat += [cin[0], cin[1], anchor[0], anchor[1], cout[0], cout[1]]
        path.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, flat, closed)
    image.insert_path(path, None, -1)
    return path


CAPS = {"butt": Gimp.CapStyle.BUTT, "round": Gimp.CapStyle.ROUND, "square": Gimp.CapStyle.SQUARE}
JOINS = {"miter": Gimp.JoinStyle.MITER, "round": Gimp.JoinStyle.ROUND, "bevel": Gimp.JoinStyle.BEVEL}


def known_color(L, name, report):
    """Couleur de nuancier d'un fond : lue dans les pixels du calque."""
    rgb = pixel_color(L.gimp)
    report.approximate(L.name, "couleur « %s » %s" % (name or "inconnue", "lue dans les pixels du calque"
                                                     if rgb else "sans valeurs dans le fichier : noir"))
    return rgb or (0.0, 0.0, 0.0)


def build_shape(image, L, sh, report):
    if not sh.paths:                    # « Tout masquer » : rien à dessiner
        apply_vector_mask(image, L, sh, report)
        return None
    if sh.fill_kind in ("gradient", "pattern") and not (sh.stroke and sh.stroke["enabled"]):
        make_path(image, L.name, sh.paths)
        report.approximate(L.name, "forme à fond %s : pixels gardés, chemin ajouté"
                           % ("dégradé" if sh.fill_kind == "gradient" else "motif"))
        return None
    if sh.fill_kind == "solid" and sh.fill is None:
        sh.fill = known_color(L, sh.unknown_color, report)
    path = make_path(image, L.name, sh.paths)
    vl = Gimp.VectorLayer.new(image, path)
    vl.set_name(L.name)
    fill = sh.fill_enabled and sh.fill_kind == "solid" and sh.fill is not None
    vl.set_enable_fill(fill)
    if fill:
        vl.set_fill_color(gegl_color(sh.fill))
    st = sh.stroke
    if st and st["enabled"] and st["color"] is not None and st["width"] > 0:
        vl.set_enable_stroke(True)
        vl.set_stroke_color(gegl_color(st["color"], st["opacity"]))
        vl.set_stroke_width(st["width"])
        vl.set_stroke_cap_style(CAPS[st["cap"]])
        vl.set_stroke_join_style(JOINS[st["join"]])
        if st["dashes"]:
            vl.set_stroke_dash_pattern(st["dashes"])
        if st["align"] != "center":
            report.approximate(L.name, "contour %s centré sur le tracé"
                               % ("intérieur" if st["align"] == "inside" else "extérieur"))
    else:
        vl.set_enable_stroke(False)
        if st and st["enabled"]:
            report.approximate(L.name, "contour en dégradé ou motif ignoré" if not st.get("unknown_color")
                               else "contour ignoré : couleur « %s » sans valeurs dans le fichier"
                               % st["unknown_color"])
    if sh.fill_kind in ("gradient", "pattern"):
        report.approximate(L.name, "fond en dégradé ou motif remplacé par aucun fond")
    image.insert_layer(vl, L.gimp.get_parent(), image.get_item_position(L.gimp))
    vl.refresh()
    report.ok(L.name, "forme vectorielle modifiable")
    return vl


def apply_vector_mask(image, L, sh, report):
    """Masque vectoriel d'un calque de pixels → masque de calque."""
    if sh.disabled:
        make_path(image, "Masque vectoriel — " + L.name, sh.paths)
        report.approximate(L.name, "masque vectoriel désactivé : chemin gardé, sans masque")
        return
    if not sh.paths and sh.full != sh.inverted:     # « Tout faire apparaître »
        return
    layer = L.gimp
    path = make_path(image, "Masque vectoriel — " + L.name, sh.paths)
    mask = layer.get_mask()
    if mask is None:
        mask = layer.create_mask(Gimp.AddMaskType.WHITE)
        layer.add_mask(mask)
    image.select_item(Gimp.ChannelOps.REPLACE, path)
    try:
        if not sh.inverted:
            Gimp.Selection.invert(image)
        if not Gimp.Selection.is_empty(image):
            Gimp.context_push()
            try:
                Gimp.context_set_foreground(gegl_color((0, 0, 0)))
                mask.edit_fill(Gimp.FillType.FOREGROUND)
            finally:
                Gimp.context_pop()
    finally:
        Gimp.Selection.none(image)
    report.ok(L.name, "masque vectoriel (masque de calque + chemin)")


# ─── effets (lfx2) ──────────────────────────────────────────────────────

def _first(fx, key, multi):
    if multi in fx and isinstance(fx[multi], list):
        on = [e for e in fx[multi] if isinstance(e, dict) and e.get("enab", True)]
        return on[0] if on else None, len(on)
    e = fx.get(key)
    if isinstance(e, dict) and e.get("enab", True):
        return e, 1
    return None, 0


def apply_effects(image, L, layer, fx, psd, report, cg_only=False):
    """Effets lfx2 → styles ChopGimp. cg_only : les filtres viennent du bloc
    cgFX (export ChopGimp) ; seule l'incrustation de dégradé (un calque
    écrêté dans ChopGimp) est encore à faire."""
    mod = fx_module()
    if mod is None:
        report.ignore(L.name, "effets (plug-in de styles absent)")
        return
    if not fx.get("masterFXSwitch", True):
        return
    scale = float(fx.get("Scl ", 100.0)) / 100.0

    def num(e, k, default=0.0):
        try:
            return float(e.get(k, default))
        except (TypeError, ValueError):
            return default

    def opacity(e):
        return num(e, "Opct", 75.0) / 100.0

    # 3.31.0 (lot 4b) : les filtres des styles de ChopGimp (ceux de la
    # fenêtre Style de calque), avec mode de fusion, grossissement
    # (Étendue / Grossi), contour et bruit ; l'export PSD fait l'inverse
    # (plug-ins/file-psd/psd-chopgimp.c)
    if not cg_only:
        made = lfx2_filters(layer, fx, psd, scale, report, L.name)
        if made:
            report.ok(L.name, "effets : " + ", ".join(made))

    e, _ = _first(fx, "GrFl", "gradientFillMulti")
    if e:
        grad = e.get("Grad", {})
        stops = [s for s in (grad.get("Clrs", []) if isinstance(grad, dict) else []) if isinstance(s, dict)]
        trns = [s for s in (grad.get("Trns", []) if isinstance(grad, dict) else []) if isinstance(s, dict)]
        c1 = psdparse._color(stops[0]) if stops else None
        c2 = psdparse._color(stops[-1]) if stops else None
        if c1 and c2:
            a1 = num(trns[0], "Opct", 100.0) / 100.0 if trns else 1.0
            a2 = num(trns[-1], "Opct", 100.0) / 100.0 if trns else 1.0
            # l'angle de Photoshop tourne dans l'autre sens (y vers le haut)
            ang = -num(e, "Angl", 90.0)
            g = gradient_overlay_layer(image, mod, layer, ang, bool(e.get("Rvrs", False)),
                                       gegl_color(c1, a1), gegl_color(c2, a2))
            g.set_opacity(opacity(e) * 100.0 if "Opct" in e else 100.0)
            mode = BLEND_NICKS.get(str(e.get("Md  ", "Nrml")), "normal")
            g.set_mode(layer_mode(mode))
            report.ok(L.name, "incrustation de dégradé (calque écrêté, modifiable)")
            if len(stops) > 2:
                report.approximate(L.name, "dégradé à %d couleurs ramené à 2" % len(stops))
        else:
            report.ignore(L.name, "incrustation de dégradé illisible")


# ─── 3.31.0 (lot 4b) : styles Photoshop → filtres de styles ChopGimp ────

# BlnM de Photoshop → nom des modes (GEGL, GIMP)
BLEND_NICKS = {
    "Nrml": "normal", "Dslv": "dissolve", "Drkn": "darken-only", "Mltp": "multiply",
    "CBrn": "burn", "linearBurn": "linear-burn", "darkerColor": "luma-darken-only",
    "Lghn": "lighten-only", "Scrn": "screen", "CDdg": "dodge", "linearDodge": "addition",
    "lighterColor": "luma-lighten-only", "Ovrl": "overlay", "SftL": "softlight",
    "HrdL": "hardlight", "vividLight": "vivid-light", "linearLight": "linear-light",
    "pinLight": "pin-light", "hardMix": "hard-mix", "Dfrn": "difference", "Xclu": "exclusion",
    "blendSubtraction": "subtract", "blendDivide": "divide", "H   ": "hsv-hue",
    "Strt": "hsv-saturation", "Clr ": "hsl-color", "Lmns": "luminance",
}
CONTOURS = {"Linear": "linear", "Cone": "cone", "Cone - Inverted": "cone-inverted",
            "Gaussian": "gaussian", "Half Round": "half-round", "Ring": "ring",
            "Ring - Double": "ring-double"}


def contour_position(n):
    """GimpContourPosition : 0 extérieur, 1 centré, 2 intérieur."""
    enum = getattr(Gimp, "ContourPosition", None)
    return enum(n) if enum is not None else n


def layer_mode(nick):
    return getattr(Gimp.LayerMode, nick.upper().replace("-", "_"), Gimp.LayerMode.NORMAL)


def style_filter(layer, op, name, props, mode=None, opacity=None, visible=True):
    f = Gimp.DrawableFilter.new(layer, op, name)
    cfg = f.get_config()
    for k, v in props.items():
        try:
            cfg.set_property(k, v)
        except (TypeError, ValueError):
            pass
    if mode is not None:
        f.set_blend_mode(mode)
    if opacity is not None:
        f.set_opacity(opacity)
    f.update()
    layer.append_filter(f)
    if not visible:
        f.set_visible(False)
    return f


def lfx2_filters(layer, fx, psd, scale, report, lname):
    """Ombres, lueurs, satin, contour, biseau, incrustations couleur et
    motif (lfx2) → les
    filtres de la fenêtre Style de calque. Taille S et étendue p (%) de
    Photoshop → grossi S·p/100 et flou S·(1 − p/100)/2 de GEGL."""
    def num(e, k, default=0.0):
        try:
            return float(e.get(k, default))
        except (TypeError, ValueError):
            return default

    def angle(e):
        return float(psd.global_angle) if e.get("uglg", False) else num(e, "lagl", 120.0)

    def color(e, key="Clr ", default=(0, 0, 0)):
        c = psdparse._color({"Clr ": e[key]}) if isinstance(e.get(key), dict) else None
        if c is None and isinstance(e.get(key), dict):
            report.approximate(lname, "effet : couleur « %s » sans valeurs dans le fichier, remplacée"
                               % psdparse.color_name(e[key]))
        return gegl_color(c or default)

    def blend(e, key="Md  ", default="Nrml"):
        return BLEND_NICKS.get(str(e.get(key, default)), "normal")

    def contour(e):
        t = e.get("TrnS")
        return CONTOURS.get(str(t.get("Nm  ", "")) if isinstance(t, dict) else "", "linear")

    def grow_blur(e):
        size = num(e, "blur", 5.0) * scale
        p = max(0.0, min(100.0, num(e, "Ckmt", 0.0))) / 100.0
        return size * p, size * (1.0 - p) / 2.0

    made = []
    keys = (("DrSh", "dropShadowMulti"), ("OrGl", "outerGlowMulti"), ("IrSh", "innerShadowMulti"),
            ("IrGl", "innerGlowMulti"), ("ebbl", "bevelEmbossMulti"), ("SoFi", "solidFillMulti"),
            ("FrFX", "frameFXMulti"))
    # les anciens effets (lrFX) posés par l'import de GIMP font doublon
    if any(_all(fx, k, m) for k, m in keys):
        for f in list(layer.get_filters() or []):
            f.delete()
    for key, multi in (("DrSh", "dropShadowMulti"), ("OrGl", "outerGlowMulti")):
        for e in _all(fx, key, multi):
            grow, blur = grow_blur(e)
            if key == "DrSh":
                a, d = math.radians(angle(e)), num(e, "Dstn", 5.0) * scale
                x, y, name, mode = -math.cos(a) * d, math.sin(a) * d, "Ombre portée", blend(e, default="Mltp")
            else:
                x, y, name, mode = 0.0, 0.0, "Lueur externe", blend(e, default="Scrn")
            style_filter(layer, "gegl:dropshadow", name,
                         {"x": x, "y": y, "radius": blur, "grow-radius": grow, "grow-shape": "circle",
                          "color": color(e), "opacity": num(e, "Opct", 75.0) / 100.0,
                          "blend-mode": mode, "contour": contour(e),
                          "noise": num(e, "Nose", 0.0) / 100.0,
                          "range": max(0.01, num(e, "Inpr", 100.0) / 100.0)},
                         visible=e.get("enab", True))
            made.append(name.lower())
    # 3.32.0 : Satin et Incrustation de motif, sous les ombres et lueurs
    # internes et le contour (ordre des effets de Photoshop)
    made += inner_filters(layer, fx, psd, scale, report, lname)
    for key, multi in (("IrSh", "innerShadowMulti"), ("IrGl", "innerGlowMulti")):
        for e in _all(fx, key, multi):
            grow, blur = grow_blur(e)
            if key == "IrSh":
                a, d = math.radians(angle(e)), num(e, "Dstn", 5.0) * scale
                x, y, name, mode = -math.cos(a) * d, math.sin(a) * d, "Ombre interne", blend(e, default="Mltp")
            else:
                x, y, name, mode = 0.0, 0.0, "Lueur interne", blend(e, default="Scrn")
            style_filter(layer, "gegl:inner-glow", name,
                         {"x": x, "y": y, "radius": blur, "grow-radius": grow,
                          "value": color(e), "opacity": num(e, "Opct", 75.0) / 100.0,
                          "contour": contour(e), "noise": num(e, "Nose", 0.0) / 100.0},
                         mode=layer_mode(mode), visible=e.get("enab", True))
            made.append(name.lower())
    for e in _all(fx, "ebbl", "bevelEmbossMulti"):
        style_filter(layer, "gegl:bevel", "Biseautage",
                     {"type": "chamfer" if str(e.get("bvlT", "SfBL")) in ("PrBL", "Slmt") else "bump",
                      "radius": max(1.0, num(e, "blur", 5.0) * scale),
                      "depth": int(max(1, min(100, num(e, "srgR", 100.0) / 5.0))),
                      "azimuth": angle(e), "elevation": num(e, "Lald", 30.0)},
                     visible=e.get("enab", True))
        made.append("biseau")
    for e in _all(fx, "SoFi", "solidFillMulti"):
        style_filter(layer, "gegl:color-overlay", "Incrustation couleur", {"value": color(e)},
                     mode=layer_mode(blend(e)), opacity=num(e, "Opct", 100.0) / 100.0,
                     visible=e.get("enab", True))
        made.append("incrustation couleur")
    for e in _all(fx, "FrFX", "frameFXMulti"):
        styl = str(e.get("Styl", "OutF"))
        if str(e.get("PntT", "SClr")) != "SClr":
            report.approximate(lname, "contour en dégradé ou motif rendu en couleur unie")
        style_filter(layer, "chopgimp:stroke", "Contour",
                     {"position": contour_position({"CtrF": 1, "InsF": 2}.get(styl, 0)),
                      "width": max(0.5, num(e, "Sz  ", 3.0) * scale), "color": color(e),
                      "opacity": num(e, "Opct", 100.0) / 100.0,
                      "mode": layer_mode(blend(e)),
                      "overprint": bool(e.get("overprint", False))},
                     visible=e.get("enab", True))
        made.append("contour")
    return made


SATIN_CONTOURS = CONTOURS


def pat_string(name, w, h, rgba):
    """Motif → chaîne du style (base64 d'un .pat GIMP compressé zlib,
    comme app/propgui/gimppropgui-layer-style.c)."""
    import base64
    import struct
    import zlib
    nm = (name or "Motif PSD").encode("utf-8") + b"\x00"
    head = struct.pack(">5I", 24 + len(nm), 1, w, h, 4) + b"GPAT" + nm
    return base64.b64encode(zlib.compress(head + rgba)).decode("ascii")


def inner_filters(layer, fx, psd, scale, report, lname):
    """3.32.0 : Satin (ChFX) → chopgimp:satin ; Incrustation de motif
    (patternFill) → chopgimp:pattern-overlay, son motif pris dans les motifs
    du document (Patt). L'export PSD fait l'inverse (psd-chopgimp.c)."""
    def num(e, k, default=0.0):
        try:
            return float(e.get(k, default))
        except (TypeError, ValueError):
            return default

    made = []
    e = fx.get("ChFX")
    if isinstance(e, dict) and e.get("present", True):
        c = psdparse._color({"Clr ": e["Clr "]}) if isinstance(e.get("Clr "), dict) else None
        t = e.get("MpgS")
        contour = SATIN_CONTOURS.get(str(t.get("Nm  ", "")) if isinstance(t, dict) else "",
                                     "gaussian")
        if isinstance(t, dict) and str(t.get("Nm  ", "")) not in SATIN_CONTOURS:
            report.approximate(lname, "contour du satin personnalisé rendu en gaussienne")
        style_filter(layer, "chopgimp:satin", "Satin",
                     {"color": gegl_color(c or (0, 0, 0)),
                      "opacity": num(e, "Opct", 50.0) / 100.0,
                      "mode": layer_mode(BLEND_NICKS.get(str(e.get("Md  ", "Mltp")), "multiply")),
                      "angle": num(e, "lagl", 19.0),
                      "distance": num(e, "Dstn", 11.0) * scale,
                      "size": num(e, "blur", 14.0) * scale,
                      "invert": bool(e.get("Invr", True)),
                      "contour": contour},
                     visible=e.get("enab", True))
        made.append("satin")
    e = fx.get("patternFill")
    if isinstance(e, dict) and e.get("present", True):
        if not hasattr(psd, "chopgimp_patterns"):
            psd.chopgimp_patterns = psdparse.document_patterns(psd)
        pt = e.get("Ptrn") if isinstance(e.get("Ptrn"), dict) else {}
        pat = psd.chopgimp_patterns.get(str(pt.get("Idnt", "")))
        if pat is None:
            report.ignore(lname, "incrustation de motif (motif « %s » absent du fichier ou trop grand)"
                          % pt.get("Nm  ", "?"))
        else:
            ph = e.get("phase") if isinstance(e.get("phase"), dict) else {}
            style_filter(layer, "chopgimp:pattern-overlay", "Incrustation de motif",
                         {"fill-type": "pattern",
                          "pattern": pat_string(*pat),
                          "opacity": num(e, "Opct", 100.0) / 100.0,
                          "mode": layer_mode(BLEND_NICKS.get(str(e.get("Md  ", "Nrml")), "normal")),
                          "pattern-scale": num(e, "Scl ", 100.0) * scale,
                          "pattern-angle": -num(e, "Angl", 0.0),
                          "pattern-offset-x": num(ph, "Hrzn", 0.0),
                          "pattern-offset-y": num(ph, "Vrtc", 0.0),
                          "align-with-layer": bool(e.get("Algn", True))},
                         visible=e.get("enab", True))
            made.append("incrustation de motif")
    return made


def _all(fx, key, multi):
    """Tous les effets d'un type (les listes « …Multi » de Photoshop CC)."""
    if multi in fx and isinstance(fx[multi], list):
        return [e for e in fx[multi] if isinstance(e, dict) and e.get("present", True)]
    e = fx.get(key)
    return [e] if isinstance(e, dict) and e.get("present", True) else []


CLIP_GROUP_PREFIX = "⧉ "     # groupes d'écrêtage de photogimp_ps


def gradient_overlay_layer(image, mod, base, angle, reverse, c1, c2):
    """Incrustation de dégradé de chopgimp_fx sur « base » ; dans un groupe
    d'écrêtage existant, le calque y est ajouté (sans refaire le groupe).
    Les réglages sont gardés (parasite chopgimp-fx) : elle reste modifiable."""
    parent = base.get_parent()
    if parent is not None and parent.get_name().startswith(CLIP_GROUP_PREFIX):
        g = Gimp.Layer.new(image, "Incrustation de dégradé", base.get_width(), base.get_height(),
                           Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        image.insert_layer(g, parent, image.get_item_position(base))
        mod.gradient_overlay(image, base, angle, reverse, c1, c2, target=g)
        g.set_composite_mode(Gimp.LayerCompositeMode.CLIP_TO_BACKDROP)
    else:
        g = mod.gradient_overlay(image, base, angle, reverse, c1, c2)
    mod.parasite_set(g, mod.FX_PARASITE, {
        "proc": "chopgimp-fx-gradient-overlay",
        "args": {"angle": angle, "reverse": reverse, "color1": mod.rgba(c1), "color2": mod.rgba(c2)},
        "src-tattoo": base.get_tattoo()})
    return g


# ─── 3.31.0 (lot 4b) : blocs privés de l'export ChopGimp ────────────────
# cgFX : filtres exacts ; cgVX : objets vectoriels ; cgTX : calque de
# texte ; cgPX : calque fait par l'export (effet pixellisé, original)

def apply_cgfx(layer, data):
    """Les filtres du calque, tels qu'ils étaient (bas → haut)."""
    for f in list(layer.get_filters() or []):
        f.delete()
    n = 0
    for line in data.decode("utf-8", "replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        op, name, vis, mode, opac, props = parts[:6]
        try:
            f = Gimp.DrawableFilter.new(layer, urllib.parse.unquote(op), urllib.parse.unquote(name))
        except Exception:
            continue
        cfg = f.get_config()
        for kv in props.split(";"):
            if "=" not in kv:
                continue
            k, _, tv = kv.partition("=")
            t, _, v = tv.partition(":")
            v = urllib.parse.unquote(v)
            try:
                if t == "d":
                    val = float(v)
                elif t in ("i", "e"):
                    val = int(float(v))
                elif t == "b":
                    val = v == "1"
                elif t == "c":
                    r, g, b, a = (float(x) for x in v.split(","))
                    val = srgb(r, g, b, a)
                else:
                    val = v
                cfg.set_property(k, val)
            except Exception:
                pass
        try:
            f.set_blend_mode(Gimp.LayerMode(int(mode)))
            f.set_opacity(float(opac))
        except (TypeError, ValueError):
            pass
        f.update()
        layer.append_filter(f)
        if vis == "0":
            f.set_visible(False)
        n += 1
    return n


def parse_kv(data):
    out = {}
    for line in data.decode("utf-8", "replace").splitlines():
        k, _, v = line.partition("=")
        out[k] = v
    return out


UNITS = {"px": "pixel", "pt": "point", "mm": "mm", "in": "inch", "pc": "pica"}


def build_cgtx(image, L, data):
    """Calque de texte refait tel qu'il était dans ChopGimp."""
    kv = parse_kv(data)
    q = urllib.parse.unquote
    font = Gimp.Font.get_by_name(q(kv.get("font", ""))) if kv.get("font") else None
    unit = getattr(Gimp.Unit, UNITS.get(q(kv.get("unit", "px")), "pixel"))()
    text = q(kv.get("text", "")) or " "
    tl = Gimp.TextLayer.new(image, text, font or Gimp.context_get_font(),
                            float(kv.get("size", "12")), unit)
    image.insert_layer(tl, L.gimp.get_parent(), image.get_item_position(L.gimp))
    if kv.get("markup"):
        tl.set_markup(q(kv["markup"]))
    try:
        r, g, b, a = (float(x) for x in kv.get("color", "0,0,0,1").split(","))
        tl.set_color(srgb(r, g, b, a))
    except ValueError:
        pass
    tl.set_justification(Gimp.TextJustification(int(kv.get("justify", "0"))))
    tl.set_letter_spacing(float(kv.get("letter-spacing", "0")))
    tl.set_line_spacing(float(kv.get("line-spacing", "0")))
    tl.set_indent(float(kv.get("indent", "0")))
    tl.set_base_direction(Gimp.TextDirection(int(kv.get("direction", "0"))))
    tl.set_offsets(int(kv.get("x", "0")), int(kv.get("y", "0")))
    w, h = int(kv.get("w", "0")), int(kv.get("h", "0"))
    if w > 0 and h > 0 and (tl.get_width(), tl.get_height()) != (w, h):
        tl.resize(w, h)                     # cadre de paragraphe
    return tl


def build_cgvx(image, L, sh, xml):
    """Calque vectoriel refait avec ses objets (chopgimp-vobjects-set-xml)."""
    if sh is None or not sh.paths:
        return None                     # un calque vectoriel vide n'est pas sûr
    path = make_path(image, L.name, sh.paths if sh else [])
    vl = Gimp.VectorLayer.new(image, path)
    image.insert_layer(vl, L.gimp.get_parent(), image.get_item_position(L.gimp))
    res = pdb_run("chopgimp-vobjects-set-xml", layer=vl, xml=xml.decode("utf-8", "replace"))
    if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
        image.remove_layer(vl)
        return None
    return vl


# ─── calques de réglage → filtres modifiables ───────────────────────────

ADJ_PREFIX = "◐ "


def new_filter(drawable, op, name, props):
    f = Gimp.DrawableFilter.new(drawable, op, name)
    cfg = f.get_config()
    for k, v in props.items():
        try:
            cfg.set_property(k, v)
        except (TypeError, ValueError):
            pass
    f.update()
    drawable.append_filter(f)
    return f


def gimp_curve(points):
    c = Gimp.Curve.new()
    c.set_curve_type(Gimp.CurveType.SMOOTH)
    c.clear_points()
    for x, y in sorted(points):
        c.add_point(max(0.0, min(1.0, x / 255.0)), max(0.0, min(1.0, y / 255.0)))
    return c


CHANNELS = [Gimp.HistogramChannel.VALUE, Gimp.HistogramChannel.RED,
            Gimp.HistogramChannel.GREEN, Gimp.HistogramChannel.BLUE]


def adjustment_filters(target, adj, name):
    """Pose le réglage Photoshop comme filtre(s) non destructif(s) sur target.
    → (nombre de filtres, texte d'approximation ou None)."""
    k = adj["kind"]
    n, approx = 0, None
    if k == "levels":
        for ch, (ilo, ihi, olo, ohi, g) in zip(CHANNELS, adj["records"]):
            if (ilo, ihi, olo, ohi, round(g, 2)) == (0, 255, 0, 255, 1.0):
                continue
            new_filter(target, "gimp:levels", name, {
                "channel": ch, "low-input": ilo / 255.0, "high-input": ihi / 255.0,
                "gamma": max(0.1, min(10.0, g)), "low-output": olo / 255.0, "high-output": ohi / 255.0})
            n += 1
    elif k == "curves":
        for ch, pts in sorted(adj["curves"].items()):
            if len(pts) < 2 or all(a == b for a, b in pts):
                continue
            new_filter(target, "gimp:curves", name, {"channel": CHANNELS[ch], "curve": gimp_curve(pts)})
            n += 1
    elif k == "brightness":
        new_filter(target, "gimp:brightness-contrast", name, {
            "brightness": max(-1.0, min(1.0, adj["brightness"] / 150.0)),
            "contrast": max(-1.0, min(1.0, adj["contrast"] / 100.0))})
        n = 1
        approx = "luminosité/contraste : échelle de GIMP, rendu proche"
    elif k == "hue-saturation":
        new_filter(target, "gimp:hue-saturation", name, {
            "hue": adj["hue"] / 180.0, "saturation": adj["saturation"] / 100.0,
            "lightness": adj["lightness"] / 100.0})
        n = 1
    elif k == "colorize":
        new_filter(target, "gimp:colorize", name, {
            "hue": (adj["hue"] % 360) / 360.0, "saturation": adj["saturation"] / 100.0,
            "lightness": adj["lightness"] / 100.0})
        n = 1
    elif k == "color-balance":
        for rng, vals in ((Gimp.TransferMode.SHADOWS, adj["shadows"]),
                          (Gimp.TransferMode.MIDTONES, adj["midtones"]),
                          (Gimp.TransferMode.HIGHLIGHTS, adj["highlights"])):
            if any(vals):
                new_filter(target, "gimp:color-balance", name, {
                    "range": rng, "cyan-red": vals[0] / 100.0, "magenta-green": vals[1] / 100.0,
                    "yellow-blue": vals[2] / 100.0, "preserve-luminosity": adj["preserve"]})
                n += 1
    elif k == "invert":
        new_filter(target, "gegl:invert-gamma", name, {})
        n = 1
    elif k == "posterize":
        new_filter(target, "gimp:posterize", name, {"levels": max(2, adj["levels"])})
        n = 1
    elif k == "threshold":
        new_filter(target, "gimp:threshold", name, {"low": adj["level"] / 255.0, "high": 1.0})
        n = 1
    elif k == "exposure":
        new_filter(target, "gegl:exposure", name, {"exposure": adj["exposure"],
                                                   "black-level": adj["offset"]})
        n = 1
        if abs(adj["gamma"] - 1.0) > 1e-3:
            new_filter(target, "gimp:levels", name, {"gamma": 1.0 / max(0.1, adj["gamma"])})
            n = 2
    elif k == "black-white":
        tot = adj["red"] + adj["green"] + adj["blue"] or 1.0
        new_filter(target, "gegl:mono-mixer", name, {
            "red": adj["red"] / tot, "green": adj["green"] / tot, "blue": adj["blue"] / tot,
            "preserve-luminosity": False})
        n = 1
        approx = "noir et blanc : 3 couleurs sur 6 (jaune, cyan, magenta ignorés)"
        if adj["tint"]:
            approx += ", teinte ignorée"
    elif k == "channel-mixer":
        rows = adj["rows"]
        if adj["mono"]:
            r = rows[0]
            new_filter(target, "gegl:mono-mixer", name, {"red": r[0] / 100.0, "green": r[1] / 100.0,
                                                         "blue": r[2] / 100.0})
        else:
            props = {}
            for i, out in enumerate("rgb"):
                for j, inn in enumerate("rgb"):
                    props["%s%s-gain" % (out, inn)] = rows[i][j] / 100.0
            new_filter(target, "gegl:channel-mixer", name, props)
        n = 1
    elif k == "vibrance":
        new_filter(target, "gegl:saturation", name, {
            "scale": max(0.0, 1.0 + (adj["vibrance"] * 0.5 + adj["saturation"]) / 100.0)})
        n = 1
        approx = "vibrance rendue par une saturation"
    return n, approx


def build_adjustment(image, L, adj, report):
    """Un calque de réglage Photoshop agit sur ce qui est dessous :
    écrêté → filtre sur le calque de base ; sinon groupe « ◐ » qui contient
    les calques du dessous (comme Calque > Nouveau calque de réglage)."""
    name = L.name
    if adj is None or adj["kind"] == "unsupported":
        report.ignore(name, "réglage %s non repris" % (adj or {}).get("key", "?"))
        return None
    layer = L.gimp
    parent = layer.get_parent()
    sibs = list(parent.get_children() if parent else image.get_layers())
    idx = sibs.index(layer)
    below = sibs[idx + 1:]
    if L.clipping and below:
        target = below[0]
        created = None
    else:
        if not below:
            report.ignore(name, "réglage sans rien en dessous")
            return None
        created = Gimp.GroupLayer.new(image, ADJ_PREFIX + name)
        image.insert_layer(created, parent, image.get_item_position(below[0]))
        for l in below:
            image.reorder_item(l, created, len(created.get_children()))
        target = created
    n, approx = adjustment_filters(target, adj, name)
    if n == 0:
        report.ok(name, "réglage neutre (aucun effet)")
    else:
        for f in target.get_filters() or []:
            if f.get_name() == name:
                f.set_opacity(L.opacity / 255.0)
                f.set_visible(L.visible)
        report.ok(name, "réglage modifiable (%s)" % adj["kind"])
    if approx:
        report.approximate(name, approx)
    if layer.get_mask() is not None:
        report.approximate(name, "masque du réglage non repris (le réglage agit partout)")
    return created


# ─── calque de remplissage couleur → calque vectoriel ───────────────────

def build_fill(image, L, report):
    data = L.blocks.get("SoCo")
    if data is None:
        report.approximate(L.name, "remplissage %s : pixels gardés"
                           % ("dégradé" if "GdFl" in L.blocks else "motif"))
        return None
    try:
        desc = psdparse.descriptor_block(data, 0)
        rgb = psdparse._color(desc)
    except psdparse.PARSE_ERRORS:
        report.ignore(L.name, "couleur de remplissage illisible (pixels gardés)")
        return None
    if rgb is None:
        rgb = known_color(L, psdparse.color_name(desc), report)
    w, h = image.get_width(), image.get_height()
    path = Gimp.Path.new(image, L.name)
    path.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                [0, 0, 0, 0, 0, 0, w, 0, w, 0, w, 0, w, h, w, h, w, h, 0, h, 0, h, 0, h],
                                True)
    image.insert_path(path, None, -1)
    vl = Gimp.VectorLayer.new(image, path)
    vl.set_name(L.name)
    vl.set_enable_fill(True)
    vl.set_fill_color(gegl_color(rgb))
    vl.set_enable_stroke(False)
    image.insert_layer(vl, L.gimp.get_parent(), image.get_item_position(L.gimp))
    vl.refresh()
    report.ok(L.name, "calque de remplissage couleur modifiable")
    return vl


# ─── objets dynamiques → calques liés ───────────────────────────────────

def smart_file(folder, uid, name, data):
    """Fichier extrait de l'objet dynamique → (chemin, créé ?). Un fichier déjà
    là et différent a été modifié (« Modifier le contenu ») ou sert à un XCF :
    il est gardé, l'objet du PSD va à côté, sous un autre nom."""
    stem, ext = os.path.splitext(name)
    i = 1
    while True:
        path = os.path.join(folder, "%s_%s%s%s" % (uid, stem, "" if i == 1 else "-%d" % i, ext))
        try:
            with open(path, "xb") as f:
                f.write(data)
            return path, True
        except FileExistsError:
            pass
        try:
            with open(path, "rb") as f:
                if f.read() == data:
                    return path, False
        except OSError:
            pass
        i += 1


def build_smart(image, L, so, files, cache_dir, report):
    entry = files.get(so["uid"])
    if entry is None:
        report.ignore(L.name, "objet dynamique lié à un fichier externe (pixels gardés)")
        return None
    fname, data = entry
    safe = re.sub(r"[^\w.\- ]", "_", fname or "objet") or "objet"
    os.makedirs(cache_dir, exist_ok=True)
    path, created = smart_file(cache_dir, re.sub(r"\W", "", so["uid"])[:12], safe, data)
    try:
        ll = Gimp.LinkLayer.new(image, Gio.File.new_for_path(path))
        err = None
    except Exception as e:
        ll, err = None, e
    if ll is None:
        # pas de calque lié : le fichier extrait ne sert à rien
        if created:
            try:
                os.remove(path)
            except OSError:
                pass
        report.ignore(L.name, "objet dynamique illisible%s" % (" (%s)" % err if err else ""))
        return None
    ll.set_name(L.name)
    image.insert_layer(ll, L.gimp.get_parent(), image.get_item_position(L.gimp))
    c = so["corners"]
    if len(c) == 8:
        ll.transform_perspective(c[0], c[1], c[2], c[3], c[6], c[7], c[4], c[5])
    report.ok(L.name, "objet dynamique → calque lié (%s, extrait dans le cache)" % fname)
    return ll


# ─── assemblage ─────────────────────────────────────────────────────────

def copy_props(src, dst):
    dst.set_opacity(src.get_opacity())
    dst.set_mode(src.get_mode())
    dst.set_visible(src.get_visible())
    try:
        dst.set_lock_position(src.get_lock_position())
    except Exception:
        pass


def transfer_mask(image, layer, new):
    mask = layer.get_mask()
    if mask is not None and new.get_mask() is None:
        nm = new.create_mask(Gimp.AddMaskType.WHITE)
        new.add_mask(nm)
        image.select_item(Gimp.ChannelOps.REPLACE, mask)
        try:
            Gimp.Selection.invert(image)
            if not Gimp.Selection.is_empty(image):
                Gimp.context_push()
                try:
                    Gimp.context_set_foreground(gegl_color((0, 0, 0)))
                    nm.edit_fill(Gimp.FillType.FOREGROUND)
                finally:
                    Gimp.context_pop()
        finally:
            Gimp.Selection.none(image)


class Originals:
    """Groupe masqué où sont rangés les calques remplacés."""

    def __init__(self, image):
        self.image = image
        self.group = None

    def keep(self, layer, new):
        if self.group is None:
            self.group = Gimp.GroupLayer.new(self.image, ORIGINALS)
            self.image.insert_layer(self.group, None, 0)
            self.group.set_visible(False)
        # le masque de calque et l'écrêtage restent sur la version modifiable
        transfer_mask(self.image, layer, new)
        self.stash(layer)

    def stash(self, layer):
        if self.group is None:
            self.group = Gimp.GroupLayer.new(self.image, ORIGINALS)
            self.image.insert_layer(self.group, None, 0)
            self.group.set_visible(False)
        self.image.reorder_item(layer, self.group, 0)
        layer.set_visible(True)
        layer.set_name("⟲ " + layer.get_name())


def replace_exact(image, old, new):
    """Un calque refait exactement (blocs cg*) : l'ancien (pixels de
    l'import) est retiré, son masque et son écrêtage passent au nouveau."""
    try:
        new.set_composite_mode(old.get_composite_mode())
    except Exception:
        pass
    transfer_mask(image, old, new)
    image.remove_layer(old)


def unwrap_gimp_group(image, group):
    """Le groupe d'écrêtage ajouté par l'import de GIMP, vide de ses calques
    écrêtés (effets pixellisés retirés) : ses calques remontent."""
    if group is None or group.get_name() != "Group added by GIMP":
        return
    children = list(group.get_children())
    if len(children) > 1:
        return
    parent, pos = group.get_parent(), image.get_item_position(group)
    for c in reversed(children):
        image.reorder_item(c, parent, pos)
    image.remove_layer(group)


def group_effects(L, fx, psd, report):
    """Effets d'un groupe Photoshop → filtres du groupe."""
    group = L.gimp
    if not isinstance(group, Gimp.GroupLayer):
        report.ignore(L.name, "effets du groupe (groupe introuvable)")
        return
    if group.get_mode() == Gimp.LayerMode.PASS_THROUGH:
        # un groupe « Transfert » n'a pas de rendu à lui : ses filtres
        # seraient sans effet
        group.set_mode(Gimp.LayerMode.NORMAL)
        report.approximate(L.name, "groupe passé du mode Transfert au mode Normal pour ses effets")
    if "cgFX" in L.blocks:
        report.ok(L.name, "%d filtre(s) ChopGimp du groupe repris tels quels"
                  % apply_cgfx(group, L.blocks["cgFX"]))
        return
    if not fx.get("masterFXSwitch", True):
        return
    made = lfx2_filters(group, fx, psd, float(fx.get("Scl ", 100.0)) / 100.0, report, L.name)
    if made:
        report.ok(L.name, "effets du groupe : " + ", ".join(made))
    if _first(fx, "GrFl", "gradientFillMulti")[0]:
        report.ignore(L.name, "incrustation de dégradé du groupe")


def convert(image, path, run_mode, report):
    psd = psdparse.parse(path)
    psdparse.cmyk_to_rgb = cmyk_converter(psd)
    # identifiant Photoshop → calque GIMP ; l'import de GIMP donne parfois
    # le même identifiant au groupe d'écrêtage qu'il crée : le vrai calque
    # l'emporte sur le groupe
    by_id = {}
    for lay in walk_layers(image.get_layers()):
        t = lay.get_tattoo()
        if t not in by_id or (isinstance(by_id[t], Gimp.GroupLayer) and
                              not isinstance(lay, Gimp.GroupLayer)):
            by_id[t] = lay

    res = image.get_resolution()[2] if hasattr(image, "get_resolution") else 72.0
    todo, adjustments, groups = [], [], []
    for L in psd.layers:
        if L.section in (1, 2) and L.id in by_id:       # effets d'un groupe
            fx = L.effects()
            if fx or "cgFX" in L.blocks:
                L.gimp = by_id[L.id]
                groups.append((L, fx))
        if L.section in (1, 2, 3) or L.id not in by_id:
            continue
        L.gimp = by_id[L.id]
        try:                        # un calque malformé ne bloque pas les autres
            adj = L.adjustment()
            if adj is not None:
                adjustments.append((L, adj))
                continue
            t = L.text() if "TySh" in L.blocks else None
            sh = L.shape() if ("vmsk" in L.blocks or "vsms" in L.blocks) else None
            if sh and sh.is_shape and sh.disabled:
                report.approximate(L.name, "masque vectoriel désactivé : non repris")
                sh = None
            elif sh and sh.is_shape and not sh.paths and sh.full != sh.inverted:
                sh = None           # « Tout faire apparaître » : remplissage entier
            so = L.smart_object()
            fill = any(k in L.blocks for k in ("SoCo", "GdFl", "PtFl")) and not (sh and sh.is_shape)
            fx = L.effects()
            # 3.31.0 (lot 4b) : blocs privés de l'export ChopGimp
            cg = {k: L.blocks[k] for k in ("cgFX", "cgVX", "cgTX", "cgPX") if k in L.blocks}
        except Exception as e:
            report.ignore(L.name, "informations illisibles (%s)" % e)
            continue
        if t or sh or fx or so or fill or cg:
            todo.append((L, t, sh, fx, so, fill, cg))
    if not todo and not adjustments and not groups:
        return psd

    settings = settings_load()
    fonts = Fonts(settings.get("fonts", {}))

    # polices absentes : choix d'un remplacement avant de construire
    if run_mode == Gimp.RunMode.INTERACTIVE:
        missing = []
        for L, t, *_ in todo:
            for _, st in (t.runs if t else []):
                ps = st.get("font")
                if ps and ps not in missing and not fonts.lookup(ps)[1]:
                    missing.append(ps)
        if missing:
            chosen, remember = missing_fonts_dialog(missing)
            for ps, name in chosen.items():
                fonts.cache[ps] = (name, True)
                report.approximate(ps, "police remplacée par « %s »" % name)
            if remember and chosen:
                settings.setdefault("fonts", {}).update(chosen)
                settings_save(settings)

    keep = Originals(image)
    files = None
    # dossier propre au fichier : deux PSD de même nom ne se mélangent pas
    digest = hashlib.sha1(os.path.abspath(path).encode("utf-8", "surrogateescape")).hexdigest()[:8]
    cache_dir = os.path.join(Gimp.directory(), "psd-objets",
                             "%s_%s" % (re.sub(r"[^\w.\- ]", "_", os.path.basename(path)), digest))
    # calques faits par l'export ChopGimp : effets pixellisés (retirés, le
    # filtre revient sur son calque) et originaux des calques dont les
    # filtres ont été fusionnés (ils reprennent leur place)
    cg_by_id = {L.id: rest[-1] for L, *rest in todo}
    with_cgfx = {i for i, cg in cg_by_id.items() if "cgFX" in cg}
    effect_layers, originals = [], {}
    for L, *rest in todo:
        mark = rest[-1].get("cgPX", b"").decode("latin-1", "replace").split()
        if len(mark) == 2 and mark[1].isdigit() and int(mark[1]) in with_cgfx:
            if mark[0] == "effect":
                effect_layers.append(L)
            elif mark[0] == "original":
                originals[int(mark[1])] = L
    final = {}

    for L, t, sh, fx, so, fill, cg in todo:
        if L in effect_layers:
            continue
        new = None
        exact = False
        parent, pos = L.gimp.get_parent(), image.get_item_position(L.gimp)
        had_paths = {p.get_id() for p in image.get_paths()}
        try:
            if "cgTX" in cg:
                new = build_cgtx(image, L, cg["cgTX"])
                exact = True
            elif "cgVX" in cg:
                new = build_cgvx(image, L, sh, cg["cgVX"])
                exact = new is not None
                if exact:
                    report.ok(L.name, "objets vectoriels ChopGimp repris")
            if new is not None:
                pass
            elif t:
                new = build_text(image, L, t, fonts, report, res)
            elif so:
                if files is None:
                    files = psdparse.linked_files(psd)
                new = build_smart(image, L, so, files, cache_dir, report)
            elif sh and sh.is_shape:
                new = build_shape(image, L, sh, report)
            elif fill:
                new = build_fill(image, L, report)
            if sh and not sh.is_shape and not exact:
                apply_vector_mask(image, L, sh, report)
        except Exception as e:      # un calque raté ne bloque pas les autres
            report.ignore(L.name, "conversion impossible (%s)" % e)
            # calque commencé (inséré juste au-dessus) et chemin : retirés
            sibs = parent.get_children() if parent else image.get_layers()
            for lay in list(sibs)[pos:image.get_item_position(L.gimp)]:
                image.remove_layer(lay)
            for p in image.get_paths():
                if p.get_id() not in had_paths:
                    image.remove_path(p)
            new = None
            exact = False
        target = new or L.gimp
        if new is not None:
            copy_props(L.gimp, new)
            if exact:
                replace_exact(image, L.gimp, new)
            else:
                keep.keep(L.gimp, new)
            new.set_name(L.name)
        final[L.id] = target
        if L.id in originals:
            continue                # les filtres vont sur l'original (plus bas)
        try:
            if "cgFX" in cg:
                n = apply_cgfx(target, cg["cgFX"])
                report.ok(L.name, "%d filtre(s) ChopGimp repris tels quels" % n)
            if fx:
                apply_effects(image, L, target, fx, psd, report, cg_only="cgFX" in cg)
        except Exception as e:
            report.ignore(L.name, "effets (%s)" % e)

    for L in effect_layers:
        lay = by_id.get(L.id)
        if lay is not None:
            parent = lay.get_parent()
            image.remove_layer(lay)
            unwrap_gimp_group(image, parent)
    for base_id, O in originals.items():
        B = next((x for x, *_ in todo if x.id == base_id), None)
        base, orig = final.get(base_id), final.get(O.id)
        if B is None or base is None or orig is None:
            continue
        try:
            image.reorder_item(orig, base.get_parent(), image.get_item_position(base))
            copy_props(base, orig)
            orig.set_composite_mode(base.get_composite_mode())
            apply_cgfx(orig, cg_by_id[base_id]["cgFX"])
            fxb = B.effects()
            if fxb:
                apply_effects(image, B, orig, fxb, psd, report, cg_only=True)
            image.remove_layer(base)
            orig.set_name(B.name)       # après le retrait : sinon « Flou #1 »
            report.ok(B.name, "calque d'origine et ses filtres repris (pixels fusionnés retirés)")
        except Exception as e:
            report.ignore(B.name, "original (%s)" % e)

    for L, fx in groups:
        try:
            group_effects(L, fx, psd, report)
        except Exception as e:
            report.ignore(L.name, "effets du groupe (%s)" % e)

    # réglages en dernier, du bas vers le haut : chacun regroupe ce qui est
    # en dessous de lui (y compris les réglages déjà convertis)
    for L, adj in adjustments:
        try:
            build_adjustment(image, L, adj, report)
            keep.stash(L.gimp)
        except Exception as e:
            report.ignore(L.name, "réglage (%s)" % e)
    return psd


# ─── fenêtres ───────────────────────────────────────────────────────────

def missing_fonts_dialog(missing):
    GimpUi.init("chopgimp_psd")
    dialog = GimpUi.Dialog(title="Polices absentes", role="chopgimp-psd-fonts", modal=True)
    dialog.add_button("_Ignorer", Gtk.ResponseType.CANCEL)
    dialog.add_button("_Remplacer", Gtk.ResponseType.OK)
    box = dialog_box(dialog, spacing=12)
    box.pack_start(Gtk.Label(label="Ces polices du fichier ne sont pas installées.\n"
                                   "Choisissez une police de remplacement pour chacune :",
                             xalign=0), False, False, 0)
    grid = Gtk.Grid(column_spacing=12, row_spacing=6)
    box.pack_start(frame("Polices de remplacement", grid), True, True, 0)
    choosers = {}
    for i, ps in enumerate(missing):
        grid.attach(Gtk.Label(label=ps, xalign=0), 0, i, 1, 1)
        ch = GimpUi.FontChooser.new(None, None, Gimp.Font.get_by_name(DEFAULT_FONT))
        grid.attach(ch, 1, i, 1, 1)
        choosers[ps] = ch
    remember = Gtk.CheckButton(label="Mémoriser ces correspondances")
    remember.set_active(True)
    box.pack_start(remember, False, False, 0)
    dialog.show_all()
    chosen = {}
    if dialog.run() == Gtk.ResponseType.OK:
        for ps, ch in choosers.items():
            f = ch.get_resource()
            if f is not None:
                chosen[ps] = f.get_name()
    rem = remember.get_active()
    dialog.destroy()
    return chosen, rem


def report_dialog(report, settings):
    GimpUi.init("chopgimp_psd")
    dialog = GimpUi.Dialog(title="Import PSD — rapport", role="chopgimp-psd-report", modal=True)
    dialog.add_button("_Fermer", Gtk.ResponseType.CLOSE)
    box = dialog_box(dialog)
    view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD,
                        left_margin=6, right_margin=6, top_margin=6, bottom_margin=6)
    view.get_buffer().set_text(report.text())
    sw = Gtk.ScrolledWindow(min_content_height=260, min_content_width=480, shadow_type=Gtk.ShadowType.IN)
    sw.add(view)
    box.pack_start(sw, True, True, 0)
    quiet = Gtk.CheckButton(label="Ne plus afficher ce rapport (sauf polices absentes)")
    box.pack_start(quiet, False, False, 0)
    dialog.show_all()
    dialog.run()
    if quiet.get_active():
        settings["quiet"] = True
        settings_save(settings)
    dialog.destroy()


# ─── procédure de chargement ────────────────────────────────────────────

def load(procedure, run_mode, file, metadata, flags, config, data):
    res = pdb_run("file-psd-load", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "file": file})
    if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
        err = res.index(1) if res is not None and res.length() > 1 else None
        return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR,
                                           GLib.Error(str(err or "Import PSD impossible")))
    image = res.index(1)
    report = Report()
    path = file.get_path()
    if path and os.environ.get("CHOPGIMP_PSD_PLAIN") != "1":
        image.undo_disable()
        Gimp.context_push()
        try:
            convert(image, path, run_mode, report)
        except Exception as e:       # analyse impossible : on garde l'import GIMP
            report.ignore(os.path.basename(path), "analyse PSD impossible (%s)" % e)
        finally:
            Gimp.context_pop()
            image.undo_enable()
    # rapport : parasite de l'image (tests, scripts) + fenêtre
    text = report.text()
    if text:
        set_parasite_text(image, "chopgimp-psd-report", text, 0)
    if run_mode == Gimp.RunMode.INTERACTIVE and (report.approx or report.ignored or report.missing):
        settings = settings_load()
        if not settings.get("quiet") or report.missing:
            report_dialog(report, settings)
    return Gimp.ValueArray.new_from_values([
        GObject.Value(Gimp.PDBStatusType, Gimp.PDBStatusType.SUCCESS),
        GObject.Value(Gimp.Image, image),
    ]), flags


def thumbnail(procedure, file, size, config, data):
    """Vignette : celle de l'import de GIMP (image composite du PSD)."""
    res = pdb_run("file-psd-load-thumb", file=file, **{"thumb-size": size})
    if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
        return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR,
                                           GLib.Error("Vignette PSD impossible"))
    return res


class ChopGimpPSD(Gimp.PlugIn):
    def do_query_procedures(self):
        return [PROC_THUMB, PROC]

    def do_create_procedure(self, name):
        if name == PROC_THUMB:
            procedure = Gimp.ThumbnailProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, thumbnail, None)
            procedure.set_documentation("Vignette d'un PSD/PSB", "Délègue à file-psd-load-thumb.", name)
            procedure.set_attribution("ChopGimp", "ChopGimp", "2026")
            return procedure
        procedure = Gimp.LoadProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, load, None)
        procedure.set_menu_label("Photoshop (calques modifiables)")
        procedure.set_documentation("Ouvre un PSD/PSB en gardant textes, formes et effets modifiables",
                                    "Import de GIMP, puis reconstruction des textes, formes vectorielles, "
                                    "masques vectoriels et styles de calque d'après le fichier.", name)
        procedure.set_attribution("ChopGimp", "ChopGimp", "2026")
        procedure.set_mime_types("image/x-psd")
        procedure.set_extensions("psd,psb")
        procedure.set_magics("0,string,8BPS")
        procedure.set_priority(-1)
        procedure.set_thumbnail_loader(PROC_THUMB)
        return procedure


if __name__ == "__main__":
    Gimp.main(ChopGimpPSD.__gtype__, sys.argv)
