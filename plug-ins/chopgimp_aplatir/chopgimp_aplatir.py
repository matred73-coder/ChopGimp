#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — Fichier > Préparer des PDF… (4.5.8 ; « Aplatir des affiches PDF… » en 4.5.4)

Chaque PDF d'un dossier (sous-dossiers compris, même arborescence en sortie)
est réécrit par Ghostscript : calques visibles fusionnés, calques masqués
supprimés (-dPrinted=false), texte en tracés ou page en image ; taille
d'origine à l'échelle voulue ou harmonisée vers un format (A5…A0, B1,
affiches, sur mesure ; ajuster avec bandes ou remplir en rognant) ; marge,
fond perdu, traits de coupe ; couleurs gardées, en niveaux de gris ou en
CMJN (profil ICC au choix) ; sortie PDF et/ou PNG/JPG, PDF regroupé,
planche contact A4 ; préréglages. Les originaux ne sont jamais modifiés ;
la sortie (« prepares », sinon prepares-2, -3…) porte le marqueur
.aplatir-affiches et n'est jamais retraitée. Un rapport.txt y est écrit,
affiché à la fin.

Fond perdu : le contenu qui touche le bord du format est légèrement agrandi
(les côtés opposés restent en place) pour déborder de la largeur du fond
perdu, puis rogné au fond perdu ; les bandes et marges sont prolongées dans
leur couleur. C'est le procédé le plus sûr avec Ghostscript (une seule passe
vectorielle, rien à deviner sur le contenu) ; la perte au bord vaut au plus
la largeur du fond perdu. Les boîtes TrimBox / BleedBox ne sont pas écrites
(pdfmark refusé par Ghostscript 10.08 dans ce montage) : le format fini est
donné par les traits de coupe et dans rapport.txt.

Ghostscript : bibliothèque libgs du paquet par ctypes (pas de commande
« gs »), une instance par passe. Tailles des pages et polices non incluses :
Poppler (gi.repository.Poppler). La procédure chopgimp-pdf-flatten (4.5.4)
reste disponible hors menu, avec les mêmes paramètres.
"""
import ctypes
import ctypes.util
import json
import os
import shutil
import struct
import sys
import tempfile

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gimp, GimpUi, Gio, GLib, GObject, Gtk, Gdk

try:
    gi.require_version("Poppler", "0.18")
    from gi.repository import Poppler
except (ValueError, ImportError):
    Poppler = None

try:
    import cairo
except ImportError:
    cairo = None

from chopgimp_common import fail, dialog_box

PROC = "chopgimp-pdf-prepare"
PROC_ALIAS = "chopgimp-pdf-flatten"          # 4.5.4, gardé hors menu
LABEL = "Préparer des PDF…"
MARQUE = ".aplatir-affiches"
MAX_OUVERTS = 20          # « Ouvrir les résultats » : au plus 20 documents
INDISPONIBLE = ("Préparer des PDF : indisponible — la bibliothèque Ghostscript (libgs) "
                "ou Poppler est introuvable sur ce système.")
MM = 72 / 25.4
PRESETS_FILE = "chopgimp-pdf-preparer.json"

# formats en mm (portrait)
FORMATS = [("A5", "A5 — 148 × 210 mm", 148, 210), ("A4", "A4 — 210 × 297 mm", 210, 297),
           ("A3", "A3 — 297 × 420 mm", 297, 420), ("A2", "A2 — 420 × 594 mm", 420, 594),
           ("A1", "A1 — 594 × 841 mm", 594, 841), ("A0", "A0 — 841 × 1189 mm", 841, 1189),
           ("B1", "B1 — 707 × 1000 mm", 707, 1000), ("40x60", "Affiche 40 × 60 cm", 400, 600),
           ("60x80", "Affiche 60 × 80 cm", 600, 800), ("120x176", "Affiche 120 × 176 cm", 1200, 1760),
           ("custom", "Sur mesure (mm)", 0, 0)]

CHOIX = {
    "mode": [("traces", "Texte en tracés"), ("image", "Image")],
    "quality": [("impression", "Impression — photos intactes"),
                ("ecran", "Écran — photos réduites, fichiers plus légers")],
    "size-mode": [("origine", "Garder la taille d'origine"), ("format", "Harmoniser vers un format")],
    "paper-format": [(f[0], f[1]) for f in FORMATS],
    "fit": [("ajuster", "Ajuster — page entière, bandes"), ("remplir", "Remplir — page pleine, bords rognés")],
    "orientation": [("auto", "Automatique (comme l'original)"), ("portrait", "Portrait"),
                    ("paysage", "Paysage")],
    "position": [("centre", "Centre"), ("haut", "Haut"), ("bas", "Bas")],
    "colors": [("garder", "Garder"), ("gris", "Niveaux de gris"), ("cmjn", "CMJN (impression)")],
    "pages": [("toutes", "Toutes les pages"), ("premiere", "Première page seulement")],
    "image-format": [("aucun", "Aucune"), ("png", "PNG"), ("jpg", "JPG"), ("png-jpg", "PNG et JPG")],
}
# options : (nom, type, défaut, libellé, aide[, (min, max)]) — ordre des paramètres PDB
# (les dix premiers sont ceux de la 4.5.4, dans le même ordre)
OPTS = [
    ("folder", "file", None, "_Dossier", "Dossier des PDF"),
    ("recursive", "bool", True, "_Sous-dossiers", "Inclure les sous-dossiers"),
    ("mode", "choice", "traces", "_Aplatissement", "traces ou image"),
    ("dpi", "int", 300, "_Résolution", "Résolution du mode image (dpi)", (36, 2400)),
    ("quality", "choice", "impression", "_Qualité", "impression ou ecran"),
    ("scale", "double", 100.0, "É_chelle (%)", "Taille en % de l'original", (1.0, 1000.0)),
    ("margin", "double", 0.0, "_Marge (mm)", "Blanc ajouté autour (taille d'origine) ou "
     "réservé dans le format", (0.0, 500.0)),
    ("output-name", "str", "prepares", "Dossier de _sortie", "Sous-dossier créé (jamais écrasé : -2, -3…)"),
    ("suffix", "str", "", "Su_ffixe", "Ajouté au nom des fichiers (vide : aucun)"),
    ("open-results", "bool", False, "_Ouvrir les résultats", "Ouvrir les résultats dans ChopGimp"),
    ("size-mode", "choice", "origine", "_Taille", "origine ou format"),
    ("paper-format", "choice", "A4", "_Format", "Format cible"),
    ("custom-width", "double", 210.0, "_Largeur (mm)", "Format sur mesure", (10.0, 5000.0)),
    ("custom-height", "double", 297.0, "_Hauteur (mm)", "Format sur mesure", (10.0, 5000.0)),
    ("fit", "choice", "ajuster", "A_justement", "ajuster (bandes) ou remplir (rogné)"),
    ("orientation", "choice", "auto", "_Orientation", "auto, portrait ou paysage"),
    ("position", "choice", "centre", "_Position", "centre, haut ou bas"),
    ("band-color", "str", "#ffffff", "_Couleur des bandes", "#rrggbb"),
    ("bleed", "double", 0.0, "_Fond perdu (mm)", "Débord autour du format", (0.0, 10.0)),
    ("crop-marks", "bool", False, "_Traits de coupe", "Traits de coupe aux coins"),
    ("remove-hidden", "bool", True, "Supprimer les calques _masqués", "Calques masqués supprimés"),
    ("colors", "choice", "garder", "C_ouleurs", "garder, gris ou cmjn"),
    ("icc-profile", "str", "", "_Profil CMJN", "Fichier .icc (vide : profil CMJN de Ghostscript)"),
    ("pages", "choice", "toutes", "_Pages", "toutes ou premiere"),
    ("output-pdf", "bool", True, "Sortie _PDF", "Écrire les PDF"),
    ("image-format", "choice", "aucun", "_Images", "aucun, png, jpg ou png-jpg"),
    ("image-dpi", "int", 150, "Résolution des _images", "dpi", (36, 1200)),
    ("image-px", "int", 0, "Plus grand _côté (px)", "0 : selon la résolution", (0, 20000)),
    ("group", "bool", False, "_Regrouper", "Un seul PDF multipage"),
    ("contact-sheet", "bool", False, "Planche _contact", "Planche contact A4 de miniatures"),
    ("preset", "str", "", "Préréglage", "Nom d'un préréglage à appliquer (remplace les paramètres)"),
    ("save-preset", "str", "", "Enregistrer le préréglage", "Nom sous lequel enregistrer ces réglages"),
]
DEFAUTS = {o[0]: o[2] for o in OPTS}
HORS_PRESET = ("folder", "preset", "save-preset")

PRESETS = {
    "Affiches A3 imprimeur": {"size-mode": "format", "paper-format": "A3", "fit": "ajuster",
                              "orientation": "auto", "position": "centre", "band-color": "#ffffff",
                              "margin": 0.0, "bleed": 3.0, "crop-marks": True, "colors": "cmjn",
                              "icc-profile": "", "mode": "traces", "quality": "impression",
                              "output-pdf": True, "image-format": "aucun", "group": False,
                              "output-name": "imprimeur", "pages": "toutes"},
    "Web 1080 px": {"size-mode": "origine", "scale": 100.0, "margin": 0.0, "bleed": 0.0,
                    "crop-marks": False, "colors": "garder", "output-pdf": False,
                    "image-format": "jpg", "image-px": 1080, "quality": "ecran",
                    "group": False, "output-name": "web", "pages": "toutes"},
    "Archive A4 gris": {"size-mode": "format", "paper-format": "A4", "fit": "ajuster",
                        "orientation": "auto", "position": "centre", "band-color": "#ffffff",
                        "margin": 0.0, "bleed": 0.0, "crop-marks": False, "colors": "gris",
                        "mode": "traces", "quality": "impression", "output-pdf": True,
                        "image-format": "aucun", "output-name": "archive", "pages": "toutes"},
}


# ─── Ghostscript (libgs) ────────────────────────────────────────────────

def _app_libs(pattern):
    """macOS : bibliothèques copiées dans ChopGimp.app/Contents/lib (python3
    est dans Contents/MacOS ; dyld ne cherche pas seul dans l'app)."""
    if sys.platform != "darwin":
        return []
    import glob
    contents = os.path.dirname(os.path.dirname(os.path.realpath(sys.executable)))
    return sorted(glob.glob(os.path.join(contents, "lib", pattern)))


_GS = None


def libgs():
    """Bibliothèque Ghostscript du paquet, ou None."""
    global _GS
    if _GS is None:
        _GS = False
        for name in ("libgs.so.10", "libgs.so", "libgs-10.dll", "gsdll64.dll",
                     *_app_libs("libgs*.dylib"), ctypes.util.find_library("gs") or ""):
            if not name:
                continue
            try:
                _GS = ctypes.CDLL(name)
                break
            except OSError:
                continue
    return _GS or None


_OUT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_char), ctypes.c_int)
_IN = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_char), ctypes.c_int)


