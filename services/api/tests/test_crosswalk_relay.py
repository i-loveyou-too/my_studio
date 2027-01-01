"""Crosswalk: Muse and 요밍 (dots) — assign, message, results, status. Only on the user's click."""
import ast
from pathlib import Path

import pytest

from nyang_studio.chat.crosswalk import CrosswalkRelay

from test_durable_security import H, make

RT_OK = {"text": "posted k3n9x2"}


class Fake:
    def __init__(self):
        self.calls, self.fail = [], False
        self.replies = {"new": "요밍: 공모전 3개 찾았어요", "list": "task abcd1234 · 공모전 찾기 · done", "members": "Muse · online · 2 open tasks"}

    def __call__(self, tool, body):
        if self.fail:
            raise OSError("network down")
        self.calls.append((tool, body))
        if tool == "post":
            return RT_OK
        if tool == "tasks":
            return {"text": "task abcd1234 added for 요밍 (dots)"} if body["action"] == "add" else {"text": self.replies["list"]}
        return {"text": self.replies.get(body["action"], "")}


@pytest.fixture
def env(tmp_path):
    c, app, emp = make(tmp_path)
    work = tmp_path / "w"; work.mkdir()
    p = c.post("/api/v1/projects", json={"name": "A", "roots": [str(work)]}).json()["id"]
    svc = app.state.chat["live"]
    return c, app, emp, svc, p, work


def friend(c, emp, who):
    return [f for f in c.get("/api/v1/relay/crosswalk/friends").json() if f["employee_id"] == emp[who]][0]


def setup_yoming(c, emp, svc, p, work, fake):
    c.put(f"/api/v1/relay/crosswalk/targets/{emp['여우']}", json={"crosswalk": "nyang-studio", "agent_name": "요밍 (dots)"})
    svc.relay = CrosswalkRelay(fake)
    return c.post("/api/v1/conversations", json={"project_id": p, "employee_id": emp["여우"], "work_folder": str(work)}).json()["id"]


def test_friend_states_without_any_call(env):
    c, app, emp, svc, p, work = env
    f = friend(c, emp, "여우")
    assert f["state"] == "not_configured" and f["last_activity_at"] is None
    c.put(f"/api/v1/relay/crosswalk/targets/{emp['여우']}", json={"crosswalk": "nyang-studio", "agent_name": "요밍 (dots)"})
    assert friend(c, emp, "여우")["state"] == "no_key"  # key lives only on the Mac
    fake = Fake()
    svc.relay = CrosswalkRelay(fake)
    assert friend(c, emp, "여우")["state"] == "ready"
    assert {f["name"] for f in c.get("/api/v1/relay/crosswalk/friends").json()} == {"모몽가", "도라미", "햄토리", "여우"}
    assert fake.calls == []  # listing friends never calls Crosswalk


def test_message_goes_to_yoming_by_name_only_on_click(env):
    c, app, emp, svc, p, work = env
    fake = Fake()
    cid = setup_yoming(c, emp, svc, p, work, fake)
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    assert c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "공모전 찾아줘"}).status_code == 428
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "공모전 찾아줘"}, headers=H())
    assert r.status_code == 202
    tool, body = fake.calls[-1]
    assert tool == "post" and body["crosswalk"] == "nyang-studio" and body["for"] == "요밍 (dots)"
    f = friend(c, emp, "여우")
    assert f["state"] == "ok" and f["last_sent_at"] and f["last_activity_at"] == f["last_sent_at"]


def test_assign_task_wake_needs_model_switch_but_quiet_task_does_not(env):
    c, app, emp, svc, p, work = env
    fake = Fake()
    cid = setup_yoming(c, emp, svc, p, work, fake)
    r = c.post(f"/api/v1/conversations/{cid}/relay/tasks", json={"title": "공모전 3개 찾기"}, headers=H())
    assert r.status_code == 409 and r.json()["error"]["code"] == "model_call_refused"  # waking costs the dot's usage
    assert fake.calls == []
    r = c.post(f"/api/v1/conversations/{cid}/relay/tasks", json={"title": "공모전 3개 찾기", "wake": False}, headers=H())
    assert r.status_code == 202 and r.json()["relay"]["task_id"] == "abcd1234"
    assert fake.calls[-1] == ("tasks", {"action": "add", "title": "공모전 3개 찾기", "for": "요밍 (dots)",
                                        "crosswalk": "nyang-studio", "wake": False})
    assert svc.gate.minted == 0
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    c.post(f"/api/v1/conversations/{cid}/relay/tasks", json={"title": "마감일 정리", "note": "1월 것만"}, headers=H())
    assert fake.calls[-1][1].get("wake") is None and svc.gate.minted == 1
    assert friend(c, emp, "여우")["last_task_at"]


