import sys
import threading
import types
from types import SimpleNamespace

import pytest

from openskydive.backends import factory, real


pytestmark = pytest.mark.skipif(real.IS_WIN or real.IS_MAC, reason="Linux capture path tests")


def _fake_mss_module():
    class FakeMSS:
        monitors = [
            {"left": 0, "top": 0, "width": 2, "height": 1},
            {"left": 0, "top": 0, "width": 2, "height": 1},
        ]

        def grab(self, mon):
            # Two BGRX pixels: red, then green.
            return SimpleNamespace(size=(2, 1), bgra=bytes([0, 0, 255, 255, 0, 255, 0, 255]))

    module = types.ModuleType("mss")
    module.MSS = FakeMSS
    return module


def test_x11_capture_uses_mss_and_never_calls_grim(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setitem(sys.modules, "mss", _fake_mss_module())
    monkeypatch.setattr(real.shutil, "which", lambda name: "/usr/bin/grim" if name == "grim" else None)

    def fail(*args, **kwargs):
        raise AssertionError("grim must not be invoked under X11")

    monkeypatch.setattr(real.subprocess, "check_output", fail)

    rt = real.RealRuntime.__new__(real.RealRuntime)
    rt._thread_local = threading.local()
    img = rt._capture_linux()
    assert img.size == (2, 1)
    assert img.getpixel((0, 0)) == (255, 0, 0)
    assert img.getpixel((1, 0)) == (0, 255, 0)


def test_x11_mss_failure_reports_error_without_grim(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    class BrokenMSS:
        def __init__(self):
            raise RuntimeError("no X connection")

    module = types.ModuleType("mss")
    module.MSS = BrokenMSS
    monkeypatch.setitem(sys.modules, "mss", module)
    monkeypatch.setattr(real.shutil, "which", lambda name: "/usr/bin/grim" if name == "grim" else None)

    rt = real.RealRuntime.__new__(real.RealRuntime)
    rt._thread_local = threading.local()
    with pytest.raises(RuntimeError, match="mss"):
        rt._capture_linux()


def test_doctor_reports_mss_on_x11(monkeypatch):
    import importlib.util

    if importlib.util.find_spec("mss") is None:
        pytest.skip("mss not installed")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(factory.shutil, "which", lambda name: "/usr/bin/xdotool" if name == "xdotool" else "/usr/bin/grim")
    details = factory.runtime_capabilities("real")["real_desktop"]
    assert details["capture"] == "mss (X11)"
    assert details["available"] is True
