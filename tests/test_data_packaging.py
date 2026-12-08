"""
Tests for plain vs gzipped data file handling.

- Source tree keeps plain JSON; loader reads it (development).
- build_py gzips each JSON at level 9 and removes the plain copy (packaging).
- Loader reads either form; packaged installs behave identically to source checkouts.
"""

import gzip
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import compassheadinglib
from compassheadinglib._data import load_data, _read_json

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG_SRC = REPO_ROOT / 'compassheadinglib'
DATA_FILES = ['compass_data.json', 'pow_data.json']
LANGS = ['en', 'de', 'es', 'pt', 'fr', 'cn', 'hi', 'jp', 'kr', 'ar']

# gzip header fields (RFC 1952)
GZIP_MAGIC = b'\x1f\x8b'
FLAG_FNAME = 0x08
XFL_MAX_COMPRESSION = 2  # zlib/gzip sets XFL=2 when compression level is 9


def _gz_header_ok_level9(blob: bytes) -> bool:
    assert blob[:2] == GZIP_MAGIC
    flags = blob[3]
    mtime = blob[4:8]
    xfl = blob[8]
    return xfl == XFL_MAX_COMPRESSION and not (flags & FLAG_FNAME) and mtime == b'\x00\x00\x00\x00'


# ---------------------------------------------------------------------------
# Loader behaviour (plain vs gz, selected by directory contents)
# ---------------------------------------------------------------------------

