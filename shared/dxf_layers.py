"""DXF layer naming rules shared by importers (no ezdxf, no Qt).

Bend lines from SOLIDWORKS and other CAD exports sit on layers named like
BEND, BEND_LINES, BÜKÜM. They are not cut contours: DFM keeps them as bend
lines and Nesting leaves them out of the contour (or marks them, on request).
"""

BEND_LAYER_WORDS = ('BEND', 'BUKUM', 'BÜKÜM', 'BÜKUM', 'BUKÜM')


def is_bend_layer(name):
    upper = str(name).upper()
    return any(word in upper for word in BEND_LAYER_WORDS)
