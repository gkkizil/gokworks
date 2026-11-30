"""Reference-preserving SolidWorks file naming with Pack and Go."""

CAD_TYPES = {'.sldprt': 'Parça', '.sldasm': 'Montaj', '.slddrw': 'Teknik resim'}


class Cancelled(Exception):
    pass
