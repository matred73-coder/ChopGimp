#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp 4.4.0 — export et import des animations (menu Animation).

Exporter l'animation…   GIF, WebP animé, APNG, séquence PNG, planche de
                        sprites (PNG + JSON), vidéo MP4 (H.264 ou AV1) ou
                        WebM (VP9 ou AV1) avec le son ; plage de lecture,
                        toute l'animation, une scène ou toutes les scènes ;
                        cadrage par la caméra ; formats réseaux sociaux
                        (1:1, 9:16, 16:9, 4:5) ; brouillons jamais exportés
Importer une animation… GIF / WebP / PNG animés (durées reprises), ou une
                        séquence d'images → calque animé, nouvelle image
Importer un son…        piste son de l'animation (forme d'onde dans la
                        ligne de temps, lecture, export vidéo)

4.6.0 (Lot 8) : préréglages (Réseaux sociaux, Web, Vidéo, Jeu), résumé et
taille estimée ; flou de mouvement (sous-images, angle d'obturation) ;
formats réseaux remplis (recadrés) ou ajustés (bandes) ; WebM VP9 avec
transparence (ffmpeg) ; planche de sprites au format JSON de TexturePacker
(« hash », lu par Phaser, Pixi…) ; son : volume, muet, décalage.

Les images sont rendues par le cœur (chopgimp-animation-command
« frame:N »), copiées depuis la projection, puis cadrées par la caméra
(« camera-matrix:N »). Les images identiques qui se suivent sont fusionnées
(une image plus longue) pour le GIF, le WebP et l'APNG. La vidéo et le son
passent par GStreamer (x264, SVT-AV1 / aom, VP9 ; AAC, Opus).
"""
import hashlib
import json
import math
import os
import re
import struct
import sys
import shutil
import subprocess
import tempfile
import zlib

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gimp, Gegl, Gio, GLib, GObject

from chopgimp_common import ok, fail, pdb_call, pdb_run, form_grid, dialog_box, _ui

PROCS = {
    "chopgimp-anim-export": "Exporter l'animation…",
    "chopgimp-anim-import": "Importer une animation…",
    "chopgimp-anim-sound-import": "Importer un son…",
    # 4.6.2 (lot 3) : bouton « Partager » de la ligne de temps
    "chopgimp-anim-share": "Partager (MP4)",
}

LAST_EXPORT = "chopgimp-anim-last-export"   # 4.6.2 : réglages du dernier export

FORMATS = [
    # (clé, libellé, extension)
    ("gif", "GIF animé", ".gif"),
    ("webp", "WebP animé", ".webp"),
    ("apng", "PNG animé (APNG)", ".png"),
    ("png", "Séquence d'images PNG", ".png"),
    ("sheet", "Planche de sprites (PNG + JSON)", ".png"),
    ("mp4", "Vidéo MP4 (H.264, lue partout)", ".mp4"),
    ("mp4av1", "Vidéo MP4 (AV1, plus légère)", ".mp4"),
    ("webm", "Vidéo WebM (VP9, pour le web, transparence possible)", ".webm"),
    ("webmav1", "Vidéo WebM (AV1)", ".webm"),
]
FMT = {k: (l, e) for k, l, e in FORMATS}

ASPECTS = [("orig", "Format de l'animation", None), ("1:1", "Carré 1:1 (Instagram)", 1.0),
           ("9:16", "Vertical 9:16 (Stories, Reels, TikTok)", 9 / 16),
           ("16:9", "Horizontal 16:9 (YouTube)", 16 / 9), ("4:5", "Portrait 4:5", 4 / 5)]

FITS = [("fit", "Ajuster (bandes autour)"), ("fill", "Remplir (recadrer au centre)")]

# 8.3 : préréglages du dialogue (format, cadre, ajustement, taille, qualité, son)
PRESETS = [
    ("social", "Réseaux sociaux", "MP4 H.264 vertical 9:16, rempli, avec le son : Reels, "
     "Stories, TikTok (choisir 1:1, 4:5 ou 16:9 dans « Cadre »)",
     dict(fmt="mp4", aspect="9:16", fit="fill", scale=100, quality=85, sound=True)),
    ("gif", "GIF", "GIF animé en boucle : lu partout (messageries, forums, courriels), "
     "256 couleurs ; au-delà de 1000 px, 50 % est proposé",
     dict(fmt="gif", aspect="orig", fit="fit", scale=100, quality=85, sound=False)),
    ("web", "Web (WebP)", "WebP animé en boucle, pour les pages web : couleurs complètes et "
     "transparence, bien plus léger qu'un GIF",
     dict(fmt="webp", aspect="orig", fit="fit", scale=100, quality=85, sound=False)),
    ("video", "Vidéo", "MP4 H.264 au format de l'animation, avec le son : lu partout",
     dict(fmt="mp4", aspect="orig", fit="fit", scale=100, quality=90, sound=True)),
    ("game", "Jeu", "Planche de sprites PNG + JSON (format TexturePacker, lu par Phaser, "
     "Pixi, Godot…)", dict(fmt="sheet", aspect="orig", fit="fit", scale=100, quality=85,
                           sound=False)),
    ("custom", "Personnalisé", "Vos propres réglages", None),
]

SKETCH = "chopgimp-sketch"
RATE = 48000          # son : 48 kHz stéréo, 16 bits


# ─── le cœur ────────────────────────────────────────────────────────────

def anim(image, command, item=None):
    """chopgimp-animation-command → texte du résultat (ou None)."""
    res = pdb_call("chopgimp-animation-command", image=image, item=item, command=command)
    if res is None:
        return None
    try:
        return res.index(2) or ""
    except Exception:
        return ""


def anim_info(image):
    """→ (ips, début, fin, longueur, image courante)."""
    txt = anim(image, "info") or "12 0 0 1 0"
    v = txt.split()
    return float(v[0]), int(v[1]), int(v[2]), int(v[3]), int(v[4])


def scenes(image):
    """→ [(début, fin, nom)]"""
    out = []
    for line in (anim(image, "scenes") or "").splitlines():
        v = line.split(" ", 2)
        if len(v) >= 2:
            out.append((int(v[0]), int(v[1]), v[2] if len(v) > 2 else ""))
    return out


REEL = "chopgimp-anim-reel"


def reel(image):
    """4.6.0 (10.4) : le montage, des scènes en fichiers XCF séparés
    assemblées à l'export, dans l'ordre (« . » : cette image). → [chemins]"""
    p = image.get_parasite(REEL)
    if p is None:
        return []
    text = bytes(p.get_data()).decode("utf-8", "replace")
    return [l for l in text.splitlines() if l.strip()]


def set_reel(image, paths):
    image.attach_parasite(Gimp.Parasite.new(REEL, Gimp.PARASITE_PERSISTENT,
                                            list("\n".join(paths).encode("utf-8"))))


def reel_path(image, entry):
    """Un chemin du montage, relatif au dossier de l'image s'il n'est pas absolu."""
    if entry == "." or os.path.isabs(entry):
        return entry
    f = image.get_file()
    base = f.get_parent().get_path() if f and f.get_parent() else os.getcwd()
    return os.path.join(base, entry)


def render_reel(image, scale, use_camera, aspect, with_sound, fit="fit", blur=0, shutter=180):
    """Rend chaque scène du montage (sa plage de lecture) et les met bout
    à bout, à la taille de la première. → (image, résultat, images, son)"""
    entries = reel(image) or ["."]
    fps = anim_info(image)[0]
    out, result, total, audio, has_audio = None, [], [], [], False
    for n, e in enumerate(entries):
        path = reel_path(image, e)
        if path == ".":
            src = image
        else:
            if not os.path.exists(path):
                raise RuntimeError("Scène introuvable : %s" % path)
            src = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(path))
        try:
            frames = frames_for(src, "play")
            o, res = render_frames(src, frames, scale, use_camera, aspect,
                                   progress=0.7 / len(entries), p0=0.7 * n / len(entries),
                                   label="Scène %d / %d" % (n + 1, len(entries)),
                                   fit=fit, blur=blur, shutter=shutter)
            sfps = anim_info(src)[0]
            if sfps and abs(sfps - fps) > 1e-6 and frames and \
                    not os.environ.get("CHOPGIMP_NO_REEL_FPS"):
                # 4.6.0 (R3) : une scène à une autre cadence garde sa durée
                # (images rééchantillonnées à la cadence du montage)
                res, frames = retime(res, frames, sfps, fps)
                a = audio_for_frames(src, frames, fps, sfps) if with_sound else None
            else:
                a = audio_for_frames(src, frames, fps) if with_sound else None
        finally:
            if src is not image:
                src.delete()
        frame_len = int(round(RATE / fps)) * 4
        if a:
            has_audio = True
        audio += a or [bytes(frame_len) for _ in frames]
        total += frames
        if out is None:
            out, result = o, res
            continue
        w, h = out.get_width(), out.get_height()
        for layer, d in res:
            nl = Gimp.Layer.new_from_drawable(layer, out)
            out.insert_layer(nl, None, 0)
            if (nl.get_width(), nl.get_height()) != (w, h):
                nl.scale(w, h, False)
            nl.set_offsets(0, 0)
            result.append([nl, d])
        o.delete()
    return out, result, total, (audio if has_audio else None)


def retime(res, frames, sfps, fps):
    """4.6.0 (R3) : [[calque, durée]] d'une scène à sfps → durées à fps
    (une image trop courte disparaît), et la position (image source,
    fractionnaire) de chaque image de sortie. → (res, positions)"""
    out, cum, prev = [], 0, 0
    for layer, d in res:
        cum += d
        end = int(round(cum * fps / sfps))
        if end > prev:
            out.append([layer, end - prev])
        else:
            layer.get_image().remove_layer(layer)
        prev = max(prev, end)
    first = frames[0]
    return out, [first + i * sfps / fps for i in range(prev)]


def frames_for(image, choice):
    """Les images à exporter, dans l'ordre."""
    fps, start, end, length, _cur = anim_info(image)
    if choice == "all":
        return list(range(0, max(1, length)))
    if choice == "scenes":
        out = []
        for a, b, _n in scenes(image):
            out += list(range(a, b + 1))
        return out or list(range(start, end + 1))
    if choice.startswith("scene:"):
        sc = scenes(image)
        i = int(choice.split(":")[1])
        if 0 <= i < len(sc):
            return list(range(sc[i][0], sc[i][1] + 1))
    return list(range(start, end + 1))