def gs_run(args):
    """Lance Ghostscript avec args (chaînes, sans argv[0]) dans une instance
    neuve. → (réussi, messages d'erreur)."""
    lib = libgs()
    err, out = [], []

    def w_err(_h, s, n):
        err.append(ctypes.string_at(s, n))
        return n

    def w_out(_h, s, n):
        out.append(ctypes.string_at(s, n))
        return n

    cb_in, cb_out, cb_err = _IN(lambda _h, _s, _n: 0), _OUT(w_out), _OUT(w_err)
    inst = ctypes.c_void_p()
    if lib.gsapi_new_instance(ctypes.byref(inst), None) < 0:
        return False, "Ghostscript : démarrage impossible\n"
    raw = [b"gs"] + [os.fsencode(a) if isinstance(a, str) else a for a in args]
    argv = (ctypes.c_char_p * len(raw))(*raw)
    code = -1
    try:
        lib.gsapi_set_stdio(inst, cb_in, cb_out, cb_err)
        lib.gsapi_set_arg_encoding(inst, 1)          # UTF-8
        code = lib.gsapi_init_with_args(inst, len(raw), argv)
        code2 = lib.gsapi_exit(inst)
        if code in (0, -101):                         # -101 : gs_error_Quit
            code = code2 if code2 not in (0, -101) else 0
    except Exception as e:                            # noqa: BLE001
        err.append(("%s\n" % e).encode())
    finally:
        lib.gsapi_delete_instance(inst)
    reussi = code == 0
    msg = b"".join(err + ([] if reussi else out)).decode("utf-8", "replace")
    if not reussi and not msg.strip():
        msg = "Ghostscript : erreur %d\n" % code
    return reussi, msg


def gs_path(p):
    return p.replace("%", "%%")                       # % = modèle de page pour gs


# ─── profils ICC CMJN ───────────────────────────────────────────────────

def icc_infos(path):
    """→ description du profil s'il est CMJN (« » si sans description), sinon None."""
    try:
        with open(path, "rb") as f:
            d = f.read(1 << 16)
        if len(d) < 132 or d[16:20] != b"CMYK" or d[36:40] != b"acsp":
            return None
        n = struct.unpack(">I", d[128:132])[0]
        for i in range(min(n, 200)):
            sig, off, _size = struct.unpack(">4sII", d[132 + 12 * i:144 + 12 * i])
            if sig != b"desc" or off + 28 > len(d):
                continue
            typ = d[off:off + 4]
            if typ == b"desc":
                ln = struct.unpack(">I", d[off + 8:off + 12])[0]
                return d[off + 12:off + 12 + ln].split(b"\0")[0].decode("latin-1").strip()
            if typ == b"mluc":
                ln, o2 = struct.unpack(">II", d[off + 20:off + 28])
                return d[off + o2:off + o2 + ln].decode("utf-16-be", "replace").strip("\0 ")
        return ""
    except (OSError, struct.error):
        return None


def icc_dossiers():
    home = os.path.expanduser("~")
    d = [("Système", "/run/host/usr/share/color/icc"), ("Système", "/usr/share/color/icc"),
         ("Système", "/run/host/usr/local/share/color/icc"), ("Système", "/usr/local/share/color/icc"),
         ("ChopGimp", "/app/share/color/icc"),
         ("Utilisateur", os.path.join(home, ".local", "share", "color", "icc")),
         ("Utilisateur", os.path.join(home, ".color", "icc"))]
    if os.name == "nt":
        d.append(("Système", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                          "System32", "spool", "drivers", "color")))
    return d


_PROFILS = None


def profils_cmjn():
    """→ [(chemin, libellé)] : profils de Ghostscript puis CMJN du système et
    de l'utilisateur (chemin vide : profil CMJN par défaut de Ghostscript)."""
    global _PROFILS
    if _PROFILS is not None:
        return _PROFILS
    res = [("", "Ghostscript — CMJN par défaut (default_cmyk.icc)"),
           ("ps_cmyk.icc", "Ghostscript — ps_cmyk.icc")]
    vus = set()
    for origine, base in icc_dossiers():
        if not os.path.isdir(base):
            continue
        for racine, dirs, files in os.walk(base):
            if racine.count(os.sep) - base.count(os.sep) >= 3:
                dirs[:] = []
            dirs.sort()
            for f in sorted(files):
                if not f.lower().endswith((".icc", ".icm")) or "gray_to_k" in f.lower():
                    continue
                p = os.path.join(racine, f)
                try:
                    cle = (os.path.getsize(p), f.lower())
                except OSError:
                    continue
                if cle in vus:
                    continue
                desc = icc_infos(p)
                if desc is None:
                    continue
                vus.add(cle)
                res.append((p, "%s — %s (%s)" % (origine, desc, f) if desc else "%s — %s" % (origine, f)))
    _PROFILS = res
    return res


def icc_libelle(path):
    for p, lab in profils_cmjn():
        if p == path:
            return lab
    return os.path.basename(path)


# ─── lecture du PDF (Poppler) ───────────────────────────────────────────

def poppler_doc(path):
    return Poppler.Document.new_from_file(Gio.File.new_for_path(path).get_uri(), None)


def pdf_infos(path):
    """→ ([(largeur, hauteur) en points de chaque page (CropBox, rotation
    comprise)], polices non incluses triées) ou None si le PDF est illisible."""
    if Poppler is None:
        return None
    try:
        doc = poppler_doc(path)
        tailles = [doc.get_page(i).get_size() for i in range(doc.get_n_pages())]
        tailles = [(w, h) for w, h in tailles if w > 0 and h > 0]
        if not tailles:
            return None
        manquantes = set()
        try:
            res = Poppler.FontInfo.new(doc).scan(doc.get_n_pages())
            it = res[1] if isinstance(res, tuple) else None
            while it is not None:
                if not it.is_embedded():
                    manquantes.add(it.get_name() or "[none]")
                if not it.next():
                    break
        except Exception:                             # noqa: BLE001
            pass
        return tailles, sorted(manquantes)
    except Exception:                                 # noqa: BLE001
        return None


