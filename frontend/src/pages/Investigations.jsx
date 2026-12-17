import { useCallback, useEffect, useState } from "react";
import { Search } from "react-bootstrap-icons";
import api from "../services/api";

export default function Investigations() {
  const [items, setItems] = useState([]);
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/investigations", { params: { limit: 100 } });
      setItems(data.investigations);
      setError("");
    } catch {
      setError("Investigation records could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/investigations", { params: { limit: 100 } })
      .then(({ data }) => {
        if (active) {
          setItems(data.investigations);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("Investigation records could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function detect() {
    setWorking(true);
    setNotice("");
    setError("");
    try {
      const { data } = await api.post("/investigations/detect", {});
      setNotice(`${data.detected_count} finding(s) detected; ${data.stored_count} new finding(s) saved. Statistical screening requires at least ${data.minimum_statistical_samples} comparable records.`);
      await load();
    } catch {
      setError("Investigation detection could not be completed.");
    } finally {
      setWorking(false);
    }
  }

  async function review(item) {
    try {
      await api.patch(`/investigations/${item.investigation_id}/review`, { note });
      setNote("");
      setNotice("Finding marked as reviewed.");
      await load();
    } catch {
      setError("The investigation could not be updated.");
    }
  }

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Evidence-led analysis</span><h2>Investigations</h2><p>Statistical flags are leads for human review, not proof of waste. Utilization-only signals do not imply energy consumption.</p></div><button className="primary-button" disabled={working} onClick={detect}><Search /> {working ? "Analyzing..." : "Run detection"}</button></div>
      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}
      <article className="panel">
        <div className="panel-header"><div><span className="eyebrow">Organization records</span><h3>Recent investigations</h3></div><span className="scope-chip">{items.length} shown</span></div>
        <label className="form-field inline-field">Review note (optional)<input value={note} maxLength={1000} onChange={(event) => setNote(event.target.value)} placeholder="Add context for the audit trail" /></label>
        {loading ? <p className="muted-copy">Loading investigations...</p> : items.length === 0 ? <p className="empty-copy">No investigation records are available. Run detection after importing data or receiving telemetry.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Detected</th><th>Severity</th><th>Resource</th><th>Metric</th><th>Observed</th><th>Baseline</th><th>Status</th><th>Review</th></tr></thead><tbody>{items.map((item) => <tr key={item.investigation_id}><td>{item.detected_at ? new Date(item.detected_at).toLocaleString() : "—"}</td><td><span className={`severity ${item.severity}`}>{item.severity}</span></td><td>{item.resource_name || item.resource_id || item.resource_type}</td><td>{item.metric}</td><td>{item.observed_value ?? "—"} {item.unit || ""}</td><td>{item.baseline_value ?? "—"} {item.unit || ""}</td><td>{item.status}</td><td>{item.status === "open" && <button className="secondary-button" onClick={() => review(item)}>Mark reviewed</button>}</td></tr>)}</tbody></table></div>}
      </article>
    </div>
  );
}
