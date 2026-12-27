"""`harness.device_env` — deploy 期的设备默认 area 写入。

约束（都是实测出来的，不是设计偏好）：
- `area.py` 只读进程环境，所以只写 `state/vars.local.yaml` 不生效；
- 用户环境写入只对新 shell 生效，当前进程不会变；
- 未知 area 是硬错误（拼错会把新产物静默丢到错误目录）；
- 注册表读不出来 = 无法校验，不伪装成"未注册"，也不阻断 deploy（workspace 是软依赖）。

测试全部走内存 store，绝不碰真实注册表。
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.device_env import AREA_ENV, PosixProfileEnv, sync_area  # noqa: E402


class MemoryStore:
    def __init__(self, value=None, name=AREA_ENV):
        self.value = value
        self.name = name
        self.writes = []

    def get(self):
        return self.value

    def set(self, value):
        self.writes.append(value)
        self.value = value


class StubbornStore(MemoryStore):
    """Accepts the write and forgets it — the only way to catch 'reported success' lies."""

    def set(self, value):
        self.writes.append(value)


class LockedStore(MemoryStore):
    """A policy-locked environment store: the write raises, nothing is persisted."""

    def set(self, value):
        raise PermissionError("registry key is write-protected")


@pytest.fixture
def device(tmp_path):
    """A repo whose device values point at a workspace with three registered areas."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "areas.toml").write_text(
        '[[area]]\nid = "personal"\nroot = "personal"\n\n'
        '[[area]]\nid = "work/acme"\nroot = "work/acme"\n',
        encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vars.yaml").write_text(
        "paths:\n"
        f'  workspace: "{workspace.as_posix()}"\n'
        "  work_area_default: work/acme\n",
        encoding="utf-8")
    return repo


def test_apply_writes_explicit_area(device, capsys):
    store = MemoryStore()
    code = sync_area(device, desired="work/acme", apply=True, store=store)

    assert code == 0
    assert store.writes == ["work/acme"]
    out = capsys.readouterr().out
    assert "unset -> work/acme" in out
    assert "new sessions only" in out  # never claim the running session sees it


def test_dry_run_never_writes(device):
    store = MemoryStore()
    assert sync_area(device, desired="work/acme", apply=False, store=store) == 0
    assert store.writes == []


def test_unknown_area_is_a_hard_error(device, capsys):
    store = MemoryStore()
    assert sync_area(device, desired="work/typo", apply=True, store=store) == 2
    assert store.writes == []
    assert "unknown area" in capsys.readouterr().err


def test_existing_correct_value_is_a_noop(device, capsys):
    store = MemoryStore("work/acme")

    def boom(_prompt):
        raise AssertionError("must not ask when the value is already right")

    assert sync_area(device, apply=True, interactive=True, store=store, ask=boom) == 0
    assert store.writes == []
    assert "= WORK_AREA_DEFAULT=work/acme" in capsys.readouterr().out


def test_existing_different_value_is_replaced_when_asked_for(device, capsys):
    store = MemoryStore("personal")
    assert sync_area(device, desired="work/acme", apply=True, store=store) == 0
    assert store.writes == ["work/acme"]
    assert "personal -> work/acme" in capsys.readouterr().out


def test_non_interactive_without_area_only_warns(device, capsys):
    store = MemoryStore()
    assert sync_area(device, apply=True, interactive=False, store=store) == 0
    assert store.writes == []
    assert "--area" in capsys.readouterr().out


def test_interactive_enter_takes_the_local_default(device):
    store = MemoryStore()
    assert sync_area(device, apply=True, interactive=True, store=store,
                     ask=lambda _p: "") == 0
    assert store.writes == ["work/acme"]


def test_interactive_number_picks_that_candidate(device):
    store = MemoryStore()
    assert sync_area(device, apply=True, interactive=True, store=store,
                     ask=lambda _p: "1") == 0
    assert store.writes == ["personal"]


def test_interactive_zero_skips(device, capsys):
    store = MemoryStore()
    assert sync_area(device, apply=True, interactive=True, store=store,
                     ask=lambda _p: "0") == 0
    assert store.writes == []
    assert "skip" in capsys.readouterr().out


def test_unregistered_current_value_is_reported(device, capsys):
    store = MemoryStore("work/gone")
    assert sync_area(device, apply=True, interactive=False, store=store) == 0
    assert "not a registered area" in capsys.readouterr().out


def test_write_that_does_not_read_back_fails(device, capsys):
    store = StubbornStore()
    assert sync_area(device, desired="work/acme", apply=True, store=store) == 2
    assert "read back" in capsys.readouterr().err


def test_locked_store_fails_without_a_traceback(device, capsys):
    store = LockedStore()
    assert sync_area(device, desired="work/acme", apply=True, store=store) == 2
    assert "FAIL writing" in capsys.readouterr().err


def test_registered_but_wrong_value_prompts_and_enter_keeps_it(device, capsys):
    """`areas.toml` is the same on every machine: a legal value from the other box must not be
    mistaken for this device's intent — but it must not be overwritten by reflex either."""
    store = MemoryStore("personal")
    assert sync_area(device, apply=True, interactive=True, store=store,
                     ask=lambda _p: "") == 0

    assert store.writes == []  # Enter = keep current
    assert "current" in capsys.readouterr().out