# ─── mise en page (commune au traitement et à l'aperçu) ─────────────────

def format_mm(o):
    if o["paper-format"] == "custom":
        w, h = o["custom-width"], o["custom-height"]
    else:
        w, h = next((f[2], f[3]) for f in FORMATS if f[0] == o["paper-format"])
    return min(w, h), max(w, h)


def inter(a, b):
    return [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]


def disposition(w, h, o):
    """Page source w × h (points) → dict : page (largeur, hauteur) ; rectangles
    (x0, y0, x1, y1 en points, origine en bas à gauche de la page finale) :
    trim (format fini), bleed (fond perdu), content (page source placée),
    clip (partie visible) ; échelle s. Lève ValueError."""
    b, m = o["bleed"] * MM, float("%.3f" % (o["margin"] * MM))   # arrondis de la 4.5.4
    slug = b + 7 * MM if o["crop-marks"] else b
    remplir = False
    if o["size-mode"] == "format":
        fw, fh = [v * MM for v in format_mm(o)]
        paysage = (w > h) if o["orientation"] == "auto" else o["orientation"] == "paysage"
        if paysage:
            fw, fh = fh, fw
        if fw - 2 * m < 1 or fh - 2 * m < 1:
            raise ValueError("La marge est trop grande pour le format choisi.")
        remplir = o["fit"] == "remplir"
        A = [m, m, fw - m, fh - m]
        if remplir and b > 0 and m == 0:               # remplir jusqu'au fond perdu
            A = [-b, -b, fw + b, fh + b]
        s = (max if remplir else min)((A[2] - A[0]) / w, (A[3] - A[1]) / h)
        cw, ch = w * s, h * s
        cx = (A[0] + A[2] - cw) / 2
        cy = {"haut": A[3] - ch, "bas": A[1]}.get(o["position"], (A[1] + A[3] - ch) / 2)
        C = [cx, cy, cx + cw, cy + ch]
        clip = inter(C, A)
    else:
        s = float("%.6f" % (o["scale"] / 100))
        fw, fh = w * s + 2 * m, h * s + 2 * m
        C = [m, m, m + w * s, m + h * s]
        clip = C[:]
    if b > 0 and not remplir:
        # fond perdu : le contenu qui touche un bord du format est agrandi pour
        # déborder de b ; les côtés qui ne touchent pas restent en place
        e = 0.5                                       # ≈ 0,2 mm
        t = [C[0] <= e, C[1] <= e, C[2] >= fw - e, C[3] >= fh - e]
        if any(t):
            L = [C[2] - C[0], C[3] - C[1]]
            f = max((L[0] + b * (t[0] + t[2])) / L[0], (L[1] + b * (t[1] + t[3])) / L[1])
            N = [0.0] * 4
            for ax in (0, 1):
                lo, hi, nl = C[ax], C[ax + 2], L[ax] * f
                if t[ax] and not t[ax + 2]:
                    nlo = hi - nl
                elif t[ax + 2] and not t[ax]:
                    nlo = lo
                else:
                    nlo = (lo + hi - nl) / 2
                N[ax], N[ax + 2] = nlo, nlo + nl
            C, s = N, s * f
            clip = [-b if t[0] else C[0], -b if t[1] else C[1],
                    fw + b if t[2] else C[2], fh + b if t[3] else C[3]]
    bleed = [-b, -b, fw + b, fh + b]
    clip = inter(clip, bleed)

    def dec(r):
        return [r[0] + slug, r[1] + slug, r[2] + slug, r[3] + slug]
    return {"page": (fw + 2 * slug, fh + 2 * slug), "trim": dec([0, 0, fw, fh]),
            "bleed": dec(bleed), "content": dec(C), "clip": dec(clip), "s": s,
            "slug": slug, "b": b}


def traits_coupe(L):
    """Segments des traits de coupe [(x0, y0, x1, y1)] : 5 mm, à 2 mm du fond perdu."""
    T, b = L["trim"], L["b"]
    d0, d1 = b + 2 * MM, b + 7 * MM
    seg = []
    for x, sx in ((T[0], -1), (T[2], 1)):
        for y, sy in ((T[1], -1), (T[3], 1)):
            seg.append((x + sx * d0, y, x + sx * d1, y))
            seg.append((x, y + sy * d0, x, y + sy * d1))
    return seg


def couleur(hexa):
    try:
        h = hexa.strip().lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, AttributeError):
        return (1.0, 1.0, 1.0)


def rect(r):
    return "%.3f %.3f %.3f %.3f" % (r[0], r[1], r[2] - r[0], r[3] - r[1])


def postscript(L, o):
    """Procédure BeginPage de la disposition L."""
    p = ["pop"]
    rgb = couleur(o["band-color"])
    if rgb != (1.0, 1.0, 1.0):
        p.append("gsave %.4f %.4f %.4f setrgbcolor %s rectfill 1 setgray %s rectfill grestore"
                 % (rgb + (rect(L["bleed"]), rect(L["clip"]))))
    if o["crop-marks"]:
        p.append("gsave 0 setgray 0.3 setlinewidth newpath %s stroke grestore" % " ".join(
            "%.3f %.3f moveto %.3f %.3f lineto" % sg for sg in traits_coupe(L)))
    C, K = L["content"], L["clip"]
    if any(abs(C[i] - K[i]) > 0.01 for i in range(4)):
        p.append("%s rectclip" % rect(K))
    p.append("%.3f %.3f translate %.6f %.6f scale" % (C[0], C[1], L["s"], L["s"]))
    return "<</BeginPage {%s}>> setpagedevice" % " ".join(p)


# ─── traitement ─────────────────────────────────────────────────────────

def g(v):
    return "%g" % v


def mm(p):
    return "%.0f" % (p * 25.4 / 72)


def lister(src, recursif):
    """PDF du dossier (sous-dossiers compris si recursif), sauf les dossiers
    de sortie précédents (marqueur .aplatir-affiches)."""
    fichiers = []
    for racine, dirs, files in os.walk(src):
        if os.path.exists(os.path.join(racine, MARQUE)):
            dirs[:] = []
            continue
        for f in files:
            p = os.path.join(racine, f)
            if f.lower().endswith(".pdf") and os.path.isfile(p) and not os.path.islink(p):
                fichiers.append(p)
        if not recursif:
            dirs[:] = []
    return sorted(fichiers)


def dossier_sortie(src, nom):
    out, i = os.path.join(src, nom), 2
    while os.path.lexists(out):
        out, i = os.path.join(src, "%s-%d" % (nom, i)), i + 1
    return out


def libre(p):
    """Chemin p, ou p-2, p-3… s'il existe déjà (jamais écrasé)."""
    base, ext = os.path.splitext(p)
    i = 2
    while os.path.lexists(p):
        p, i = "%s-%d%s" % (base, i, ext), i + 1
    return p


def args_couleurs(o, pdfwrite):
    a = []
    if o["colors"] == "gris" and pdfwrite:
        a = ["-sColorConversionStrategy=Gray", "-dProcessColorModel=/DeviceGray"]
    elif o["colors"] == "cmjn":
        if pdfwrite:
            a = ["-sColorConversionStrategy=CMYK", "-dProcessColorModel=/DeviceCMYK"]
        icc = o["icc-profile"]
        if icc and os.name == "nt":
            icc = icc.replace("\\", "/")                # chemins Ghostscript sous Windows
        if icc:
            if os.path.isabs(icc):
                a.append("--permit-file-read=" + icc)
            a.append("-sOutputICCProfile=" + icc)
    return a


def groupes(tailles):
    """Pages consécutives de même taille → [[première, dernière, w, h]] (1-based)."""
    gr = []
    for i, (w, h) in enumerate(tailles, 1):
        if gr and abs(gr[-1][2] - w) < 0.05 and abs(gr[-1][3] - h) < 0.05:
            gr[-1][1] = i
        else:
            gr.append([i, i, w, h])
    return gr


