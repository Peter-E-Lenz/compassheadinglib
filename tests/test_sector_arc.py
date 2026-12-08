"""Tests for Sector.arc()"""

import pytest
from random import shuffle, seed
from compassheadinglib import Compass


class TestSectorArc:

    def test_arc_empty_raises(self):
        with pytest.raises(ValueError):
            Compass.sector().arc()

    def test_arc_single_heading_is_zero(self):
        sector = Compass.sector([Compass.findHeading(90, 1)])
        assert sector.arc() == 0

    def test_arc_simple(self):
        # East to South: 90 degrees apart
        sector = Compass.sector([Compass.findHeading(90, 1), Compass.findHeading(180, 1)])
        assert sector.arc() == pytest.approx(90)

    def test_arc_wraps_across_north(self):
        # NbW (348.75) to NbE (11.25): 22.5 degrees, not 337.5
        sector = Compass.sector([Compass.findHeading(348.75, 4), Compass.findHeading(11.25, 4)])
        assert sector.arc() == pytest.approx(22.5)

    def test_arc_three_headings_across_north(self):
        sector = Compass.sector([
            Compass.findHeading(348.75, 4),
            Compass.findHeading(0, 4),
            Compass.findHeading(11.25, 4),
        ])
        assert sector.arc() == pytest.approx(22.5)

    def test_arc_opposite_headings(self):
        # Exactly 180 apart: shorter way is 180 either direction
        sector = Compass.sector([Compass.findHeading(0, 1), Compass.findHeading(180, 1)])
        assert sector.arc() == pytest.approx(180)

    def test_arc_is_order_independent(self):
        seed(42)
        headings = [Compass.findHeading(b, 4) for b in (300, 330, 0, 15, 45)]
        expected = Compass.sector(headings).arc()
        for _ in range(20):
            shuffle(headings)
            assert Compass.sector(headings).arc() == pytest.approx(expected)

    def test_arc_spanning_more_than_180_returns_shorter_way(self):
        # 0, 120, 240: min=0, max=240 clockwise, but shortest distance between them is 120.
        # arc() reports the shorter distance, as specified.
        sector = Compass.sector([Compass.findHeading(0, 1),
                                 Compass.findHeading(120, 3),
                                 Compass.findHeading(240, 3)])
        assert sector.arc() == pytest.approx(120)

    def test_arc_does_not_mutate_sector(self):
        sector = Compass.sector([Compass.findHeading(90, 1), Compass.findHeading(0, 1)])
        before = [float(h) for h in sector]
        sector.arc()
        assert [float(h) for h in sector] == before
