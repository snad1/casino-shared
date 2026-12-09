"""LazyGlobal: built on first use, once, then the global is the real object."""

import subprocess
import sys
import threading
import time
import types

import pytest
from shared.core.lazy import LazyGlobal


def _counting(value):
    calls = []

    def factory():
        calls.append(1)
        return value

    return factory, calls


def test_nothing_is_built_until_first_use():
    ns = {}
    factory, calls = _counting(types.SimpleNamespace(x=1))
    ns["thing"] = LazyGlobal(ns, "thing", factory)
    assert calls == []
    assert "unbuilt" in repr(ns["thing"])


def test_first_attribute_read_rebinds_the_global_to_the_real_object():
    ns = {}
    real = types.SimpleNamespace(x=1)
    stand_in = LazyGlobal(ns, "thing", lambda: real)
    ns["thing"] = stand_in
    assert stand_in.x == 1
    assert ns["thing"] is real


def test_a_call_builds_and_forwards():
    ns = {}
    ns["make"] = LazyGlobal(ns, "make", lambda: (lambda a, b=0: a + b))
    assert ns["make"](2, b=3) == 5
    assert not isinstance(ns["make"], LazyGlobal)


def test_attribute_writes_reach_the_real_object():
    ns = {}
    real = types.SimpleNamespace(width=80)
    stand_in = LazyGlobal(ns, "console", lambda: real)
    ns["console"] = stand_in
    stand_in.width = 200
    assert real.width == 200
    del stand_in.width
    assert not hasattr(real, "width")


def test_a_global_replaced_before_first_use_is_left_alone():
    ns = {}
    stand_in = LazyGlobal(ns, "thing", lambda: types.SimpleNamespace(x=1))
    ns["thing"] = "patched"
    assert stand_in.x == 1
    assert ns["thing"] == "patched"


def test_threads_racing_build_it_once():
    ns = {}
    calls = []

    def slow():
        calls.append(1)
        time.sleep(0.05)
        return types.SimpleNamespace(x=1)

    stand_in = LazyGlobal(ns, "thing", slow)
    ns["thing"] = stand_in
    seen = []
    threads = [threading.Thread(target=lambda: seen.append(stand_in.x)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == [1]
    assert seen == [1] * 8


def test_a_failing_factory_raises_and_can_retry():
    ns = {}
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise ImportError("not installed")
        return types.SimpleNamespace(x=1)

    stand_in = LazyGlobal(ns, "thing", flaky)
    ns["thing"] = stand_in
    with pytest.raises(ImportError, match="not installed"):
        _ = stand_in.x
    assert ns["thing"] is stand_in
    assert stand_in.x == 1


def test_a_module_global_is_not_imported_until_used():
    code = (
        "import sys\n"
        "from importlib import import_module\n"
        "from shared.core.lazy import LazyGlobal\n"
        "json_mod = LazyGlobal(globals(), 'json_mod', lambda: import_module('json'))\n"
        "sys.modules.pop('json', None)\n"
        "assert 'json' not in sys.modules\n"
        "assert json_mod.dumps([1]) == '[1]'\n"
        "assert 'json' in sys.modules and json_mod is sys.modules['json']\n"
    )
    result = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
