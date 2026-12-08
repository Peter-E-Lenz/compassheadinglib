"""Tests for points-of-wind direction family (pow_data.json) and the inFamily/pointOfWind API"""

import pytest
from random import uniform, seed
from json import load
from pathlib import Path

import compassheadinglib
from compassheadinglib import Compass, Wind
from compassheadinglib.common import Heading, _Headings

DATA_DIR = Path(compassheadinglib.__file__).parent


@pytest.fixture(scope="module")
def pow_data():
    with open(DATA_DIR / 'pow_data.json', encoding='utf-8') as f:
        return load(f)


@pytest.fixture(scope="module")
def compass_data():
    with open(DATA_DIR / 'compass_data.json', encoding='utf-8') as f:
        return load(f)


class TestPointsOfWindData:

    def test_every_compass_language_has_points_of_wind(self, pow_data, compass_data):
        compass_langs = set(compass_data[0]['Lang'].keys())
        for entry in pow_data:
            assert set(entry['Lang'].keys()) == compass_langs

    def test_entries_have_required_fields(self, pow_data):
        for entry in pow_data:
            assert 0 <= entry['Azimuth'] <= 180
            assert entry['Order'] in (1, 2, 3, 4)
            for lang, names in entry['Lang'].items():
                assert names['Heading'].strip()
                assert names['Abbreviation'].strip()

    def test_azimuths_are_sorted_and_unique(self, pow_data):
        azimuths = [e['Azimuth'] for e in pow_data]
        assert azimuths == sorted(azimuths)
        assert len(set(azimuths)) == len(azimuths)

    def test_starts_head_to_wind_ends_running(self, pow_data):
        assert pow_data[0]['Azimuth'] == 0
        assert pow_data[-1]['Azimuth'] == 180

    def test_english_names(self):
        names = [h.name for h in Wind]
        assert names == ['Head to Wind', 'Close Hauled', 'Close Reach',
                         'Beam Reach', 'Broad Reach', 'Running']


class TestWindFamilyLookup:

    @pytest.mark.parametrize("bearing, wind, expected", [
        (0, 0, 'Head to Wind'),        # heading straight into the wind
        (45, 0, 'Close Hauled'),
        (90, 0, 'Beam Reach'),
        (135, 0, 'Broad Reach'),
        (180, 0, 'Running'),
        (67.5, 0, 'Close Reach'),
    ])
    def test_point_of_wind_basic(self, bearing, wind, expected):
        assert Compass.pointOfWind(bearing, wind).name == expected

    def test_port_and_starboard_share_names(self):
        # Wind from north. Heading 90 (east) is starboard-beam; 270 (west) is port-beam.
        assert Compass.pointOfWind(90, 0).name == 'Beam Reach'
        assert Compass.pointOfWind(270, 0).name == 'Beam Reach'
        assert Compass.pointOfWind(45, 0).name == Compass.pointOfWind(315, 0).name == 'Close Hauled'

    def test_wind_from_arbitrary_direction(self):
        # Wind from 90 (east): heading 90 is head to wind, heading 270 is running
        assert Compass.pointOfWind(90, 90).name == 'Head to Wind'
        assert Compass.pointOfWind(270, 90).name == 'Running'
        assert Compass.pointOfWind(0, 90).name == 'Beam Reach'

    def test_wraparound_across_north(self):
        # Wind from 350, heading 10 is 20 degrees off the wind -> head to wind region
        assert Compass.pointOfWind(10, 350).name == 'Head to Wind'
        # Wind from 350, heading 170 is 180 off -> running
        assert Compass.pointOfWind(170, 350).name == 'Running'

    def test_relative_azimuth_is_folded_offset(self):
        # Result azimuth is the folded relative bearing, not the compass bearing
        h = Compass.pointOfWind(270, 0)
        assert float(h) == pytest.approx(90)
        h = Compass.pointOfWind(10, 350)
        assert float(h) == pytest.approx(20)

    def test_reflection_symmetry(self):
        # Mirroring a bearing across the wind axis must give the same point of wind
        seed(7)
        for _ in range(500):
            wind = uniform(0, 360)
            bearing = uniform(0, 360)
            mirrored = (2 * wind - bearing) % 360
            assert Compass.pointOfWind(bearing, wind).name == Compass.pointOfWind(mirrored, wind).name

    def test_order_limits_resolution(self):
        # Order 1 skips the Close Reach (order 2) entry, so 60 degrees resolves to Close Hauled
        assert Compass.pointOfWind(60, 0, order=1).name == 'Close Hauled'
        # Order 2 includes Close Reach
        assert Compass.pointOfWind(60, 0, order=2).name == 'Close Reach'

    def test_result_is_heading_with_parent_family(self):
        h = Compass.pointOfWind(90, 0)
        assert isinstance(h, Heading)
        assert h.parent is Wind


class TestHeadingMethods:

    def test_heading_point_of_wind(self):
        beam = Compass.findHeading(90, 1)
        assert beam.pointOfWind(0).name == 'Beam Reach'
        assert beam.pointOfWind(90).name == 'Head to Wind'

    def test_heading_point_of_wind_accepts_heading(self):
        beam = Compass.findHeading(90, 1)
        north = Compass.findHeading(0, 1)
        assert beam.pointOfWind(north).name == 'Beam Reach'

    def test_heading_in_family_generic(self):
        h = Compass.findHeading(180, 1)
        assert h.inFamily('wind', 0).name == 'Running'

    def test_unknown_family_raises(self):
        h = Compass.findHeading(90, 1)
        with pytest.raises(ValueError):
            h.inFamily('helm', 0)

    def test_compass_names_unchanged(self):
        # Adding the wind family must not alter normal compass lookups
        assert Compass.findHeading(90, 1).name == 'East'
        assert Compass.findHeading(0, 1).name == 'North'


class TestPointsOfWindTranslation:

    def test_translated_names_via_language_module(self):
        from compassheadinglib.de import Wind as WindDE
        from compassheadinglib.fr import Wind as WindFR
        assert WindDE.pointOfWind(90, 0).name == 'Halber Wind'
        assert WindFR.pointOfWind(90, 0).name == 'Travers'
        assert WindFR.pointOfWind(180, 0).name == 'Vent arrière'

    def test_translate_point_of_wind_heading(self):
        h = Compass.pointOfWind(90, 0)
        assert h.translate('FR').name == 'Travers'
        assert h.translate('DE').name == 'Halber Wind'

    @pytest.mark.parametrize("lang", ['EN', 'DE', 'ES', 'PT', 'FR', 'CN', 'HI', 'JP', 'KR', 'AR'])
    def test_every_language_resolves_all_points(self, lang, pow_data):
        import importlib
        mod = importlib.import_module(f'compassheadinglib.{lang.lower()}')
        for bearing, wind in [(0, 0), (45, 0), (67.5, 0), (90, 0), (135, 0), (180, 0)]:
            h = mod.Wind.pointOfWind(bearing, wind)
            assert h.name
            assert h.abbr
            assert h.name == h.translate(lang).name

    def test_language_modules_have_wind(self):
        import importlib
        for lang in ['en', 'de', 'es', 'pt', 'fr', 'cn', 'hi', 'jp', 'kr', 'ar']:
            mod = importlib.import_module(f'compassheadinglib.{lang}')
            assert isinstance(mod.Wind, _Headings)
            assert mod.Wind.pointOfWind(90, 0).name
