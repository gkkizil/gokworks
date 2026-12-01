"""Check five pinned vendor API surfaces and compile all shipping C# bridges.

Windows + .NET Framework required. No SOLIDWORKS license/session is needed.
Downloaded interops are test inputs, never application runtime dependencies.
"""

import argparse
import ast
from collections import defaultdict
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
YEARS = tuple(range(2022, 2027))


def checked_bytes(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('API reference SHA256 does not match the pinned input')
    return data


def stage(origin, cache):
    """Hash-check the archive and both selected DLLs, including cached inputs."""
    folder = cache/'references'/str(origin['year'])
    folder.mkdir(parents=True, exist_ok=True)
    if all((folder/f['name']).is_file() for f in origin['files']):
        for item in origin['files']:
            checked_bytes((folder/item['name']).read_bytes(), item['sha256'])
        return folder
    archive = cache/f"interop-{origin['version']}.nupkg"
    if not archive.exists():
        with urllib.request.urlopen(origin['url'], timeout=60) as response:
            data = checked_bytes(response.read(), origin['sha256'])
        archive.write_bytes(data)
    data = checked_bytes(archive.read_bytes(), origin['sha256'])
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        for item in origin['files']:
            value = package.read('lib/net20/'+item['name'])
            (folder/item['name']).write_bytes(checked_bytes(value, item['sha256']))
    return folder


def inventory(repository):
    """Conservative inventory: literals, attributes, C# names and enum tokens.

    This is an over-approximation, not Python COM owner/type inference. Owner
    ambiguities and capability-guarded newer members are reviewed in README.
    """
    members, constants, guids = defaultdict(set), defaultdict(set), set()
    for area in ('solidworks', 'modules'):
        for path in sorted((repository/area).rglob('*')):
            if path.suffix not in ('.py', '.cs') or 'tests' in path.parts:
                continue
            relative = path.relative_to(repository).as_posix()
            text = path.read_text(encoding='utf-8-sig')
            if path.suffix == '.py':
                for node in ast.walk(ast.parse(text)):
                    name = (node.attr if isinstance(node, ast.Attribute) else node.value
                            if isinstance(node, ast.Constant) and isinstance(node.value, str) else '')
                    if re.fullmatch(r'[A-Z][A-Za-z0-9]+', name):
                        members[name].add(relative)
            else:
                for name in re.findall(r'\.([A-Z][A-Za-z0-9]+)\b', text):
                    members[name].add(relative)
            for name in re.findall(r'\bsw[A-Z][A-Za-z0-9_]+\b', text):
                constants[name].add(relative)
            guids.update(g.lower() for g in re.findall(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b', text))
    return members, constants, guids


# Optional members without a 2022 equivalent. Both readers reject missing COM
# members before changing CAD; the converted-feature path preflights snapshots.
GUARDED = {
    'BendCalculationTableFile': {'modules/k_factor/apply.py', 'modules/k_factor/sheetmetal_parameters.py'},
    'SheetThickness': {'modules/k_factor/apply.py'},
    'OverrideDefaultBendAllowanceParameters': {'modules/k_factor/apply.py'},
}


def compare(metadata, members, constants, guids):
    errors, records, enums, identities = [], [], [], []
    latest = metadata[2026]['interfaces']
    catalog = defaultdict(list)
    for owner, info in latest.items():
        if owner.startswith('I'):
            for name in info['members']:
                catalog[name].append(owner)
    for name, paths in sorted(members.items()):
        paths = paths - {'solidworks/compatibility.py'}  # capability declaration, not a COM invocation
        if not paths:
            continue
        owners = catalog[name]
        if not owners:
            continue
        stable = []
        for owner in owners:
            baseline = metadata[2022]['interfaces'].get(owner)
            if baseline is None or name not in baseline['members']:
                continue
            expected = baseline['members'][name]
            if all(metadata[y]['interfaces'].get(owner, {}).get('guid') == baseline['guid']
                   and metadata[y]['interfaces'].get(owner, {}).get('members', {}).get(name) == expected
                   for y in YEARS):
                stable.append(owner)
        guarded = bool(not stable and set(paths) <= GUARDED.get(name, set()))
        if not stable and not guarded:
            errors.append('No stable/guarded API: '+name+' in '+', '.join(sorted(paths)))
        records.append(dict(name=name, files=sorted(paths), stable_owners=stable, guarded=guarded))
    for name, paths in sorted(constants.items()):
        values = [metadata[y]['constants'].get(name) for y in YEARS]
        if all(v is None for v in values):
            continue  # enum type names and comments are not enum values
        if values[0] is None or any(v != values[0] for v in values):
            errors.append('Missing/changed constant: '+name)
        enums.append(dict(name=name, values=values, files=sorted(paths)))
    known = {info['guid'].lower(): owner for owner, info in latest.items() if info['guid']}
    for guid in sorted(guids & known.keys()):
        owner = known[guid]
        if any(metadata[y]['interfaces'].get(owner, {}).get('guid', '').lower() != guid for y in YEARS):
            errors.append('Changed interface identity: '+owner)
        identities.append(dict(interface=owner, guid=guid))
    return dict(errors=errors, members=records, constants=enums, identities=identities)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='scratch/cache directory outside the packaged app')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Run this API/compile check on Windows, using Windows PowerShell 5.1')
    cache = args.directory.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    origins = json.loads((HERE/'references.json').read_text(encoding='utf-8'))
    if tuple(o['year'] for o in origins) != YEARS:
        raise ValueError('Reference manifest must cover all five target years')
    powershell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    metadata, compiles = {}, []
    for origin in origins:
        year = origin['year']
        refs = stage(origin, cache)
        output = cache/'checked'/str(year)
        result = subprocess.run([str(powershell), '-NoLogo', '-NoProfile', '-NonInteractive',
            '-File', str(HERE/'inspect.ps1'), '-References', str(refs), '-Output', str(output),
            '-Repository', str(ROOT)], capture_output=True, text=True, errors='replace', timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError(f'{year}: {result.stdout}\n{result.stderr}')
        value = json.loads((output/'metadata.json').read_text(encoding='utf-8-sig'))
        for assembly in value['assemblies']:
            if int(assembly['version'].split('.')[0]) != year-1992:
                raise ValueError(f'{year}: wrong assembly major')
        metadata[year] = value
        compiles.extend(dict(year=year, **row) for row in
                        json.loads((output/'compile.json').read_text(encoding='utf-8-sig')))
        print(f'{year}: vendor API read, three C# hosts compiled', flush=True)
    report = compare(metadata, *inventory(ROOT))
    report.update(references=origins, assemblies={y: metadata[y]['assemblies'] for y in YEARS}, compiles=compiles,
                  scope='Static API signatures/constants/IIDs and C# compilation; no live CAD execution')
    (cache/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{len(report['members'])} member names, {len(report['constants'])} constants, "
          f"{len(report['identities'])} explicit interface IDs; {len(compiles)} compiles")
    if report['errors'] or not all(row['passed'] for row in compiles):
        raise RuntimeError('\n'.join(report['errors']) or 'C# compilation failed')


if __name__ == '__main__':
    main()