def fusionner(pdfs, dest, o):
    args = ["-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-dAutoRotatePages=/None",
            "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.6",
            "-sOutputFile=" + gs_path(dest)] + args_couleurs(o, True) + ["-f"] + pdfs
    return gs_run(args)


def preparer_un(f, dest, o, tmp):
    """Un PDF source → dest. → None (illisible) ou (réussi, messages,
    (w, h) source, (W, H) final, polices remplacées, nb pages)."""
    infos = pdf_infos(f)
    if infos is None:
        return None
    tailles, manquantes = infos
    if o["pages"] == "premiere":
        tailles = tailles[:1]
    image = o["mode"] == "image"
    if image:
        dev = {"gris": "pdfimage8", "cmjn": "pdfimage32"}.get(o["colors"], "pdfimage24")
        dev = ["-sDEVICE=" + dev, "-r%d" % o["dpi"]]
    else:
        dev = ["-sDEVICE=pdfwrite", "-dNoOutputFonts", "-dCompatibilityLevel=1.6",
               "-dPDFSETTINGS=" + ("/ebook" if o["quality"] == "ecran" else "/prepress")]
    gr = groupes(tailles)
    morceaux, msgs, final = [], [], None
    for k, (p0, p1, w, h) in enumerate(gr):
        L = disposition(w, h, o)
        if final is None:
            final = L["page"]
        cible = dest if len(gr) == 1 else os.path.join(tmp, "morceau-%d.pdf" % k)
        # -dPrinted=false : état « affichage » des calques, les calques masqués disparaissent ;
        # -dPreserveMarkedContent=false : sans lui, pdfwrite (gs 10) recopie le contenu masqué
        # dans un calque OCG éteint au lieu de le supprimer
        args = ["-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-dAutoRotatePages=/None", "-dUseCropBox",
                "-dPrinted=false"]
        if o["remove-hidden"]:
            args.append("-dPreserveMarkedContent=false")
        if len(gr) > 1 or len(tailles) != len(infos[0]):
            args += ["-dFirstPage=%d" % p0, "-dLastPage=%d" % p1]
        args += dev + args_couleurs(o, not image) + [
            "-sOutputFile=" + gs_path(cible),
            "-dFIXEDMEDIA", "-dDEVICEWIDTHPOINTS=%.3f" % L["page"][0],
            "-dDEVICEHEIGHTPOINTS=%.3f" % L["page"][1],
            "-c", postscript(L, o), "-f", f]
        ok, msg = gs_run(args)
        # avertissement sans conséquence de pdfwrite quand BeginPage dessine (bandes, traits)
        msg = "".join(x for x in msg.splitlines(True) if "reserved for an Annotation" not in x)
        if msg.strip():
            msgs.append(msg)
        if not (ok and os.path.isfile(cible) and os.path.getsize(cible) > 0):
            return False, msgs, tailles[0], final, manquantes, len(tailles)
        morceaux.append(cible)
    if len(morceaux) > 1:
        ok, msg = fusionner(morceaux, dest, o)
        if msg.strip():
            msgs.append(msg)
        if not ok:
            return False, msgs, tailles[0], final, manquantes, len(tailles)
    return True, msgs, tailles[0], final, manquantes, len(tailles)


def images(pdf, base0, o, fmt):
    """PDF préparé → base.png (ou base-001.png… si plusieurs pages), jamais
    écrasé. → (réussi, message, [fichiers])."""
    doc = poppler_doc(pdf)
    n = doc.get_n_pages()

    def noms(b):
        return [b + "." + fmt] if n == 1 else ["%s-%03d.%s" % (b, i, fmt) for i in range(1, n + 1)]
    base, k = base0, 2
    while any(os.path.lexists(x) for x in noms(base)):
        base, k = "%s-%d" % (base0, k), k + 1
    if fmt == "png":
        dev = "pnggray" if o["colors"] == "gris" else "png16m"
    else:
        dev = {"gris": "jpeggray", "cmjn": "jpegcmyk"}.get(o["colors"], "jpeg")
    sortie = gs_path(base) + ("." + fmt if n == 1 else "-%03d." + fmt)
    args = ["-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=" + dev,
            "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4"]
    if o["image-px"] > 0:
        w, h = doc.get_page(0).get_size()
        z = o["image-px"] / max(w, h)
        args += ["-g%dx%d" % (max(1, round(w * z)), max(1, round(h * z))), "-dPDFFitPage"]
    else:
        args.append("-r%d" % o["image-dpi"])
    if fmt == "jpg":
        args.append("-dJPEGQ=%d" % (80 if o["quality"] == "ecran" else 92))
    if dev == "jpegcmyk":
        args += args_couleurs(o, False)
    ok, msg = gs_run(args + ["-sOutputFile=" + sortie, "-f", pdf])
    faits = [x for x in noms(base) if os.path.isfile(x)]
    return ok and len(faits) == n, msg, faits


