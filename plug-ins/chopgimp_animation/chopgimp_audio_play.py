#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp 4.4.0 — lecteur du son de l'animation (lancé et arrêté par GIMP
pendant la lecture, voir app/core/chopgimp-animation-rig.c).

  chopgimp_audio_play.py FICHIER DÉBUT VOLUME

DÉBUT en secondes : positif, on saute dans le son ; négatif, le son
commence plus tard (silence d'abord).

4.6.0 (6.3) : chopgimp_audio_play.py --wav SOURCE DESTINATION
décode le son (MP3, FLAC, M4A…) en WAV mono 16 kHz pour Rhubarb Lip Sync
(app/core/chopgimp-animation-auto.c).

4.6.0 (8.1) : chopgimp_audio_play.py --serve FICHIER VOLUME
reste ouvert pendant le glisser de la tête de lecture : chaque ligne
« TEMPS DURÉE » (secondes) lue sur l'entrée joue ce court extrait.
"""
import signal
import sys
import time

import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst, GLib


def to_wav(src, dst):
    """Le son → WAV PCM 16 bits mono 16 kHz (0 : réussi)."""
    import wave
    Gst.init(None)
    pipe = Gst.parse_launch(
        "filesrc name=src ! decodebin ! audioconvert ! audioresample ! "
        "audio/x-raw,format=S16LE,channels=1,rate=16000,layout=interleaved ! "
        "appsink name=sink sync=false")
    pipe.get_by_name("src").set_property("location", src)
    sink = pipe.get_by_name("sink")
    pipe.set_state(Gst.State.PLAYING)
    chunks = []
    while True:
        sample = sink.emit("try-pull-sample", 10 * Gst.SECOND)
        if sample is None:
            break
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if ok:
            chunks.append(bytes(info.data))
            buf.unmap(info)
    pipe.set_state(Gst.State.NULL)
    if not chunks:
        sys.stderr.write("Ce fichier son ne peut pas être lu.\n")
        return 1
    w = wave.open(dst, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(16000)
    w.writeframes(b"".join(chunks))
    w.close()
    return 0


def serve(path, volume):
    """Extraits courts à la demande (glisser de la tête de lecture)."""
    Gst.init(None)
    player = Gst.ElementFactory.make("playbin", None)
    if player is None:
        return 1
    player.set_property("uri", Gst.filename_to_uri(path))
    player.set_property("volume", max(0.0, min(4.0, volume)))
    player.set_state(Gst.State.PAUSED)
    player.get_state(5 * Gst.SECOND)
    loop = GLib.MainLoop()
    pause = [0]

    def stop(*_a):
        player.set_state(Gst.State.NULL)
        loop.quit()
        return False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def silence():
        pause[0] = 0
        player.set_state(Gst.State.PAUSED)
        return False

    def play(t, dur):
        if pause[0]:
            GLib.source_remove(pause[0])
        player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE,
                           int(max(0.0, t) * Gst.SECOND))
        player.set_state(Gst.State.PLAYING)
        pause[0] = GLib.timeout_add(max(20, int(dur * 1000)), silence)
        return False

    def reader():
        # un fil (portable : Windows n'a pas de veille sur l'entrée) ;
        # seul le dernier extrait demandé compte
        for line in sys.stdin:
            try:
                t, dur = (float(v) for v in line.split()[:2])
            except ValueError:
                continue
            GLib.idle_add(play, t, dur)
        GLib.idle_add(stop)

    import threading
    threading.Thread(target=reader, daemon=True).start()
    GLib.timeout_add(100, lambda: True)
    loop.run()
    return 0


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--wav":
        return to_wav(sys.argv[2], sys.argv[3])
    if len(sys.argv) == 4 and sys.argv[1] == "--serve":
        return serve(sys.argv[2], float(sys.argv[3]))
    if len(sys.argv) < 4:
        return 1
    path, start, volume = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    Gst.init(None)
    player = Gst.ElementFactory.make("playbin", None)
    if player is None:
        return 1
    player.set_property("uri", Gst.filename_to_uri(path))
    player.set_property("volume", max(0.0, min(4.0, volume)))
    loop = GLib.MainLoop()

    def stop(*_a):
        player.set_state(Gst.State.NULL)
        loop.quit()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    bus = player.get_bus()
    bus.add_signal_watch()
    bus.connect("message::eos", stop)
    bus.connect("message::error", stop)

    if start < 0:
        time.sleep(-start)
        start = 0.0
    player.set_state(Gst.State.PAUSED)
    player.get_state(5 * Gst.SECOND)
    if start > 0:
        player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE,
                           int(start * Gst.SECOND))
    player.set_state(Gst.State.PLAYING)
    # GLib laisse passer les signaux toutes les 100 ms
    GLib.timeout_add(100, lambda: True)
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
