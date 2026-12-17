import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRepeat, ArrowRight, Lightbulb, Search } from "react-bootstrap-icons";
import api from "../services/api";

const METRIC_LABELS = {
  measured_whole_device_energy_kwh: "Measured whole-device energy",
  estimated_whole_device_energy_kwh: "Estimated whole-device energy",
  cpu_package_energy_kwh: "CPU package energy",
  cpu_utilization_percent: "CPU use",
  memory_utilization_percent: "Memory use",
};

const MEASUREMENT_LABELS = {
  measured_whole_device: "Measured whole-device energy",
  estimated_whole_device: "Estimated whole-device energy",
  measured_cpu_package: "Measured CPU package energy",
  system_utilization: "System utilization",
};

function errorText(error) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : "Insights could not be loaded. Check your connection and try again.";
}

function formatValue(value, unit = "") {
  if (typeof value !== "number" || !Number.isFinite(value)) return "not available";
  return `${value.toLocaleString(undefined, { maximumFractionDigits: 3 })}${unit ? ` ${unit}` : ""}`;
}

function readableMetric(metric) {
  return METRIC_LABELS[metric] || String(metric || "measurement").replaceAll("_", " ");
}

function readableSource(source) {
  if (source === "energy_records") return "energy records";
  if (source === "application_records") return "application records";
  if (source === "device_telemetry") return "device monitoring";
  return source || "organization records";
}

function FindingCard({ item }) {
  const evidence = item.supporting_evidence || {};
  const resource = item.resource_name || item.resource_id || item.resource_type || "Organization";
  const metric = readableMetric(item.metric);
  const happened = item.observed_value == null
    ? `${metric} showed an unusual pattern for ${resource}.`
    : item.baseline_value == null
      ? `${metric} was ${formatValue(item.observed_value, item.unit)} for ${resource}.`
      : `${metric} was ${formatValue(item.observed_value, item.unit)} for ${resource}, compared with a usual level of ${formatValue(item.baseline_value, item.unit)}.`;
  const whyItMatters = evidence.interpretation
    || "This is a reason to review the records, not proof that energy was wasted.";
  const possibleExplanations = Array.isArray(item.possible_explanations)
    ? item.possible_explanations.filter(Boolean)
    : [];
  const measurement = MEASUREMENT_LABELS[evidence.measurement_type] || evidence.measurement_type;

  return (
    <article className="panel finding-card">
      <header className="finding-card-header">
        <div>
          <span className="eyebrow">{resource}</span>
          <h3>{item.title || metric}</h3>
        </div>
        <span className={`severity ${String(item.severity || "low").toLowerCase()}`}>
          {String(item.severity || "Review").replaceAll("_", " ")}
        </span>
      </header>

      <section>
        <h4>What happened?</h4>
        <p>{happened}{item.deviation_percent == null ? "" : ` (${formatValue(item.deviation_percent, "%")} from the comparison level).`}</p>
        {item.observation_timestamp && (
          <p className="finding-meta">Observed {new Date(item.observation_timestamp).toLocaleString()}</p>
        )}
      </section>

      <section>
        <h4>Why does it matter?</h4>
        <p>{whyItMatters}</p>
        {possibleExplanations.length > 0 && (
          <p className="finding-meta">Possible explanation: {possibleExplanations.join(" ")}</p>
        )}
      </section>

      <section>
        <h4>What evidence supports this?</h4>
        <div className="finding-evidence">
          {measurement && <span>{measurement}</span>}
          {evidence.sample_count != null && <span>{formatValue(evidence.sample_count)} comparison records</span>}
          {evidence.source && <span>Source: {readableSource(evidence.source)}</span>}
          {evidence.median_cpu_utilization_percent != null
            && <span>Typical CPU use in samples: {formatValue(evidence.median_cpu_utilization_percent, "%")}</span>}
          {evidence.median_user_idle_seconds != null
            && <span>Typical idle interval: {formatValue(evidence.median_user_idle_seconds, "seconds")}</span>}
        </div>
      </section>

      <section className="finding-next-step">
        <h4>What should we investigate?</h4>
        <p>{item.recommended_next_step || "Check the measurement source, timing, and related workload before drawing a conclusion."}</p>
      </section>
    </article>
  );
}

export default function Insights() {
  const [investigations, setInvestigations] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.get("/investigations", { params: { limit: 100 } }),
      api.get("/recommendations", { params: { limit: 20 } }),
    ])
      .then(([findingResponse, recommendationResponse]) => {
        if (!active) return;
        setInvestigations(findingResponse.data.investigations);
        setRecommendations(recommendationResponse.data.recommendations);
        setError("");
      })
      .catch((requestError) => {
        if (active) setError(errorText(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reloadKey]);

  function retry() {
    setLoading(true);
    setError("");
    setReloadKey((key) => key + 1);
  }

  return (
    <div className="workspace-page">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Evidence-led findings</span>
          <h2>Insights</h2>
          <p>Each finding explains the observed change, why it may matter, the evidence behind it, and a practical next step.</p>
        </div>
        <div className="insights-header-actions">
          <button className="secondary-button" type="button" onClick={retry} disabled={loading}>
            <ArrowRepeat aria-hidden="true" /> Refresh
          </button>
          <Link className="secondary-button" to="/investigations"><Search aria-hidden="true" /> Review investigations</Link>
        </div>
      </header>

      {error && <div className="notice error" role="alert">{error}</div>}
      {loading ? (
        <div className="dashboard-loading" role="status" aria-live="polite">Loading organization findings…</div>
      ) : (
        <>
          <section aria-labelledby="insight-findings-title">
            <div className="panel-header insights-section-heading">
              <div><span className="eyebrow">Observed data</span><h3 id="insight-findings-title">Recent findings</h3></div>
              <span className="scope-chip">{investigations.length} shown</span>
            </div>
            {investigations.length === 0 ? (
              <p className="dashboard-empty">
                No findings are available yet. Import sustainability data, then run detection in{" "}
                <Link to="/investigations">Investigations</Link>.
              </p>
            ) : (
              <div className="finding-grid">
                {investigations.map((item) => (
                  <FindingCard key={item.investigation_id} item={item} />
                ))}
              </div>
            )}
          </section>

          <section className="panel dashboard-panel" aria-labelledby="insight-actions-title">
            <div className="panel-header">
              <div><span className="eyebrow">Potential actions</span><h3 id="insight-actions-title">Recommendations to review</h3></div>
              <Link className="panel-link" to="/recommendations">Manage actions <ArrowRight aria-hidden="true" /></Link>
            </div>
            {recommendations.length === 0 ? (
              <p className="dashboard-empty">
                No recommendations are available yet. Import energy data or run investigation detection.
              </p>
            ) : (
              <ul className="dashboard-list">
                {recommendations.slice(0, 5).map((item) => (
                  <li key={item.recommendation_id}>
                    <span className="dashboard-list-icon" aria-hidden="true"><Lightbulb /></span>
                    <div>
                      <strong>{item.title}</strong>
                      <p>{item.description}</p>
                      <p className="dashboard-evidence">
                        {item.supporting_evidence?.measurement_type
                          ? MEASUREMENT_LABELS[item.supporting_evidence.measurement_type] || item.supporting_evidence.measurement_type
                          : "Evidence is available in the recommendation details."}
                      </p>
                    </div>
                    <span className={`priority priority-${item.priority || "low"}`}>{item.priority || "Review"}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
