#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp 4.4.0 — lecteur du son de l'animation (lancé et arrêté par GIMP
pendant la lecture, voir app/core/chopgimp-animation-rig.c).

  chopgimp_audio_play.py FICHIER DÉBUT VOLUME

DÉBUT en secondes : positif, on saute dans le son ; négatif, le son
commence plus tard (silence d'abord).
"""
import signal
import sys
import time

import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst, GLib


def main():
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
    stopped = [False]

    def stop(*_a):
        stopped[0] = True
        player.set_state(Gst.State.NULL)
        loop.quit()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    bus = player.get_bus()
    bus.add_signal_watch()
    bus.connect("message::eos", stop)
    bus.connect("message::error", stop)

    if start < 0:
        # par tranches : l'arrêt pendant le silence arrête vraiment
        end = time.monotonic() - start
        while not stopped[0] and time.monotonic() < end:
            time.sleep(max(0.0, min(0.05, end - time.monotonic())))
        start = 0.0
    if stopped[0]:
        return 0
    player.set_state(Gst.State.PAUSED)
    player.get_state(5 * Gst.SECOND)
    if start > 0:
        player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE,
                           int(start * Gst.SECOND))
    # GLib laisse passer les signaux toutes les 100 ms
    GLib.timeout_add(100, lambda: True)
    if not stopped[0]:
        player.set_state(Gst.State.PLAYING)
    if not stopped[0]:
        loop.run()
    player.set_state(Gst.State.NULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