def camera(image, frame, frac=0.0):
    """→ (matrice 3×3 image → sortie, largeur, hauteur) ou None.
    frac : sous-image (flou de mouvement)."""
    txt = anim(image, ("camera-matrix:%d:%.4f" % (frame, frac)) if frac
               else "camera-matrix:%d" % frame)
    if not txt:
        return None
    v = txt.split()
    a, b, c, d, e, f = (float(x) for x in v[:6])
    return (a, c, e, b, d, f, 0.0, 0.0, 1.0), int(v[6]), int(v[7])


# ─── rendu des images ───────────────────────────────────────────────────

def sketch_layers(image):
    out = []

    def walk(layers):
        for l in layers:
            if l.get_parasite(SKETCH) is not None:
                out.append(l)
            elif isinstance(l, Gimp.GroupLayer):
                walk(l.get_children())
    walk(image.get_layers())
    return out


def layer_bytes(layer, w, h, fmt="R'G'B'A u8"):
    return bytes(layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0, fmt,
                                        Gegl.AbyssPolicy.NONE))


def export_copy(image):
    """4.6.0 (10.3) : une copie fidèle de l'image (mêmes tatouages) dont on
    rend les images : l'utilisateur continue de travailler pendant l'export.
    → la copie, ou None (ancien cœur, ou CHOPGIMP_NO_ANIM_EXPORT_COPY)."""
    if os.environ.get("CHOPGIMP_NO_ANIM_EXPORT_COPY"):
        return None
    try:
        copy = Gimp.Image.get_by_id(int(anim(image, "export-copy") or "0"))
    except Exception:
        copy = None
    return copy if copy is not None and copy.is_valid() else None


def render_frames(image, frames, scale, use_camera=True, aspect=None, progress=0.7, p0=0.0,
                  label="Rendu de l'animation", fit="fit", blur=0, shutter=180):
    """Rend les images dans une nouvelle image (un calque par image
    distincte, la première en bas). → (image, [[calque, durée en images]])."""
    copy = export_copy(image)
    src = copy or image
    try:
        return _render_frames(src, frames, scale, use_camera, aspect, progress, p0, label,
                              restore=copy is None, fit=fit, blur=blur, shutter=shutter)
    finally:
        if copy is not None:
            copy.delete()


def _grab(image, out, f, frac, use_camera):
    """L'image f (+ frac : sous-image) rendue, cadrée par la caméra, en
    calque de out (posé en haut)."""
    anim(image, ("frame:%d:%.4f" % (f, frac)) if frac else "frame:%d" % f)
    layer = Gimp.Layer.new_from_visible(image, out, "Image %d" % (f + 1))
    out.insert_layer(layer, None, 0)
    if use_camera:
        c = camera(image, f, frac)
        if c:
            Gimp.context_push()
            Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)
            layer = layer.transform_matrix(*c[0])
            Gimp.context_pop()
            layer.resize_to_image_size()
    return layer


def _motion_blur(image, out, layer, f, w, h, blur, shutter, use_camera):
    """8.2 : flou de mouvement — la moyenne de « blur » sous-images
    réparties sur l'ouverture de l'obturateur (180° : une demi-image),
    en couleurs prémultipliées (la transparence est moyennée aussi)."""
    fmt = "RaGaBaA float"
    rect = Gegl.Rectangle.new(0, 0, w, h)
    try:
        import numpy as np
    except ImportError:
        np = None
    acc = np.frombuffer(layer.get_buffer().get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE),
                        dtype=np.float32).copy() if np is not None else None
    for k in range(1, blur):
        sub = _grab(image, out, f, shutter / 360.0 * k / blur, use_camera)
        if acc is not None:
            acc += np.frombuffer(sub.get_buffer().get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE),
                                 dtype=np.float32)
            out.remove_layer(sub)
        else:
            # sans numpy : mélange approché (l'alpha s'accumule)
            sub.set_opacity(100.0 / (k + 1))
            layer = out.merge_down(sub, Gimp.MergeType.CLIP_TO_IMAGE)
    if acc is not None:
        acc /= blur
        layer.get_buffer().set(rect, fmt, acc.tobytes())
        layer.update(0, 0, w, h)
    layer.set_name("Image %d" % (f + 1))
    return layer


def _render_frames(image, frames, scale, use_camera, aspect, progress, p0, label, restore,
                   fit="fit", blur=0, shutter=180):
    cam = camera(image, frames[0]) if use_camera and frames else None
    w, h = (cam[1], cam[2]) if cam else (image.get_width(), image.get_height())
    out = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    out.undo_disable()
    result = []
    last_hash = None
    cur = anim_info(image)[4]

    # les brouillons ne sont jamais exportés
    hidden = [l for l in sketch_layers(image) if l.get_visible()]
    for l in hidden:
        l.set_visible(False)
    try:
        for i, f in enumerate(frames):
            if i % 4 == 0:
                Gimp.progress_set_text("%s : image %d / %d" % (label, i + 1, len(frames)))
            layer = _grab(image, out, f, 0.0, use_camera)
            if blur > 1:
                layer = _motion_blur(image, out, layer, f, w, h, blur, shutter, use_camera)
            data = layer_bytes(layer, w, h)
            digest = hashlib.blake2b(data, digest_size=16).digest()
            if digest == last_hash and result:
                result[-1][1] += 1
                out.remove_layer(layer)
            else:
                result.append([layer, 1])
                last_hash = digest
            Gimp.progress_update(p0 + (i + 1) / len(frames) * progress)
    finally:
        if restore:
            for l in hidden:
                l.set_visible(True)
            anim(image, "frame:%d" % cur)

    if scale != 100:
        out.scale(max(1, round(w * scale / 100)), max(1, round(h * scale / 100)))

    # formats des réseaux : bandes autour (transparentes ; fond en vidéo),
    # ou 8.3 rempli : recadré au centre
    if aspect:
        nw, nh = output_size(out.get_width(), out.get_height(), 100, aspect, fit)
        cw, ch = out.get_width(), out.get_height()
        out.resize(nw, nh, (nw - cw) // 2, (nh - ch) // 2)
        for layer, _d in result:
            layer.resize_to_image_size()

    return out, result


def output_size(w, h, scale, aspect, fit):
    """Les dimensions exportées : taille (%), puis le cadre des réseaux,
    ajusté (bandes) ou rempli (recadré) ; paires."""
    cw, ch = max(1, round(w * scale / 100)), max(1, round(h * scale / 100))
    if not aspect:
        return cw, ch
    if (cw / ch > aspect) == (fit != "fill"):
        nw, nh = cw, round(cw / aspect)
    else:
        nw, nh = round(ch * aspect), ch
    return nw + nw % 2, nh + nh % 2


# ─── PNG / APNG / planche (écrits ici : pas de dépendance) ──────────────

def _chunk(kind, data):
    c = kind + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def _raw(rgba, w, h):
    stride = w * 4
    return b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(h))


def write_png(path, rgba, w, h):
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(_chunk(b"IDAT", zlib.compress(_raw(rgba, w, h), 6)))
        f.write(_chunk(b"IEND", b""))


def write_apng(path, frames, w, h, fps, loops):
    """frames : [(octets RGBA, durée en images)] ; loops 0 = sans fin."""
    seq = 0
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(_chunk(b"acTL", struct.pack(">II", len(frames), loops)))
        for i, (rgba, dur) in enumerate(frames):
            num, den = dur * 1000, max(1, round(fps * 1000))
            while num > 65535 or den > 65535:
                num, den = max(1, num // 2), max(1, den // 2)
            f.write(_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, h, 0, 0, num, den, 0, 0)))
            seq += 1
            data = zlib.compress(_raw(rgba, w, h), 6)
            if i == 0:
                f.write(_chunk(b"IDAT", data))
            else:
                f.write(_chunk(b"fdAT", struct.pack(">I", seq) + data))
                seq += 1
            Gimp.progress_update(0.7 + 0.3 * (i + 1) / len(frames))
        f.write(_chunk(b"IEND", b""))


