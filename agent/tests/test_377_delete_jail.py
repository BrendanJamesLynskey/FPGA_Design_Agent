"""Brief 377: the Deep Agents harness offers a ``delete`` tool; a role that works on the real design folder may delete only what it may write."""
from types import SimpleNamespace

import pytest

from agent.core.session import ROOT, Session
from agent.graph import run as gr

FILES = ("spec.yaml", "model.py", "tests/test_a.py", "rtl/a.sv", "fw/main.c")


@pytest.fixture
def design(tmp_path_factory):
    import shutil
    d = ROOT / "build" / f"t377_{tmp_path_factory.mktemp('x').name}"
    for f in FILES:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("x\n")
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.mark.parametrize("role,own", [("rtl", "rtl/a.sv"), ("firmware", "fw/main.c")])
def test_a_role_deletes_only_what_it_may_write(design, role, own):
    rt = SimpleNamespace(session=Session(design=design, board="nexys_a7_100t", bank=None), design=design, cfg=SimpleNamespace(arms=()))
    backend = gr._jail_backend(rt, role)
    for f in FILES:
        try:
            backend.delete(f"/{f}")
        except Exception:  # noqa: BLE001  (a refusal may be raised or returned: what counts is the file)
            pass
        assert (design / f).exists() is (f != own), f"{role}: {f}"


@pytest.mark.parametrize("folder", ["/", "/rtl", "/tests"])
def test_a_folder_is_not_deleted(design, folder):
    rt = SimpleNamespace(session=Session(design=design, board="nexys_a7_100t", bank=None), design=design, cfg=SimpleNamespace(arms=()))
    try:
        gr._jail_backend(rt, "rtl").delete(folder)
    except Exception:  # noqa: BLE001
        pass
    assert all((design / f).exists() for f in FILES)
