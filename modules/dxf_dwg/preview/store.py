"""Preview snapshots on disk, so a part seen before shows at once after a restart.

The in-memory PreviewCache forgets everything when the application closes; the
native flat export behind a 2D preview costs seconds per part. Entries are keyed
exactly like PreviewCache (request + source and output file revisions), so an
edited or re-saved part never matches an old entry. They remain "last read"
snapshots: production review still re-reads live CAD (ui.start_export).

Format: magic, a JSON header and raw little-endian arrays. Nothing is unpickled
or executed on load; a damaged or foreign file is ignored and removed.
"""

import hashlib
import json
import os
import struct
from pathlib import Path

import numpy as np

from .models import Flat, Mesh, Payload, Stroke

MAGIC = b'GWPREV01'
SUFFIX = '.gwp'


def _tuples(value):
    """JSON lists back to the tuples the payload uses (revision, info, bounds)."""
    if isinstance(value, list):
        return tuple(_tuples(item) for item in value)
    return value


def _source_tag(source):
    return hashlib.sha256(str(source).casefold().encode('utf-8')).hexdigest()[:16]


class SnapshotStore:
    def __init__(self, folder, maximum=100 * 1024 * 1024, entry_limit=16 * 1024 * 1024):
        self.folder = Path(folder)
        self.maximum, self.entry_limit = maximum, entry_limit

    def path(self, key):
        request = key[0]
        digest = hashlib.sha256(repr(key).encode('utf-8')).hexdigest()[:32]
        return self.folder / f'{_source_tag(request.source)}-{digest}{SUFFIX}'

    def save(self, key, payload):
        try:
            data = self._encode(key, payload)
            if data is None or len(data) > self.entry_limit:
                return
            self.folder.mkdir(parents=True, exist_ok=True)
            target = self.path(key)
            temporary = target.with_name(target.name + '.tmp')
            temporary.write_bytes(data)
            os.replace(temporary, target)
            self._prune()
        except OSError:
            pass  # a cache: a full or read-only disk only costs the speed-up

    def load(self, key):
        target = self.path(key)
        try:
            data = target.read_bytes()
        except OSError:
            return None
        try:
            payload = self._decode(key, data)
        except Exception:
            payload = None
        if payload is None:
            target.unlink(missing_ok=True)
            return None
        try:
            os.utime(target)  # recently used entries survive pruning
        except OSError:
            pass
        return payload

    def discard_source(self, source):
        try:
            for path in self.folder.glob(f'{_source_tag(source)}-*{SUFFIX}'):
                path.unlink(missing_ok=True)
        except OSError:
            pass

    def _prune(self):
        entries = []
        for path in self.folder.glob('*' + SUFFIX):
            try:
                info = path.stat()
            except OSError:
                continue
            entries.append((info.st_mtime, info.st_size, path))
        total = sum(size for _, size, _ in entries)
        if total <= self.maximum:
            return
        for _, size, path in sorted(entries):
            path.unlink(missing_ok=True)
            total -= size
            if total <= self.maximum * .8:
                break

    @staticmethod
    def _encode(key, payload):
        mesh, flat = payload.mesh, payload.flat
        if flat is None or not flat.strokes:
            return None
        points = np.asarray([coordinate for stroke in flat.strokes for point in stroke.points for coordinate in point],
                            dtype='<f8')
        blobs = (mesh.positions, mesh.normals, mesh.edges, mesh.colours, points.tobytes())
        header = dict(
            key=repr(key), source=payload.source, configuration=payload.configuration,
            info=payload.info, revision=payload.revision, warnings=payload.warnings,
            mesh=dict(bounds=mesh.bounds, triangles=mesh.triangles, origin=mesh.origin),
            flat=dict(bounds=flat.bounds, description=flat.description, cut_length=flat.cut_length,
                      warnings=flat.warnings,
                      strokes=[(s.color, s.layer, s.bend, len(s.points), len(s.points[0]) if s.points else 2)
                               for s in flat.strokes]),
            blobs=[len(blob) for blob in blobs])
        encoded = json.dumps(header, ensure_ascii=False).encode('utf-8')
        return MAGIC + struct.pack('<I', len(encoded)) + encoded + b''.join(blobs)

    @staticmethod
    def _decode(key, data):
        if not data.startswith(MAGIC):
            return None
        (length,) = struct.unpack_from('<I', data, len(MAGIC))
        start = len(MAGIC) + 4
        header = json.loads(data[start:start + length].decode('utf-8'))
        if header.get('key') != repr(key):
            return None
        offset, blobs = start + length, []
        for size in header['blobs']:
            if type(size) is not int or size < 0 or offset + size > len(data):
                return None
            blobs.append(data[offset:offset + size]); offset += size
        if offset != len(data):
            return None
        positions, normals, edges, colours, raw_points = blobs
        values = np.frombuffer(raw_points, dtype='<f8').tolist()
        strokes, cursor = [], 0
        for color, layer, bend, count, width in header['flat']['strokes']:
            size = count * width
            chunk = values[cursor:cursor + size]; cursor += size
            if len(chunk) != size:
                return None
            strokes.append(Stroke(tuple(tuple(chunk[i:i + width]) for i in range(0, size, width)),
                                  color, layer, bool(bend)))
        if cursor != len(values):
            return None
        m, f = header['mesh'], header['flat']
        mesh = Mesh(positions, normals, edges, _tuples(m['bounds']), int(m['triangles']), _tuples(m['origin']), colours)
        flat = Flat(tuple(strokes), _tuples(f['bounds']), f['description'], f['cut_length'], _tuples(f['warnings']))
        return Payload(header['source'], header['configuration'], mesh, flat, _tuples(header['info']),
                       _tuples(header['revision']), _tuples(header['warnings']))
