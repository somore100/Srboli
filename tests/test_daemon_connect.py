# tests/test_daemon_connect.py - a service that never answers must not freeze the caller.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import tempfile
import os, sys, tempfile, time
from multiprocessing.connection import Listener
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import daemon_ipc as d

if os.name != "nt":
    d._daemon_dir = lambda folder=tempfile.mkdtemp(): folder
    address, family = d._address_and_family()
    assert d.try_connect() is None                      # nothing there
    silent = Listener(address, family=family, authkey=d.get_authkey())    # never accepts
    start = time.time()
    assert d.try_connect() is None and not d.is_running()
    assert time.time() - start < 3 * d._CONNECT_TIMEOUT
    silent.close()
print("daemon connect OK")

# --- only one service: the lock, whether or not the holder answers
import app_data as _ad
_ad.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import daemon_ipc as _ipc
_first = _ipc.lock_instance()
assert _first is not None and _ipc.lock_instance() is None
from core.daemon import Daemon as _Daemon
assert _Daemon()._take_lock(wait=0.5) is None
_first.close()
_again = _ipc.lock_instance()
assert _again is not None
_again.close()
print("daemon lock OK")
