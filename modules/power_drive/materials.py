"""Material tables used by several applications."""

# Tensile strength Rm · kg/mm² for wire drawing and cold rolling.
TENSILE = {
    'Çelik St37': 37, 'Çelik St42': 42, 'Çelik St50': 50, 'Çelik St60': 60, 'Çelik St70': 70,
    'Paslanmaz çelik': 60, 'Bakır': 23, 'Soğuk çekilmiş bakır': 37, 'Bronz': 43,
    'Fosfor bronzu': 60, 'Alüminyum bronzu': 92,
}
OWN = 'Kendi değerim'

# Bulk materials: γ ≈ specific weight · kN/m³ (≈ 10 × t/m³), repose angle β°,
# screw-conveyor resistance w, bucket-elevator scooping class, elevator bucket fill,
# screw-conveyor fill %, heavy/abrasive group for screw speeds and pitch.
BULK = {
    #                          γ     β   w    cls fill screw% heavy
    'Kuru kum':               (15,   30, 4,   3, .7,  25, True),
    'Çimento':                (12.5, 35, 4,   4, .7,  32, True),
    'Kuru kil, küçük parçalı': (13,  40, 4,   4, .7,  32, False),
    'Çakıl':                  (17,   30, 4,   5, .6,  13, True),
    'Kuru toprak':            (12,   30, 4,   4, .7,  13, True),
    'Döküm kumu':             (13,   30, 4,   3, .8,  32, False),
    'Kül, kuru':              (5,    40, 4,   1, .8,  25, True),
    'Kireçtaşı, küçük parçalı': (14, 30, 4,   1, .7,  32, False),
    'Kok':                    (4.5,  35, 4,   5, .6,  13, True),
    'Buğday unu':             (5.5,  49, 3,   1, .8,  40, False),
    'Yulaf':                  (4.5,  28, 2.5, 2, .7,  40, False),
    'Talaş':                  (2.5,  30, 4,   2, .7,  32, False),
    'Buğday':                 (7.5,  25, 2.5, 2, .7,  40, False),
    'Demir cevheri':          (23,   30, 4,   5, .5,  13, True),
    'Kömür, tuvenan':         (7,    35, 4,   5, .6,  13, True),
    'Kırma taş':              (18,   35, 3,   5, .6,  25, True),
}
BULK_NAMES = tuple(BULK)


def bulk(name):
    gamma, repose, w, cls, fill, screw_fill, heavy = BULK[name]
    return dict(gamma=gamma, repose=repose, w=w, cls=cls, fill=fill, screw_fill=screw_fill, heavy=heavy)
