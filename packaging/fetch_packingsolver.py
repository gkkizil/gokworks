"""Stage the pinned Windows irregular PackingSolver executable for GOKWORKS."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from modules.nesting.packing_solver import EXECUTABLE, EXECUTABLE_SHA256, REVISION


ASSET_ID = '810290037'
ASSET_SHA256 = '18d0019e8484c2b22f3d39f59daf7c1386d23bb8834d4da9f756969032be82ba'
ARCHIVE_LIMIT = 24 * 1024 * 1024
DESTINATION = ROOT/'packaging'/'vendor'/'packingsolver'


def fetch_packingsolver(destination=DESTINATION):
    target = Path(destination)/EXECUTABLE
    if target.is_file() and sha256(target.read_bytes()).hexdigest()==EXECUTABLE_SHA256:
        return target

    sources = (f'https://api.github.com/repos/fontanf/packingsolver/releases/assets/{ASSET_ID}',
               'https://github.com/fontanf/packingsolver/releases/download/latest/packingsolver-windows-x64.zip')
    for url in sources:
        try:
            request = Request(url,headers={'User-Agent':'GOKWORKS','Accept':'application/octet-stream'})
            with urlopen(request,timeout=30) as response:
                archive = response.read(ARCHIVE_LIMIT+1)
        except OSError as error:
            print(f'PackingSolver {REVISION[:7]} alınamadı: {error}',file=sys.stderr)
            continue
        if (len(archive)>ARCHIVE_LIMIT or sha256(archive).hexdigest()!=ASSET_SHA256):
            continue
        with ZipFile(BytesIO(archive)) as zipped:
            binary = zipped.read(f'packingsolver-windows-x64/{EXECUTABLE}')
        if sha256(binary).hexdigest()!=EXECUTABLE_SHA256:
            raise ValueError('PackingSolver yürütülebilir dosyasının özeti uyuşmuyor.')
        target.parent.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(prefix='packing-download-',dir=target.parent) as folder:
            staged = Path(folder)/EXECUTABLE
            staged.write_bytes(binary)
            staged.replace(target)
        return target
    return None


if __name__ == '__main__':
    executable = fetch_packingsolver()
    if executable is None:
        raise SystemExit(f'Doğrulanmış PackingSolver {REVISION[:7]} arşivi bulunamadı.')
    print(executable)
