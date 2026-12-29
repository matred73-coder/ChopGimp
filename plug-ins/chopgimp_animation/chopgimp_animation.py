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

Les images sont rendues par le cœur (chopgimp-animation-command
« frame:N »), copiées depuis la projection, puis cadrées par la caméra
(« camera-matrix:N »). Les images identiques qui se suivent sont fusionnées
(une image plus longue) pour le GIF, le WebP et l'APNG. La vidéo et le son
passent par GStreamer (x264, SVT-AV1 / aom, VP9 ; AAC, Opus).
"""
import contextlib
import hashlib
import json
import math
import os
import re
import struct
import sys
import tempfile
import time
import zlib

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gimp, Gegl, Gio, GLib, GObject

from chopgimp_common import (ok, fail, pdb_call, pdb_run, form_grid, dialog_box, _ui,
                             free_path)

PROCS = {
    "chopgimp-anim-export": "Exporter l'animation…",
    "chopgimp-anim-import": "Importer une animation…",
    "chopgimp-anim-sound-import": "Importer un son…",
}

FORMATS = [
    # (clé, libellé, extension)
    ("gif", "GIF animé", ".gif"),
    ("webp", "WebP animé", ".webp"),
    ("apng", "PNG animé (APNG)", ".png"),
    ("png", "Séquence d'images PNG", ".png"),
    ("sheet", "Planche de sprites (PNG + JSON)", ".png"),
    ("mp4", "Vidéo MP4 (H.264, lue partout)", ".mp4"),
    ("mp4av1", "Vidéo MP4 (AV1, plus légère)", ".mp4"),
    ("webm", "Vidéo WebM (VP9, pour le web)", ".webm"),
    ("webmav1", "Vidéo WebM (AV1)", ".webm"),
]
FMT = {k: (l, e) for k, l, e in FORMATS}

ASPECTS = [("orig", "Format de l'animation", None), ("1:1", "Carré 1:1 (Instagram)", 1.0),
           ("9:16", "Vertical 9:16 (Stories, Reels, TikTok)", 9 / 16),
           ("16:9", "Horizontal 16:9 (YouTube)", 16 / 9), ("4:5", "Portrait 4:5", 4 / 5)]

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


def camera(image, frame):
    """→ (matrice 3×3 image → sortie, largeur, hauteur) ou None."""
    txt = anim(image, "camera-matrix:%d" % frame)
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


def render_frames(image, frames, scale, use_camera=True, aspect=None, progress=0.7):
    """Rend les images dans une nouvelle image (un calque par image
    distincte, la première en bas). → (image, [[calque, durée en images]])."""
    cam = camera(image, frames[0]) if use_camera and frames else None
    w, h = (cam[1], cam[2]) if cam else (image.get_width(), image.get_height())
    out = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    out.undo_disable()
    result = []
    done = False
    last_hash = None
    cur = anim_info(image)[4]

    # les brouillons ne sont jamais exportés
    hidden = [l for l in sketch_layers(image) if l.get_visible()]
    for l in hidden:
        l.set_visible(False)
    try:
        for i, f in enumerate(frames):
            anim(image, "frame:%d" % f)
            layer = Gimp.Layer.new_from_visible(image, out, "Image %d" % (f + 1))
            if anim_info(image)[4] != f:        # la lecture a changé d'image entre-temps
                raise RuntimeError("L'animation est en cours de lecture : arrêtez-la avant "
                                   "de l'exporter.")
            out.insert_layer(layer, None, 0)
            if use_camera:
                c = camera(image, f)
                if c:
                    Gimp.context_push()
                    Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)
                    layer = layer.transform_matrix(*c[0])
                    Gimp.context_pop()
                    layer.resize_to_image_size()
            data = layer_bytes(layer, w, h)
            digest = hashlib.blake2b(data, digest_size=16).digest()
            if digest == last_hash and result:
                result[-1][1] += 1
                out.remove_layer(layer)
            else:
                result.append([layer, 1])
                last_hash = digest
            Gimp.progress_update((i + 1) / len(frames) * progress)
        done = True
    finally:
        if not done:
            out.delete()
        for l in hidden:
            l.set_visible(True)
        anim(image, "frame:%d" % cur)

    if scale != 100:
        out.scale(max(1, round(w * scale / 100)), max(1, round(h * scale / 100)))

    # formats des réseaux : bandes autour (transparentes ; fond en vidéo)
    if aspect:
        cw, ch = out.get_width(), out.get_height()
        if cw / ch > aspect:
            nw, nh = cw, round(cw / aspect)
        else:
            nw, nh = round(ch * aspect), ch
        nw += nw % 2
        nh += nh % 2
        out.resize(nw, nh, (nw - cw) // 2, (nh - ch) // 2)
        for layer, _d in result:
            layer.resize_to_image_size()

    return out, result


# ─── PNG / APNG / planche (écrits ici : pas de dépendance) ──────────────

def _chunk(kind, data):
    c = kind + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def _raw(rgba, w, h):
    stride = w * 4
    return b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(h))


@contextlib.contextmanager
def safe_open(path, mode="wb", **kw):
    """Écrit à côté puis remplace : une écriture interrompue (disque plein…)
    ne laisse pas de fichier tronqué et garde l'ancien."""
    path = os.path.realpath(path)
    part = path + ".part"
    try:
        with open(part, mode, **kw) as f:
            yield f
        os.replace(part, path)
    except BaseException:
        remove_quiet(part)
        raise


