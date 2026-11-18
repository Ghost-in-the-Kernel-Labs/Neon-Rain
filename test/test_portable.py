"""The viewer on Windows (Ghost's order 2026-11-18; docs/LOCAL.md), as far as Linux can show it.

Proved here: the lock on POSIX (fcntl), the viewer's import path read from its syntax (no POSIX-only import or call,
nothing outside the viewer's lock), the viewer's lock a part of requirements.lock, the lock folders' defaults and the
UTF-8 refusal. Only simulated: Windows itself. `windows` imports the viewer's modules afresh with `fcntl` unimportable
and a fake `msvcrt` (FakeMsvcrt: locks keyed by file and byte offset, exclusive between handles, LK_NBLCK refused at
once, LK_LOCK giving up after `patience` as the real one gives up after ten seconds); the real msvcrt is not run."""
import errno
import importlib
import os
import sys
import threading
import types
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from scripts.checks import filelock, portable

OURS = ("scripts", "neonrain")


class FakeMsvcrt(types.ModuleType):
    """msvcrt.locking's contract: a byte range locked from the handle's position, one handle at a time."""

    LK_UNLCK, LK_LOCK, LK_NBLCK = 0, 1, 2

    def __init__(self, patience: float) -> None:
        super().__init__("msvcrt")
        self.patience = patience
        self.owners: dict[tuple[int, int, int, int], int] = {}
        self.calls: list[tuple[int, int]] = []
        self.change = threading.Condition()

    def locking(self, fd: int, mode: int, nbytes: int) -> None:
        stat = os.fstat(fd)
        key = (stat.st_dev, stat.st_ino, os.lseek(fd, 0, os.SEEK_CUR), nbytes)
        with self.change:
            self.calls.append((mode, key[2]))
            if mode == self.LK_UNLCK:
                if self.owners.get(key) != fd:
                    raise OSError(errno.EACCES, "Permission denied: not locked by this handle")
                del self.owners[key]
                self.change.notify_all()
                return
            if mode == self.LK_LOCK:
                self.change.wait_for(lambda: key not in self.owners, self.patience)
            if key in self.owners:
                raise OSError(errno.EACCES if mode == self.LK_NBLCK else errno.EDEADLK, "locked by another handle")
            self.owners[key] = fd


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeMsvcrt]:
    """Our modules imported afresh as on Windows: no fcntl, the fake msvcrt; sys.modules restored after."""
    saved = [name for name in sys.modules if name.split(".")[0] in OURS]
    for name in saved:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "fcntl", None)
    fake = FakeMsvcrt(patience=0.05)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(sys, "path", list(sys.path))
    yield fake
    for name in [n for n in sys.modules if n.split(".")[0] in OURS and n not in saved]:
        del sys.modules[name]


def test_the_viewer_path_holds_nothing_windows_lacks(root: Path) -> None:
    assert portable.problems(root) == []
    assert portable.lock_problems(root) == []


def test_the_closure_follows_our_imports_at_any_depth(root: Path) -> None:
    found = portable.closure(root)
    assert found[0] == Path(portable.ENTRY)
    assert {Path("scripts/checks/filelock.py"), Path("scripts/checks/frontlive.py"), Path("neonrain/chain/tx.py"),
            Path("neonrain/__init__.py")} <= set(found)
    assert Path("scripts/checks/supply_chain.py") not in found


def plant(tmp_path: Path, root: Path, files: dict[str, str]) -> Path:
    """A root with the real locks and the given files; scripts/frontend.py imports scripts/checks/a.py."""
    for name in ("requirements.lock", portable.VIEWER_LOCK):
        (tmp_path / name).write_text((root / name).read_text())
    for name, source in {"scripts/frontend.py": "from scripts.checks import a\n", **files}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(source)
    return tmp_path