class TestReadJson:

    def test_reads_plain_when_only_plain_present(self, tmp_path):
        (tmp_path / 'x.json').write_text(json.dumps({'a': 1}), encoding='utf-8')
        assert _read_json(tmp_path, 'x.json') == {'a': 1}

    def test_reads_gzip_when_only_gz_present(self, tmp_path):
        blob = gzip.compress(json.dumps({'b': 2}).encode('utf-8'), compresslevel=9)
        (tmp_path / 'x.json.gz').write_bytes(blob)
        assert _read_json(tmp_path, 'x.json') == {'b': 2}

    def test_prefers_gz_when_both_present(self, tmp_path):
        # Make the two contents differ so we can see which one was read
        (tmp_path / 'x.json').write_text(json.dumps([1]), encoding='utf-8')
        (tmp_path / 'x.json.gz').write_bytes(gzip.compress(json.dumps([2]).encode('utf-8')))
        assert _read_json(tmp_path, 'x.json') == [2]

    def test_missing_both_raises_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError) as exc:
            _read_json(tmp_path, 'nope.json')
        assert 'nope.json' in str(exc.value)

    def test_gzip_unicode_round_trip(self, tmp_path):
        payload = {'Lang': {'CN': '北偏东', 'AR': 'شمال إلى شرق', 'HI': 'उत्तर', 'KR': '북동향'}}
        (tmp_path / 'u.json.gz').write_bytes(
            gzip.compress(json.dumps(payload, ensure_ascii=False).encode('utf-8'), compresslevel=9)
        )
        assert _read_json(tmp_path, 'u.json') == payload

    def test_plain_unicode_round_trip(self, tmp_path):
        payload = {'Lang': {'CN': '北偏东', 'AR': 'شمال إلى شرق'}}
        (tmp_path / 'u.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        assert _read_json(tmp_path, 'u.json') == payload

    def test_gz_takes_precedence_even_if_plain_corrupt(self, tmp_path):
        # Plain file is not valid JSON; the gz one is read without touching it
        (tmp_path / 'x.json').write_text('{not json', encoding='utf-8')
        (tmp_path / 'x.json.gz').write_bytes(gzip.compress(b'[3]'))
        assert _read_json(tmp_path, 'x.json') == [3]


class TestLoadDataInSourceTree:

    @pytest.mark.parametrize('name', DATA_FILES)
    def test_load_data_matches_plain_file(self, name):
        with open(PKG_SRC / name, encoding='utf-8') as f:
            expected = json.load(f)
        assert load_data(name) == expected

    def test_source_tree_has_plain_json_and_no_gz(self):
        # Development layout: plain JSON is committed; no compressed copies are checked in
        for name in DATA_FILES:
            assert (PKG_SRC / name).is_file()
            assert not (PKG_SRC / (name + '.gz')).exists()

    def test_missing_data_file_raises(self):
        with pytest.raises(FileNotFoundError):
            load_data('does_not_exist.json')

    def test_load_data_accepts_explicit_directory(self, tmp_path):
        (tmp_path / 'z.json').write_text('[7]', encoding='utf-8')
        assert load_data('z.json', directory=tmp_path) == [7]


# ---------------------------------------------------------------------------
# Build step: setup.py build_py output
# ---------------------------------------------------------------------------

def _copy_source(dst: Path) -> Path:
    """Copy the project (without VCS/build artefacts) so builds don't touch the working tree."""
    def ignore(_dir, names):
        return {n for n in names if n in {'.git', 'build', 'dist', '__pycache__'}
                or n.endswith('.egg-info')}
    shutil.copytree(REPO_ROOT, dst, ignore=ignore)
    return dst


@pytest.fixture(scope='module')
def build_lib(tmp_path_factory):
    """Run `setup.py build_py` on a copy of the project; return the build-lib directory."""
    work = _copy_source(tmp_path_factory.mktemp('src') / 'proj')
    out = tmp_path_factory.mktemp('build_lib')
    subprocess.run(
        [sys.executable, 'setup.py', 'build_py', '--build-lib', str(out)],
        cwd=work, check=True, capture_output=True, text=True,
    )
    return out


class TestBuildStep:

    @pytest.mark.parametrize('name', DATA_FILES)
    def test_gz_produced_and_plain_removed(self, build_lib, name):
        pkg = build_lib / 'compassheadinglib'
        assert (pkg / (name + '.gz')).is_file()
        assert not (pkg / name).exists()

    @pytest.mark.parametrize('name', DATA_FILES)
    def test_gz_is_level_9(self, build_lib, name):
        blob = (build_lib / 'compassheadinglib' / (name + '.gz')).read_bytes()
        assert _gz_header_ok_level9(blob)

    @pytest.mark.parametrize('name', DATA_FILES)
    def test_gz_content_matches_source(self, build_lib, name):
        blob = (build_lib / 'compassheadinglib' / (name + '.gz')).read_bytes()
        assert gzip.decompress(blob) == (PKG_SRC / name).read_bytes()

    @pytest.mark.parametrize('name', DATA_FILES)
    def test_gz_is_smaller_than_plain(self, build_lib, name):
        gz_size = (build_lib / 'compassheadinglib' / (name + '.gz')).stat().st_size
        assert gz_size < (PKG_SRC / name).stat().st_size

    def test_python_modules_still_built(self, build_lib):
        pkg = build_lib / 'compassheadinglib'
        for module in ['__init__.py', 'common.py', '_data.py']:
            assert (pkg / module).is_file()

    def test_loader_reads_built_directory(self, build_lib):
        pkg = build_lib / 'compassheadinglib'
        for name in DATA_FILES:
            assert load_data(name, directory=pkg) == load_data(name, directory=PKG_SRC)

    def test_build_is_reproducible(self, tmp_path):
        # Two builds of identical sources yield byte-identical compressed files
        a = _copy_source(tmp_path / 'a')
        b = _copy_source(tmp_path / 'b')
        out_a, out_b = tmp_path / 'oa', tmp_path / 'ob'
        for src, out in [(a, out_a), (b, out_b)]:
            subprocess.run([sys.executable, 'setup.py', 'build_py', '--build-lib', str(out)],
                           cwd=src, check=True, capture_output=True)
        for name in DATA_FILES:
            gz = name + '.gz'
            assert (out_a / 'compassheadinglib' / gz).read_bytes() == \
                   (out_b / 'compassheadinglib' / gz).read_bytes()


# ---------------------------------------------------------------------------
# Wheel: what end users install
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def built_wheel(tmp_path_factory):
    work = _copy_source(tmp_path_factory.mktemp('wheel_src') / 'proj')
    out = tmp_path_factory.mktemp('wheel_out')
    subprocess.run(
        [sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation',
         '-q', '-w', str(out), str(work)],
        check=True, capture_output=True, text=True,
    )
    wheels = list(out.glob('compassheadinglib-*.whl'))
    assert len(wheels) == 1
    return wheels[0]


@pytest.fixture(scope='module')
def installed_dir(built_wheel, tmp_path_factory):
    """Unpack the wheel as an installer would, so the package is importable from there."""
    target = tmp_path_factory.mktemp('installed')
    with zipfile.ZipFile(built_wheel) as zf:
        zf.extractall(target)
    return target


class TestWheel:

    def test_wheel_contains_gz_only(self, built_wheel):
        with zipfile.ZipFile(built_wheel) as zf:
            names = zf.namelist()
        pkg_files = [n for n in names if n.startswith('compassheadinglib/')]
        for name in DATA_FILES:
            assert f'compassheadinglib/{name}.gz' in names
            assert f'compassheadinglib/{name}' not in names
        assert not [n for n in pkg_files if n.endswith('.json')]

    def test_wheel_gz_is_level_9(self, built_wheel):
        with zipfile.ZipFile(built_wheel) as zf:
            for name in DATA_FILES:
                blob = zf.read(f'compassheadinglib/{name}.gz')
                assert _gz_header_ok_level9(blob)

    def test_installed_package_imports_from_install_dir(self, installed_dir):
        out = _run_python(installed_dir, 'import compassheadinglib; print(compassheadinglib.__file__)')
        assert Path(out.strip()).resolve().is_relative_to(installed_dir.resolve())

    def test_installed_package_names_match_source_checkout(self, installed_dir):
        """The packaged install must expose exactly the same names as the source checkout."""
        script = _NAMES_SCRIPT
        from_source = json.loads(_run_python(REPO_ROOT, script))
        from_wheel = json.loads(_run_python(installed_dir, script))
        assert from_wheel['compass'] == from_source['compass']
        assert from_wheel['wind'] == from_source['wind']

    def test_installed_package_gives_expected_values(self, installed_dir):
        script = (
            "from compassheadinglib import Compass, Wind\n"
            "from compassheadinglib.de import Wind as WindDE\n"
            "import json\n"
            "print(json.dumps([Compass.findHeading(90,1).name, "
            "Wind.pointOfWind(90,0).name, WindDE.pointOfWind(90,0).name]))\n"
        )
        assert json.loads(_run_python(installed_dir, script)) == ['East', 'Beam Reach', 'Halber Wind']


_NAMES_SCRIPT = """
import importlib, json
out = {'compass': {}, 'wind': {}}
for lang in %r:
    m = importlib.import_module('compassheadinglib.' + lang)
    out['compass'][lang] = [h.name for h in m.Compass]
    out['wind'][lang] = [h.name for h in m.Wind]
    out['compass'][lang + '_abbr'] = [h.abbr for h in m.Compass]
    out['wind'][lang + '_abbr'] = [h.abbr for h in m.Wind]
print(json.dumps(out, ensure_ascii=False))
""" % (LANGS,)


def _run_python(cwd: Path, code: str) -> str:
    """Run code in a fresh interpreter from cwd, so the package resolves from there."""
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=cwd, capture_output=True, text=True, encoding='utf-8',
        env={'PYTHONIOENCODING': 'utf-8', 'PATH': _path_env(), 'PYTHONNOUSERSITE': '1'},
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _path_env():
    import os
    return os.environ.get('PATH', '')
