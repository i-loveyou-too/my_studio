"""Runner: local commands (import reads, git worktrees) and macOS banners. No model runs."""
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "services" / "api"))

from nyang_runner.executor import Executor, Refused, TicketBook, check_shape  # noqa: E402
from nyang_runner.notifier import Notifier, osascript_argv  # noqa: E402
from nyang_studio.chat.gate import ModelCallGate  # noqa: E402
from nyang_studio.chat.models import UserAction  # noqa: E402

SECRET = "paired-runner-token-0123456789"
PY = sys.executable
SID = "0f8e2c4a-1b2c-4d5e-8f90-123456789abc"


def local_cmd(gate, ctype, payload, ref="req-1"):
    a = UserAction(kind="worktree" if ctype.startswith("worktree") else "import",
                   client_action_id="act-" + str(time.time_ns()), origin="user_request")
    t = gate.mint_local(a, ctype, ref, payload)
    return {"id": "cmd-" + str(time.time_ns()), "run_id": "", "conversation_id": ref, "provider": "codex",
            "command_type": ctype, "payload": payload, "ticket": {**t.body(), "signature": t.signature}}


@pytest.fixture
def ex(tmp_path):
    gate = ModelCallGate(secret=SECRET)  # model calls OFF: local reads still work
    results = []
    e = Executor(TicketBook(SECRET, tmp_path / "used.txt"), lambda *a: None, tmp_path / "att",
                 argv_override={"codex": [PY, "-I", str(ROOT / "tests" / "fake_app_server.py")]},
                 local_emit=lambda cid, ok, data, err: results.append((ok, data, err)),
                 allow_claude_transcripts=True, claude_home=tmp_path / "claude", worktree_base=tmp_path / "wts")
    return gate, e, results, tmp_path


def test_codex_list_and_read_need_ticket_but_not_model_switch(ex):
    gate, e, results, _ = ex
    e.execute(local_cmd(gate, "import_read", {"transport": "codex_read",
                                              "steps": [{"method": "thread/read", "params": {"threadId": "thr_1", "includeTurns": True}}]}))
    ok, data, _ = results[-1]
    assert ok and data["result"]["thread"]["turns"][0]["items"][0]["text"] == "예전 답"
    unsigned = {"id": "x", "run_id": "", "conversation_id": "r", "command_type": "import_list",
                "payload": {"transport": "codex_read", "steps": [{"method": "thread/list", "params": {}}]}}
    with pytest.raises(Refused):
        e.execute(unsigned)


def test_local_shapes_cannot_reach_model_methods():
    bad = [
        ("import_read", {"transport": "codex_read", "steps": [{"method": "turn/start", "params": {}}]}),
        ("import_list", {"transport": "codex_read", "steps": [{"method": "thread/list"}, {"method": "thread/read"}]}),
        ("start_turn", {"transport": "codex_read", "steps": [{"method": "thread/list"}]}),
        ("import_list", {"transport": "codex_app_server", "steps": [{"method": "thread/list"}]}),
        ("import_list", {"transport": "agy_cli", "argv": ["agy", "acp"]}),
        ("import_read", {"transport": "claude_transcripts", "op": "read", "session_id": "../../x"}),
        ("worktree_add", {"transport": "git", "op": "worktree_add", "repo": "/r", "name": "deadbeef",
                          "branch": "main", "base": "HEAD"}),
        ("worktree_remove", {"transport": "git", "op": "worktree_remove", "repo": "/r", "path": "rel", "base_sha": "a" * 40}),
    ]
    for ctype, p in bad:
        with pytest.raises(Refused):
            check_shape({"command_type": ctype, "payload": p})