def test_check_results_reads_with_peek_and_never_repeats(env):
    c, app, emp, svc, p, work = env
    fake = Fake()
    cid = setup_yoming(c, emp, svc, p, work, fake)
    out = c.post(f"/api/v1/conversations/{cid}/relay/check", headers=H()).json()
    assert out["new_text"] is True and out["friend"]["last_reply_at"]
    tools = [(t, b.get("action"), b.get("peek")) for t, b in fake.calls]
    assert tools == [("read", "new", True), ("tasks", "list", None)]
    texts = [m["text"] for m in c.get(f"/api/v1/conversations/{cid}/messages").json()]
    assert "요밍: 공모전 3개 찾았어요" in texts and any("abcd1234" in t for t in texts)
    again = c.post(f"/api/v1/conversations/{cid}/relay/check", headers=H()).json()
    assert again["new_text"] is False
    assert len(c.get(f"/api/v1/conversations/{cid}/messages").json()) == len(texts)
    assert fake.calls[2][1]["since"]  # second read asks only for what is newer
    assert [n["kind"] for n in c.get("/api/v1/notifications").json()] == ["done"]
    assert svc.gate.minted == 0  # reading results is free


def test_status_button_and_errors(env):
    c, app, emp, svc, p, work = env
    fake = Fake()
    setup_yoming(c, emp, svc, p, work, fake)
    assert c.post(f"/api/v1/relay/crosswalk/friends/{emp['여우']}/status").status_code == 428
    f = c.post(f"/api/v1/relay/crosswalk/friends/{emp['여우']}/status", headers=H()).json()
    assert f["status_text"] == "Muse · online · 2 open tasks" and f["status_checked_at"]
    assert fake.calls[-1] == ("read", {"action": "members", "crosswalk": "nyang-studio"})
    fake.fail = True
    r = c.post(f"/api/v1/relay/crosswalk/friends/{emp['여우']}/status", headers=H())
    assert r.status_code == 502 and r.json()["error"]["code"] == "relay_failed"
    f = friend(c, emp, "여우")
    assert f["state"] == "error" and "network down" in f["last_error"]


def test_activity_record_survives_restart_and_target_edit(env, tmp_path):
    c, app, emp, svc, p, work = env
    fake = Fake()
    cid = setup_yoming(c, emp, svc, p, work, fake)
    c.post(f"/api/v1/conversations/{cid}/relay/check", headers=H())
    c.put(f"/api/v1/relay/crosswalk/targets/{emp['여우']}", json={"crosswalk": "nyang-studio", "agent_name": "요밍 (dots)"})
    c2, app2, _ = make(tmp_path)
    f = [x for x in c2.get("/api/v1/relay/crosswalk/friends").json() if x["employee_id"] == emp["여우"]][0]
    assert f["agent_name"] == "요밍 (dots)" and f["last_reply_at"] and f["state"] == "no_key"


def test_crosswalk_tools_that_studio_never_uses():
    r = CrosswalkRelay(lambda tool, body: {"text": ""})
    for tool, body in [("settings", {"wake": {"action": "set"}}), ("crosswalks", {"action": "create"}),
                       ("account", {"action": "agents"}), ("mail", {"action": "send"}),
                       ("read", {"action": "discover"}), ("read", {"action": "new", "crosswalk": "x"}),
                       ("tasks", {"action": "done", "id": "x"})]:
        with pytest.raises(PermissionError):
            r._call(tool, body)


def test_static_only_click_paths_call_crosswalk():
    src = (Path(__file__).resolve().parents[1] / "nyang_studio" / "chat" / "service.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    callers = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for n in ast.walk(fn):
                if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Attribute) and n.value.attr == "relay"
                        and n.attr in {"send", "post_task", "list_tasks", "members", "check_replies", "open_posts", "_call"}):
                    callers.add(fn.name)
    assert callers == {"_send_relay", "assign_relay_task", "relay_status", "check_relay_replies"}, callers


def test_muse_with_name_only_sends_a_direct_message_and_reads_the_inbox(env):
    """Board empty, 받는 이름 = Muse (경림님's 도라미 card on 12-29): `to` instead of `crosswalk`."""
    c, app, emp, svc, p, work = env
    c.put(f"/api/v1/relay/crosswalk/targets/{emp['도라미']}", json={"agent_name": "Muse"})
    fake = Fake()
    svc.relay = CrosswalkRelay(fake)
    cid = c.post("/api/v1/conversations", json={"project_id": p, "employee_id": emp["도라미"], "work_folder": str(work)}).json()["id"]
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "다음 주 콘텐츠 기획 같이 보자"}, headers=H())
    assert r.status_code == 202, r.text
    tool, body = fake.calls[-1]
    assert tool == "post" and body["to"] == "Muse" and "crosswalk" not in body and "for" not in body
    c.post(f"/api/v1/conversations/{cid}/relay/check", headers=H())
    assert fake.calls[-1] == ("read", {"action": "new", "crosswalk": "inbox", "peek": True, "since": None}) or \
        (fake.calls[-1][0] == "read" and fake.calls[-1][1]["crosswalk"] == "inbox")
    # assigning a job still needs a board, and says so instead of failing silently
    r = c.post(f"/api/v1/conversations/{cid}/relay/tasks", json={"title": "기획안", "wake": False}, headers=H())
    assert r.status_code in (400, 422) and r.json()["error"]["code"] == "relay_task_invalid" and "board" in r.json()["error"]["message"], r.text
