"""
Build hook: gzip the package's JSON data files (level 9) when the package is built.

Plain JSON stays in the source tree. During build_py, each `<name>.json` copied into the
build directory is replaced by `<name>.json.gz`, and the plain copy is removed, so built
wheels and sdists-installed packages ship only the compressed form. The loader in
compassheadinglib/_data.py reads either form.

All other project metadata lives in pyproject.toml.
"""

import gzip
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py

GZIP_LEVEL = 9
PACKAGE = 'compassheadinglib'


def compress_json_file(src: Path, level: int = GZIP_LEVEL) -> Path:
    """Write src as src.gz at the given gzip level, then delete src. Returns the .gz path."""
    dst = src.with_name(src.name + '.gz')
    data = src.read_bytes()
    # mtime=0 and no stored filename keep the output reproducible
    with open(dst, 'wb') as raw, gzip.GzipFile(
        filename='', mode='wb', fileobj=raw, compresslevel=level, mtime=0
    ) as gz:
        gz.write(data)
    src.unlink()
    return dst


class build_py(_build_py):
    def run(self):
        super().run()
        pkg_dir = Path(self.build_lib) / PACKAGE
        for src in sorted(pkg_dir.glob('*.json')):
            compress_json_file(src)


setup(cmdclass={'build_py': build_py})
