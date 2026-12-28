"""``python3 flow/softcpu/selftest/run.py <design> <top>``: the maintainers' known-good program on the design's own RTL, with the behavioural
model in place of the supplied system. Exit 0: the board wiring works without the design's program; 1: it does not; 2: it could not be run.
The design's build/soc/sim/ must be there (flow/softcpu/agent.py prepare_sim) with the self-test's words beside it (selftest.words)."""
import glob
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import yaml                                  # noqa: E402

from flow import cocotb_run                  # noqa: E402
from flow.softcpu import config as C         # noqa: E402


def main(design: Path, top: str) -> int:
    sim = design / "build" / "soc" / "sim"
    words = sim / "selftest.words"
    cfg = yaml.safe_load((design / "build.yaml").read_text())
    if not words.is_file():
        print("SELFTEST not run: the self-test program was not built")
        return 2
    srcs = [Path(p) for pat in cfg["sources"] for p in sorted(glob.glob(str(ROOT / pat)))]
    saved = sim / "fw.words.design"
    shutil.copy(sim / "fw.words", saved)
    try:
        shutil.copy(words, sim / "fw.words")
        cocotb_run.run("fda_selftest", top, srcs + [sim / "fda_mbv_model.sv", sim / "fda_mbv_soc.sv"], "test_selftest", Path(__file__).parent,
                       extra_env={"FDA_SELFTEST_BAUD": str(C.soc_params(cfg)["uart_baud"])}, coverage=False)
    except AssertionError as e:
        print(f"SELFTEST failed: {e}")
        return 1
    except Exception as e:                   # noqa: BLE001 (the design may not build around these ports)
        print(f"SELFTEST not run: {type(e).__name__}: {e}")
        return 2
    finally:
        shutil.copy(saved, sim / "fw.words")
    print("SELFTEST passed")
    return 0


if __name__ == "__main__":
    for k in ("FDA_SIM_RESULTS_DIR", "FDA_SIM_JOURNAL", "FDA_COVERAGE", "FDA_MODEL_RECORD", "FDA_DIAG_SNAPSHOT"):
        os.environ.pop(k, None)              # the self-test is not evidence about the design's bench
    sys.exit(main(Path(sys.argv[1]).resolve(), sys.argv[2]))
