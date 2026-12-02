"""Numbered GOKWORKS releases: Sürüm 1.0, 1.1, 1.2 …

Every published EXE gets the next number of the current series. The number is kept as a
permanent Git tag ``v<series>.<n>`` (separate from the ``windows-onefile-*`` release tags,
which are cleaned up), so a failed build does not use a number and numbers never repeat.

    python packaging/release_version.py next          → prints e.g. 1.4
    python packaging/release_version.py tag 1.4 SHA   → creates and pushes tag v1.4
"""

import re
import subprocess
import sys

# First number of the version. Raise it (2, 3 …) for a major release; the second number then
# starts again from 0.
SERIES = 1
TAG = re.compile(r'v(\d+)\.(\d+)')


def next_version(tags, series=SERIES):
    """Next '<series>.<n>' from tag names such as 'v1.3' or 'refs/tags/v1.3'."""
    used = []
    for name in tags:
        match = TAG.fullmatch(name.strip().removeprefix('refs/tags/').removesuffix('^{}'))
        if match and int(match.group(1)) == series:
            used.append(int(match.group(2)))
    return f'{series}.{max(used) + 1 if used else 0}'


def remote_tags():
    output = subprocess.check_output(['git', 'ls-remote', '--tags', 'origin', 'v*'], text=True)
    return [line.split('\t', 1)[1] for line in output.splitlines() if '\t' in line]


def main(argv):
    if argv[:1] == ['next']:
        print(next_version(remote_tags()))
    elif len(argv) == 3 and argv[0] == 'tag' and re.fullmatch(r'\d+\.\d+', argv[1]):
        tag = 'v' + argv[1]
        subprocess.check_call(['git', 'tag', tag, argv[2]])
        subprocess.check_call(['git', 'push', 'origin', 'refs/tags/' + tag])
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
