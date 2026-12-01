"""Stage the pinned Windows irregular PackingSolver executable for GOKWORKS."""

from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from modules.nesting.packing_solver import EXECUTABLE, EXECUTABLE_SHA256, REVISION


ARCHIVE = ROOT/'packaging'/'dependencies'/f'packingsolver-irregular-{REVISION[:7]}-win-x64.zip'
EXECUTABLE_LIMIT = 16 * 1024 * 1024
DESTINATION = ROOT/'packaging'/'vendor'/'packingsolver'


def fetch_packingsolver(destination=DESTINATION):
    target = Path(destination)/EXECUTABLE
    if target.is_file() and sha256(target.read_bytes()).hexdigest()==EXECUTABLE_SHA256:
        return target

    try:
        with ZipFile(ARCHIVE) as bundle, bundle.open(EXECUTABLE) as entry:
            binary = entry.read(EXECUTABLE_LIMIT+1)
    except (OSError, KeyError, BadZipFile) as error:
        raise RuntimeError(f'PackingSolver {REVISION[:7]} arşivi okunamadı. {ARCHIVE}') from error
    if len(binary)>EXECUTABLE_LIMIT or sha256(binary).hexdigest()!=EXECUTABLE_SHA256:
        raise ValueError('PackingSolver yürütülebilir dosyasının özeti uyuşmuyor.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='packingsolver-stage-',dir=target.parent) as folder:
        staged = Path(folder)/EXECUTABLE
        staged.write_bytes(binary)
        staged.replace(target)
    return target


if __name__ == '__main__':
    print(fetch_packingsolver())
