import { useEffect, useState } from "react";
import { useLiveData, usePoll } from "./useLiveData.js";
import { Compass, DirectionArrow, Heatmap, LineChart, TankMap, fishColor } from "./components/Charts.jsx";

const RANGES = [
  { label: "10 min", minutes: 10 },
  { label: "1 hour", minutes: 60 },
  { label: "24 hours", minutes: 1440 },
];

export default function App() {
  const [range, setRange] = useState(10);
  const { connected, status, latest, trails, liveAlerts } = useLiveData();
  const history = usePoll(`/api/history?minutes=${range}`, 5000);
  const directions = usePoll(`/api/directions?minutes=${range}`, 5000);
  const heatmap = usePoll(`/api/heatmap?minutes=${range}`, 10000);
  const fishStats = usePoll(`/api/fish-stats?minutes=${range}`, 5000);
  const storedAlerts = usePoll(`/api/alerts?limit=20`, 15000);

  const online = status?.tracker_online;
  const fish = (online && latest?.fish) || [];
  const moving = fish.filter((f) => f.direction !== "Stationary");
  const avgSpeed = fish.length ? fish.reduce((a, f) => a + f.speed, 0) / fish.length : 0;

  // merge live alerts with stored ones, newest first, no duplicates
  const seen = new Set();
  const alerts = [...liveAlerts, ...(storedAlerts || [])].filter((a) => !seen.has(a.id) && seen.add(a.id)).slice(0, 20);

  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo">🐟</span>
          <div>
            <h1>Aquarium Fish Tracker</h1>
            <p className="muted">Live fish movement and direction from the top-view camera</p>
          </div>
        </div>
        <div className="header-right">
          <Pill ok={connected} label={connected ? "Dashboard live" : "Connecting…"} />
          <Pill ok={online} label={online ? "Tracker online" : "Tracker offline"} />
          {status?.mqtt_enabled && <Pill ok={status.mqtt_connected} label="MQTT" />}
          <select value={range} onChange={(e) => setRange(+e.target.value)}>
            {RANGES.map((r) => <option key={r.minutes} value={r.minutes}>{r.label}</option>)}
          </select>
          <a className="btn" href={`/api/export.csv?minutes=${range}`}>Export CSV</a>
          {"Notification" in window && Notification.permission === "default" && (
            <button className="btn" onClick={() => Notification.requestPermission()}>Enable alerts</button>
          )}
        </div>
      </header>

      <section className="kpis">
        <Kpi label="Fish detected" value={fish.length} />
        <Kpi label="Moving now" value={moving.length} sub={fish.length ? `${Math.round((moving.length / fish.length) * 100)}%` : ""} />
        <Kpi label="Average speed" value={avgSpeed.toFixed(0)} sub="px/s" />
        <Kpi label="Last update" value={status?.last_seen ? new Date(status.last_seen * 1000).toLocaleTimeString() : "—"} />
      </section>

      <section className="grid two">
        <Card title="Live camera">
          <VideoFeed url={status?.video_url} />
        </Card>
        <Card title="Live tank map (top view)">
          <TankMap latest={online ? latest : null} trails={trails} />
        </Card>
      </section>

      <Card title="Fish right now">
        {fish.length === 0 ? (
          <div className="empty">No fish detected. Is the tracker running?</div>
        ) : (
          <div className="fishcards">
            {fish.map((f) => (
              <div className="fishcard" key={f.id} style={{ borderColor: fishColor(f.id) }}>
                <div className="fishid" style={{ color: fishColor(f.id) }}>Fish #{f.id}</div>
                <div className="fishdir"><DirectionArrow direction={f.direction} /> {f.direction}</div>
                <div className="muted">{f.speed.toFixed(0)} px/s · ({f.x}, {f.y})</div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <section className="grid three">
        <Card title="Swimming directions">
          <Compass counts={directions} />
        </Card>
        <Card title="Activity over time">
          <LineChart data={history} series={[
            { key: "count", label: "Fish detected", color: "#4fc3f7" },
            { key: "moving", label: "Fish moving", color: "#81c784" },
          ]} />
          <LineChart data={history} height={110} unit="px/s" series={[
            { key: "speed", label: "Average speed", color: "#ffb74d" },
          ]} />
        </Card>
        <Card title="Where fish spend time">
          <Heatmap data={heatmap} />
        </Card>
      </section>

      <section className="grid two">
        <Card title="Per-fish statistics">
          {!fishStats?.length ? <div className="empty">No data yet</div> : (
            <table>
              <thead><tr><th>Fish</th><th>Samples</th><th>Avg speed</th><th>Max speed</th><th>Active</th></tr></thead>
              <tbody>
                {fishStats.map((s) => (
                  <tr key={s.fish_id}>
                    <td style={{ color: fishColor(s.fish_id) }}>#{s.fish_id}</td>
                    <td>{s.samples}</td><td>{s.avg_speed} px/s</td><td>{s.max_speed} px/s</td>
                    <td><div className="bar"><i style={{ width: `${s.active_pct}%` }} /></div>{s.active_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="muted small">Fish IDs can change when fish cross paths or leave the view.</p>
        </Card>
        <Card title="Alerts">
          {!alerts.length ? <div className="empty">No alerts</div> : (
            <ul className="alerts">
              {alerts.map((a) => (
                <li key={a.id} className={a.level}>
                  <span>{a.message}</span>
                  <time>{new Date(a.ts * 1000).toLocaleString()}</time>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>

      <footer className="muted small">
        Data: tracker → {status?.mqtt_enabled ? `MQTT (${status.mqtt_topic})` : "HTTP"} → FastAPI → WebSocket → this dashboard
      </footer>
    </div>
  );
}

function Card({ title, children }) {
  return (
    <div className="card">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

function Kpi({ label, value, sub }) {
  return (
    <div className="card kpi">
      <span className="muted">{label}</span>
      <strong>{value}</strong>
      {sub && <span className="muted">{sub}</span>}
    </div>
  );
}

function Pill({ ok, label }) {
  return <span className={`pill ${ok ? "ok" : "bad"}`}><i />{label}</span>;
}

function VideoFeed({ url }) {
  const [failed, setFailed] = useState(false);
  const [key, setKey] = useState(0);
  useEffect(() => {          // retry the stream every 5 s while it is down
    if (!failed) return;
    const id = setTimeout(() => { setFailed(false); setKey((k) => k + 1); }, 5000);
    return () => clearTimeout(id);
  }, [failed, key]);
  if (!url) return <div className="empty video">Loading…</div>;
  if (failed) {
    return (
      <div className="empty video">
        Video stream not available ({url})
        <button className="btn" onClick={() => { setFailed(false); setKey((k) => k + 1); }}>Retry</button>
      </div>
    );
  }
  return <img key={key} className="video" src={`${url}?k=${key}`} alt="Live aquarium camera" onError={() => setFailed(true)} />;
}
