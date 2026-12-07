"""TEMP: trap FE_INVALID at the faulting instruction while running the polarized-stack model."""
import ctypes
import ctypes.util
import importlib.util
import sys

libm = ctypes.CDLL(ctypes.util.find_library("m"))
spec = importlib.util.spec_from_file_location("m", "tcad/devsim/polarized_stack_1d.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["m"] = mod
spec.loader.exec_module(mod)
import devsim as d  # noqa: E402

d.get_device_list()
libm.feclearexcept(0x3D)
if len(sys.argv) > 1 and sys.argv[1] == "trap":
    libm.feenableexcept(0x01)
try:
    mod.solve_stack(0.2, 0.0, 0.0)
    print("PROBE OK", flush=True)
except Exception as e:  # noqa: BLE001
    print("PROBE FAIL", e, flush=True)
