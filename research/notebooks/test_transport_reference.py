"""Regression checks for the stand-alone analytical references."""

import unittest

from transport_reference import (
    COX,
    UT_V,
    Threshold,
    film_displacement,
    finite_slab_ratio,
    long_id,
    mos_charge,
    reference,
    threshold,
)


class TransportReferenceTest(unittest.TestCase):
    def test_mos_charge_and_flatband(self) -> None:
        self.assertGreater(mos_charge(-0.1, 1e23, 1e9), 0)
        self.assertLess(mos_charge(0.2, 1e23, 1e9), 0)
        self.assertEqual(mos_charge(0, 1e23, 1e9), 0)
        step = UT_V * 1e-7

        def charge(psi: float) -> float:
            return mos_charge(psi, 1e23, 1e9)

        cs = -(charge(step) - charge(-step)) / (2 * step)
        cflat = reference()["flatband_capacitance_F_per_m2"]
        self.assertIsInstance(cflat, float)
        if isinstance(cflat, float):
            self.assertAlmostEqual(1 / (1 / COX + 1 / cs), cflat)

    def test_gradual_channel_and_polarity(self) -> None:
        saturation = 0.05 * COX * 0.2**2
        self.assertAlmostEqual(long_id(0.55, 0.20, 0.35, 0.05, 1), saturation)
        self.assertAlmostEqual(long_id(0.55, 0.40, 0.35, 0.05, 1), saturation)
        self.assertAlmostEqual(long_id(-0.55, -0.40, -0.35, 0.05, -1), -saturation)
        self.assertEqual(long_id(0.35, 0.40, 0.35, 0.05, 1), 0)
        self.assertEqual(long_id(0.55, 0, 0.35, 0.05, 1), 0)
        with self.assertRaises(ValueError):
            long_id(-0.55, 0.40, -0.35, 0.05, -1)

    def test_signed_threshold_and_bracket_endpoints(self) -> None:
        n_sweep = [(0.2, 1e-9), (0.4, 1e-7)]
        p_sweep = [(-0.4, -1e-7), (-0.2, -1e-9)]
        n, p = threshold(n_sweep, 1e-8, 1), threshold(p_sweep, 1e-8, -1)
        self.assertEqual((n.status, p.status), ("ok", "ok"))
        assert n.voltage_V is not None
        assert p.voltage_V is not None
        self.assertAlmostEqual(n.voltage_V, 0.3)
        self.assertAlmostEqual(p.voltage_V, -0.3)
        self.assertEqual(threshold(n_sweep, 1e-9, 1), Threshold(0.2, "ok"))
        self.assertEqual(threshold(n_sweep, 1e-6, 1), Threshold(None, "no_bracket"))

    def test_threshold_rejects_invalid_or_ambiguous_data(self) -> None:
        self.assertEqual(
            threshold([(0.2, 1e-9), (0.2, 1e-7)], 1e-8, 1), Threshold(None, "ambiguous")
        )
        self.assertEqual(
            threshold([(0.2, 1e-7), (0.4, 1e-9)], 1e-8, 1), Threshold(None, "ambiguous")
        )
        self.assertEqual(threshold([(0.2, 0), (0.4, 1e-7)], 1e-8, 1), Threshold(None, "failed"))
        self.assertEqual(threshold([(0.2, 1e-9), (0.4, 1e-7)], 0, 1), Threshold(None, "failed"))

    def test_fe_field_and_mesh(self) -> None:
        positive = film_displacement(0, 0.01)
        disp, ef, ei = positive
        self.assertGreater(disp, 0)
        self.assertLess(ef, 0)
        self.assertGreater(ei, 0)
        self.assertAlmostEqual(ef * 10e-9 + ei * 2e-9, 0)
        self.assertEqual(film_displacement(0, -0.01), tuple(-item for item in positive))
        self.assertEqual(film_displacement(0, 0), (0, 0, 0))
        self.assertGreater(finite_slab_ratio(6, 8), finite_slab_ratio(6, 16))
        self.assertAlmostEqual(finite_slab_ratio(6, 32), 0.09976149)
        with self.assertRaises(ValueError):
            finite_slab_ratio(6, 5)

    def test_cli_reference_has_provenance(self) -> None:
        data = reference()
        self.assertIs(data["is_fixture"], True)
        self.assertEqual(data["classification"], "assumed")