def remove_quiet(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def write_png(path, rgba, w, h):
    with safe_open(path) as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(_chunk(b"IDAT", zlib.compress(_raw(rgba, w, h), 6)))
        f.write(_chunk(b"IEND", b""))


def write_apng(path, frames, w, h, fps, loops):
    """frames : [(octets RGBA, durée en images)] ; loops 0 = sans fin."""
    seq = 0
    with safe_open(path) as f:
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


def sheet_json(path):
    """Le JSON de la planche : remplacé avec elle, sinon un nom libre."""
    stem = os.path.splitext(path)[0]
    if os.path.exists(path):
        return stem + ".json"
    return free_path(os.path.dirname(stem), os.path.basename(stem), "json")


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
    meta = {"image": os.path.basename(path), "fps": fps, "frame_width": w, "frame_height": h,
            "columns": cols, "rows": rows, "frames": []}
    for i, rgba in enumerate(cells):
        cx, cy = (i % cols) * w, (i // cols) * h
        for y in range(h):
            o = ((cy + y) * W + cx) * 4
            sheet[o:o + w * 4] = rgba[y * w * 4:(y + 1) * w * 4]
        meta["frames"].append({"x": cx, "y": cy, "w": w, "h": h,
                               "duration_ms": round(1000 / fps)})
        Gimp.progress_update(0.7 + 0.25 * (i + 1) / n)
    side = sheet_json(path)
    write_png(path, bytes(sheet), W, H)
    with safe_open(side, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    return [path, side]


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
    """→ (fichier, image de départ, volume) de la piste son, ou None."""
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
    return info["file"], int(info.get("start", "0") or 0), float(info.get("volume", "1") or 1)


def audio_for_frames(image, frames, fps):
    """Le son des images exportées (morceaux PCM, un par image), ou None."""
    s = sound_info(image)
    if not s or not os.path.exists(s[0]):
        return None
    pcm = decode_audio(s[0])
    if not pcm:
        return None
    start, vol = s[1], s[2]
    frame_bytes = RATE / fps * 4
    out = []
    for f in frames:
        a = int(round((f - start) * frame_bytes / 4)) * 4
        b = int(round((f + 1 - start) * frame_bytes / 4)) * 4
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


def write_video(path, out, frames, fps, fmt, background, quality, audio=None):
    """Essaie les encodeurs du format l'un après l'autre."""
    msg = None
    path = os.path.realpath(path)
    part = path + ".part"               # l'ancienne vidéo reste si l'encodage échoue
    try:
        for name in VIDEO[fmt][0]:
            msg = _write_video(part, out, frames, fps, fmt, background, quality, name, audio)
            if msg is None:
                os.replace(part, path)
                return None
    finally:
        remove_quiet(part)
    return msg


STALL = 60                  # secondes sans aucun progrès : encodage abandonné


def _error_text(encoder, msg):
    err, _ = msg.parse_error()
    return "Vidéo impossible (%s) : %s" % (encoder, err.message)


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
    # jamais bloquant : si l'encodeur échoue, plus rien ne vide la file ;
    # l'attente se fait ici, en surveillant les erreurs
    src.set_property("block", False)
    src.set_property("max-bytes", 0)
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
    bus = pipe.get_bus()
    limit = max(4 * ew * eh * 3, 8 << 20)

    def failed(message):
        pipe.set_state(Gst.State.NULL)
        return message

    def position():
        """Ce qui montre que l'encodage avance."""
        return (src.get_property("current-level-bytes"), sink.query_position(Gst.Format.TIME)[1],
                os.path.getsize(path) if os.path.exists(path) else 0)

    for layer, d in frames:
        data = _flat_frame(layer, w, h, ew, eh, background)
        for _ in range(d):
            buf = Gst.Buffer.new_wrapped(data)
            buf.pts = int(n * Gst.SECOND / fps)
            buf.duration = dur
            last, since = None, time.monotonic()
            while True:
                full = src.get_property("current-level-bytes") > limit
                msg = bus.timed_pop_filtered(20 * Gst.MSECOND if full else 0, Gst.MessageType.ERROR)
                if msg:
                    return failed(_error_text(encoder, msg))
                if not full:
                    break
                now = position()
                if now != last:
                    last, since = now, time.monotonic()
                elif time.monotonic() - since > STALL:
                    return failed("Vidéo impossible (%s) : l'encodage n'avance plus." % encoder)
            if src.emit("push-buffer", buf) != Gst.FlowReturn.OK:
                msg = bus.timed_pop_filtered(Gst.SECOND, Gst.MessageType.ERROR)
                return failed(_error_text(encoder, msg) if msg else
                              "Vidéo impossible (%s) : l'encodage s'est arrêté." % encoder)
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
    last, since = None, time.monotonic()
    while True:
        msg = bus.timed_pop_filtered(200 * Gst.MSECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        if msg:
            break
        now = position()
        if now != last:
            last, since = now, time.monotonic()
        elif time.monotonic() - since > STALL:
            return failed("Vidéo impossible (%s) : l'encodage n'avance plus." % encoder)
    pipe.set_state(Gst.State.NULL)
    if msg.type == Gst.MessageType.ERROR:
        return _error_text(encoder, msg)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return "La vidéo n'a pas pu être écrite."
    return None


# ─── export ─────────────────────────────────────────────────────────────

def export(image, fmt, path, *args, written=None, **kw):
    """→ message d'erreur, ou None. @written reçoit les fichiers écrits."""
    written = [] if written is None else written
    try:
        return _export(image, fmt, path, written, *args, **kw)
    except RuntimeError as e:
        return str(e)
    except OSError as e:
        msg = "L'export a échoué : %s." % (e.strerror or e)
        if written:
            msg += " %d fichier(s) déjà écrit(s)." % len(written)
        return msg


def _export(image, fmt, path, written, choice, scale, loop, quality, background, dither,
            aspect=None, use_camera=True, with_sound=True):
    fps = anim_info(image)[0]
    frames = frames_for(image, choice)
    if not frames:
        return "Aucune image à exporter."
    Gimp.progress_init("Rendu de l'animation")
    out, rendered = render_frames(image, frames, scale, use_camera, aspect)
    try:
        w, h = out.get_width(), out.get_height()
        if fmt in ("gif", "webp"):
            existed = os.path.exists(path)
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
                if not existed:
                    remove_quiet(path)
                return "L'export a échoué (%s)." % FMT[fmt][0]
            written.append(path)
        elif fmt == "apng":
            write_apng(path, [(layer_bytes(l, w, h), d) for l, d in rendered], w, h, fps,
                       0 if loop else 1)
            written.append(path)
        elif fmt == "sheet":
            written += write_sheet(path, [(layer_bytes(l, w, h), d) for l, d in rendered], w, h, fps)
        elif fmt == "png":
            base, ext = os.path.splitext(path)
            n, total = 1, sum(d for _, d in rendered)
            # un même nom libre pour toute la suite : rien n'est remplacé ni mélangé
            stem, k = base, 2
            while any(re.fullmatch(re.escape(os.path.basename(base)) + r"_\d{4,}" +
                                   re.escape(ext or ".png"), f)
                      for f in os.listdir(os.path.dirname(base) or ".")):
                base, k = "%s (%d)" % (stem, k), k + 1
            for layer, dur in rendered:
                rgba = layer_bytes(layer, w, h)
                for _ in range(dur):
                    write_png("%s_%04d%s" % (base, n, ext or ".png"), rgba, w, h)
                    written.append("%s_%04d%s" % (base, n, ext or ".png"))
                    Gimp.progress_update(0.7 + 0.3 * n / total)
                    n += 1
        else:
            audio = audio_for_frames(image, frames, fps) if with_sound else None
            msg = write_video(path, out, rendered, fps, fmt, background, quality, audio)
            if msg:
                return msg
            written.append(path)
    finally:
        out.delete()
    return None


def export_dialog(image):
    GimpUi, Gtk = _ui()
    GimpUi.init("chopgimp_animation")
    fps, start, end, length, _ = anim_info(image)

    d = GimpUi.Dialog(title="Exporter l'animation", role="chopgimp-anim-export")
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Exporter", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)

    fmt = Gtk.ComboBoxText()
    for k, l, _e in FORMATS:
        fmt.append(k, l)
    fmt.set_active_id("mp4")

    f = image.get_file()
    base = os.path.splitext(f.get_basename())[0] if f else "animation"
    folder = f.get_parent().get_path() if f and f.get_parent() else GLib.get_user_special_dir(
        GLib.UserDirectory.DIRECTORY_VIDEOS) or GLib.get_home_dir()
    name = Gtk.Entry(text=base + ".mp4")
    where = Gtk.FileChooserButton(title="Dossier", action=Gtk.FileChooserAction.SELECT_FOLDER)
    where.set_current_folder(folder)

    rng = Gtk.ComboBoxText()
    rng.append("play", "Plage de lecture (images %d à %d)" % (start + 1, end + 1))
    rng.append("all", "Toute l'animation (images 1 à %d)" % length)
    sc = scenes(image)
    if sc:
        rng.append("scenes", "Toutes les scènes, dans l'ordre (%d)" % len(sc))
        for i, (a, b, n) in enumerate(sc):
            rng.append("scene:%d" % i, "Scène « %s » (images %d à %d)" % (n, a + 1, b + 1))
    rng.set_active_id("play")

    aspect = Gtk.ComboBoxText()
    for k, l, _v in ASPECTS:
        aspect.append(k, l)
    aspect.set_active_id("orig")

    scale = Gtk.SpinButton.new_with_range(5, 400, 5)
    scale.set_value(100)
    quality = Gtk.SpinButton.new_with_range(1, 100, 1)
    quality.set_value(85)
    loop = Gtk.CheckButton(label="Lire en boucle")
    loop.set_active(True)
    dither = Gtk.CheckButton(label="Tramage (dégradés plus doux en GIF)")
    dither.set_active(True)
    has_cam = camera(image, start) is not None
    use_cam = Gtk.CheckButton(label="Cadrer avec la caméra")
    use_cam.set_active(has_cam)
    use_cam.set_sensitive(has_cam)
    has_sound = sound_info(image) is not None
    sound = Gtk.CheckButton(label="Avec le son")
    sound.set_active(has_sound)
    bg = GimpUi.ColorButton.new("Fond de la vidéo", 60, 20, Gegl.Color.new("white"),
                                GimpUi.ColorAreaType.FLAT)

    info = Gtk.Label(xalign=0.0)
    info.set_line_wrap(True)
    info.get_style_context().add_class("dim-label")

    def on_fmt(_w):
        k = fmt.get_active_id()
        root = os.path.splitext(name.get_text())[0] or base
        name.set_text(root + FMT[k][1])
        video = k in VIDEO
        loop.set_sensitive(k in ("gif", "webp", "apng"))
        dither.set_sensitive(k == "gif")
        bg.set_sensitive(video)
        sound.set_sensitive(video and has_sound)
        quality.set_sensitive(k == "webp" or video)
        info.set_text({
            "gif": "256 couleurs, transparence tout ou rien ; lu partout.",
            "webp": "Couleurs complètes et transparence ; navigateurs récents.",
            "apng": "Sans perte, transparence complète ; navigateurs récents.",
            "png": "Un fichier par image : nom_0001.png, nom_0002.png…",
            "sheet": "Toutes les images en grille dans un PNG, et un JSON (positions, durées) "
                     "pour les moteurs de jeu.",
            "mp4": "H.264 : lu par tous les lecteurs, téléphones et réseaux sociaux.",
            "mp4av1": "AV1 : même qualité pour un fichier plus léger ; lecteurs récents.",
            "webm": "VP9 : pour les pages web.",
            "webmav1": "AV1 en WebM : pour le web, fichier léger ; navigateurs récents.",
        }[k] + " Les calques de brouillon ne sont jamais exportés.")
    fmt.connect("changed", on_fmt)
    on_fmt(None)

    box.pack_start(form_grid([("Format", fmt), ("Nom", name), ("Dossier", where),
                              ("Images", rng), ("Cadre", aspect), ("Taille (%)", scale),
                              ("Qualité", quality), ("Fond (vidéo)", bg), ("", use_cam),
                              ("", sound), ("", loop), ("", dither)]), False, False, 0)
    box.pack_start(info, False, False, 0)
    d.show_all()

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
        args = (fmt.get_active_id(), path, rng.get_active_id(), scale.get_value_as_int(),
                loop.get_active(), quality.get_value_as_int(), bg.get_color(), dither.get_active(),
                a, use_cam.get_active(), sound.get_active())
        d.destroy()
        return args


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


def import_files(paths, fps):
    """Un GIF / WebP / PNG animé, ou une séquence d'images → nouvelle image
    avec un calque animé."""
    paths = sorted(paths, key=lambda p: [int(t) if t.isdigit() else t.lower()
                                         for t in re.split(r"(\d+)", os.path.basename(p))])
    image, apng_delays = (None, None)
    if len(paths) == 1 and paths[0].lower().endswith((".png", ".apng")):
        image, apng_delays = import_apng(paths[0])
    if image is None:
        image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(paths[0]))
    if image is None:
        return None, "Impossible d'ouvrir %s." % os.path.basename(paths[0])
    try:
        return _import_layers(image, apng_delays, paths, fps)
    except Exception:           # pas d'image à moitié importée laissée ouverte
        image.delete()
        raise


def _import_layers(image, apng_delays, paths, fps):
    image.undo_disable()
    bad = []
    if len(paths) > 1:
        # séquence : chaque fichier devient un calque (au-dessus du précédent)
        for i, p in enumerate(paths[1:]):
            try:
                layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, image,
                                             Gio.File.new_for_path(p))
            except GLib.Error:
                layer = None
            if layer is None:
                bad.append(os.path.basename(p))
            else:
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
        fps = max(1, min(60, round(1000 / min(known))))
    durations = [max(1, round((d or 1000 / fps) * fps / 1000)) for d in delays]

    group = Gimp.GroupLayer.new(image, os.path.splitext(os.path.basename(paths[0]))[0])
    image.insert_layer(group, None, 0)
    for l in reversed(layers):
        image.reorder_item(l, group, 0)
        # « Image 3 (100ms) (combine) » → « Image 3 »
        l.set_name(re.sub(r"\s*\((\d+\s*ms|combine|replace)\)", "", l.get_name()).strip() or "Image")
        l.set_visible(True)
    image.undo_enable()

    anim(image, "settings:%g:0:%d:0" % (fps, max(0, sum(durations) - 1)))
    anim(image, "from-layers:" + ",".join(str(d) for d in durations), item=group)
    anim(image, "frame:0")
    image.set_selected_layers([group])
    if bad:
        Gimp.message("Import de l'animation : %d fichier(s) illisible(s), sans image à leur place : %s"
                     % (len(bad), ", ".join(bad[:8])))
    return image, None


def import_dialog():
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
    box.show_all()
    d.set_extra_widget(box)

    resp = d.run()
    files = d.get_filenames() if resp == Gtk.ResponseType.OK else []
    rate = fps.get_value_as_int()
    d.destroy()
    return files, rate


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
            p.add_string_argument("range", "Images", "play, all, scenes, scene:N (vide : whole)",
                                  "", _flags())
            p.add_string_argument("aspect", "Cadre", "orig 1:1 9:16 16:9 4:5", "orig", _flags())
        return p

    def run(self, procedure, run_mode, image, drawables, config, data):
        name = procedure.get_name()
        inter = run_mode == Gimp.RunMode.INTERACTIVE

        if name == "chopgimp-anim-import":
            if inter:
                files, rate = import_dialog()
            else:
                files = [f for f in config.get_property("files").split("|") if f]
                rate = config.get_property("fps")
            if not files:
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            Gimp.progress_init("Import de l'animation")
            img, msg = import_files(files, rate)
            if msg:
                return fail(procedure, msg)
            if inter:
                Gimp.Display.new(img)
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

        if inter:
            args = export_dialog(image)
            if args == "cancel":
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        else:
            choice = config.get_property("range") or ("all" if config.get_property("whole") else "play")
            a = dict((k, v) for k, _l, v in ASPECTS).get(config.get_property("aspect") or "orig")
            args = (config.get_property("format"), config.get_property("path"), choice,
                    config.get_property("scale"), True, 85, Gegl.Color.new("white"), True,
                    a, True, True)
            if args[0] not in FMT or not args[1]:
                return fail(procedure, "Format ou fichier invalide.")
        written = []
        msg = export(image, *args, written=written)
        Gimp.displays_flush()
        if msg:
            return fail(procedure, msg)
        if inter:
            Gimp.message("Animation exportée : %s" % (
                "%s … %s (%d images)" % (written[0], os.path.basename(written[-1]), len(written))
                if args[0] == "png" and len(written) > 1 else "\n".join(written) or args[1]))
        return ok(procedure)


if __name__ == "__main__":
    Gimp.main(ChopGimpAnimation.__gtype__, sys.argv)
