"""Compatibility import: all G2 rows come from the real subject engine."""
from implementations.subject.g2_regression import SCENARIOS, run_scenario

__all__ = ['SCENARIOS', 'run_scenario']