def planche_contact(entrees, dest, titre):
    """Planche contact A4 (3 × 4 miniatures par page) : [(pdf, libellé)]."""
    W, H, M = 595.276, 841.89, 28.0
    cols, rows = 3, 4
    par_page = cols * rows
    surf = cairo.PDFSurface(dest, W, H)
    cr = cairo.Context(surf)
    cw, chh = (W - 2 * M) / cols, (H - 2 * M - 24) / rows
    npages = (len(entrees) + par_page - 1) // par_page
    for i, (pdf, lab) in enumerate(entrees):
        k = i % par_page
        if k == 0:
            if i:
                cr.show_page()
            cr.set_source_rgb(0, 0, 0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(11)
            cr.move_to(M, M + 10)
            cr.show_text("%s — %d / %d" % (titre, i // par_page + 1, npages))
        x0, y0 = M + (k % cols) * cw, M + 24 + (k // cols) * chh
        try:
            page = poppler_doc(pdf).get_page(0)
            pw, ph = page.get_size()
            sc = min((cw - 12) / pw, (chh - 26) / ph)
            tx, ty = x0 + (cw - pw * sc) / 2, y0 + 4 + (chh - 26 - ph * sc) / 2
            cr.save()
            cr.rectangle(tx, ty, pw * sc, ph * sc)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgb(0.6, 0.6, 0.6)
            cr.set_line_width(0.5)
            cr.stroke()
            cr.translate(tx, ty)
            cr.scale(sc, sc)
            cr.rectangle(0, 0, pw, ph)
            cr.clip()
            page.render_for_printing(cr)
            cr.restore()
        except Exception:                             # noqa: BLE001
            pass
        cr.set_source_rgb(0, 0, 0)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(7)
        while len(lab) > 8 and cr.text_extents(lab).width > cw - 8:
            lab = "…" + lab[2:]
        cr.move_to(x0 + (cw - cr.text_extents(lab).width) / 2, y0 + chh - 8)
        cr.show_text(lab)
    surf.finish()


def resume(o):
    """Ligne de rapport décrivant les réglages de la 4.5.8."""
    if o["size-mode"] == "format":
        fw, fh = format_mm(o)
        t = "format %s (%g × %g mm, %s, orientation %s, %s, bandes %s)" % (
            o["paper-format"] if o["paper-format"] != "custom" else "sur mesure", fw, fh,
            o["fit"], o["orientation"], o["position"], o["band-color"])
    else:
        t = "taille d'origine × %s %%" % g(o["scale"])
    t += " · fond perdu : %s mm" % g(o["bleed"])
    if o["crop-marks"]:
        t += " · traits de coupe"
    c = {"garder": "gardées", "gris": "niveaux de gris", "cmjn": "CMJN"}[o["colors"]]
    if o["colors"] == "cmjn":
        c += " (%s)" % (icc_libelle(o["icc-profile"]) if o["icc-profile"]
                        else "profil CMJN par défaut de Ghostscript")
    sorties = (["PDF" + (" regroupé" if o["group"] else "")] if o["output-pdf"] else [])
    if o["image-format"] != "aucun":
        sorties.append("%s %s" % (o["image-format"].upper().replace("-", "+"),
                                  "%d px" % o["image-px"] if o["image-px"] else "%d dpi" % o["image-dpi"]))
    if o["contact-sheet"]:
        sorties.append("planche contact")
    return "Préparation : %s · couleurs : %s · pages : %s · calques masqués : %s · sorties : %s\n" % (
        t, c, o["pages"], "supprimés" if o["remove-hidden"] else "gardés", ", ".join(sorties) or "aucune")


def preparer(o, progress=True, mot="préparé(s)"):
    """o : options (noms des paramètres PDB, folder = chemin). → (dossier de
    sortie, nb OK, nb échecs, [fichiers à ouvrir]) ou lève ValueError."""
    src = os.path.abspath(o["folder"])
    if not os.path.isdir(src):
        raise ValueError("Dossier introuvable : %s" % src)
    if o["scale"] <= 0:
        raise ValueError("L'échelle doit être positive.")
    if not o["output-pdf"] and o["image-format"] == "aucun" and not o["contact-sheet"]:
        raise ValueError("Aucune sortie choisie (PDF, images ou planche contact).")
    if o["colors"] == "cmjn" and os.path.isabs(o["icc-profile"]) and not os.path.isfile(o["icc-profile"]):
        raise ValueError("Profil ICC introuvable : %s" % o["icc-profile"])
    if o["contact-sheet"] and cairo is None:
        raise ValueError("Planche contact indisponible (pycairo absent).")
    if o["size-mode"] == "format":
        disposition(100, 100, o)                      # vérifie marge / format
    nom = (o["output-name"].strip().replace("/", "-").replace("\\", "-") or "prepares")
    suffixe = o["suffix"].replace("/", "-").replace("\\", "-")
    mode, qualite = o["mode"], o["quality"]
    fichiers = lister(src, o["recursive"])
    if not fichiers:
        raise ValueError("Aucun PDF dans %s" % src)

    out = dossier_sortie(src, nom)
    os.makedirs(out)
    open(os.path.join(out, MARQUE), "w").close()       # marque : jamais retraité
    tmp = tempfile.mkdtemp(prefix="chopgimp-pdf-")
    rapport = os.path.join(out, "rapport.txt")
    entete = "Aplatissement : %s%s · photos : %s · échelle : %s %% · marge : %s mm%s\n" % (
        mode, " (%d dpi)" % o["dpi"] if mode == "image" else "", qualite,
        g(o["scale"]), g(o["margin"]), " · suffixe : %s" % suffixe if suffixe else "")
    lignes = [entete, resume(o), "Source : %s\n" % src, "\n"]
    pdf_sortie = o["output-pdf"] and not o["group"]
    formats = {"png": ["png"], "jpg": ["jpg"], "png-jpg": ["png", "jpg"]}.get(o["image-format"], [])

    total = len(fichiers)
    erreurs, crees, faits, imgs = [], [], [], []
    nok = nko = npol = 0
    try:
        for n, f in enumerate(fichiers, 1):
            rel = os.path.relpath(f, src)
            base_rel = os.path.splitext(rel)[0] + suffixe
            if pdf_sortie:
                dest = os.path.join(out, base_rel + ".pdf")
            else:
                dest = os.path.join(tmp, "f%04d" % n, os.path.basename(base_rel) + ".pdf")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if progress:
                Gimp.progress_set_text("%d / %d : %s" % (n, total, rel))
                Gimp.progress_update((n - 1) / total)
            t1 = tempfile.mkdtemp(dir=tmp)
            r = preparer_un(f, dest, o, t1)
            shutil.rmtree(t1, ignore_errors=True)
            if r is None:
                lignes.append("ÉCHEC  %s  (PDF illisible)\n" % rel)
                nko += 1
                continue
            reussi, msgs, (w, h), final, manquantes, npages = r
            erreurs += [m if m.endswith("\n") else m + "\n" for m in msgs]
            if not reussi:
                if os.path.exists(dest):
                    os.remove(dest)
                lignes.append("ÉCHEC  %s  (détail dans rapport.txt.err)\n" % rel)
                nko += 1
                continue
            ligne = "OK     %s  (%s × %s mm → %s × %s mm)" % (rel, mm(w), mm(h), mm(final[0]), mm(final[1]))
            if npages > 1:
                ligne += "  %d pages" % npages
            if formats:
                os.makedirs(os.path.dirname(os.path.join(out, base_rel)), exist_ok=True)
            for fmt in formats:
                okim, msg, fx = images(dest, os.path.join(out, base_rel), o, fmt)
                if msg.strip():
                    erreurs.append(msg if msg.endswith("\n") else msg + "\n")
                imgs += fx
                ligne += ("  %s ×%d" % (fmt.upper(), len(fx))) if okim else "  ⚠ %s en échec" % fmt.upper()
            if manquantes:
                ligne += "  ⚠ polices non incluses, remplacées : %s " % " ".join(manquantes)
                npol += 1
            nok += 1
            faits.append((dest, rel))
            if pdf_sortie:
                crees.append(dest)
            lignes.append(ligne + "\n")
        if progress:
            Gimp.progress_update(1.0)
        if o["output-pdf"] and o["group"] and faits:
            dest = libre(os.path.join(out, nom + ".pdf"))
            ok, msg = fusionner([d for d, _r in faits], dest, o)
            if msg.strip():
                erreurs.append(msg if msg.endswith("\n") else msg + "\n")
            if ok and os.path.isfile(dest):
                lignes.append("\nPDF regroupé : %s (%d pages)\n"
                              % (os.path.basename(dest), poppler_doc(dest).get_n_pages()))
                crees.append(dest)
            else:
                lignes.append("\nÉCHEC  PDF regroupé (détail dans rapport.txt.err)\n")
        if o["contact-sheet"] and faits:
            dest = libre(os.path.join(out, "planche-contact.pdf"))
            try:
                planche_contact(faits, dest, "Planche contact — %s" % os.path.basename(src))
                lignes.append("Planche contact : %s (%d miniatures)\n" % (os.path.basename(dest), len(faits)))
            except Exception as e:                    # noqa: BLE001
                lignes.append("ÉCHEC  planche contact (%s)\n" % e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not crees:
        crees = imgs

    if erreurs:
        with open(rapport + ".err", "w", encoding="utf-8") as fe:
            fe.write("".join(erreurs))
    lignes.append("\nTerminé : %d %s, %d échec(s), %d avec polices remplacées.\n"
                  "Résultats : %s\n" % (nok, mot, nko, npol, out))
    with open(rapport, "w", encoding="utf-8") as fr:
        fr.write("".join(lignes))
    return out, nok, nko, crees


# ─── préréglages ────────────────────────────────────────────────────────

def presets_path():
    return os.path.join(Gimp.directory(), PRESETS_FILE)


def presets_user():
    try:
        with open(presets_path(), encoding="utf-8") as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def presets_tous():
    d = dict(PRESETS)
    d.update(presets_user())
    return d


def _ecrire_presets(d):
    os.makedirs(os.path.dirname(presets_path()), exist_ok=True)
    tmp = presets_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, presets_path())


def preset_save(nom, o):
    d = presets_user()
    d[nom] = {k: v for k, v in o.items() if k in DEFAUTS and k not in HORS_PRESET}
    _ecrire_presets(d)


def preset_delete(nom):
    d = presets_user()
    if nom in d:
        del d[nom]
        _ecrire_presets(d)


def appliquer(o, valeurs):
    for k, v in valeurs.items():
        if k in DEFAUTS and k not in HORS_PRESET:
            try:
                o[k] = type(DEFAUTS[k])(v)
            except (TypeError, ValueError):
                pass
    return o


# ─── fenêtre ────────────────────────────────────────────────────────────

class Apercu:
    """Miniature de la 1re page du 1er PDF, mise dans le format cible."""

    def __init__(self):
        self.path, self.surf, self.size = None, None, None
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(260, 340)
        self.info = Gtk.Label(xalign=0.5, sensitive=False, wrap=True, max_width_chars=34)
        self.options = None
        self.area.connect("draw", self.dessiner)

    def charger(self, dossier, recursif):
        p = None
        if dossier and os.path.isdir(dossier):
            f = lister(dossier, recursif)
            p = f[0] if f else None
        if p == self.path:
            return
        self.path, self.surf, self.size = p, None, None
        if p and Poppler is not None and cairo is not None:
            try:
                page = poppler_doc(p).get_page(0)
                w, h = page.get_size()
                k = 400 / max(w, h)
                s = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, int(w * k)), max(1, int(h * k)))
                cr = cairo.Context(s)
                cr.set_source_rgb(1, 1, 1)
                cr.paint()
                cr.scale(k, k)
                page.render(cr)
                self.surf, self.size = s, (w, h)
            except Exception:                         # noqa: BLE001
                self.surf = None
        self.area.queue_draw()

    def dessiner(self, _w, cr):
        aw, ah = self.area.get_allocated_width(), self.area.get_allocated_height()
        cr.set_source_rgb(0.32, 0.32, 0.32)
        cr.paint()
        if self.surf is None or self.options is None:
            self.info.set_text("Aucun PDF à prévisualiser")
            return False
        o = self.options()
        w, h = self.size
        try:
            L = disposition(w, h, o)
        except ValueError as e:
            self.info.set_text(str(e))
            return False
        PW, PH = L["page"]
        k = min((aw - 16) / PW, (ah - 16) / PH)
        cr.translate((aw - PW * k) / 2, (ah + PH * k) / 2)
        cr.scale(k, -k)                               # repère PDF (y vers le haut)
        cr.rectangle(0, 0, PW, PH)
        cr.set_source_rgb(1, 1, 1)
        cr.fill()
        B, K, C = L["bleed"], L["clip"], L["content"]
        cr.rectangle(B[0], B[1], B[2] - B[0], B[3] - B[1])
        cr.set_source_rgb(*couleur(o["band-color"]))
        cr.fill()
        cr.save()
        cr.rectangle(K[0], K[1], K[2] - K[0], K[3] - K[1])
        cr.clip()
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        cr.translate(C[0], C[3])
        sc = (C[2] - C[0]) / self.surf.get_width()
        cr.scale(sc, -sc)
        cr.set_source_surface(self.surf, 0, 0)
        cr.paint()
        cr.restore()
        if o["colors"] == "gris":
            cr.save()
            cr.rectangle(0, 0, PW, PH)
            cr.set_source_rgb(0.5, 0.5, 0.5)
            cr.set_operator(cairo.OPERATOR_HSL_SATURATION)
            cr.fill()
            cr.restore()
        T = L["trim"]
        cr.set_line_width(1 / k)
        if L["b"] > 0:
            cr.set_source_rgba(0.85, 0.1, 0.1, 0.9)
            cr.set_dash([4 / k, 3 / k])
            cr.rectangle(T[0], T[1], T[2] - T[0], T[3] - T[1])
            cr.stroke()
            cr.set_dash([])
        if o["crop-marks"]:
            cr.set_source_rgb(0, 0, 0)
            for x0, y0, x1, y1 in traits_coupe(L):
                cr.move_to(x0, y0)
                cr.line_to(x1, y1)
            cr.stroke()
        txt = "Final : %s × %s mm" % (mm(PW), mm(PH))
        if L["slug"] > 0:
            txt += " (format fini %s × %s mm)" % (mm(T[2] - T[0]), mm(T[3] - T[1]))
        self.info.set_text(txt + "\n" + os.path.basename(self.path))
        return False


def demander(parent, titre, texte, defaut=""):
    d = Gtk.Dialog(title=titre, transient_for=parent, modal=True)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Enregistrer", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    e = Gtk.Entry(text=defaut, activates_default=True)
    box = d.get_content_area()
    box.set_spacing(8)
    box.set_border_width(10)
    box.pack_start(Gtk.Label(label=texte, xalign=0), False, False, 0)
    box.pack_start(e, False, False, 0)
    d.show_all()
    r = e.get_text().strip() if d.run() == Gtk.ResponseType.OK else None
    d.destroy()
    return r or None


def avertir(parent, texte):
    m = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.WARNING,
                          buttons=Gtk.ButtonsType.OK, text=texte)
    m.run()
    m.destroy()


def fenetre(config):
    """Fenêtre à onglets + aperçu, préremplie par config. → dict d'options ou None."""
    GimpUi.init("chopgimp_aplatir")
    dlg = GimpUi.Dialog(title="Préparer des PDF", role=PROC, modal=True)
    dlg.set_default_size(880, -1)
    dlg.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    okb = dlg.add_button("_Préparer", Gtk.ResponseType.OK)
    okb.get_style_context().add_class("suggested-action")
    dlg.set_default_response(Gtk.ResponseType.OK)
    get = config.get_property
    W = {}                                            # nom → (lire, écrire)
    maj = []                                          # rappels « une valeur a changé »

    def changed(*_):
        for f in maj:
            f()

    def combo(nom, items=None):
        c = Gtk.ComboBoxText()
        for i, t in items or CHOIX[nom]:
            c.append(i, t)
        W[nom] = (c.get_active_id, lambda v: c.set_active_id(str(v)))
        c.connect("changed", changed)
        return c

    def spin(nom, lo, hi, pas, chiffres=0):
        s = Gtk.SpinButton.new_with_range(lo, hi, pas)
        s.set_digits(chiffres)
        W[nom] = (s.get_value if isinstance(DEFAUTS[nom], float) else s.get_value_as_int, s.set_value)
        s.connect("value-changed", changed)
        return s

    def case(nom, texte):
        b = Gtk.CheckButton(label=texte)
        W[nom] = (b.get_active, lambda v: b.set_active(bool(v)))
        b.connect("toggled", changed)
        return b

    def grille():
        gr = Gtk.Grid(column_spacing=12, row_spacing=8, border_width=10)
        gr.r = 0
        return gr

    def ligne(gr, nom, widget, aide=None):
        if nom is None:
            gr.attach(widget, 0, gr.r, 2, 1)
        else:
            gr.attach(Gtk.Label(label=nom, xalign=0), 0, gr.r, 1, 1)
            widget.set_hexpand(True)
            gr.attach(widget, 1, gr.r, 1, 1)
        if aide:
            widget.set_tooltip_text(aide)
        gr.r += 1
        return widget

    def note(gr, texte):
        ligne(gr, None, Gtk.Label(label=texte, xalign=0, sensitive=False, wrap=True, max_width_chars=60))

    # ── haut : préréglages et dossier
    haut = grille()
    dialog_box(dlg).pack_start(haut, False, False, 0)
    pre = Gtk.ComboBoxText()
    pre_box = Gtk.Box(spacing=6)
    pre_box.pack_start(pre, True, True, 0)
    b_save = Gtk.Button(label="Enregistrer…")
    b_del = Gtk.Button(label="Supprimer")
    pre_box.pack_start(b_save, False, False, 0)
    pre_box.pack_start(b_del, False, False, 0)
    ligne(haut, "Préréglage", pre_box, "Rappelle un jeu de réglages ; les vôtres sont enregistrés "
          "dans le dossier de configuration de ChopGimp (%s)" % PRESETS_FILE)
    dossier = Gtk.FileChooserButton(title="Dossier des PDF", action=Gtk.FileChooserAction.SELECT_FOLDER)
    f0 = get("folder")
    if f0 is not None and f0.get_path() and os.path.isdir(f0.get_path()):
        dossier.set_filename(f0.get_path())
    ligne(haut, "Dossier des PDF", dossier)
    rec = ligne(haut, None, case("recursive", "Inclure les sous-dossiers (même arborescence en sortie)"))

    corps = Gtk.Box(spacing=10, border_width=6)
    dialog_box(dlg).pack_start(corps, True, True, 0)
    nb = Gtk.Notebook()
    corps.pack_start(nb, True, True, 0)
    ap = Apercu()
    cadre = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    cadre.pack_start(Gtk.Label(label="Aperçu (1re page)", xalign=0), False, False, 0)
    cadre.pack_start(ap.area, True, True, 0)
    cadre.pack_start(ap.info, False, False, 0)
    corps.pack_start(cadre, False, False, 0)

    # ── 1. Taille
    t1 = grille()
    nb.append_page(t1, Gtk.Label(label="Taille"))
    r_orig = Gtk.RadioButton.new_with_label(None, "Garder la taille d'origine")
    r_fmt = Gtk.RadioButton.new_with_label_from_widget(r_orig, "Harmoniser vers un format")
    W["size-mode"] = (lambda: "format" if r_fmt.get_active() else "origine",
                      lambda v: (r_fmt if v == "format" else r_orig).set_active(True))
    r_fmt.connect("toggled", changed)
    ligne(t1, None, r_orig)
    echelle = ligne(t1, "Échelle (%)", spin("scale", 1, 1000, 5, 1), "100 % = taille d'origine")
    ligne(t1, None, r_fmt)
    fmt = ligne(t1, "Format", combo("paper-format"))
    cw = ligne(t1, "Largeur sur mesure (mm)", spin("custom-width", 10, 5000, 1, 1))
    chh = ligne(t1, "Hauteur sur mesure (mm)", spin("custom-height", 10, 5000, 1, 1))
    fit = ligne(t1, "Ajustement", combo("fit"))
    ori = ligne(t1, "Orientation", combo("orientation"))
    pos = ligne(t1, "Position", combo("position"), "Partie gardée (remplir) ou place de la page (ajuster)")
    bandes = Gtk.ComboBoxText()
    for i, t in (("#ffffff", "Blanc"), ("#000000", "Noir"), ("autre", "Au choix")):
        bandes.append(i, t)
    cbtn = Gtk.ColorButton()
    bbox = Gtk.Box(spacing=6)
    bbox.pack_start(bandes, True, True, 0)
    bbox.pack_start(cbtn, False, False, 0)

    def bande_get():
        i = bandes.get_active_id()
        if i != "autre":
            return i
        c = cbtn.get_rgba()
        return "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in (c.red, c.green, c.blue))

    def bande_set(v):
        v = (v or "#ffffff").lower()
        if not bandes.set_active_id(v):
            bandes.set_active_id("autre")
        r, g_, b = couleur(v)
        cbtn.set_rgba(Gdk.RGBA(red=r, green=g_, blue=b, alpha=1))
    W["band-color"] = (bande_get, bande_set)
    bandes.connect("changed", changed)
    cbtn.connect("color-set", changed)
    ligne(t1, "Couleur des bandes", bbox)

    # ── 2. Marges et impression
    t2 = grille()
    nb.append_page(t2, Gtk.Label(label="Marges et impression"))
    ligne(t2, "Marge (mm)", spin("margin", 0, 500, 1, 1),
          "Taille d'origine : ajoutée autour ; format : réservée à l'intérieur du format")
    ligne(t2, "Fond perdu (mm)", spin("bleed", 0, 10, 0.5, 1), "Débord ajouté autour du format fini")
    note(t2, "Fond perdu : le contenu qui touche le bord est légèrement agrandi pour déborder, "
             "les bandes et marges sont prolongées (perte au bord : au plus la largeur du fond perdu).")
    ligne(t2, None, case("crop-marks", "Traits de coupe aux coins"))

    # ── 3. Contenu
    t3 = grille()
    nb.append_page(t3, Gtk.Label(label="Contenu"))
    traces = Gtk.RadioButton.new_with_label(None, "Texte en tracés — net à toute taille (recommandé)")
    image = Gtk.RadioButton.new_with_label_from_widget(traces, "Image — chaque page devient une image")
    W["mode"] = (lambda: "image" if image.get_active() else "traces",
                 lambda v: (image if v == "image" else traces).set_active(True))
    image.connect("toggled", changed)
    ligne(t3, None, traces)
    ligne(t3, None, image)
    dpi = Gtk.ComboBoxText()
    for v, t in (("300", "300 dpi — impression"), ("150", "150 dpi — écran, léger"),
                 ("600", "600 dpi — grand format")):
        dpi.append(v, t)

    def dpi_set(v):
        if not dpi.set_active_id(str(v)):
            dpi.append(str(v), "%d dpi" % v)
            dpi.set_active_id(str(v))
    W["dpi"] = (lambda: int(dpi.get_active_id() or 300), dpi_set)
    ligne(t3, "Résolution de l'image", dpi)
    ligne(t3, "Qualité des photos", combo("quality"))
    ligne(t3, None, case("remove-hidden", "Supprimer les calques masqués (les visibles sont fusionnés)"))
    col = ligne(t3, "Couleurs", combo("colors"))
    icc = Gtk.ComboBoxText()
    for p, lab in profils_cmjn():
        icc.append(p, lab)
    icc_btn = Gtk.Button(label="Autre fichier .icc…")
    ibox = Gtk.Box(spacing=6)
    ibox.pack_start(icc, True, True, 0)
    ibox.pack_start(icc_btn, False, False, 0)

    def icc_set(v):
        v = v or ""
        if not icc.set_active_id(v):
            icc.append(v, "Fichier — %s" % os.path.basename(v))
            icc.set_active_id(v)
    W["icc-profile"] = (lambda: icc.get_active_id() or "", icc_set)

    def icc_autre(_b):
        fc = Gtk.FileChooserDialog(title="Profil ICC CMJN", transient_for=dlg,
                                   action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("_Annuler", Gtk.ResponseType.CANCEL, "_Ouvrir", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Profils ICC (*.icc, *.icm)")
        for pat in ("*.icc", "*.icm", "*.ICC", "*.ICM"):
            flt.add_pattern(pat)
        fc.add_filter(flt)
        if fc.run() == Gtk.ResponseType.OK:
            p = fc.get_filename()
            if icc_infos(p) is None:
                avertir(dlg, "Ce fichier n'est pas un profil ICC CMJN.")
            else:
                icc_set(p)
        fc.destroy()
    icc_btn.connect("clicked", icc_autre)
    ligne(t3, "Profil CMJN", ibox, "Profils de Ghostscript, du système et de "
          "~/.local/share/color/icc ; « Autre fichier .icc… » pour le profil de l'imprimeur")
    ligne(t3, "Pages", combo("pages"))

    # ── 4. Sortie
    t4 = grille()
    nb.append_page(t4, Gtk.Label(label="Sortie"))
    nom = Gtk.Entry()
    W["output-name"] = (nom.get_text, lambda v: nom.set_text(v or "prepares"))
    ligne(t4, "Dossier de sortie", nom, "Créé dans le dossier des PDF ; jamais écrasé (prepares-2…)")
    suff_case = Gtk.CheckButton(label="Ajouter un suffixe au nom des fichiers")
    suff = Gtk.Entry()

    def suff_set(v):
        suff_case.set_active(bool(v))
        if v:
            suff.set_text(v)
        elif not suff.get_text():
            suff.set_text("-preparee")
    W["suffix"] = (lambda: suff.get_text() if suff_case.get_active() else "", suff_set)
    t4.attach(suff_case, 0, t4.r, 1, 1)
    suff.set_hexpand(True)
    t4.attach(suff, 1, t4.r, 1, 1)
    t4.r += 1
    exemple = Gtk.Label(xalign=0, sensitive=False)
    ligne(t4, None, exemple)
    pdf_case = ligne(t4, None, case("output-pdf", "Écrire les PDF"))
    grp = ligne(t4, None, case("group", "Regrouper en un seul PDF multipage (au lieu d'un PDF par fichier)"))
    ligne(t4, "Images", combo("image-format"))
    idpi = ligne(t4, "Résolution des images (dpi)", spin("image-dpi", 36, 1200, 10))
    ipx = ligne(t4, "Plus grand côté (px)", spin("image-px", 0, 20000, 10),
                "0 : selon la résolution ; sinon taille exacte du plus grand côté")
    ligne(t4, None, case("contact-sheet", "Planche contact A4 de miniatures"))
    ligne(t4, None, case("open-results", "Ouvrir les résultats dans ChopGimp"))
    note(t4, "Les originaux ne sont jamais modifiés ; un rapport.txt est écrit dans la sortie.")

    def lire():
        o = {k: f() for k, (f, _s) in W.items()}
        o["folder"] = dossier.get_filename() or ""
        o["preset"] = o["save-preset"] = ""
        return o
    ap.options = lire

    def sensibilites():
        fm = r_fmt.get_active()
        echelle.set_sensitive(not fm)
        for w_ in (fmt, fit, ori, pos, bbox):
            w_.set_sensitive(fm)
        sur = fm and fmt.get_active_id() == "custom"
        cw.set_sensitive(sur)
        chh.set_sensitive(sur)
        cbtn.set_sensitive(bandes.get_active_id() == "autre")
        dpi.set_sensitive(image.get_active())
        ibox.set_sensitive(col.get_active_id() == "cmjn")
        suff.set_sensitive(suff_case.get_active())
        grp.set_sensitive(pdf_case.get_active())
        imgs_on = W["image-format"][0]() != "aucun"
        idpi.set_sensitive(imgs_on and ipx.get_value_as_int() == 0)
        ipx.set_sensitive(imgs_on)
        exemple.set_text("Exemple : affiche.pdf → affiche%s.pdf" % W["suffix"][0]().replace("/", "-"))
        ap.area.queue_draw()
    maj.append(sensibilites)
    suff.connect("changed", changed)
    suff_case.connect("toggled", changed)

    def recharger(*_):
        ap.charger(dossier.get_filename(), rec.get_active())
    dossier.connect("selection-changed", recharger)
    rec.connect("toggled", recharger)

    def remplir(o):
        for k, (_f, s) in W.items():
            if k in o and o[k] is not None:
                s(o[k])
        changed()

    # préréglages
    def pre_liste(actif=None):
        pre.remove_all()
        pre.append("", "— Réglages actuels —")
        perso = presets_user()
        for k in sorted(presets_tous()):
            pre.append(k, k + ((" (modifié)" if k in perso else "") if k in PRESETS else " (perso)"))
        pre.set_active_id(actif or "")

    def pre_choisi(_c):
        k = pre.get_active_id()
        b_del.set_sensitive(bool(k) and k in presets_user())
        if k:
            remplir(appliquer(lire(), presets_tous()[k]))
    pre.connect("changed", pre_choisi)

    def pre_save(_b):
        k = demander(dlg, "Enregistrer le préréglage", "Nom du préréglage :", pre.get_active_id() or "")
        if k:
            try:
                preset_save(k, lire())
            except OSError as e:
                avertir(dlg, "Préréglage non enregistré : %s" % e)
            pre_liste(k)

    def pre_del(_b):
        k = pre.get_active_id()
        if k and k in presets_user():
            preset_delete(k)
            pre_liste()
    b_save.connect("clicked", pre_save)
    b_del.connect("clicked", pre_del)

    remplir({k: get(k) for k in W})
    pre_liste()
    recharger()
    dlg.show_all()
    sensibilites()

    o = None
    while dlg.run() == Gtk.ResponseType.OK:
        o = lire()
        if not o["folder"]:
            avertir(dlg, "Choisissez le dossier des PDF.")
        elif not o["output-pdf"] and o["image-format"] == "aucun" and not o["contact-sheet"]:
            avertir(dlg, "Choisissez au moins une sortie : PDF, images ou planche contact.")
        else:
            try:
                if o["size-mode"] == "format":
                    disposition(100, 100, o)
                break
            except ValueError as e:
                avertir(dlg, str(e))
        o = None
    dlg.destroy()
    if o:   # mémorisé pour la prochaine fois
        for k, v in o.items():
            try:
                config.set_property(k, Gio.File.new_for_path(v) if k == "folder" else v)
            except (TypeError, ValueError):
                pass
    return o


def montrer_rapport(path):
    GimpUi.init("chopgimp_aplatir")
    dlg = GimpUi.Dialog(title="Rapport", role=PROC + "-rapport", modal=True)
    dlg.add_button("_Fermer", Gtk.ResponseType.CLOSE)
    dlg.set_default_size(760, 420)
    sw = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
    tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    tv.get_buffer().set_text(open(path, encoding="utf-8").read())
    sw.add(tv)
    dialog_box(dlg).pack_start(sw, True, True, 0)
    dlg.show_all()
    dlg.run()
    dlg.destroy()


def ouvrir_resultats(crees):
    for p in crees[:MAX_OUVERTS]:
        try:
            im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(p))
            if im:
                Gimp.Display.new(im)
        except Exception as e:                        # noqa: BLE001
            Gimp.message("Ouverture impossible : %s (%s)" % (p, e))
    if len(crees) > MAX_OUVERTS:
        Gimp.message("%d résultats : seuls les %d premiers ont été ouverts."
                     % (len(crees), MAX_OUVERTS))


# ─── procédure ──────────────────────────────────────────────────────────

def run(procedure, config, data):
    alias = procedure.get_name() == PROC_ALIAS
    interactive = config.get_property("run-mode") == Gimp.RunMode.INTERACTIVE
    if libgs() is None or Poppler is None:
        if interactive:
            Gimp.message(INDISPONIBLE)
        return fail(procedure, INDISPONIBLE)
    if interactive:
        o = fenetre(config)
        if o is None:
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
    else:
        f = config.get_property("folder")
        if f is None or not f.get_path():
            return fail(procedure, "Aucun dossier indiqué (paramètre folder).")
        o = {k: config.get_property(k) for k in DEFAUTS if k != "folder"}
        o["folder"] = f.get_path()
        if o["preset"]:
            tous = presets_tous()
            if o["preset"] not in tous:
                return fail(procedure, "Préréglage inconnu : %s" % o["preset"])
            appliquer(o, tous[o["preset"]])
        if o["save-preset"]:
            try:
                preset_save(o["save-preset"], o)
            except OSError as e:
                return fail(procedure, "Préréglage non enregistré : %s" % e)
    o["output-name"] = o["output-name"] or ("aplaties" if alias else "prepares")
    Gimp.progress_init("Préparation des PDF")
    try:
        out, nok, nko, crees = preparer(o, mot="aplatie(s)" if alias else "préparé(s)")
    except (ValueError, OSError) as e:
        if interactive:
            Gimp.message(str(e))
        return fail(procedure, str(e))
    finally:
        Gimp.progress_end()
    if o["open-results"] and crees:
        ouvrir_resultats(crees)
    if interactive:
        montrer_rapport(os.path.join(out, "rapport.txt"))
    return Gimp.ValueArray.new_from_values([
        GObject.Value(Gimp.PDBStatusType, Gimp.PDBStatusType.SUCCESS),
        GObject.Value(GObject.TYPE_STRING, out),
        GObject.Value(GObject.TYPE_INT, nok),
        GObject.Value(GObject.TYPE_INT, nko)])


class ChopGimpAplatir(Gimp.PlugIn):
    def do_query_procedures(self):
        return [PROC, PROC_ALIAS]

    def do_set_i18n(self, name):
        return False

    def do_create_procedure(self, name):
        p = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN, run, None)
        alias = name == PROC_ALIAS
        if not alias:
            p.set_menu_label(LABEL)
            # pas de chemin : placé par tools/build_menus.py (Fichier)
        p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
        if alias:
            p.set_documentation("Aplatir un dossier d'affiches PDF (4.5.4)",
                                "Ancien nom de chopgimp-pdf-prepare (Fichier > Préparer des PDF…), "
                                "mêmes paramètres ; sortie « aplaties » par défaut.", name)
        else:
            p.set_documentation("Préparer un dossier de PDF",
                                "Calques visibles fusionnés, calques masqués supprimés, texte en "
                                "tracés ou page en image ; taille d'origine ou format harmonisé, "
                                "marge, fond perdu, traits de coupe ; gris ou CMJN (profil ICC) ; "
                                "PDF, PNG/JPG, PDF regroupé, planche contact ; préréglages. "
                                "Originaux intacts, sortie dans un sous-dossier jamais écrasé, "
                                "avec rapport.txt.", name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        P = GObject.ParamFlags.READWRITE
        p.add_enum_argument("run-mode", "Run mode", "Run mode", Gimp.RunMode,
                            Gimp.RunMode.INTERACTIVE, P)
        for spec in OPTS:
            nom, typ, d, nick, blurb = spec[:5]
            if nom == "output-name" and alias:
                d = "aplaties"
            if typ == "file":
                p.add_file_argument(nom, nick, blurb, Gimp.FileChooserAction.SELECT_FOLDER,
                                    True, None, P)
            elif typ == "bool":
                p.add_boolean_argument(nom, nick, blurb, d, P)
            elif typ == "int":
                p.add_int_argument(nom, nick, blurb, spec[5][0], spec[5][1], d, P)
            elif typ == "double":
                p.add_double_argument(nom, nick, blurb, spec[5][0], spec[5][1], d, P)
            elif typ == "str":
                p.add_string_argument(nom, nick, blurb, d, P)
            else:
                ch = Gimp.Choice.new()
                for i, (cid, lab) in enumerate(CHOIX[nom]):
                    ch.add(cid, i, lab, "")
                p.add_choice_argument(nom, nick, blurb, ch, d, P)
        p.add_string_return_value("output-folder", "Sortie", "Dossier de sortie créé", "", P)
        p.add_int_return_value("n-ok", "Traités", "PDF traités", 0, 1 << 30, 0, P)
        p.add_int_return_value("n-failed", "Échecs", "PDF en échec", 0, 1 << 30, 0, P)
        return p


if __name__ == "__main__":
    Gimp.main(ChopGimpAplatir.__gtype__, sys.argv)
