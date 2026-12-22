import { useEffect, useRef, useState } from "react";

const TRAIL_LENGTH = 30; // snapshots of history kept per fish for the live map

/** Connects to the backend WebSocket, reconnects automatically, and keeps live state. */
export function useLiveData() {
  const [connected, setConnected] = useState(false);
  const [status, setStatus] = useState(null);
  const [latest, setLatest] = useState(null);
  const [trails, setTrails] = useState({});
  const [liveAlerts, setLiveAlerts] = useState([]);
  const wsRef = useRef(null);

  useEffect(() => {
    let stopped = false;
    let retry;

    function connect() {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws`);
      wsRef.current = ws;
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!stopped) retry = setTimeout(connect, 2000);
      };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "status") setStatus(msg.data);
        if (msg.type === "alert") {
          setLiveAlerts((a) => [msg.data, ...a].slice(0, 50));
          notify(msg.data);
        }
        if (msg.type === "snapshot") {
          const snap = msg.data;
          setLatest(snap);
          setStatus((s) => (s ? { ...s, last_seen: snap.received } : s));
          setTrails((prev) => {
            const next = {};
            for (const f of snap.fish) {
              next[f.id] = [...(prev[f.id] || []), [f.x, f.y]].slice(-TRAIL_LENGTH);
            }
            return next; // fish that disappeared are dropped
          });
        }
      };
    }

    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      wsRef.current?.close();
    };
  }, []);

  return { connected, status, latest, trails, liveAlerts };
}

function notify(alert) {
  if (alert.level !== "danger" && alert.level !== "warning") return;
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification("Fish Tracker alert", { body: alert.message });
  }
}

/** Polls a REST endpoint every `ms` milliseconds. */
export function usePoll(url, ms = 5000) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let alive = true;
    async function load() {
      try {
        const r = await fetch(url);
        if (r.ok && alive) setData(await r.json());
      } catch {
        /* backend not reachable yet */
      }
    }
    load();
    const id = setInterval(load, ms);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [url, ms]);
  return data;
}
