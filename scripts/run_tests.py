"""Run the test suite: python3 -I scripts/run_tests.py"""
import os
import sys
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
TESTS_DIR = os.path.join(SCRIPTS_DIR, "tests")

sys.path.insert(0, SCRIPTS_DIR)

if __name__ == "__main__":
    unittest.main(module=None, argv=["", "discover", "-s", TESTS_DIR, "-p", "test_*.py"])
