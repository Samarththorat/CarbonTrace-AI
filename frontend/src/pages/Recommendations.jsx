import { useCallback, useEffect, useState } from "react";
import { Lightbulb } from "react-bootstrap-icons";
import api from "../services/api";

export default function Recommendations() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/recommendations", { params: { limit: 100 } });
      setItems(data.recommendations);
      setError("");
    } catch {
      setError("Recommendations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/recommendations", { params: { limit: 100 } })
      .then(({ data }) => {
        if (active) {
          setItems(data.recommendations);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("Recommendations could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function generate() {
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post("/recommendations/generate");
      setNotice(`${data.created_count} new evidence-based recommendation(s) saved. Savings remain unquantified without a validated method.`);
      await load();
    } catch {
      setError("Recommendations could not be generated.");
    } finally {
      setWorking(false);
    }
  }

  async function updateStatus(item, status) {
    try {
      await api.patch(`/recommendations/${item.recommendation_id}/status`, { status });
      await load();
    } catch {
      setError("The recommendation status could not be updated.");
    }
  }

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Actions grounded in evidence</span><h2>Recommendations</h2><p>Review supporting records and manage action status. Quantified savings are not fabricated.</p></div><button className="primary-button" disabled={working} onClick={generate}><Lightbulb /> {working ? "Generating..." : "Generate recommendations"}</button></div>
      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}
      <article className="panel">
        <div className="panel-header"><div><span className="eyebrow">Organization records</span><h3>Recommendations and status</h3></div><span className="scope-chip">{items.length} shown</span></div>
        {loading ? <p className="muted-copy">Loading recommendations...</p> : items.length === 0 ? <p className="empty-copy">No recommendations are available. Import energy data or run investigation detection first.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Priority</th><th>Recommendation</th><th>Category</th><th>Evidence</th><th>Estimated savings</th><th>Status</th></tr></thead><tbody>{items.map((item) => <tr key={item.recommendation_id}><td><span className="priority">{item.priority}</span></td><td><strong>{item.title}</strong><div className="muted-copy">{item.description}</div></td><td>{item.category}</td><td>{item.supporting_evidence?.measurement_type || item.supporting_evidence?.source || "See details"}</td><td>{item.estimated_energy_savings_kwh == null ? "Not quantified" : `${item.estimated_energy_savings_kwh} kWh`}</td><td><select aria-label={`Status for ${item.title}`} value={item.status} onChange={(event) => updateStatus(item, event.target.value)}><option value="open" disabled>Open</option><option value="accepted">Accepted</option><option value="dismissed">Dismissed</option><option value="in_progress">In progress</option><option value="completed">Completed</option></select></td></tr>)}</tbody></table></div>}
      </article>
    </div>
  );
}
