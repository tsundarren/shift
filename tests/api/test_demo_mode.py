"""The public demo is read-only and protected against overload. Needs Postgres."""
from contextlib import ExitStack

from api import config, service
from api.limits import SlidingWindowLimiter
from api.routes import solve_gate
from tests.api.conftest import MONDAY, small_team


def build(client):
    """A team and a solved schedule, created while the app is still writable."""
    small_team(client)
    r = client.post("/api/schedules", json=dict(name="Demo", start_date=MONDAY, num_days=3, time_limit=10))
    assert r.status_code == 201, r.text
    return r.json()


def assigned_pair(detail):
    slot = next(s for s in detail["view"]["slots"] if s["assignments"])
    return slot["assignments"][0]["employee_id"], slot["id"]


def test_the_config_endpoint_reports_the_mode(client, monkeypatch):
    monkeypatch.delenv("READ_ONLY", raising=False)
    assert client.get("/api/config").json() == {"read_only": False, "max_solve_seconds": 30}
    monkeypatch.setenv("READ_ONLY", "1")
    assert client.get("/api/config").json() == {"read_only": True, "max_solve_seconds": 3.0}


def test_read_only_mode_refuses_every_write_and_allows_every_read(client, monkeypatch):
    detail = build(client)
    sid = detail["schedule"]["id"]
    employee_id, slot_id = assigned_pair(detail)
    monkeypatch.setenv("READ_ONLY", "1")

    writes = [
        client.post("/api/rotations", json={}),
        client.put("/api/employees/1", json={}),
        client.delete("/api/employees/1"),
        client.delete("/api/rotations/1"),
        client.post("/api/schedules", json={}),
        client.post(f"/api/schedules/{sid}/overrides", json={}),
        client.delete(f"/api/schedules/{sid}/locks/1"),
    ]
    assert [r.status_code for r in writes] == [403] * len(writes)
    assert all("read-only" in r.json()["detail"] for r in writes)

    reads = [
        client.get("/api/employees"), client.get("/api/rotations"), client.get("/api/schedules"),
        client.get(f"/api/schedules/{sid}"), client.get(f"/api/schedules/{sid}/slots/{slot_id}/candidates"),
        client.get(f"/api/schedules/{sid}/explain", params=dict(employee_id=employee_id, slot_id=slot_id)),
        client.get("/api/audit"), client.get("/healthz"),
    ]
    assert [r.status_code for r in reads] == [200] * len(reads)
    assert len(client.get("/api/employees").json()) == 4          # nothing was changed


def test_explanations_are_capped_at_the_demo_solve_limit(client, monkeypatch):
    detail = build(client)
    employee_id, slot_id = assigned_pair(detail)
    seen = []
    monkeypatch.setattr(service, "explain", lambda session, schedule_id, employee, slot, time_limit: seen.append(time_limit) or {})
    params = dict(employee_id=employee_id, slot_id=slot_id, time_limit=30)
    url = f"/api/schedules/{detail['schedule']['id']}/explain"

    monkeypatch.setenv("READ_ONLY", "1")
    client.get(url, params=params)
    monkeypatch.delenv("READ_ONLY")
    client.get(url, params=params)
    assert seen == [3.0, 30]


def test_a_busy_server_turns_requests_away_politely(client):
    detail = build(client)
    employee_id, slot_id = assigned_pair(detail)
    url = f"/api/schedules/{detail['schedule']['id']}/explain"
    with ExitStack() as stack:
        for _ in range(config.max_concurrent_solves()):
            stack.enter_context(solve_gate.slot())             # occupy every solve slot
        busy = client.get(url, params=dict(employee_id=employee_id, slot_id=slot_id))
    assert busy.status_code == 503 and "busy" in busy.json()["detail"] and busy.headers["retry-after"] == "5"
    assert client.get(url, params=dict(employee_id=employee_id, slot_id=slot_id)).status_code == 200


def test_one_visitor_cannot_hammer_the_explain_endpoint(client, monkeypatch):
    detail = build(client)
    employee_id, slot_id = assigned_pair(detail)
    url = f"/api/schedules/{detail['schedule']['id']}/explain"
    monkeypatch.setattr("api.routes.explain_limiter", SlidingWindowLimiter(2))
    codes = [client.get(url, params=dict(employee_id=employee_id, slot_id=slot_id)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
