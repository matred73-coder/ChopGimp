# ChopGimp — scènes du banc tools/dev/bench-anim.sh (A4 animé 300/150 dpi, témoin).
# Lancer avec gimp-console : -b "exec(open('tools/dev/make_anim_xcf.py').read())"
import os, traceback
from gi.repository import Gimp, Gio, Gegl
OUT = os.path.expanduser("~/.cache/chopgimp-dev/prof")
log = open(os.path.join(OUT, "make_anim_xcf.log"), "w")
def run(proc, **kw):
    p = Gimp.get_pdb().lookup_procedure(proc); c = p.create_config()
    for k, v in kw.items(): c.set_property(k, v)
    return p.run(c)
def acmd(im, c, item=None):
    r = run("chopgimp-animation-command", image=im, item=item, command=c)
    v = r.index(2) if r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    log.write("%s -> %s\n" % (c, v)); return v
def col(r, g, b):
    c = Gegl.Color.new("black"); c.set_rgba(r, g, b, 1); return c
for name, w, h, anim in (("a4-300-anim.xcf", 3508, 2480, True), ("a4-150-anim.xcf", 1754, 1240, True),
                         ("a4-300-plain.xcf", 3508, 2480, False)):
    try:
        im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", w, h, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_background(col(1, 1, 1)); bg.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(col(0.9, 0.2, 0.1))
        r = w // 12
        if anim:
            gid = acmd(im, "new"); grp = Gimp.Item.get_by_id(int(gid))
            acmd(im, "settings:12:0:52:0")
            cell = grp.get_children()[0]
        else:
            cell = Gimp.Layer.new(im, "Rond", w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(cell, None, 0); cell.fill(Gimp.FillType.TRANSPARENT)
        im.select_ellipse(Gimp.ChannelOps.REPLACE, w // 4, h // 3, 2 * r, 2 * r)
        cell.edit_fill(Gimp.FillType.FOREGROUND); Gimp.Selection.none(im)
        if anim:
            acmd(im, "record-affine:0:1:0:0:1:0.5:0", grp)
            acmd(im, "record-affine:26:1:0:0:1:%d:%d" % (w // 3, h // 4), grp)
            acmd(im, "record-affine:52:1:0:0:1:%d:%d" % (-w // 6, -h // 5), grp)
            acmd(im, "frame:0")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(os.path.join(OUT, name)), None)
        log.write("saved %s\n" % name)
    except Exception:
        log.write(traceback.format_exc())
log.close()
Gimp.get_pdb().lookup_procedure("gimp-quit").run(Gimp.get_pdb().lookup_procedure("gimp-quit").create_config())
