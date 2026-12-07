import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { AppConfig, Employee, Rotation } from "./api";
import ActivityView from "./components/ActivityView";
import RotationsView from "./components/RotationsView";
import ScheduleView from "./components/ScheduleView";
import TeamView from "./components/TeamView";
import { describeThrown } from "./lib/errors";

type Tab = "schedule" | "team" | "rotations" | "activity";
const TABS: [Tab, string][] = [["schedule", "Schedule"], ["team", "Team"], ["rotations", "Rotations"], ["activity", "Activity"]];

export default function App() {
  const [tab, setTab] = useState<Tab>("schedule");
  const [rotations, setRotations] = useState<Rotation[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [config, setConfig] = useState<AppConfig>({ read_only: false, max_solve_seconds: 30 });

  const reload = useCallback(async () => {
    try {
      const [r, e] = await Promise.all([api.listRotations(), api.listEmployees()]);
      setRotations(r);
      setEmployees(e);
      setError(null);
    } catch (err) {
      setError(describeThrown(err));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void reload();
    api.config().then(setConfig).catch(() => undefined); // an older server without /api/config just stays editable
  }, [reload]);

  return (
    <div className="page">
      <header>
        <span className="brand">Shift</span>
        <nav>
          {TABS.map(([id, label]) => (
            <button key={id} className={tab === id ? "tab active" : "tab"} onClick={() => setTab(id)}>{label}</button>
          ))}
        </nav>
        <span className="muted">synthetic data</span>
      </header>
      {config.read_only && (
        <p className="banner">
          Read-only demo with synthetic data. Explore the schedule, click a shift, and ask &quot;Why not?&quot;; nothing here can be changed.
        </p>
      )}
      {error && <p className="error">Could not reach the server: {error}. Is the API running on port 8000?</p>}
      {loaded && tab === "schedule" && <ScheduleView employees={employees} rotations={rotations} readOnly={config.read_only} />}
      {loaded && tab === "team" && <TeamView employees={employees} rotations={rotations} onChanged={reload} readOnly={config.read_only} />}
      {loaded && tab === "rotations" && <RotationsView rotations={rotations} onChanged={reload} readOnly={config.read_only} />}
      {loaded && tab === "activity" && <ActivityView />}
    </div>
  );
}
