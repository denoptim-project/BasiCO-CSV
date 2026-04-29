"""Unit tests for standalone time-course helpers."""

from pathlib import Path
import numpy as np
import sys
import types
import unittest
import scipy.constants as spc

# Ensure src/ is importable when running tests as a script.
sys.path.append(str(Path(__file__).resolve().parents[1] / "src"))

# Stub basico so this unit test can run without COPASI/BasiCO installed.
if "basico" not in sys.modules:
    sys.modules["basico"] = types.ModuleType("basico")

from run_time_course import caclulate_rate_constant, convert_energy_KcalMolToJouleMol


class CalculateRateConstantTests(unittest.TestCase):
    def test_eyring_polanyi_value_matches_expected_formula(self) -> None:
        self.assertAlmostEqual(caclulate_rate_constant(50000.0, 298.15), 10805.405028, places=6)
        self.assertAlmostEqual(caclulate_rate_constant(75000.0, 298.15), 0.450640834, places=9)
        self.assertAlmostEqual(caclulate_rate_constant(100000.0, 298.15), 1.879403513e-05, places=12)
        self.assertAlmostEqual(caclulate_rate_constant(convert_energy_KcalMolToJouleMol(15.8), 350), 993.409983804, places=6)

    def test_rate_increases_with_temperature_for_positive_barrier(self) -> None:
        activation_energy = 50_000.0  # J/mol

        low_temp_rate = caclulate_rate_constant(
            activation_energy=activation_energy,
            temperature=280.0,
        )
        high_temp_rate = caclulate_rate_constant(
            activation_energy=activation_energy,
            temperature=320.0,
        )

        self.assertGreater(high_temp_rate, low_temp_rate)


if __name__ == "__main__":
    unittest.main()
