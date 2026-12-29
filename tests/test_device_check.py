# tests/test_device_check.py - the "will it work on this device?" check reads, never breaks.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.checks import device

with tempfile.TemporaryDirectory() as tmp:
    results = device.run(tmp, online=False)
    names = [r[1] for r in results]
    assert all(len(r) == 3 and r[0] in (device.OK, device.WARN, device.PROBLEM, device.INFO) for r in results)
    for want in ("Srboli", "Memory", "Processor", "Storage", "Data folder"):
        assert want in names, names
    assert os.listdir(tmp) == []                    # it wrote nothing that stays
    text = device.report(results)
    assert "Srboli" in text and text.rstrip().splitlines()[-1].endswith(".")
    assert device.disk("/nonexistent/folder")[0] == device.WARN
    assert device.data_folder("/proc/nope/x")[0] == device.PROBLEM
    assert device.memory()[0] in (device.OK, device.WARN)
    # a probe that raises is reported, not fatal
    real = device.memory
    device.memory = lambda: 1 / 0
    boom = device.run(tmp, online=False)
    assert any("Could not check" in r[2] for r in boom)
    device.memory = real
    # offline: the network probe says so instead of raising
    got = device.network(host="no-such-host.invalid", timeout=1)
    assert got[0] == device.WARN and got[1] == "Network"
print("device check: OK")