def test_each_thing_windows_lacks_is_caught_and_a_fallback_is_not(tmp_path: Path, root: Path) -> None:
    files = {
        "scripts/checks/a.py": "import os\nimport signal\nimport numpy\nfrom neonrain.b import c\nos.fork()\n"
                               "signal.alarm(1)\ntry:\n    import fcntl\nexcept ImportError:\n    import msvcrt\n",
        "neonrain/__init__.py": "",
        "neonrain/b/__init__.py": "from . import c\n",
        "neonrain/b/c.py": "import pwd\nfrom fcntl import flock\nimport polars\n",
    }
    assert portable.problems(plant(tmp_path, root, files)) == [
        "scripts/checks/a.py imports numpy, which requirements-viewer.lock does not pin",
        "scripts/checks/a.py uses os.fork, which Windows lacks",
        "scripts/checks/a.py uses signal.alarm, which Windows lacks",
        "neonrain/b/c.py imports pwd, which Windows lacks",
        "neonrain/b/c.py imports fcntl, which Windows lacks",
    ]


def test_the_viewer_lock_must_be_a_part_of_the_main_lock(tmp_path: Path, root: Path) -> None:
    good = "a" * 64
    (tmp_path / "requirements.lock").write_text(f"polars==2.0.0 \\\n    --hash=sha256:{good}\n")
    (tmp_path / portable.VIEWER_LOCK).write_text(
        f"polars==2.0.0 \\\n    --hash=sha256:{good} \\\n    --hash=sha256:{'b' * 64}\nnumpy==2.0 \\\n"
        f"    --hash=sha256:{good}\n")
    assert portable.lock_problems(tmp_path) == [
        "requirements-viewer.lock pins numpy, which requirements.lock does not",
        "requirements-viewer.lock: polars has 1 hashes requirements.lock does not",
    ]
    (tmp_path / portable.VIEWER_LOCK).write_text("polars==1.9.0 \\\n    # via x\n")
    assert portable.lock_problems(tmp_path) == ["requirements-viewer.lock pins polars 1.9.0, requirements.lock 2.0.0"]
    (tmp_path / portable.VIEWER_LOCK).write_text("polars==2.0.0\n")
    assert portable.lock_problems(tmp_path) == ["requirements-viewer.lock: polars has no hash"]


def test_the_viewer_lock_holds_the_four_platform_wheels_and_no_more(root: Path) -> None:
    """R-062 (4) and (7): Windows x64 and Linux x86_64 as before, byte for byte, and macOS arm64 and x86_64 (a
    reviewer's Mac); polars is one universal wheel. Every hash is one requirements.lock holds (lock_problems)."""
    from scripts.checks import supply_chain
    viewer = supply_chain.lock_entries((root / portable.VIEWER_LOCK).read_text())
    assert viewer == {
        "polars": ("2.0.0", {"35d62f3541b7a6d4c360a2e2f07fccc0c2bcbd33b0ea51c83a25417a47a3f3ad"}),
        "polars-runtime-32": ("2.0.0", {
            "7da1caf3c7b4f397fb213c984013a0c755557619a2d511899a1ff74392484078",  # cp310-abi3-win_amd64
            "0d6ac584ea2b38913784db943879412380d92e28ab9cb88e20a77ba71ba3f911",  # cp310-abi3-manylinux_2_17_x86_64
            "7012d8a0201bd95638545ce8f256c0efe2c5cab0f806eb043021dddde5a9498b",  # cp310-abi3-macosx_11_0_arm64
            "ffb7ac6cf4e8c4a652df1951e3c3840c7c23a033603d5a9efd422fa8dd699d82",  # cp310-abi3-macosx_10_12_x86_64
        }),
    }
    assert portable.lock_problems(root) == []


def waits(hold: Path, take: Callable[[], None]) -> None:
    """While `hold` is held, `take()` in a thread does not finish; once released, it does."""
    done = threading.Event()
    worker = threading.Thread(target=lambda: (take(), done.set()))
    with filelock.held(hold):
        worker.start()
        assert not done.wait(0.3)
    assert done.wait(5)
    worker.join()


def test_on_posix_the_lock_is_flock_exclusive_and_refuses_or_waits(tmp_path: Path) -> None:
    assert filelock.fcntl is not None
    path = tmp_path / ".x.lock"
    with filelock.held(path), pytest.raises(filelock.Held), filelock.held(path, block=False):
        pass
    with filelock.held(path, block=False):
        pass  # free again once released

    def take() -> None:
        with filelock.held(path):
            pass
    waits(path, take)