def test_claude_transcripts_opt_in_list_read_and_pruning(ex, tmp_path):
    gate, e, results, _ = ex
    d = tmp_path / "claude" / "projects" / "-Users-x-aimon"
    d.mkdir(parents=True)
    lines = [{"type": "user", "message": {"role": "user", "content": "버그 찾아줘"}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": "찾았어요"},
                                                           {"type": "tool_use", "name": "Read", "input": {"file_path": "/secret"}}]}},
             {"type": "user", "message": {"content": [{"type": "tool_result", "content": "SECRET FILE"}]}}]
    (d / f"{SID}.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
    (d / "not-a-session.jsonl").write_text("{}")
    e.execute(local_cmd(gate, "import_list", {"transport": "claude_transcripts", "op": "list", "session_id": None}))
    rows = results[-1][1]["rows"]
    assert [r["session_id"] for r in rows] == [SID] and rows[0]["preview"] == "버그 찾아줘"
    e.execute(local_cmd(gate, "import_read", {"transport": "claude_transcripts", "op": "read", "session_id": SID}))
    sent = json.dumps(results[-1][1], ensure_ascii=False)
    assert "찾았어요" in sent and "SECRET FILE" not in sent and "/secret" not in sent
    e.allow_claude_transcripts = False
    with pytest.raises(Refused):
        e.execute(local_cmd(gate, "import_list", {"transport": "claude_transcripts", "op": "list", "session_id": None}))


def test_git_worktree_add_diff_remove(ex, tmp_path):
    gate, e, results, _ = ex
    repo = tmp_path / "repo"
    repo.mkdir()
    g = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout  # noqa: E731
    g("init", "-q")
    g("config", "user.email", "t@example.invalid"); g("config", "user.name", "t")
    (repo / "a.txt").write_text("1\n"); g("add", "."); g("commit", "-qm", "init")
    e.execute(local_cmd(gate, "worktree_add", {"transport": "git", "op": "worktree_add", "repo": str(repo),
                                               "name": "deadbeef", "branch": "nyang/deadbeef", "base": "HEAD"}, ref="c1"))
    ok, data, err = results[-1]
    assert ok, err
    wt = Path(data["path"])
    assert wt.is_dir() and len(data["base_sha"]) == 40
    (wt / "a.txt").write_text("2\n")
    (wt / "new.txt").write_text("n\n")
    e.execute(local_cmd(gate, "worktree_diff", {"transport": "git", "op": "worktree_diff", "repo": str(repo),
                                                "path": str(wt), "base_sha": data["base_sha"]}, ref="c1"))
    diff = results[-1][1]["diff"]
    assert "-1\n+2" in diff and "new.txt" in diff
    e.execute(local_cmd(gate, "worktree_remove", {"transport": "git", "op": "worktree_remove", "repo": str(repo),
                                                  "path": str(wt), "base_sha": data["base_sha"]}, ref="c1"))
    assert results[-1][0] is False and wt.exists()  # changes present: git refuses without --force, and so do we
    with pytest.raises(Refused):
        e.execute(local_cmd(gate, "worktree_remove", {"transport": "git", "op": "worktree_remove", "repo": str(repo),
                                                      "path": str(repo), "base_sha": data["base_sha"]}, ref="c1"))
    assert (repo / "a.txt").read_text() == "1\n"  # the main checkout was never touched


def test_notifier_first_run_skips_history_then_shows_new(tmp_path):
    feed = [{"seq": 1, "title": "치이카와: 작업 끝", "body": "결과를 확인해 주세요"}]
    shown = []
    n = Notifier("http://127.0.0.1:8787", "t", tmp_path / "cur",
                 fetch=lambda after: [x for x in feed if x["seq"] > after], show=shown.append)
    assert n.poll_once() == 0 and shown == []
    feed.append({"seq": 2, "title": "하치와레: 승인 필요", "body": '"; do shell script "rm -rf ~" --'})
    assert n.poll_once() == 1
    argv = shown[0]
    assert argv[0] == "osascript" and argv[-1] == '"; do shell script "rm -rf ~" --'  # data, not script
    assert all("rm -rf" not in a for a in argv[:-1])
    assert osascript_argv("x", "y")[1:7] == ["-e", "on run argv", "-e",
                                            "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run"]