def test_registered_but_wrong_value_warns_when_non_interactive(device, capsys):
    store = MemoryStore("personal")
    assert sync_area(device, apply=True, interactive=False, store=store) == 0
    assert store.writes == []
    out = capsys.readouterr().out
    assert "differs from paths.work_area_default=work/acme" in out
    assert "state/vars.local.yaml" in out


def test_registered_value_without_a_local_suggestion_is_not_nagged(device, tmp_path, capsys):
    (device / "vars.yaml").write_text(
        "paths:\n" + f'  workspace: "{(tmp_path / "workspace").as_posix()}"\n',
        encoding="utf-8")
    store = MemoryStore("personal")

    def boom(_prompt):
        raise AssertionError("no suggestion means nothing to compare intent against")

    assert sync_area(device, apply=True, interactive=True, store=store, ask=boom) == 0
    assert store.writes == []
    assert "= WORK_AREA_DEFAULT=personal" in capsys.readouterr().out


def test_invalid_choice_changes_nothing(device, capsys):
    store = MemoryStore()
    assert sync_area(device, apply=True, interactive=True, store=store,
                     ask=lambda _p: "9") == 0
    assert store.writes == []
    out = capsys.readouterr().out
    assert "invalid choice" in out
    assert "no change" in out


def test_eof_on_the_prompt_changes_nothing(device, capsys):
    store = MemoryStore()

    def eof(_prompt):
        raise EOFError

    assert sync_area(device, apply=True, interactive=True, store=store, ask=eof) == 0
    assert store.writes == []
    assert "no change" in capsys.readouterr().out


def test_missing_registry_is_unchecked_not_failed(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vars.yaml").write_text(
        f'paths:\n  workspace: "{(tmp_path / "nowhere").as_posix()}"\n', encoding="utf-8")
    store = MemoryStore()
    assert sync_area(repo, desired="work/acme", apply=True, store=store) == 0
    assert store.writes == []
    assert "unchecked" in capsys.readouterr().out


def test_unreadable_registry_is_unchecked_not_failed(tmp_path, capsys):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "areas.toml").write_text("not toml [[[", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vars.yaml").write_text(
        f'paths:\n  workspace: "{workspace.as_posix()}"\n', encoding="utf-8")
    store = MemoryStore()
    assert sync_area(repo, desired="work/acme", apply=True, store=store) == 0
    assert "unchecked" in capsys.readouterr().out


def test_missing_workspace_is_unchecked(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vars.yaml").write_text("paths:\n  work_area_default: work/acme\n",
                                    encoding="utf-8")
    store = MemoryStore()
    assert sync_area(repo, desired="work/acme", apply=True, store=store) == 0
    assert store.writes == []
    assert "unchecked" in capsys.readouterr().out


class TestPosixProfileEnv:
    def test_roundtrip_and_idempotence(self, tmp_path):
        profile = tmp_path / ".profile"
        profile.write_text("# existing\nexport PATH=/usr/bin\n", encoding="utf-8")
        store = PosixProfileEnv(path=profile)

        store.set("work/acme")
        store.set("personal")

        assert store.get() == "personal"
        text = profile.read_text(encoding="utf-8")
        assert text.count("WORK_AREA_DEFAULT") == 1  # rewritten in place, no duplicate export
        assert "export PATH=/usr/bin" in text        # untouched neighbours

    def test_append_branch_keeps_the_file_and_marks_the_block(self, tmp_path):
        profile = tmp_path / ".profile"
        profile.write_text("export PATH=/usr/bin\n", encoding="utf-8")
        store = PosixProfileEnv(path=profile)

        store.set("work/acme")

        assert store.get() == "work/acme"
        assert profile.read_text(encoding="utf-8").startswith("export PATH=/usr/bin\n")

    def test_set_creates_a_missing_profile(self, tmp_path):
        profile = tmp_path / ".profile"
        store = PosixProfileEnv(path=profile)

        store.set("work/acme")

        assert store.get() == "work/acme"

    def test_duplicate_exports_collapse_to_one(self, tmp_path):
        """Two `export` lines would make the shell (last wins) disagree with what we wrote."""
        profile = tmp_path / ".profile"
        profile.write_text(
            "export WORK_AREA_DEFAULT=work/acme\n"
            "export OTHER=1\n"
            "export WORK_AREA_DEFAULT=personal\n",
            encoding="utf-8")
        store = PosixProfileEnv(path=profile)

        store.set("personal")

        text = profile.read_text(encoding="utf-8")
        assert text.count("WORK_AREA_DEFAULT") == 1
        assert store.get() == "personal"
        assert "export OTHER=1" in text


def test_windows_store_reads_the_user_scope():
    import os

    if os.name != "nt":
        pytest.skip("Windows registry only")
    from harness.device_env import WindowsUserEnv

    # Read-only: no test may write the real user environment.
    value = WindowsUserEnv("HARNESS_TEST_DEFINITELY_UNSET").get()
    assert value is None
