import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# How Decky loads a plugin: a frozen program, so Python does not store bytecode, reading main.py by its path.
LOADER = """
import importlib.util, sys
sys.frozen, sys.dont_write_bytecode = True, True
sys.path.insert(0, sys.argv[1])
compiled = []
import importlib._bootstrap_external as external
to_code = external.SourceFileLoader.source_to_code
def source_to_code(self, data, path, **kwargs):
    compiled.append(str(path).rsplit("/", 1)[-1])
    return to_code(self, data, path, **kwargs)
external.SourceFileLoader.source_to_code = source_to_code
spec = importlib.util.spec_from_file_location("_", sys.argv[2])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.VALUE, *sorted(compiled))
"""


def _start(plugin):
    return subprocess.run(
        [sys.executable, "-I", "-c", LOADER, str(plugin / "py_modules"), str(plugin / "main.py")],
        capture_output=True, text=True, check=True,
    ).stdout.split()


def test_a_second_start_compiles_nothing_and_an_update_compiles_what_changed(tmp_path):
    modules = tmp_path / "py_modules"
    modules.mkdir()
    for name in ("bytecode_cache.py", "pdc_import_paths.py"):
        (modules / name).write_text((ROOT / "py_modules" / name).read_text())
    (modules / "part.py").write_text("VALUE = 1\n")
    main = tmp_path / "main.py"
    main.write_text(textwrap.dedent("""
        import sys
        import pdc_import_paths
        import bytecode_cache
        from part import VALUE
        bytecode_cache.keep_main(sys._getframe().f_code, __file__)
    """))

    assert _start(tmp_path) == ["1", "bytecode_cache.py", "main.py", "part.py", "pdc_import_paths.py"]
    assert _start(tmp_path) == ["1", "pdc_import_paths.py"]
    main.write_text(main.read_text() + "VALUE = 22\n")
    assert _start(tmp_path) == ["22", "main.py", "pdc_import_paths.py"]


def test_panel_keeps_its_own_main():
    source = (ROOT / "main.py").read_text()
    assert source.index("import pdc_import_paths") < source.index("import auto_tdp")
    assert "\nbytecode_cache.keep_main(sys._getframe().f_code, __file__)\n" in source
