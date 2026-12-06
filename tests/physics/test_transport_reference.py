"""Regression checks for the stand-alone analytical references."""

import importlib.util
import sys
import unittest
from math import exp, isclose
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.physics


def _load_reference() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "research/notebooks/transport_reference.py"
    spec = importlib.util.spec_from_file_location("vtrim_transport_reference", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ref = _load_reference()


class TransportReferenceTest(unittest.TestCase):
    def test_mos_charge_and_flatband(self) -> None:
        self.assertGreater(ref.mos_charge(-0.1, 1e23, 1e9), 0)
        self.assertLess(ref.mos_charge(0.2, 1e23, 1e9), 0)
        self.assertEqual(ref.mos_charge(0, 1e23, 1e9), 0)
        step = ref.UT_V * 1e-7

        def charge(psi: float) -> float:
            return ref.mos_charge(psi, 1e23, 1e9)

        cs = -(charge(step) - charge(-step)) / (2 * step)
        cflat = ref.reference()["flatband_capacitance_F_per_m2"]
        assert isinstance(cflat, float)
        assert isclose(1 / (1 / ref.COX + 1 / cs), cflat, rel_tol=1e-10)

    def test_gradual_channel_and_polarity(self) -> None:
        saturation = 0.05 * ref.COX * 0.2**2
        self.assertAlmostEqual(ref.long_id(0.55, 0.20, 0.35, 0.05, 1), saturation)
        self.assertAlmostEqual(ref.long_id(0.55, 0.40, 0.35, 0.05, 1), saturation)
        self.assertAlmostEqual(ref.long_id(-0.55, -0.40, -0.35, 0.05, -1), -saturation)
        self.assertEqual(ref.long_id(0.35, 0.40, 0.35, 0.05, 1), 0)
        self.assertEqual(ref.long_id(0.55, 0, 0.35, 0.05, 1), 0)
        with self.assertRaises(ValueError):
            ref.long_id(-0.55, 0.40, -0.35, 0.05, -1)

    def test_signed_threshold_and_bracket_endpoints(self) -> None:
        n_sweep = [(0.2, 1e-9), (0.4, 1e-7)]
        p_sweep = [(-0.4, -1e-7), (-0.2, -1e-9)]
        n, p = ref.threshold(n_sweep, 1e-8, 1), ref.threshold(p_sweep, 1e-8, -1)
        self.assertEqual((n.status, p.status), ("ok", "ok"))
        assert n.voltage_V is not None
        assert p.voltage_V is not None
        self.assertAlmostEqual(n.voltage_V, 0.3)
        self.assertAlmostEqual(p.voltage_V, -0.3)
        self.assertEqual(ref.threshold(n_sweep, 1e-9, 1), ref.Threshold(0.2, "ok"))
        self.assertEqual(ref.threshold(n_sweep, 1e-6, 1), ref.Threshold(None, "no_bracket"))

    def test_threshold_rejects_invalid_or_ambiguous_data(self) -> None:
        self.assertEqual(
            ref.threshold([(0.2, 1e-9), (0.2, 1e-7)], 1e-8, 1), ref.Threshold(None, "ambiguous")
        )
        self.assertEqual(
            ref.threshold([(0.2, 1e-7), (0.4, 1e-9)], 1e-8, 1), ref.Threshold(None, "ambiguous")
        )
        self.assertEqual(
            ref.threshold([(0.2, 0), (0.4, 1e-7)], 1e-8, 1), ref.Threshold(None, "failed")
        )
        self.assertEqual(
            ref.threshold([(0.2, 1e-9), (0.4, 1e-7)], 0, 1), ref.Threshold(None, "failed")
        )

    def test_curved_transfer_threshold_converges_under_refinement(self) -> None:
        target = 1e-8
        root = 0.35

        def bracketed_error(step: float) -> float:
            sweep = [
                (root + offset, target * exp(18 * offset + 20 * offset**2))
                for offset in (-step, step)
            ]
            result = ref.threshold(sweep, target, 1)
            assert result.status == "ok"
            assert result.voltage_V is not None
            return abs(result.voltage_V - root)

        coarse, fine = bracketed_error(0.1), bracketed_error(0.02)
        assert fine < 0.001
        assert isclose(coarse / fine, 25, rel_tol=1e-10)

    def test_fe_field_and_mesh(self) -> None:
        positive = ref.film_displacement(0, 0.01)
        disp, ef, ei = positive
        self.assertGreater(disp, 0)
        self.assertLess(ef, 0)
        self.assertGreater(ei, 0)
        self.assertAlmostEqual(ef * 10e-9 + ei * 2e-9, 0)
        self.assertEqual(ref.film_displacement(0, -0.01), tuple(-item for item in positive))
        self.assertEqual(ref.film_displacement(0, 0), (0, 0, 0))
        self.assertGreater(ref.finite_slab_ratio(6, 8), ref.finite_slab_ratio(6, 16))
        self.assertAlmostEqual(ref.finite_slab_ratio(6, 32), 0.09976149)
        with self.assertRaises(ValueError):
            ref.finite_slab_ratio(6, 5)

    def test_cli_reference_has_provenance(self) -> None:
        data = ref.reference()
        self.assertIs(data["is_fixture"], True)
        self.assertEqual(data["classification"], "assumed")
