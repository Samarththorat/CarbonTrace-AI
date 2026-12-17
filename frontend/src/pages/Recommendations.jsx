import { useCallback, useEffect, useState } from "react";
import { Lightbulb } from "react-bootstrap-icons";
import api from "../services/api";

const MEASUREMENT_LABELS = {
  measured_whole_device: "Measured whole-device energy",
  estimated_whole_device: "Estimated whole-device energy",
  measured_cpu_package: "Measured CPU package energy",
  system_utilization: "System utilization",
};

function getErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function formatNumber(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString(undefined, { maximumFractionDigits: 3 })
    : "—";
}

function formatMeasurement(value) {
  return MEASUREMENT_LABELS[value] || String(value || "").replaceAll("_", " ");
}

function evidenceDetails(evidence = {}) {
  const details = [];
  if (evidence.measurement_type) {
    details.push(["Measurement scope", formatMeasurement(evidence.measurement_type)]);
  }
  if (evidence.observed_value != null) {
    details.push(["Observed", `${formatNumber(evidence.observed_value)} ${evidence.unit || ""}`.trim()]);
  }
  if (evidence.baseline_value != null) {
    details.push(["Comparison level", `${formatNumber(evidence.baseline_value)} ${evidence.unit || ""}`.trim()]);
  }
  if (evidence.measured_whole_device_energy_kwh != null) {
    details.push(["Attributed measured energy", `${formatNumber(evidence.measured_whole_device_energy_kwh)} kWh`]);
  }
  if (evidence.record_count != null) details.push(["Records considered", formatNumber(evidence.record_count)]);
  if (evidence.compared_application_count != null) {
    details.push(["Applications compared", formatNumber(evidence.compared_application_count)]);
  }
  if (evidence.sample_count != null) details.push(["Monitoring samples", formatNumber(evidence.sample_count)]);
  if (evidence.median_cpu_utilization_percent != null) {
    details.push(["Typical CPU use", `${formatNumber(evidence.median_cpu_utilization_percent)}%`]);
  }
  if (evidence.median_user_idle_seconds != null) {
    details.push(["Typical idle interval", `${formatNumber(evidence.median_user_idle_seconds)} seconds`]);
  }
  if (evidence.energy_inference === "none") {
    details.push(["Energy impact", "Not established by utilization data"]);
  }
  return details;
}

function RecommendationCard({ item, onStatusChange, updating }) {
  const evidence = evidenceDetails(item.supporting_evidence);
  const actions = Array.isArray(item.recommended_actions) ? item.recommended_actions : [];

  return (
    <article className="panel recommendation-card">
      <header className="recommendation-card-header">
        <div className="recommendation-title">
          <span className="recommendation-card-icon" aria-hidden="true"><Lightbulb /></span>
          <div>
            <span className={`priority priority-${item.priority || "low"}`}>{item.priority || "Priority not set"}</span>
            <h3>{item.title || "Recommendation"}</h3>
          </div>
        </div>
        <label className="recommendation-status">
          Status
          <select
            aria-label={`Status for ${item.title || "recommendation"}`}
            value={item.status}
            onChange={(event) => onStatusChange(item, event.target.value)}
            disabled={updating}
          >
            <option value="open" disabled>Open</option>
            <option value="accepted">Accepted</option>
            <option value="dismissed">Dismissed</option>
            <option value="in_progress">In progress</option>
            <option value="completed">Completed</option>
          </select>
        </label>
      </header>

      <div className="recommendation-card-section">
        <h4>Problem identified</h4>
        <p>{item.description || "Review the evidence below to understand why this action was suggested."}</p>
        {item.affected_resource?.id && (
          <p className="recommendation-muted">Related to {item.affected_resource.type || "resource"}: {item.affected_resource.id}</p>
        )}
      </div>

      <div className="recommendation-card-section">
        <h4>Suggested action</h4>
        {actions.length > 0 ? (
          <ul className="recommendation-actions">
            {actions.map((action, index) => <li key={`${index}-${action}`}>{action}</li>)}
          </ul>
        ) : (
          <p>Review the related measurements and confirm the next step with your operations team.</p>
        )}
      </div>

      <div className="recommendation-potential-grid">
        <div>
          <span>Potential energy savings</span>
          <strong>{item.estimated_energy_savings_kwh == null
            ? "Not quantified"
            : `${formatNumber(item.estimated_energy_savings_kwh)} kWh`}</strong>
        </div>
        <div>
          <span>Potential carbon reduction</span>
          <strong>{item.estimated_carbon_savings_kg_co2e == null
            ? "Not quantified"
            : `${formatNumber(item.estimated_carbon_savings_kg_co2e)} kg CO₂e`}</strong>
        </div>
      </div>
      <p className="recommendation-caveat">
        Any quantified value is a potential estimate, not a guaranteed or measured saving.
      </p>

      <details className="recommendation-evidence">
        <summary>Supporting evidence</summary>
        {evidence.length === 0 ? (
          <p>No additional supporting measurements were returned.</p>
        ) : (
          <dl>
            {evidence.map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
            ))}
          </dl>
        )}
      </details>
      {item.calculation_methodology && (
        <details className="recommendation-evidence">
          <summary>How potential savings are estimated</summary>
          <p>{item.calculation_methodology}</p>
        </details>
      )}
    </article>
  );
}

export default function Recommendations() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [updatingId, setUpdatingId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/recommendations", { params: { limit: 100 } });
      setItems(data.recommendations);
      setError("");
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Recommendations could not be loaded. Check your connection and try again."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/recommendations", { params: { limit: 100 } })
      .then(({ data }) => {
        if (!active) return;
        setItems(data.recommendations);
        setError("");
      })
      .catch((requestError) => {
        if (active) {
          setError(getErrorMessage(requestError, "Recommendations could not be loaded. Check your connection and try again."));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function generate() {
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post("/recommendations/generate");
      setNotice(`${data.created_count} new evidence-based recommendation(s) saved. Savings are only quantified when the returned evidence supports a calculation.`);
      await load();
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Recommendations could not be generated."));
    } finally {
      setWorking(false);
    }
  }

  async function updateStatus(item, status) {
    setUpdatingId(item.recommendation_id);
    setError("");
    setNotice("");
    try {
      await api.patch(`/recommendations/${item.recommendation_id}/status`, { status });
      await load();
      setNotice("Recommendation status updated.");
    } catch (requestError) {
      setError(getErrorMessage(requestError, "The recommendation status could not be updated."));
    } finally {
      setUpdatingId("");
    }
  }

  return (
    <div className="workspace-page recommendations-page">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Actions grounded in evidence</span>
          <h2>Recommendations</h2>
          <p>Review the problem, practical next steps, and the measurements behind each suggestion. Potential savings are not promises.</p>
        </div>
        <button className="primary-button" type="button" disabled={working} onClick={generate}>
          <Lightbulb aria-hidden="true" /> {working ? "Generating…" : "Generate recommendations"}
        </button>
      </header>

      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}

      {loading ? (
        <div className="dashboard-loading" role="status" aria-live="polite">Loading recommendations…</div>
      ) : items.length === 0 ? (
        <div className="panel dashboard-empty" role="status">
          No recommendations are available. Import energy data or run investigation detection first.
        </div>
      ) : (
        <section className="recommendation-grid" aria-label="Organization recommendations">
          {items.map((item) => (
            <RecommendationCard
              key={item.recommendation_id}
              item={item}
              onStatusChange={updateStatus}
              updating={updatingId === item.recommendation_id}
            />
          ))}
        </section>
      )}
    </div>
  );
}
