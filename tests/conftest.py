# pytest entry point. The tests/test_*.py files are stand-alone scripts (plain
# asserts at module level, run with `python3 tests/test_x.py`), so pytest must
# not import them itself; tests/test_scripts.py runs each one in a subprocess.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
def pytest_ignore_collect(collection_path, config):
    n = collection_path.name
    return n.startswith("test_") and n != "test_scripts.py"
