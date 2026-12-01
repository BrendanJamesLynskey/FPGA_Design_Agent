"""run_author.py <design> <rtl file> -> pass/fail of the author's bench (no model; simulation only)."""
import shutil, sys, tempfile, pathlib, os, traceback
REPO = pathlib.Path(os.environ["FDA_REPO"])
sys.path.insert(0, str(REPO))
from flow import cocotb_run
design, rtl = sys.argv[1], pathlib.Path(sys.argv[2]).resolve()
H = pathlib.Path(__file__).parent
tmp = pathlib.Path(tempfile.mkdtemp(prefix=f"author_{design}_", dir=os.environ.get("TMPDIR", "/tmp")))
(tmp / "tests").mkdir()
(tmp / ".no_shell").write_text("")
shutil.copy(H / "bench" / f"{design}_author.py", tmp / "tests")
shutil.copy(rtl, tmp / rtl.name)
sys.path.insert(0, str(tmp / "tests"))
try:
    cocotb_run.run(f"auth_{design}_{rtl.stem}", design, [tmp / rtl.name], f"{design}_author", tmp / "tests", parameters={}, seed=1,
                   build_root=tmp / "sim")
    print("PASS", design, rtl.name)
except BaseException as e:
    print("FAIL", design, rtl.name, str(e)[-300:].replace("\n", " "))
    sys.exit(1)
