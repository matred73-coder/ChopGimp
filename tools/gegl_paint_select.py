#!/usr/bin/env python3
"""
ChopGimp 4.5.13 — GEGL avec gegl:paint-select, pour Windows et macOS.

L'outil « Sélection rapide » n'existe que si GEGL a cette opération, rangée
dans ses opérations expérimentales (« workshop »), non compilées par défaut.
On active l'option en ne gardant que paint-select : comme le Flatpak, qui
retire les autres après coup (tools/make_manifest.py).

Usage : gegl_paint_select.py <sources de GEGL 0.4.72>   (avant « meson setup »)
"""
import os
import re
import sys

MESON = """# ChopGimp : paint-select seul (tools/gegl_paint_select.py)
if not maxflow.found()
  error('maxflow introuvable : ChopGimp perdrait la Sélection rapide')
endif

gegl_operations += shared_module('paint-select',
  'paint-select.cc',
  include_directories: [ rootInclude, geglInclude, seamlessInclude, ],
  dependencies: gegl_operations_common_deps + maxflow,
  link_with: [
    gegl_lib,
  ],
  name_prefix: '',
  install: true,
  install_dir: get_option('libdir') / api_name,
)
"""


def main(gegl):
    opts = os.path.join(gegl, "meson_options.txt")
    text = open(opts, encoding="utf-8").read()
    new, n = re.subn(r"(option\('workshop',\s*type: 'boolean',\s*value: )'false'", r"\1'true'", text)
    if n != 1:
        sys.exit("option « workshop » introuvable dans " + opts)
    source = os.path.join(gegl, "operations", "workshop", "external", "paint-select.cc")
    if not os.path.isfile(source):
        sys.exit("absent : " + source)
    with open(opts, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    # dans external/ : gegl-op.h relit paint-select.cc depuis son dossier
    for path, content in ((("meson.build",), "subdir('external')\n"),
                          (("external", "meson.build"), MESON)):
        with open(os.path.join(gegl, "operations", "workshop", *path), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(content)
    print("GEGL : paint-select activé")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
