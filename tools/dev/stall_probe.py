#!/usr/bin/env python3
"""ChopGimp 4.5.10 — sonde de blocage de la boucle principale (banc sans écran).

  stall_probe.py <dossier du banc> <action> [<action>…]

Chaque action ChopGimp (org.gtk.Actions.Activate) est lancée dans un fil à
part ; pendant qu'elle s'exécute, l'autre connexion appelle sans arrêt
org.gtk.Actions.List, servi par la boucle principale comme le « ping » du
compositeur. La plus longue attente d'une réponse = le plus long blocage.
Sortie : « <action> <durée de l'action en ms> <blocage max en ms> <heure> ».
"""
import os
import sys
import threading
import time

from gi.repository import Gio, GLib

H = sys.argv[1]
ADDR = open(os.path.join(H, "bus")).read().strip()
FLAGS = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
PATH, IFACE = "/org/cen_na/ChopGimp", "org.gtk.Actions"


def connect():
    return Gio.DBusConnection.new_for_address_sync(ADDR, FLAGS, None, None)


probe = connect()
owner = probe.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                        "GetNameOwner", GLib.Variant("(s)", ("org.cen_na.ChopGimp.UI",)),
                        None, Gio.DBusCallFlags.NONE, 10000, None).unpack()[0]


def ping():
    t = time.monotonic()
    probe.call_sync(owner, PATH, IFACE, "List", None, None, Gio.DBusCallFlags.NONE, 600000, None)
    return time.monotonic() - t


for name in sys.argv[2:]:
    ping()
    done = threading.Event()

    def run(n=name):
        try:
            connect().call_sync(owner, PATH, IFACE, "Activate",
                                GLib.Variant("(sava{sv})", (n, [], {})),
                                None, Gio.DBusCallFlags.NONE, 600000, None)
        finally:
            done.set()

    t0 = time.monotonic()
    threading.Thread(target=run, daemon=True).start()
    worst = 0.0
    while not done.is_set():
        worst = max(worst, ping())
        time.sleep(0.02)
    dur = time.monotonic() - t0
    # l'action rend la main : derniers travaux différés (rendu, vignettes)
    t1 = time.monotonic()
    while time.monotonic() - t1 < 5:
        worst = max(worst, ping())
        time.sleep(0.02)
    print("%s %d %d %s" % (name, dur * 1000, worst * 1000, time.strftime("%H:%M:%S")), flush=True)
