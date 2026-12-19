# tests/test_daemon_connect.py - a service that never answers must not freeze the caller.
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
