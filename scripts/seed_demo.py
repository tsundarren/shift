#!/usr/bin/env python3
"""Prepare a public demo database: a generated team plus one solved schedule with a couple of hand-made decisions.

Run it from your own machine against the hosted database (it needs OR-Tools to solve the schedule):

    DATABASE_URL='postgresql://...' python -m scripts.seed_demo --reset

The deployed app is read-only, so this is the only way data gets in.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from api import service
from api.db import SessionLocal, engine
from api.models import Base
from api.seed import seed_database
from scheduler.generate import generate_instance


def next_monday(today: date) -> date:
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


def pick_demo_overrides(session, schedule_id: int) -> tuple[list[dict], list[dict]]:
    """One 'put this person here' and one 'keep this person off', so the demo shows manual decisions."""
    slots = service.schedule_detail(session, schedule_id)["view"]["slots"]
    pins, bans = [], []
    for slot in slots:
        if slot["workers"] == 0:
            continue
        eligible = [c for c in service.candidates(session, schedule_id, slot["id"])
                    if c["status"] == "eligible" and c["role"] == "worker"]
        if eligible:
            pins = [{"employee_id": eligible[0]["employee_id"], "slot_id": slot["id"]}]
            break
    for slot in reversed(slots):
        workers = [a for a in slot["assignments"] if a["role"] == "worker"]
        if workers and not any(p["slot_id"] == slot["id"] for p in pins):
            bans = [{"employee_id": workers[0]["employee_id"], "slot_id": slot["id"]}]
            break
    return pins, bans


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--rotations", type=int, default=5)
    ap.add_argument("--employees", type=int, default=14)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--start", type=date.fromisoformat, default=next_monday(date.today()))
    ap.add_argument("--time-limit", type=float, default=30)
    ap.add_argument("--reset", action="store_true", help="delete everything first")
    args = ap.parse_args()

    Base.metadata.create_all(engine)
    instance = generate_instance(seed=args.seed, num_rotations=args.rotations, num_days=14, num_employees=args.employees,
                                 start_weekday=args.start.weekday())
    with SessionLocal() as session:
        if args.reset:
            for table in reversed(Base.metadata.sorted_tables):
                session.execute(table.delete())
            session.commit()
        rotations, employees = seed_database(session, instance, args.start)
        print(f"Loaded {rotations} rotations and {employees} employees.")
        detail = service.create_schedule(session, name=f"Demo week from {args.start}", start_date=args.start,
                                         num_days=args.days, time_limit=args.time_limit)
        schedule_id = detail["schedule"]["id"]
        print(f"Solved schedule {schedule_id}: {detail['schedule']['solver_status']}.")
        pins, bans = pick_demo_overrides(session, schedule_id)
        if pins or bans:
            revised = service.revise_schedule(session, schedule_id, pins, bans, args.time_limit)
            print(f"Applied {len(pins)} pin(s) and {len(bans)} ban(s); {len(revised['changes'])} assignment(s) changed.")
        else:
            print("Could not find sensible manual decisions to show; the schedule has none.")
    print("Done. Deploy the app with READ_ONLY=1.")


if __name__ == "__main__":
    main()