def write_sheet(path, frames, w, h, fps):
    """Planche de sprites : une case par image (durées dépliées), en grille
    presque carrée ; JSON à côté (positions, durées)."""
    cells = []
    for rgba, dur in frames:
        cells += [rgba] * dur
    n = len(cells)
    cols = max(1, math.ceil(math.sqrt(n)))
    rows = math.ceil(n / cols)
    W, H = cols * w, rows * h
    sheet = bytearray(W * H * 4)
    # 8.3 : le JSON « hash » de TexturePacker (Phaser, Pixi, Godot…), plus
    # « animations » et la durée de chaque image (comme Aseprite)
    stem = os.path.splitext(os.path.basename(path))[0]
    names = ["%s_%04d.png" % (stem, i) for i in range(n)]
    meta = {"frames": {}, "animations": {stem: names},
            "meta": {"app": "ChopGimp", "version": "1.0", "image": os.path.basename(path),
                     "format": "RGBA8888", "size": {"w": W, "h": H}, "scale": "1",
                     "fps": fps, "columns": cols, "rows": rows}}
    for i, rgba in enumerate(cells):
        cx, cy = (i % cols) * w, (i // cols) * h
        for y in range(h):
            o = ((cy + y) * W + cx) * 4
            sheet[o:o + w * 4] = rgba[y * w * 4:(y + 1) * w * 4]
        meta["frames"][names[i]] = {
            "frame": {"x": cx, "y": cy, "w": w, "h": h}, "rotated": False, "trimmed": False,
            "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h},
            "sourceSize": {"w": w, "h": h}, "duration": round(1000 / fps)}
        Gimp.progress_update(0.7 + 0.25 * (i + 1) / n)
    write_png(path, bytes(sheet), W, H)
    with open(os.path.splitext(path)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)


# ─── son ────────────────────────────────────────────────────────────────

def gst():
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    return Gst


def decode_audio(path):
    """Le fichier son → octets PCM S16LE stéréo 48 kHz (None si illisible)."""
    Gst = gst()
    pipe = Gst.Pipeline.new("chopgimp-decode")
    src = Gst.ElementFactory.make("filesrc", None)
    dec = Gst.ElementFactory.make("decodebin", None)
    conv = Gst.ElementFactory.make("audioconvert", None)
    res = Gst.ElementFactory.make("audioresample", None)
    caps = Gst.ElementFactory.make("capsfilter", None)
    sink = Gst.ElementFactory.make("appsink", None)
    if None in (src, dec, conv, res, caps, sink):
        return None
    src.set_property("location", path)
    caps.set_property("caps", Gst.Caps.from_string(
        "audio/x-raw,format=S16LE,channels=2,rate=%d,layout=interleaved" % RATE))
    sink.set_property("sync", False)
    for e in (src, dec, conv, res, caps, sink):
        pipe.add(e)
    src.link(dec)
    conv.link(res)
    res.link(caps)
    caps.link(sink)

    def on_pad(_dec, pad):
        sinkpad = conv.get_static_pad("sink")
        if not sinkpad.is_linked() and pad.query_caps(None).to_string().startswith("audio"):
            pad.link(sinkpad)
    dec.connect("pad-added", on_pad)

    pipe.set_state(Gst.State.PLAYING)
    chunks = []
    while True:
        sample = sink.emit("try-pull-sample", 5 * Gst.SECOND)
        if sample is None:
            break
        buf = sample.get_buffer()
        ok_, info = buf.map(Gst.MapFlags.READ)
        if ok_:
            chunks.append(bytes(info.data))
            buf.unmap(info)
    pipe.set_state(Gst.State.NULL)
    data = b"".join(chunks)
    return data or None


def sound_info(image):
    """→ (fichier, image de départ, volume, muet) de la piste son, ou None."""
    p = image.get_parasite("chopgimp-anim-sound")
    if p is None:
        return None
    txt = bytes(b & 0xFF for b in p.get_data()).decode("utf-8", "replace")
    info = {}
    for line in txt.splitlines():
        k, _, v = line.partition(" ")
        info[k] = v
    if "file" not in info:
        return None
    return (info["file"], int(info.get("start", "0") or 0), float(info.get("volume", "1") or 1),
            info.get("mute", "0").strip() not in ("", "0"))


def audio_for_frames(image, frames, fps, src_fps=None):
    """Le son des images exportées (morceaux PCM, un par image), ou None.
    src_fps (4.6.0, R3) : cadence de l'image source si elle diffère de
    celle de l'export (montage) ; les images peuvent alors être fractionnaires."""
    s = sound_info(image)
    if not s or s[3] or not os.path.exists(s[0]):
        return None
    pcm = decode_audio(s[0])
    if not pcm:
        return None
    start, vol = s[1], s[2]
    sfps = src_fps or fps
    out = []
    for f in frames:
        a = int(round((f - start) * RATE / sfps)) * 4
        b = a + int(round(RATE / fps)) * 4 if src_fps else int(round((f + 1 - start) * RATE / sfps)) * 4
        piece = b""
        if b > 0 and a < len(pcm):
            piece = pcm[max(0, a):min(len(pcm), b)]
            if a < 0:
                piece = bytes(-a) + piece
        piece = piece + bytes(max(0, (b - a) - len(piece)))
        if vol != 1.0 and piece:
            import array
            arr = array.array("h", piece)
            for i in range(len(arr)):
                arr[i] = max(-32768, min(32767, int(arr[i] * vol)))
            piece = arr.tobytes()
        out.append(piece)
    return out


def sound_import(image, path):
    """La piste son de l'image : fichier, image de départ, forme d'onde."""
    pcm = decode_audio(path)
    if not pcm:
        return "Ce fichier son ne peut pas être lu."
    import array
    arr = array.array("h", pcm)
    win = RATE // 100 * 2                       # 10 ms, stéréo
    peaks = []
    for i in range(0, len(arr), win):
        m = 0
        for v in arr[i:i + win:8]:              # un échantillon sur 4 (stéréo)
            if v < 0:
                v = -v
            if v > m:
                m = v
        peaks.append(min(255, m * 255 // 32767))
    start = anim_info(image)[4]
    text = "file %s\nstart %d\nvolume 1\nrate 100\npeaks %s\n" % (
        path, start, "".join("%02x" % p for p in peaks))
    data = [b if b < 128 else b - 256 for b in text.encode("utf-8")] + [0]
    image.attach_parasite(Gimp.Parasite.new("chopgimp-anim-sound",
                                            Gimp.PARASITE_PERSISTENT | Gimp.PARASITE_UNDOABLE, data))
    anim(image, "frame:%d" % start)
    return None


# ─── vidéo (GStreamer : H.264, AV1, VP9 ; AAC, Opus) ───────────────────
# GEGL ff-save plante sans piste audio : la vidéo passe par GStreamer
# (comme le timelapse), éléments créés un par un (aucun texte interprété).

VIDEO = {
    # format : (encodeurs essayés, analyseur, multiplexeur, encodeur audio)
    "mp4": (["x264enc"], "h264parse", "mp4mux", "avenc_aac"),
    "mp4av1": (["svtav1enc", "av1enc"], "av1parse", "mp4mux", "avenc_aac"),
    "webm": (["vp9enc"], None, "webmmux", "opusenc"),
    "webmav1": (["svtav1enc", "av1enc"], "av1parse", "webmmux", "opusenc"),
}


def _set(e, prop, value):
    try:
        if isinstance(value, str):
            Gst = gst()
            Gst.util_set_object_arg(e, prop, value)
        else:
            e.set_property(prop, value)
    except Exception:
        pass


def _encoder(Gst, name, quality, w, h, fps):
    e = Gst.ElementFactory.make(name, None)
    if e is None:
        return None
    q = max(1, min(100, quality))
    if name == "x264enc":
        _set(e, "pass", "qual")
        _set(e, "quantizer", int(round(36 - q * 0.18)))       # 85 → 21
        _set(e, "speed-preset", "medium")
    elif name == "svtav1enc":
        _set(e, "crf", int(round(55 - q * 0.35)))             # 85 → 25
        _set(e, "preset", 8)
    elif name == "av1enc":
        _set(e, "end-usage", "q")
        _set(e, "cq-level", int(round(55 - q * 0.35)))
        _set(e, "cpu-used", 6)
        _set(e, "row-mt", True)
    elif name == "vp9enc":
        _set(e, "end-usage", "cq")
        _set(e, "cq-level", int(round(55 - q * 0.35)))
        _set(e, "target-bitrate", max(200000, int(w * h * fps * 0.15)))
        _set(e, "cpu-used", 4)
        _set(e, "row-mt", True)
        _set(e, "deadline", 1000000)
    return e


def _flat_frame(layer, w, h, ew, eh, background):
    """Le calque sur le fond (sans transparence), en R'G'B' u8, ew × eh."""
    g = Gegl.Node()
    src = g.create_child("gegl:buffer-source")
    src.set_property("buffer", layer.get_buffer())
    col = g.create_child("gegl:color")
    col.set_property("value", background)
    crop = g.create_child("gegl:crop")
    for k, v in (("x", 0.0), ("y", 0.0), ("width", float(ew)), ("height", float(eh))):
        crop.set_property(k, v)
    over = g.create_child("gegl:over")
    target = Gegl.Buffer.new("R'G'B' u8", 0, 0, ew, eh)
    sink = g.create_child("gegl:write-buffer")
    sink.set_property("buffer", target)
    col.link(crop)
    crop.connect_to("output", over, "input")
    src.connect_to("output", over, "aux")
    over.link(sink)
    sink.process()
    return bytes(target.get(Gegl.Rectangle.new(0, 0, ew, eh), 1.0, "R'G'B' u8",
                            Gegl.AbyssPolicy.NONE))


def ffmpeg_path():
    """ffmpeg (8.3) : dans le Flatpak (runtime GNOME, /usr/bin/ffmpeg) ;
    Windows (4.6.0, R8) : ffmpeg.exe à côté de python.exe dans bin\\ du
    paquet (windows_bundle_extras.py), sinon le PATH."""
    if os.environ.get("CHOPGIMP_NO_FFMPEG"):
        return None
    if os.name == "nt":
        local = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
        if os.path.isfile(local):
            return local
    return shutil.which("ffmpeg")


FFMPEG = {
    # format : (codec vidéo, options, codec audio)
    "mp4": ("libx264", ["-pix_fmt", "yuv420p", "-movflags", "+faststart"], "aac"),
    "mp4av1": ("libsvtav1", ["-pix_fmt", "yuv420p"], "aac"),
    "webm": ("libvpx-vp9", ["-pix_fmt", "yuv420p", "-row-mt", "1", "-b:v", "0"], "libopus"),
    "webmav1": ("libsvtav1", ["-pix_fmt", "yuv420p"], "libopus"),
}


def write_video_ffmpeg(path, out, frames, fps, fmt, background, quality, audio, alpha):
    """La vidéo par ffmpeg (images RGBA par un tube, son en WAV temporaire).
    alpha : WebM VP9 avec transparence (yuva420p)."""
    import wave
    exe = ffmpeg_path()
    if not exe:
        return "ffmpeg introuvable."
    Gegl.init(None)
    w, h = out.get_width(), out.get_height()
    ew, eh = w + (w % 2), h + (h % 2)
    vcodec, vopts, acodec = FFMPEG[fmt]
    vopts = list(vopts)
    if alpha and fmt == "webm":
        vopts[1] = "yuva420p"
        vopts += ["-auto-alt-ref", "0"]
    q = max(1, min(100, quality))
    crf = int(round(36 - q * 0.18)) if vcodec == "libx264" else int(round(55 - q * 0.35))
    tmp = None
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
           "-pix_fmt", "rgba" if alpha else "rgb24", "-s", "%dx%d" % (ew, eh),
           "-framerate", "%g" % fps, "-i", "-"]
    if audio:
        fd, tmp = tempfile.mkstemp(prefix="chopgimp-son-", suffix=".wav")
        os.close(fd)
        wv = wave.open(tmp, "wb")
        wv.setnchannels(2)
        wv.setsampwidth(2)
        wv.setframerate(RATE)
        wv.writeframes(b"".join(audio))
        wv.close()
        cmd += ["-i", tmp]
    cmd += ["-c:v", vcodec, "-crf", str(crf)] + vopts
    cmd += (["-c:a", acodec, "-shortest"] if audio else ["-an"]) + [path]
    total = sum(d for _, d in frames)
    n = 0
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for layer, d in frames:
                if alpha:
                    data = bytes(layer.get_buffer().get(Gegl.Rectangle.new(0, 0, ew, eh), 1.0,
                                                        "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
                else:
                    data = _flat_frame(layer, w, h, ew, eh, background)
                for _ in range(d):
                    proc.stdin.write(data)
                    n += 1
                    Gimp.progress_update(0.7 + 0.3 * n / max(1, total))
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read().decode("utf-8", "replace").strip()
        if proc.wait() != 0:
            return "Vidéo impossible (ffmpeg) : %s" % (err.splitlines() or ["?"])[-1]
    finally:
        if tmp:
            os.remove(tmp)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return "La vidéo n'a pas pu être écrite."
    return None


def write_video(path, out, frames, fps, fmt, background, quality, audio=None, alpha=False):
    """Essaie les encodeurs du format l'un après l'autre (GStreamer), puis
    ffmpeg ; la transparence WebM passe par ffmpeg seul."""
    if alpha and fmt == "webm":
        return write_video_ffmpeg(path, out, frames, fps, fmt, background, quality, audio, True)
    msg = None
    for name in VIDEO[fmt][0]:
        msg = _write_video(path, out, frames, fps, fmt, background, quality, name, audio)
        if msg is None:
            return None
    if ffmpeg_path():
        alt = write_video_ffmpeg(path, out, frames, fps, fmt, background, quality, audio, False)
        if alt is None:
            return None
    return msg


def _write_video(path, out, frames, fps, fmt, background, quality, encoder, audio):
    Gst = gst()
    Gegl.init(None)
    w, h = out.get_width(), out.get_height()
    ew, eh = w + (w % 2), h + (h % 2)          # dimensions paires
    _encs, parse, mux_name, aenc_name = VIDEO[fmt]
    enc = _encoder(Gst, encoder, quality, ew, eh, fps)
    if enc is None:
        return "Encodeur vidéo indisponible (%s)." % encoder

    pipe = Gst.Pipeline.new("chopgimp-video")
    src = Gst.ElementFactory.make("appsrc", None)
    src.set_property("caps", Gst.Caps.from_string(
        "video/x-raw,format=RGB,width=%d,height=%d,framerate=%d/1000,pixel-aspect-ratio=1/1"
        % (ew, eh, int(round(fps * 1000)))))
    src.set_property("format", Gst.Format.TIME)
    src.set_property("block", True)
    conv = Gst.ElementFactory.make("videoconvert", None)
    yuv = Gst.ElementFactory.make("capsfilter", None)
    # 4:2:0, lu par tous les lecteurs
    yuv.set_property("caps", Gst.Caps.from_string("video/x-raw,format=I420"))
    mux = Gst.ElementFactory.make(mux_name, None)
    sink = Gst.ElementFactory.make("filesink", None)
    chain = [src, conv, yuv, enc]
    if parse:
        chain.append(Gst.ElementFactory.make(parse, None))
    chain.append(mux)
    if any(e is None for e in chain) or sink is None:
        return "Élément GStreamer manquant pour la vidéo."
    sink.set_property("location", path)
    for e in chain + [sink]:
        pipe.add(e)
    for a, b in zip(chain, chain[1:]):
        if not a.link(b):
            return "Vidéo impossible : %s → %s." % (a.get_factory().get_name(),
                                                   b.get_factory().get_name())
    mux.link(sink)

    asrc = None
    if audio:
        asrc = Gst.ElementFactory.make("appsrc", None)
        aconv = Gst.ElementFactory.make("audioconvert", None)
        ares = Gst.ElementFactory.make("audioresample", None)
        aenc = Gst.ElementFactory.make(aenc_name, None)
        if None in (asrc, aconv, ares, aenc):
            asrc = None
        else:
            asrc.set_property("caps", Gst.Caps.from_string(
                "audio/x-raw,format=S16LE,channels=2,rate=%d,layout=interleaved" % RATE))
            asrc.set_property("format", Gst.Format.TIME)
            # le son n'attend jamais : l'encodeur vidéo garde des dizaines
            # d'images d'avance, une file audio bornée bloquerait tout
            asrc.set_property("block", False)
            asrc.set_property("max-bytes", 0)
            for e in (asrc, aconv, ares, aenc):
                pipe.add(e)
            asrc.link(aconv)
            aconv.link(ares)
            ares.link(aenc)
            if not aenc.link(mux):
                return "Son impossible dans ce format."

    pipe.set_state(Gst.State.PLAYING)
    total = sum(d for _, d in frames)
    n = 0
    dur = int(Gst.SECOND / fps)
    for layer, d in frames:
        data = _flat_frame(layer, w, h, ew, eh, background)
        for _ in range(d):
            buf = Gst.Buffer.new_wrapped(data)
            buf.pts = int(n * Gst.SECOND / fps)
            buf.duration = dur
            if src.emit("push-buffer", buf) != Gst.FlowReturn.OK:
                break
            # le son de cette image, juste après (le multiplexeur entrelace)
            if asrc is not None and n < len(audio) and audio[n]:
                ab = Gst.Buffer.new_wrapped(audio[n])
                ab.pts = buf.pts
                ab.duration = dur
                asrc.emit("push-buffer", ab)
            n += 1
            Gimp.progress_update(0.7 + 0.3 * n / max(1, total))
    src.emit("end-of-stream")
    if asrc is not None:
        asrc.emit("end-of-stream")
    bus = pipe.get_bus()
    msg = bus.timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    pipe.set_state(Gst.State.NULL)
    if msg and msg.type == Gst.MessageType.ERROR:
        err, _ = msg.parse_error()
        return "Vidéo impossible (%s) : %s" % (encoder, err.message)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return "La vidéo n'a pas pu être écrite."
    return None


# ─── export ─────────────────────────────────────────────────────────────

def export(image, fmt, path, choice, scale, loop, quality, background, dither,
           aspect=None, use_camera=True, with_sound=True, fit="fit", blur=0, shutter=180,
           alpha=False):
    fps = anim_info(image)[0]
    Gimp.progress_init("Rendu de l'animation")
    audio_reel = None
    if choice == "reel":
        try:
            out, rendered, frames, audio_reel = render_reel(image, scale, use_camera, aspect,
                                                            with_sound, fit, blur, shutter)
        except RuntimeError as e:
            return str(e)
    else:
        frames = frames_for(image, choice)
        if not frames:
            return "Aucune image à exporter."
        out, rendered = render_frames(image, frames, scale, use_camera, aspect, fit=fit,
                                      blur=blur, shutter=shutter)
    try:
        w, h = out.get_width(), out.get_height()
        if fmt in ("gif", "webp"):
            for layer, dur in rendered:
                ms = max(10, round(dur * 1000 / fps))
                layer.set_name("%s (%dms) (replace)" % (layer.get_name(), ms))
            if fmt == "gif":
                out.convert_indexed(Gimp.ConvertDitherType.FS if dither else Gimp.ConvertDitherType.NONE,
                                    Gimp.ConvertPaletteType.GENERATE, 255, False, True, "")
                res = pdb_run("file-gif-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=out,
                              file=Gio.File.new_for_path(path),
                              **{"as-animation": True, "loop": loop, "default-delay": 100,
                                 "default-dispose": "replace", "force-delay": False,
                                 "force-dispose": False})
            else:
                res = pdb_run("file-webp-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=out,
                              file=Gio.File.new_for_path(path),
                              **{"animation": True, "animation-loop": loop,
                                 "quality": float(quality), "lossless": quality >= 100,
                                 "default-delay": 100, "force-delay": False,
                                 "minimize-size": True})
            Gimp.progress_update(1.0)
            if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
                return "L'export a échoué (%s)." % FMT[fmt][0]
        elif fmt == "apng":
            write_apng(path, [(layer_bytes(l, w, h), d) for l, d in rendered], w, h, fps,
                       0 if loop else 1)
        elif fmt == "sheet":
            write_sheet(path, [(layer_bytes(l, w, h), d) for l, d in rendered], w, h, fps)
        elif fmt == "png":
            base, ext = os.path.splitext(path)
            n, total = 1, sum(d for _, d in rendered)
            for layer, dur in rendered:
                rgba = layer_bytes(layer, w, h)
                for _ in range(dur):
                    write_png("%s_%04d%s" % (base, n, ext or ".png"), rgba, w, h)
                    Gimp.progress_update(0.7 + 0.3 * n / total)
                    n += 1
        else:
            if choice == "reel":
                audio = audio_reel
            else:
                audio = audio_for_frames(image, frames, fps) if with_sound else None
            msg = write_video(path, out, rendered, fps, fmt, background, quality, audio, alpha)
            if msg:
                return msg
    finally:
        out.delete()
    return None


def measure_frames(image, frames, use_camera=True):
    """4.6.2 (lot 3) : trois images réelles (début, milieu, fin) rendues sur
    une copie et compressées → (octets par pixel, part d'images distinctes),
    ou None (CHOPGIMP_NO_EXPORT_MEASURE, ou échec)."""
    if os.environ.get("CHOPGIMP_NO_EXPORT_MEASURE") or not frames:
        return None
    picks = sorted(set([frames[0], frames[len(frames) // 2], frames[-1]]))
    try:
        out, res = render_frames(image, picks, 100, use_camera, None, progress=0.0,
                                 label="Estimation du poids")
    except Exception:
        return None
    try:
        w, h = out.get_width(), out.get_height()
        sizes = [len(zlib.compress(layer_bytes(l, w, h), 6)) for l, _d in res]
        return (sum(sizes) / len(sizes) / max(1, w * h), len(res) / len(picks))
    finally:
        out.delete()


def estimate_size(fmt, w, h, n_frames, n_unique, fps, quality, sound, measured=None):
    """8.3 : taille approximative du fichier (octets), pour l'ordre de grandeur ;
    4.6.2 : mesurée sur des images réelles si measured = (octets / pixel,
    part d'images distinctes)."""
    q = max(1, min(100, quality)) / 85.0
    px = w * h
    secs = n_frames / max(1.0, fps)
    if measured:
        bpp, distinct = measured
        uniq = max(1, round(n_frames * distinct))
        if fmt in VIDEO:
            per = {"mp4": 0.10, "mp4av1": 0.06, "webm": 0.08, "webmav1": 0.06}[fmt]
            # la complexité mesurée module l'ordre de grandeur des codecs
            size = px * n_frames * per * q ** 2 / 8 * min(2.0, max(0.3, bpp / 0.5))
            if sound:
                size += 128000 / 8 * secs
        elif fmt == "gif":
            size = px * uniq * bpp * 0.45
        elif fmt == "webp":
            size = px * uniq * bpp * 0.12 * q ** 2
        else:
            size = px * bpp * (n_frames if fmt in ("png", "sheet") else uniq)
        return int(size)
    if fmt in VIDEO:
        per = {"mp4": 0.10, "mp4av1": 0.06, "webm": 0.08, "webmav1": 0.06}[fmt]
        size = px * n_frames * per * q ** 2 / 8
        if sound:
            size += 128000 / 8 * secs
    elif fmt == "gif":
        size = px * n_unique * 0.35
    elif fmt == "webp":
        size = px * n_unique * 0.08 * q ** 2
    else:                                  # PNG, APNG, planche : sans perte
        size = px * (n_frames if fmt in ("png", "sheet") else n_unique) * 0.6
    return int(size)


def human_size(n):
    for unit in ("octets", "Ko", "Mo", "Go"):
        if n < 1024 or unit == "Go":
            return ("%d %s" % (n, unit)) if unit == "octets" else \
                ("%.1f %s" % (n, unit)).replace(".", ",")
        n /= 1024.0


def save_last_export(image, d):
    """4.6.2 : les réglages du dernier export (repris par « Partager »)."""
    try:
        image.attach_parasite(Gimp.Parasite.new(LAST_EXPORT, Gimp.PARASITE_PERSISTENT,
                                                json.dumps(d).encode()))
    except Exception:
        pass


def load_last_export(image):
    p = image.get_parasite(LAST_EXPORT)
    if p is None:
        return {}
    try:
        return json.loads(bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0"))
    except Exception:
        return {}


def share_args(image):
    """4.6.2 (lot 3) « Partager » : un MP4 avec les réglages du dernier export
    (sinon ceux par défaut) → (arguments d'export, dossier)."""
    last = load_last_export(image)
    f = image.get_file()
    folder = last.get("folder")
    if not folder or not os.path.isdir(folder):
        folder = f.get_parent().get_path() if f and f.get_parent() else GLib.get_user_special_dir(
            GLib.UserDirectory.DIRECTORY_VIDEOS) or GLib.get_home_dir()
    base = os.path.splitext(last.get("name") or (f.get_basename() if f else "animation"))[0]
    fmt = last.get("fmt") if last.get("fmt") in ("mp4", "mp4av1") else "mp4"
    path = os.path.join(folder, base + ".mp4")
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s (%d).mp4" % (base, n))
        n += 1
    a = dict((k, v) for k, _l, v in ASPECTS).get(last.get("aspect") or "orig")
    rng = last.get("range") or "play"
    if rng == "reel":
        rng = "play"
    return ((fmt, path, rng, int(last.get("scale", 100)), True, int(last.get("quality", 90)),
             Gegl.Color.new("white"), True, a, bool(last.get("camera", True)),
             bool(last.get("sound", True)), last.get("fit") or "fit", 0, 180, False), folder)


def export_dialog(image):
    """8.3 : dialogue guidé — un préréglage, puis le fichier, les images,
    le cadre et les options ; résumé et taille estimée en bas."""
    GimpUi, Gtk = _ui()
    from chopgimp_common import frame as gframe
    GimpUi.init("chopgimp_animation")
    fps, start, end, length, _ = anim_info(image)

    d = GimpUi.Dialog(title="Exporter l'animation", role="chopgimp-anim-export")
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Exporter", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)
    busy = [False]           # les préréglages règlent les champs

    # ── 1. préréglage : quatre gros boutons ──
    preset_box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                             max_children_per_line=5, min_children_per_line=2)
    preset_btn = {}
    group = None
    for key, label, tip, _v in PRESETS:
        bt = Gtk.RadioButton.new_with_label_from_widget(group, label)
        bt.set_mode(False)                 # un bouton enfoncé, pas une pastille
        bt.set_tooltip_text(tip)
        group = group or bt
        preset_btn[key] = bt
        preset_box.add(bt)
    preset_tip = Gtk.Label(xalign=0.0)
    preset_tip.set_line_wrap(True)
    preset_tip.get_style_context().add_class("dim-label")
    pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    pbox.pack_start(preset_box, False, False, 0)
    pbox.pack_start(preset_tip, False, False, 0)
    box.pack_start(gframe("1. Pour quoi faire ?", pbox), False, False, 0)

    # ── 2. fichier ──
    fmt = Gtk.ComboBoxText()
    for k, l, _e in FORMATS:
        fmt.append(k, l)
    f = image.get_file()
    base = os.path.splitext(f.get_basename())[0] if f else "animation"
    folder = f.get_parent().get_path() if f and f.get_parent() else GLib.get_user_special_dir(
        GLib.UserDirectory.DIRECTORY_VIDEOS) or GLib.get_home_dir()
    name = Gtk.Entry(text=base + ".mp4")
    where = Gtk.FileChooserButton(title="Dossier", action=Gtk.FileChooserAction.SELECT_FOLDER)
    where.set_current_folder(folder)
    info = Gtk.Label(xalign=0.0)
    info.set_line_wrap(True)
    info.get_style_context().add_class("dim-label")
    box.pack_start(gframe("2. Fichier", form_grid([("Format", fmt), ("", info), ("Nom", name),
                                                   ("Dossier", where)])), False, False, 0)

    # ── 3. images ──
    rng = Gtk.ComboBoxText()
    rng.append("play", "Plage de lecture (images %d à %d)" % (start + 1, end + 1))
    rng.append("all", "Toute l'animation (images 1 à %d)" % length)
    sc = scenes(image)
    if sc:
        rng.append("scenes", "Toutes les scènes, dans l'ordre (%d)" % len(sc))
        for i, (a, b, n) in enumerate(sc):
            rng.append("scene:%d" % i, "Scène « %s » (images %d à %d)" % (n, a + 1, b + 1))
    rng.append("reel", "Montage : scènes en fichiers séparés, assemblées (%d)"
               % len(reel(image) or ["."]))
    rng.set_active_id("play")

    def edit_reel(_b):
        reel_dialog(image, d)
        n = len(reel(image) or ["."])
        active = rng.get_active_id()
        rng.remove(rng.get_model().iter_n_children(None) - 1)
        rng.append("reel", "Montage : scènes en fichiers séparés, assemblées (%d)" % n)
        rng.set_active_id(active)
    reel_btn = Gtk.Button(label="Montage…")
    reel_btn.set_tooltip_text("Les scènes de l'animation enregistrées dans des fichiers XCF "
                              "séparés, mises bout à bout à l'export (chacune sa plage de "
                              "lecture)")
    reel_btn.connect("clicked", edit_reel)
    rbox = Gtk.Box(spacing=6)
    rbox.pack_start(rng, True, True, 0)
    rbox.pack_start(reel_btn, False, False, 0)
    rng.set_tooltip_text("Les calques de brouillon ne sont jamais exportés.")
    box.pack_start(gframe("3. Images", form_grid([("Images", rbox)])), False, False, 0)

    # ── 4. cadre et taille ──
    aspect = Gtk.ComboBoxText()
    for k, l, _v in ASPECTS:
        aspect.append(k, l)
    aspect.set_active_id("orig")
    fit = Gtk.ComboBoxText()
    for k, l in FITS:
        fit.append(k, l)
    fit.set_active_id("fit")
    fit.set_tooltip_text("Ajuster : toute l'image, bandes autour (transparentes, ou le fond en "
                         "vidéo). Remplir : le cadre est plein, les bords sont coupés. Pour "
                         "choisir ce qui est gardé : cadrer avec la caméra.")
    scale = Gtk.SpinButton.new_with_range(5, 400, 5)
    scale.set_value(100)
    has_cam = camera(image, start) is not None
    use_cam = Gtk.CheckButton(label="Cadrer avec la caméra" if has_cam
                              else "Cadrer avec la caméra (aucune caméra animée)")
    use_cam.set_active(has_cam)
    use_cam.set_sensitive(has_cam)
    # 4.6.2 (lot 3) : un GIF de plus de 1000 px est lourd → 50 % proposé
    gif_hint = Gtk.Box(spacing=6)
    gif_label = Gtk.Label(xalign=0.0)
    gif_label.set_line_wrap(True)
    gif_half = Gtk.Button(label="Réduire à 50 %")
    gif_half.connect("clicked", lambda _b: scale.set_value(50))
    gif_hint.pack_start(gif_label, True, True, 0)
    gif_hint.pack_start(gif_half, False, False, 0)
    gif_hint.set_no_show_all(True)
    gif_label.show()
    gif_half.show()
    box.pack_start(gframe("4. Cadre et taille", form_grid([
        ("Cadre", aspect), ("Remplissage", fit), ("Taille (%)", scale), ("", use_cam),
        ("", gif_hint)])),
        False, False, 0)

    # ── 5. options ──
    quality = Gtk.SpinButton.new_with_range(1, 100, 1)
    quality.set_value(85)
    loop = Gtk.CheckButton(label="Lire en boucle")
    loop.set_active(True)
    dither = Gtk.CheckButton(label="Tramage (dégradés plus doux en GIF)")
    dither.set_active(True)
    snd = sound_info(image)
    has_sound = snd is not None and not snd[3]
    sound = Gtk.CheckButton(label="Avec le son" if snd is None or not snd[3]
                            else "Avec le son (piste muette)")
    sound.set_active(has_sound)
    alpha = Gtk.CheckButton(label="Garder la transparence (WebM VP9, par ffmpeg)")
    alpha.set_tooltip_text("Vidéo avec couche alpha, lue par les navigateurs (Chrome, Firefox) "
                           "et les logiciels de montage")
    bg = GimpUi.ColorButton.new("Fond de la vidéo", 60, 20, Gegl.Color.new("white"),
                                GimpUi.ColorAreaType.FLAT)
    blur = Gtk.CheckButton(label="Flou de mouvement")
    blur.set_tooltip_text("Chaque image est la moyenne de plusieurs instants (sous-images) "
                          "pris pendant l'ouverture de l'obturateur : les mouvements rapides "
                          "filent. Export plus long d'autant.")
    subs = Gtk.SpinButton.new_with_range(2, 32, 1)
    subs.set_value(8)
    shutter = Gtk.SpinButton.new_with_range(10, 360, 10)
    shutter.set_value(180)
    shutter.set_tooltip_text("180° : la moitié d'une image (aspect cinéma) ; 360° : toute "
                             "l'image (flou maximal)")
    blur_box = Gtk.Box(spacing=6)
    blur_box.pack_start(blur, False, False, 0)
    blur_box.pack_start(Gtk.Label(label="Sous-images"), False, False, 0)
    blur_box.pack_start(subs, False, False, 0)
    blur_box.pack_start(Gtk.Label(label="Obturation (°)"), False, False, 0)
    blur_box.pack_start(shutter, False, False, 0)
    def pair(a, b, expand=True):
        row = Gtk.Box(spacing=12)
        row.pack_start(a, expand, expand, 0)
        row.pack_start(b, expand, expand, 0)
        return row
    bg_box = Gtk.Box(spacing=6)
    bg_box.pack_start(Gtk.Label(label="Fond (vidéo)"), False, False, 0)
    bg_box.pack_start(bg, True, True, 0)
    # 4.6.2 (lot 3) : flou de mouvement, sous-images, obturation : réglages
    # d'expert, repliés sous « Avancé » (CHOPGIMP_NO_EXPORT_ADVANCED : à plat)
    if os.environ.get("CHOPGIMP_NO_EXPORT_ADVANCED"):
        advanced = blur_box
    else:
        advanced = Gtk.Expander(label="Avancé")
        advanced.set_tooltip_text("Flou de mouvement (sous-images, angle d'obturation)")
        advanced.add(blur_box)
    box.pack_start(gframe("5. Options", form_grid([
        ("Qualité", pair(quality, bg_box)), ("", pair(sound, alpha, False)),
        ("", pair(loop, dither, False)), ("", advanced)])), False, False, 0)

    # ── résumé ──
    summary = Gtk.Label(xalign=0.0)
    summary.set_line_wrap(True)
    summary.set_selectable(True)
    box.pack_start(gframe("Résumé", summary), False, False, 0)

    has_ff = ffmpeg_path() is not None
    measured = [None]       # 4.6.2 : mesuré sur 3 images réelles, après l'ouverture

    def update(*_a):
        k = fmt.get_active_id()
        video = k in VIDEO
        loop.set_sensitive(k in ("gif", "webp", "apng"))
        dither.set_sensitive(k == "gif")
        alpha.set_sensitive(k == "webm" and has_ff)
        bg.set_sensitive(video and not (k == "webm" and alpha.get_active()))
        sound.set_sensitive(video and has_sound)
        quality.set_sensitive(k == "webp" or video)
        fit.set_sensitive(aspect.get_active_id() != "orig")
        subs.set_sensitive(blur.get_active())
        shutter.set_sensitive(blur.get_active())
        info.set_text({
            "gif": "256 couleurs (palette optimale calculée sur toutes les images), "
                   "transparence tout ou rien ; lu partout.",
            "webp": "Couleurs complètes et transparence ; navigateurs récents.",
            "apng": "Sans perte, transparence complète ; navigateurs récents.",
            "png": "Un fichier par image : nom_0001.png, nom_0002.png…",
            "sheet": "Toutes les images en grille dans un PNG, et un JSON au format "
                     "TexturePacker (Phaser, Pixi, Godot…).",
            "mp4": "H.264 : lu par tous les lecteurs, téléphones et réseaux sociaux.",
            "mp4av1": "AV1 : même qualité pour un fichier plus léger ; lecteurs récents.",
            "webm": "VP9 : pour les pages web" + (", transparence possible." if has_ff
                                                  else " (transparence : ffmpeg absent)."),
            "webmav1": "AV1 en WebM : pour le web, fichier léger ; navigateurs récents.",
        }[k])
        # le résumé
        choice = rng.get_active_id()
        frames = frames_for(image, choice) if choice != "reel" else None
        if use_cam.get_active() and has_cam:
            c = camera(image, start)
            w0, h0 = c[1], c[2]
        else:
            w0, h0 = image.get_width(), image.get_height()
        a = dict((kk, v) for kk, _l, v in ASPECTS)[aspect.get_active_id()]
        w, h = output_size(w0, h0, scale.get_value_as_int(), a, fit.get_active_id())
        big_gif = k == "gif" and max(w, h) > 1000 and \
            not os.environ.get("CHOPGIMP_NO_EXPORT_GIF_HALF")
        if big_gif:
            gif_label.set_text("Ce GIF fera %d × %d px : lourd et lent à charger. "
                               "À 50 %% : %d × %d px." % (w, h, w // 2, h // 2))
        gif_hint.set_visible(big_gif)
        parts = [FMT[k][0], "%d × %d px" % (w, h), "%g i/s" % fps]
        if frames is not None:
            n = len(frames)
            parts.append("%d images (%s s)" % (n, ("%.1f" % (n / fps)).replace(".", ",")))
        else:
            parts.append("montage de %d scènes" % len(reel(image) or ["."]))
        with_sound = video and sound.get_active() and has_sound
        if video:
            parts.append("avec le son" if with_sound else "sans son")
        if k == "webm" and alpha.get_active() and has_ff:
            parts.append("transparente")
        if blur.get_active():
            parts.append("flou de mouvement ×%d" % subs.get_value_as_int())
        text = " · ".join(parts) + " · brouillons non exportés"
        if frames is not None:
            est = estimate_size(k, w, h, len(frames), max(1, len(set(frames)) // 2 or 1), fps,
                                quality.get_value_as_int(), with_sound, measured[0])
            text += "\nTaille estimée : ≈ %s (%s)" % (
                human_size(est), "mesurée sur 3 images" if measured[0] else "ordre de grandeur")
        summary.set_text(text)

    def on_fmt(_w):
        k = fmt.get_active_id()
        root = os.path.splitext(name.get_text())[0] or base
        name.set_text(root + FMT[k][1])
        if not busy[0]:
            preset_btn["custom"].set_active(True)
        update()

    def on_user(_w):
        if not busy[0]:
            preset_btn["custom"].set_active(True)
        update()

    def on_preset(bt, key):
        if not bt.get_active():
            return
        tip = next(t for kk, _l, t, _v in PRESETS if kk == key)
        preset_tip.set_text(tip)
        v = next(vv for kk, _l, _t, vv in PRESETS if kk == key)
        if v is None:
            return
        busy[0] = True
        fmt.set_active_id(v["fmt"])
        aspect.set_active_id(v["aspect"])
        fit.set_active_id(v["fit"])
        scale.set_value(v["scale"])
        quality.set_value(v["quality"])
        sound.set_active(v["sound"] and has_sound)
        busy[0] = False
        update()

    for key, bt in preset_btn.items():
        bt.connect("toggled", on_preset, key)
    fmt.connect("changed", on_fmt)
    for w_, sig in ((aspect, "changed"), (fit, "changed"), (scale, "value-changed"),
                    (quality, "value-changed")):
        w_.connect(sig, on_user)
    for w_, sig in ((rng, "changed"), (use_cam, "toggled"), (sound, "toggled"),
                    (alpha, "toggled"), (blur, "toggled"), (subs, "value-changed")):
        w_.connect(sig, update)
    preset_btn["video"].set_active(True)
    on_preset(preset_btn["video"], "video")
    d.show_all()

    def measure():
        measured[0] = measure_frames(image, frames_for(image, "play"), has_cam)
        update()
        return False
    GLib.idle_add(measure)

    while True:
        resp = d.run()
        if resp != Gtk.ResponseType.OK:
            d.destroy()
            return "cancel"
        nm = name.get_text().strip()
        if not nm:
            continue
        path = os.path.join(where.get_filename() or folder, nm)
        if os.path.exists(path) and fmt.get_active_id() != "png":
            q = Gtk.MessageDialog(transient_for=d, modal=True, message_type=Gtk.MessageType.QUESTION,
                                  buttons=Gtk.ButtonsType.YES_NO,
                                  text="« %s » existe déjà. Le remplacer ?" % nm)
            yes = q.run() == Gtk.ResponseType.YES
            q.destroy()
            if not yes:
                continue
        a = dict((k, v) for k, _l, v in ASPECTS)[aspect.get_active_id()]
        save_last_export(image, dict(fmt=fmt.get_active_id(), folder=os.path.dirname(path),
                                     name=nm, range=rng.get_active_id(),
                                     scale=scale.get_value_as_int(),
                                     aspect=aspect.get_active_id(), fit=fit.get_active_id(),
                                     quality=quality.get_value_as_int(),
                                     camera=use_cam.get_active(), sound=sound.get_active()))
        args = (fmt.get_active_id(), path, rng.get_active_id(), scale.get_value_as_int(),
                loop.get_active(), quality.get_value_as_int(), bg.get_color(), dither.get_active(),
                a, use_cam.get_active(), sound.get_active() and has_sound, fit.get_active_id(),
                subs.get_value_as_int() if blur.get_active() else 0,
                shutter.get_value_as_int(), alpha.get_active() and fmt.get_active_id() == "webm")
        d.destroy()
        return args


def reel_dialog(image, parent):
    """10.4 : la liste des scènes du montage (fichiers XCF), dans l'ordre."""
    GimpUi, Gtk = _ui()
    d = Gtk.Dialog(title="Montage des scènes", transient_for=parent, modal=True)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Valider", Gtk.ResponseType.OK)
    box = d.get_content_area()
    box.set_spacing(6)
    box.set_border_width(8)
    tip = Gtk.Label(label="Chaque scène est un fichier XCF ; sa plage de lecture est exportée, "
                          "dans l'ordre de la liste. « Cette image » : l'image ouverte.",
                    xalign=0.0)
    tip.set_line_wrap(True)
    tip.get_style_context().add_class("dim-label")
    box.pack_start(tip, False, False, 0)

    store = Gtk.ListStore(str)
    for e in reel(image) or ["."]:
        store.append([e])
    view = Gtk.TreeView(model=store, headers_visible=False)
    cell = Gtk.CellRendererText()
    col = Gtk.TreeViewColumn("", cell)
    col.set_cell_data_func(cell, lambda _c, r, m, it, _d:
                           r.set_property("text", "Cette image" if m[it][0] == "."
                                          else m[it][0]))
    view.append_column(col)
    sw = Gtk.ScrolledWindow()
    sw.set_size_request(420, 180)
    sw.add(view)
    box.pack_start(sw, True, True, 0)

    def selected():
        m, it = view.get_selection().get_selected()
        return it

    def add_file(_b):
        fc = Gtk.FileChooserDialog(title="Ajouter une scène (XCF)", transient_for=d,
                                   action=Gtk.FileChooserAction.OPEN)
        fc.add_button("_Annuler", Gtk.ResponseType.CANCEL)
        fc.add_button("_Ajouter", Gtk.ResponseType.OK)
        fc.set_select_multiple(True)
        flt = Gtk.FileFilter()
        flt.set_name("Images GIMP (XCF)")
        flt.add_pattern("*.xcf")
        flt.add_pattern("*.XCF")
        fc.add_filter(flt)
        f = image.get_file()
        if f and f.get_parent():
            fc.set_current_folder(f.get_parent().get_path())
        if fc.run() == Gtk.ResponseType.OK:
            for path in fc.get_filenames():
                store.append([path])
        fc.destroy()

    def add_self(_b):
        store.append(["."])

    def remove(_b):
        it = selected()
        if it:
            store.remove(it)

    def move(delta):
        it = selected()
        if not it:
            return
        other = store.iter_previous(it) if delta < 0 else store.iter_next(it)
        if other:
            store.swap(it, other)

    row = Gtk.Box(spacing=4)
    for label, cb in (("Ajouter des fichiers…", add_file), ("Ajouter cette image", add_self),
                      ("Retirer", remove), ("Monter", lambda b: move(-1)),
                      ("Descendre", lambda b: move(1))):
        b = Gtk.Button(label=label)
        b.connect("clicked", cb)
        row.pack_start(b, False, False, 0)
    box.pack_start(row, False, False, 0)
    d.show_all()
    if d.run() == Gtk.ResponseType.OK:
        set_reel(image, [r[0] for r in store])
    d.destroy()


# ─── import ─────────────────────────────────────────────────────────────

MS = re.compile(r"\((\d+)\s*ms\)")


def apng_frames(path):
    """→ [(fichier PNG temporaire, x, y, délai ms, dispose, blend)], ou None
    si ce n'est pas un PNG animé."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, chunks = 8, []
    while pos + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks.append((kind, data[pos + 8:pos + 8 + n]))
        pos += 12 + n
    if not any(k == b"acTL" for k, _ in chunks):
        return None
    ihdr = next(c for k, c in chunks if k == b"IHDR")
    extra = [(k, c) for k, c in chunks if k in (b"PLTE", b"tRNS", b"gAMA", b"iCCP", b"sRGB")]
    frames, cur, seen_idat = [], None, False
    for kind, c in chunks:
        if kind == b"fcTL":
            if cur and cur["data"]:
                frames.append(cur)
            _s, w, h, x, y, dn, dd, dop, bop = struct.unpack(">IIIIIHHBB", c[:26])
            cur = {"w": w, "h": h, "x": x, "y": y, "ms": dn * 1000 / (dd or 100),
                   "dispose": dop, "blend": bop, "data": []}
        elif kind == b"IDAT":
            seen_idat = True
            if cur is not None:
                cur["data"].append(c)
        elif kind == b"fdAT" and cur is not None:
            cur["data"].append(c[4:])
    if cur and cur["data"]:
        frames.append(cur)
    out = []
    tmp = tempfile.mkdtemp(prefix="chopgimp-apng-")
    for i, fr in enumerate(frames):
        p = os.path.join(tmp, "%04d.png" % i)
        with open(p, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            f.write(_chunk(b"IHDR", struct.pack(">II", fr["w"], fr["h"]) + ihdr[8:13]))
            for k, c in extra:
                f.write(_chunk(k, c))
            f.write(_chunk(b"IDAT", b"".join(fr["data"])))
            f.write(_chunk(b"IEND", b""))
        out.append((p, fr["x"], fr["y"], fr["ms"], fr["dispose"], fr["blend"]))
    return out


def import_apng(path):
    """Un PNG animé → (image avec un calque complet par image, délais ms).
    Les images partielles sont posées sur la précédente selon leurs règles
    (blend : remplacer ou fusionner ; dispose : garder, effacer la zone,
    revenir à l'image d'avant)."""
    frames = apng_frames(path)
    if not frames:
        return None, None
    W, H = struct.unpack(">II", open(path, "rb").read()[16:24])
    image = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
    image.undo_disable()
    canvas = None          # la base de l'image suivante
    work = []              # calques de travail (bases effacées), retirés à la fin
    delays = []
    for i, (p, x, y, ms, dispose, blend) in enumerate(frames):
        piece = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, image, Gio.File.new_for_path(p))
        os.remove(p)
        if piece is None:
            continue
        pw, ph = piece.get_width(), piece.get_height()
        if canvas is None:
            base = Gimp.Layer.new(image, "Image", W, H, Gimp.ImageType.RGBA_IMAGE, 100,
                                  Gimp.LayerMode.NORMAL)
            image.insert_layer(base, None, 0)
            base.fill(Gimp.FillType.TRANSPARENT)
        else:
            base = canvas.copy()
            image.insert_layer(base, None, 0)
            base.set_visible(True)
        if blend == 0:      # APNG_BLEND_OP_SOURCE : la zone est remplacée
            image.select_rectangle(Gimp.ChannelOps.REPLACE, x, y, pw, ph)
            base.edit_clear()
            Gimp.Selection.none(image)
        image.insert_layer(piece, None, 0)
        piece.set_offsets(x, y)
        full = image.merge_down(piece, Gimp.MergeType.CLIP_TO_BOTTOM_LAYER)
        full.set_name("Image %d" % (i + 1))
        delays.append(max(10, int(ms)))

        if dispose == 0:     # garder
            canvas = full
        elif dispose == 1:   # la zone redevient transparente
            canvas = full.copy()
            image.insert_layer(canvas, None, 0)
            image.select_rectangle(Gimp.ChannelOps.REPLACE, x, y, pw, ph)
            canvas.edit_clear()
            Gimp.Selection.none(image)
            canvas.set_visible(False)
            work.append(canvas)
        # dispose 2 : revenir à la base d'avant (canvas inchangé)
    for l in work:
        image.remove_layer(l)
    try:
        os.rmdir(os.path.dirname(frames[0][0]))
    except OSError:
        pass
    image.undo_enable()
    return image, delays


def import_fps(delays):
    """8.4 : la cadence qui respecte le mieux les durées des images (en
    expositions entières) : la plus basse des cadences usuelles dont
    l'écart reste sous 10 % pour chaque image, sinon la plus juste."""
    def err(fps):
        e = 0.0
        for d in delays:
            x = d * fps / 1000.0
            e = max(e, abs(x - max(1, round(x))) / max(1, round(x)))
        return e
    cands = sorted(set([10, 12, 15, 20, 24, 25, 30, 50, 60,
                        max(1, min(60, round(1000 / min(delays))))]))
    for fps in cands:
        if err(fps) <= 0.1:
            return fps
    return min(cands, key=err)


def import_files(paths, fps, target=None):
    """Un GIF / WebP / PNG animé, ou une séquence d'images → nouvelle image
    avec un calque animé ; 4.6.0 (R8) : target, le calque animé est ajouté
    à cette image (durées converties à sa cadence)."""
    paths = sorted(paths, key=lambda p: [int(t) if t.isdigit() else t.lower()
                                         for t in re.split(r"(\d+)", os.path.basename(p))])
    image, apng_delays = (None, None)
    if len(paths) == 1 and paths[0].lower().endswith((".png", ".apng")):
        image, apng_delays = import_apng(paths[0])
    if image is None:
        image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(paths[0]))
    if image is None:
        return None, "Impossible d'ouvrir %s." % os.path.basename(paths[0])
    image.undo_disable()
    if len(paths) > 1:
        # séquence : chaque fichier devient un calque (au-dessus du précédent)
        for i, p in enumerate(paths[1:]):
            layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, image, Gio.File.new_for_path(p))
            if layer is not None:
                layer.set_name(os.path.splitext(os.path.basename(p))[0])
                image.insert_layer(layer, None, 0)
            Gimp.progress_update((i + 1) / len(paths))

    # GIF « (combine) » : chaque image ne contient que ce qui change ; elle
    # devient complète (posée sur la précédente)
    order = list(reversed(image.get_layers()))       # la 1re image en bas
    if len(paths) == 1 and apng_delays is None and any("(combine)" in l.get_name() for l in order):
        full = order[0]
        result = [full]
        for l in order[1:]:
            if "(combine)" in l.get_name() or "(replace)" not in l.get_name():
                name = l.get_name()
                base = full.copy()
                image.insert_layer(base, None, image.get_item_position(l) + 1)
                base.set_visible(True)
                l.set_visible(True)
                l = image.merge_down(l, Gimp.MergeType.EXPAND_AS_NECESSARY)
                l.set_name(name)
            result.append(l)
            full = l
        order = result
    for l in order:
        if l.get_width() != image.get_width() or l.get_height() != image.get_height():
            l.resize_to_image_size()

    layers = list(reversed(order))                    # du haut vers le bas
    if apng_delays is not None:
        delays = list(apng_delays)
    else:
        delays = []
        for l in reversed(layers):                     # la 1re image est en bas
            m = MS.search(l.get_name())
            delays.append(int(m.group(1)) if m else None)
    known = [d for d in delays if d]
    if known and len(paths) == 1:
        fps = import_fps(known)
    durations = [max(1, round((d or 1000 / fps) * fps / 1000)) for d in delays]

    group = Gimp.GroupLayer.new(image, os.path.splitext(os.path.basename(paths[0]))[0])
    image.insert_layer(group, None, 0)
    for l in reversed(layers):
        image.reorder_item(l, group, 0)
        # « Image 3 (100ms) (combine) » → « Image 3 »
        l.set_name(re.sub(r"\s*\((\d+\s*ms|combine|replace)\)", "", l.get_name()).strip() or "Image")
        l.set_visible(True)
    image.undo_enable()

    if target is not None and not os.environ.get("CHOPGIMP_NO_IMPORT_INTO"):
        # 4.6.0 (R8) : dans l'image ouverte, à sa cadence
        tfps = anim_info(target)[0] or fps
        ms = [(d or 1000 / fps) for d in delays]
        tdur, cum, prev = [], 0.0, 0
        for d in ms:
            cum += d
            end = max(prev + 1, int(round(cum * tfps / 1000)))
            tdur.append(end - prev)
            prev = end
        target.undo_group_start()
        try:
            ng = Gimp.Layer.new_from_drawable(group, target)
            # 4.6.0 : le nom du groupe (celui du fichier), pas « Copie de … »
            if not os.environ.get("CHOPGIMP_NO_IMPORT_INTO_NAME"):
                ng.set_name(group.get_name())
            target.insert_layer(ng, None, 0)
            ox, oy = (target.get_width() - image.get_width()) // 2, \
                     (target.get_height() - image.get_height()) // 2
            for c in ng.get_children():
                c.set_offsets(c.get_offsets()[1] + ox, c.get_offsets()[2] + oy)
            anim(target, "from-layers:" + ",".join(str(d) for d in tdur), item=ng)
            anim(target, "frame:%d" % anim_info(target)[4])
            target.set_selected_layers([ng])
        finally:
            target.undo_group_end()
            image.delete()
        return target, None

    anim(image, "settings:%g:0:%d:0" % (fps, max(0, sum(durations) - 1)))
    anim(image, "from-layers:" + ",".join(str(d) for d in durations), item=group)
    anim(image, "frame:0")
    image.set_selected_layers([group])
    return image, None


def _fit_to_screen(d):
    """4.6.0 : un sélecteur de fichiers plus haut que l'écran (écran de
    900 px) cachait ses options du bas : hauteur bornée à l'espace utile."""
    from gi.repository import GLib

    def clamp(*_):
        try:
            win = d.get_window()
            mon = d.get_display().get_monitor_at_window(win) if win else None
            if mon is None:
                return False
            wa = mon.get_workarea()
            w, h = d.get_size()
            if h > wa.height - 60:
                d.resize(w, max(400, wa.height - 60))
                d.move(max(wa.x, wa.x + (wa.width - w) // 2), wa.y + 20)
        except Exception:
            pass
        return False

    d.connect("map", lambda *_: GLib.idle_add(clamp))


def import_dialog(image=None):
    GimpUi, Gtk = _ui()
    GimpUi.init("chopgimp_animation")
    d = Gtk.FileChooserDialog(title="Importer une animation", action=Gtk.FileChooserAction.OPEN)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Importer", Gtk.ResponseType.OK)
    d.set_select_multiple(True)
    flt = Gtk.FileFilter()
    flt.set_name("Animations et images (GIF, WebP, PNG / APNG, JPEG…)")
    for pat in ("*.gif", "*.webp", "*.png", "*.apng", "*.jpg", "*.jpeg", "*.tif", "*.tiff", "*.xcf",
                "*.GIF", "*.WEBP", "*.PNG", "*.APNG", "*.JPG", "*.JPEG"):
        flt.add_pattern(pat)
    d.add_filter(flt)

    extra = Gtk.Box(spacing=6)
    extra.pack_start(Gtk.Label(label="Images par seconde (séquence d'images) :"), False, False, 0)
    fps = Gtk.SpinButton.new_with_range(1, 60, 1)
    fps.set_value(12)
    extra.pack_start(fps, False, False, 0)
    hint = Gtk.Label(label="Un GIF, un WebP ou un PNG animé : ses durées sont reprises. "
                           "Plusieurs images : une séquence, dans l'ordre des noms.")
    hint.get_style_context().add_class("dim-label")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.pack_start(extra, False, False, 0)
    box.pack_start(hint, False, False, 0)
    into = None
    if image is not None and not os.environ.get("CHOPGIMP_NO_IMPORT_INTO"):
        # 4.6.0 (R8) : dans l'image ouverte (à sa cadence)
        # sur la ligne de la cadence : visible même si le bas du dialogue est coupé
        into = Gtk.CheckButton(label="Ajouter à l'image ouverte (calque animé, à sa cadence)")
        into.set_margin_start(18)
        extra.pack_start(into, False, False, 0)
    box.show_all()
    d.set_extra_widget(box)
    _fit_to_screen(d)

    resp = d.run()
    files = d.get_filenames() if resp == Gtk.ResponseType.OK else []
    rate = fps.get_value_as_int()
    target = image if into is not None and into.get_active() else None
    d.destroy()
    return files, rate, target


def sound_dialog():
    GimpUi, Gtk = _ui()
    GimpUi.init("chopgimp_animation")
    d = Gtk.FileChooserDialog(title="Importer un son", action=Gtk.FileChooserAction.OPEN)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Importer", Gtk.ResponseType.OK)
    flt = Gtk.FileFilter()
    flt.set_name("Sons (WAV, MP3, OGG, FLAC, M4A…)")
    for pat in ("*.wav", "*.mp3", "*.ogg", "*.oga", "*.opus", "*.flac", "*.m4a", "*.aac",
                "*.WAV", "*.MP3", "*.OGG", "*.FLAC", "*.M4A"):
        flt.add_pattern(pat)
    d.add_filter(flt)
    hint = Gtk.Label(label="Le son commence à l'image courante (clic droit dans sa ligne pour le "
                          "déplacer). Le fichier reste à sa place : ne le déplacez pas.")
    hint.set_line_wrap(True)
    hint.get_style_context().add_class("dim-label")
    hint.show()
    d.set_extra_widget(hint)
    resp = d.run()
    path = d.get_filename() if resp == Gtk.ResponseType.OK else None
    d.destroy()
    return path


# ─── greffon ────────────────────────────────────────────────────────────

def _flags():
    return GObject.ParamFlags.READWRITE


class ChopGimpAnimation(Gimp.PlugIn):
    def do_query_procedures(self):
        return list(PROCS)

    def do_create_procedure(self, name):
        p = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        p.set_image_types("*")
        p.set_menu_label(PROCS[name])
        # barre de menus : menu Animation, placé par tools/build_menus.py
        p.set_documentation(PROCS[name].rstrip("…"), PROCS[name].rstrip("…"), name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        if name == "chopgimp-anim-import":
            p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS |
                                   Gimp.ProcedureSensitivityMask.NO_IMAGE)
            p.add_string_argument("files", "Fichiers", "Chemins séparés par « | » (non interactif)",
                                  "", _flags())
            p.add_int_argument("fps", "IPS", "Images par seconde (séquence)", 1, 60, 12, _flags())
            p.add_boolean_argument("into-image", "Dans l'image ouverte",
                                   "Ajouter le calque animé à l'image ouverte (4.6.0)", False,
                                   _flags())
        elif name == "chopgimp-anim-share":
            p.add_boolean_argument("open-folder", "Ouvrir le dossier",
                                   "Ouvrir le dossier de la vidéo à la fin", True, _flags())
        elif name == "chopgimp-anim-sound-import":
            p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
            p.add_string_argument("file", "Fichier", "Fichier son (non interactif)", "", _flags())
        else:
            # appel par script : format, chemin…
            p.add_string_argument("format", "Format", " ".join(FMT), "gif", _flags())
            p.add_string_argument("path", "Fichier", "Fichier de sortie", "", _flags())
            p.add_boolean_argument("whole", "Toute l'animation", "Sinon la plage de lecture",
                                   False, _flags())
            p.add_int_argument("scale", "Taille (%)", "Taille (%)", 5, 400, 100, _flags())
            p.add_string_argument("range", "Images", "play, all, scenes, scene:N, reel (vide : whole)",
                                  "", _flags())
            p.add_string_argument("aspect", "Cadre", "orig 1:1 9:16 16:9 4:5", "orig", _flags())
            # 4.6.0 (Lot 8)
            p.add_string_argument("fit", "Remplissage", "fit (bandes) ou fill (recadré)", "fit",
                                  _flags())
            p.add_int_argument("motion-blur", "Flou de mouvement",
                               "Sous-images par image (0 : sans flou)", 0, 32, 0, _flags())
            p.add_int_argument("shutter", "Obturation", "Angle d'obturation (°)", 10, 360, 180,
                               _flags())
            p.add_boolean_argument("alpha", "Transparence", "WebM VP9 avec transparence (ffmpeg)",
                                   False, _flags())
            p.add_int_argument("quality", "Qualité", "Qualité (1 à 100)", 1, 100, 85, _flags())
        return p

    def run(self, procedure, run_mode, image, drawables, config, data):
        name = procedure.get_name()
        inter = run_mode == Gimp.RunMode.INTERACTIVE

        if name == "chopgimp-anim-import":
            if inter:
                files, rate, target = import_dialog(image)
            else:
                files = [f for f in config.get_property("files").split("|") if f]
                rate = config.get_property("fps")
                target = image if config.get_property("into-image") else None
            if not files:
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            Gimp.progress_init("Import de l'animation")
            img, msg = import_files(files, rate, target)
            if msg:
                return fail(procedure, msg)
            if inter and target is None:
                Gimp.Display.new(img)
            if inter:
                Gimp.displays_flush()
            r = procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())
            return r

        if name == "chopgimp-anim-sound-import":
            if image is None:
                return fail(procedure, "Ouvrez d'abord l'image de l'animation.")
            path = sound_dialog() if inter else config.get_property("file")
            if not path:
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            Gimp.progress_init("Lecture du son")
            msg = sound_import(image, path)
            Gimp.displays_flush()
            return fail(procedure, msg) if msg else ok(procedure)

        if name == "chopgimp-anim-share":
            if image is None:
                return fail(procedure, "Ouvrez d'abord l'image de l'animation.")
            args, folder = share_args(image)
            Gimp.progress_init("Partager : vidéo MP4")
            msg = export(image, *args)
            if msg:
                return fail(procedure, msg)
            if config.get_property("open-folder"):
                try:
                    Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(folder, None), None)
                except Exception:
                    pass
            r = procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())
            return r

        if inter:
            args = export_dialog(image)
            if args == "cancel":
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        else:
            choice = config.get_property("range") or ("all" if config.get_property("whole") else "play")
            a = dict((k, v) for k, _l, v in ASPECTS).get(config.get_property("aspect") or "orig")
            args = (config.get_property("format"), config.get_property("path"), choice,
                    config.get_property("scale"), True, config.get_property("quality"),
                    Gegl.Color.new("white"), True, a, True, True,
                    config.get_property("fit") or "fit", config.get_property("motion-blur"),
                    config.get_property("shutter"), config.get_property("alpha"))
            if args[0] not in FMT or not args[1]:
                return fail(procedure, "Format ou fichier invalide.")
        msg = export(image, *args)
        Gimp.displays_flush()
        if msg:
            return fail(procedure, msg)
        if inter:
            Gimp.message("Animation exportée : %s" % args[1])
        return ok(procedure)


if __name__ == "__main__":
    Gimp.main(ChopGimpAnimation.__gtype__, sys.argv)
