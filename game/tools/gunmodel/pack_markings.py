"""De-cal helpers shared by the pack gun builders: markings on the +Z side of a gun.

The atlas DECAL band holds a 188 x 50 pixel plate at (4..192, 449..499) with the gun name,
maker line and serial, and a 60 x 9 pixel calibre mark at (256..316, 452..461)."""
from gunlib import add_quad_decal


def decal(mb, x0, x1, y0, y1, z, px0, px1, py_top=449, py_bot=499):
    """Marking plate on the +Z side: atlas pixel box (px0..px1, py_top..py_bot)."""
    add_quad_decal(mb, (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z),
                   ((px0, py_bot), (px1, py_bot), (px1, py_top), (px0, py_top)))


def cal_decal(mb, x0, x1, y0, y1, z):
    decal(mb, x0, x1, y0, y1, z, 256, 316, 452, 461)