def test_on_windows_the_lock_is_msvcrt_and_refuses_at_once(windows: FakeMsvcrt, tmp_path: Path) -> None:
    lock = importlib.import_module("scripts.checks.filelock")
    assert lock.fcntl is None and lock.msvcrt is windows
    path = tmp_path / ".x.lock"
    path.write_text("not empty")  # a handle opened to append sits at the end: the lock must still be byte 0
    with lock.held(path), pytest.raises(lock.Held), lock.held(path, block=False):
        pass
    assert windows.owners == {} and {offset for _, offset in windows.calls} == {0}
    with lock.held(path, block=False):
        assert len(windows.owners) == 1


def test_on_windows_frontlive_is_one_at_a_time(windows: FakeMsvcrt, tmp_path: Path) -> None:
    frontlive = importlib.import_module("scripts.checks.frontlive")
    with frontlive.one_at_a_time(tmp_path / "live"), pytest.raises(frontlive.LiveError, match="one at a time"):
        with frontlive.one_at_a_time(tmp_path / "live"):
            pass
    with frontlive.one_at_a_time(tmp_path / "live"):
        pass
    assert windows.owners == {}


def test_on_windows_the_limiter_waits_past_msvcrt_giving_up(windows: FakeMsvcrt, tmp_path: Path) -> None:
    avaxclient = importlib.import_module("scripts.checks.avaxclient")
    lock = importlib.import_module("scripts.checks.filelock")
    assert avaxclient.filelock is lock and lock.fcntl is None
    limiter = avaxclient.Limiter(tmp_path / "locks", "rpc", lambda: 0.0, lambda seconds: None)
    done = threading.Event()
    worker = threading.Thread(target=lambda: (limiter.change(lambda state: state.update(count=7)), done.set()))
    with lock.held(limiter.lock):
        worker.start()
        assert not done.wait(0.3)
    assert done.wait(5)
    worker.join()
    assert limiter.read()["count"] == 7
    assert sum(mode == windows.LK_LOCK for mode, _ in windows.calls) >= 3  # gave up, tried again, still waited


def test_on_windows_the_viewer_imports_and_answers(windows: FakeMsvcrt, tmp_path: Path) -> None:
    cli = importlib.import_module("scripts.frontend")
    status, body = cli.answer(tmp_path, "/api/networks", {})
    assert status == 200 and body
    live = cli.real_live(tmp_path, tmp_path / "avax", tmp_path / "sol")
    client, _guard = live.routes["avalanche"].make()
    assert sorted(client.limiters) == ["data", "rpc"]
    assert cli.main(["--data", str(cli.ROOT)]) == 2  # the repository refused, as on Linux


def test_a_lock_folder_not_given_is_the_fetch_scripts_else_under_data(tmp_path: Path) -> None:
    from scripts import frontend as cli
    fixed, data = tmp_path / "nr-data/avax", tmp_path / "C/nr-data"
    assert cli.lock_folder(tmp_path / "given", fixed, data) == tmp_path / "given"
    assert cli.lock_folder(None, fixed, data) == data / "avax"
    fixed.mkdir(parents=True)
    assert cli.lock_folder(None, fixed, data) == fixed


def test_windows_without_utf8_is_refused(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from scripts import frontend as cli
    assert cli.text_problem("nt", "cp1252").startswith("refused: this Python reads text as cp1252")
    assert cli.text_problem("nt", "utf-8") is None and cli.text_problem("nt", "cp65001") is None
    assert cli.text_problem("posix", "latin-1") is None
    monkeypatch.setattr(cli.locale, "getpreferredencoding", lambda do_setlocale: "cp1252")
    monkeypatch.setattr(cli.os, "name", "nt")
    assert cli.main(["--data", "elsewhere"]) == 2
    monkeypatch.undo()
    assert "-X utf8" in capsys.readouterr().err
