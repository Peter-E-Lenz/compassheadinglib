"""
Loading of the package's JSON data files.

Data files are stored as plain JSON in the source tree (for development). When the
package is built, they are gzip-compressed (level 9) into `<name>.json.gz` (see setup.py).
Both forms are read transparently here, so the compression is invisible to callers.
"""

import gzip
import json
from importlib.resources import files as import_files

PACKAGE = 'compassheadinglib'


def _read_json(directory, name):
    """
    Read `name` from `directory` (a pathlib.Path or importlib Traversable).

    Prefers the packaged `<name>.gz` when present, otherwise reads plain `<name>`.
    Raises FileNotFoundError if neither exists.
    """
    gz = directory.joinpath(name + '.gz')
    if gz.is_file():
        with gz.open('rb') as f:
            return json.loads(gzip.decompress(f.read()).decode('utf-8'))

    plain = directory.joinpath(name)
    if plain.is_file():
        with plain.open('r', encoding='utf-8') as f:
            return json.load(f)

    raise FileNotFoundError(
        "Data file {!r} not found in {!s} (looked for {!r} and {!r})".format(
            name, directory, name, name + '.gz')
    )


def load_data(name, directory=None):
    """Load a JSON data file shipped with the package, in either plain or gzipped form."""
    if directory is None:
        directory = import_files(PACKAGE)
    return _read_json(directory, name)
