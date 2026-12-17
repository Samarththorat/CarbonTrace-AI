import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRepeat,
  ArrowRight,
  CheckCircle,
  Cpu,
  ExclamationCircle,
  Leaf,
  Lightning,
  Upload,
} from "react-bootstrap-icons";
import api from "../services/api";
import { createDashboardModel, getCarbonRegions } from "../services/dashboardData";

const requests = {
  energy: () => api.get("/analytics/energy"),
  trends: () => api.get("/analytics/trends"),
  deviceAnalytics: () => api.get("/analytics/devices"),
  devices: () => api.get("/devices"),
  recommendations: () => api.get("/recommendations", { params: { limit: 500 } }),
  investigations: () => api.get("/investigations", { params: { limit: 5 } }),
  emissionFactors: () => api.get("/analytics/emission-factors"),
};

const requestLabels = {
  energy: "Energy totals",
  trends: "Energy trends",
  deviceAnalytics: "Device energy",
  devices: "Active devices",
  recommendations: "Recommendations",
  investigations: "Recent insights",
  emissionFactors: "Reporting regions",
};

function formatNumber(value, maximumFractionDigits = 2) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits }).format(value);
}

function formatEnergy(value) {
  return value == null ? "No readings yet" : `${formatNumber(value)} kWh`;
}

function formatCarbon(value) {
  return value == null ? "Not calculated" : `${formatNumber(value)} kg CO₂e`;
}

function getErrorMessage(error) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : "The data service could not be reached.";
}

function MetricCard({ label, value, detail, icon: Icon, tone }) {
  return (
    <article className="dashboard-metric">
      <div className={`dashboard-metric-icon ${tone}`} aria-hidden="true"><Icon /></div>
      <div className="dashboard-metric-copy">
        <h3>{label}</h3>
        <strong>{value}</strong>
        <p>{detail}</p>
      </div>
    </article>
  );
}

function EmptyPanel({ children }) {
  return <p className="dashboard-empty" role="status">{children}</p>;
}

export default function Dashboard() {
  const [resources, setResources] = useState(null);
  const [resourceErrors, setResourceErrors] = useState({});
  const [carbonResult, setCarbonResult] = useState({ region: "", reloadKey: -1, data: null, error: "" });
  const [selectedRegion, setSelectedRegion] = useState("");
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const regions = getCarbonRegions(resources?.emissionFactors?.emission_factors);
  const region = selectedRegion && regions.includes(selectedRegion)
    ? selectedRegion
    : regions.length === 1 ? regions[0] : "";
  const hasCurrentCarbonResult = carbonResult.region === region
    && carbonResult.reloadKey === reloadKey;
  const carbon = hasCurrentCarbonResult ? carbonResult.data : null;
  const carbonError = hasCurrentCarbonResult ? carbonResult.error : "";
  const carbonLoading = Boolean(region && !hasCurrentCarbonResult);

  useEffect(() => {
    let active = true;

    async function loadDashboard() {
      const entries = Object.entries(requests);
      const results = await Promise.allSettled(entries.map(([, request]) => request()));
      if (!active) return;

      const nextResources = {};
      const nextErrors = {};
      results.forEach((result, index) => {
        const [key] = entries[index];
        if (result.status === "fulfilled") {
          nextResources[key] = result.value.data;
        } else {
          nextResources[key] = null;
          nextErrors[key] = getErrorMessage(result.reason);
        }
      });

      setResources(nextResources);
      setResourceErrors(nextErrors);
      setLoading(false);
    }

    loadDashboard();
    return () => {
      active = false;
    };
  }, [reloadKey]);

  useEffect(() => {
    let active = true;
    if (!region) return undefined;
    api.get("/analytics/carbon", { params: { region } })
      .then(({ data }) => {
        if (active) setCarbonResult({ region, reloadKey, data, error: "" });
      })
      .catch((error) => {
        if (active) setCarbonResult({
          region,
          reloadKey,
          data: null,
          error: getErrorMessage(error),
        });
      });

    return () => {
      active = false;
    };
  }, [region, reloadKey]);

  const model = useMemo(() => resources && createDashboardModel({
    ...resources,
    carbon,
  }), [resources, carbon]);

  const steps = model ? [
    {
      title: "Upload sustainability data",
      description: "Bring in a CSV or spreadsheet of your organization's energy records.",
      complete: model.hasEnergyRecords,
      action: <Link className="onboarding-action" to="/data-import"><Upload /> Upload data <ArrowRight /></Link>,
    },
    {
      title: "Analyze energy consumption",
      description: "See measured and estimated whole-device energy as separate totals.",
      complete: model.wholeDeviceEnergyKwh != null && model.wholeDeviceEnergyKwh > 0,
      action: <Link className="onboarding-action" to="/energy">View analytics <ArrowRight /></Link>,
    },
    {
      title: "Understand emissions and explore recommendations",
      description: "Choose a reporting region for carbon calculations, then review evidence-based actions.",
      complete: Boolean(model.carbon) && model.activeRecommendationCount > 0,
      action: (
        <div className="onboarding-links">
          <Link className="onboarding-action" to="/carbon">Carbon analytics <ArrowRight /></Link>
          <Link className="onboarding-action" to="/recommendations">Recommendations <ArrowRight /></Link>
        </div>
      ),
    },
  ] : [];
  const completedSteps = steps.filter((step) => step.complete).length;
  const setupComplete = steps.length > 0 && completedSteps === steps.length;
  const showOnboarding = Boolean(model && model.energyRecordCount != null && !setupComplete);
  const failures = Object.entries(resourceErrors);
  const refreshDashboard = () => {
    setLoading(true);
    setReloadKey((key) => key + 1);
  };

  if (loading && !resources) {
    return <div className="dashboard-loading" role="status" aria-live="polite">Loading your sustainability data…</div>;
  }

  return (
    <div className="workspace-page dashboard-page">
      <header className="dashboard-heading">
        <div>
          <span className="eyebrow">Organization overview</span>
          <h2>Your sustainability at a glance</h2>
          <p>Verified organization data only. Estimates and calculated emissions are labelled separately.</p>
        </div>
        <button
          className="secondary-button"
          type="button"
          onClick={refreshDashboard}
          disabled={loading}
          aria-label="Refresh dashboard data"
        >
          <ArrowRepeat aria-hidden="true" /> {loading ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      {failures.length > 0 && (
        <div className="notice error" role="alert">
          <ExclamationCircle aria-hidden="true" />
          <span>
            Some dashboard information could not be loaded: {failures.map(([key]) => requestLabels[key]).join(", ")}.
            Refresh to try again.
          </span>
        </div>
      )}

      {model && showOnboarding && (
        <section className="onboarding-panel" aria-labelledby="onboarding-title">
          <div className="onboarding-header">
            <div>
              <span className="eyebrow">{model.hasEnergyRecords ? "Setup guide" : "Welcome to CarbonTrace"}</span>
              <h2 id="onboarding-title">
                {model.hasEnergyRecords ? "Complete your sustainability setup" : "Start with your organization's data"}
              </h2>
              <p>Follow these steps to turn your records into clear, actionable sustainability information.</p>
            </div>
            <span className="onboarding-progress-label">{completedSteps} of 3 steps complete</span>
          </div>
          <div
            className="onboarding-progress"
            role="progressbar"
            aria-label="Sustainability setup progress"
            aria-valuemin={0}
            aria-valuemax={3}
            aria-valuenow={completedSteps}
          >
            <span style={{ width: `${(completedSteps / 3) * 100}%` }} />
          </div>
          <ol className="onboarding-steps">
            {steps.map((step, index) => (
              <li className={`onboarding-step ${step.complete ? "complete" : ""}`} key={step.title}>
                <span className="onboarding-step-number" aria-hidden="true">
                  {step.complete ? <CheckCircle /> : index + 1}
                </span>
                <div className="onboarding-step-content">
                  <h3>{step.title}</h3>
                  <p>{step.description}</p>
                  {step.action}
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}

      {model && (
        <>
          <section className="dashboard-metrics" aria-label="Sustainability metrics">
            <MetricCard
              label="Measured energy"
              value={resourceErrors.energy ? "Unavailable" : formatEnergy(model.measuredEnergyKwh)}
              detail={resourceErrors.energy ? "Energy totals could not be loaded" : "Whole-device readings only"}
              icon={Lightning}
              tone="green"
            />
            <MetricCard
              label="Estimated energy"
              value={resourceErrors.energy ? "Unavailable" : formatEnergy(model.estimatedEnergyKwh)}
              detail={resourceErrors.energy ? "Energy totals could not be loaded" : "Shown separately from measured energy"}
              icon={Lightning}
              tone="teal"
            />
            <MetricCard
              label="Calculated carbon emissions"
              value={resourceErrors.emissionFactors || carbonError
                ? "Unavailable"
                : carbonLoading ? "Calculating…" : formatCarbon(model.carbon?.totalKg ?? null)}
              detail={resourceErrors.emissionFactors || carbonError
                ? "Carbon calculation data could not be loaded"
                : model.carbon
                ? `Measured ${formatNumber(model.carbon.measuredKg)} · Estimated ${formatNumber(model.carbon.estimatedKg)} kg CO₂e`
                : "Requires a reporting region and applicable emission factor"}
              icon={Leaf}
              tone="blue"
            />
            <MetricCard
              label="Potential energy savings"
              value={resourceErrors.recommendations
                ? "Unavailable"
                : !model.recommendationsComplete
                  ? "Open recommendations"
                : model.potentialSavingsKwh == null
                  ? "Not quantified"
                  : `${formatNumber(model.potentialSavingsKwh)} kWh`}
              detail={resourceErrors.recommendations
                ? "Recommendation data could not be loaded"
                : !model.recommendationsComplete
                  ? "Too many records to total safely on this dashboard"
                : model.quantifiedSavingsCount
                ? "Sum of quantified active recommendations; potential, not measured"
                : "No active recommendation has a quantified savings estimate"}
              icon={ArrowRight}
              tone="amber"
            />
          </section>

          <div className="dashboard-context" aria-label="Additional organization status">
            <span><Cpu aria-hidden="true" /> {model.activeDeviceCount == null ? "Active devices unavailable" : `${model.activeDeviceCount} active device${model.activeDeviceCount === 1 ? "" : "s"}`}</span>
            <span>{model.energyRecordCount == null ? "Energy record count unavailable" : `${formatNumber(model.energyRecordCount, 0)} energy record${model.energyRecordCount === 1 ? "" : "s"} analyzed`}</span>
          </div>

          <section className="dashboard-panels" aria-label="Energy and recommendations">
            <article className="panel dashboard-panel" aria-labelledby="energy-trend-title">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">Energy use</span>
                  <h3 id="energy-trend-title">Daily energy trend</h3>
                </div>
                <Link className="panel-link" to="/energy">View analytics <ArrowRight aria-hidden="true" /></Link>
              </div>
              {resourceErrors.trends ? (
                <EmptyPanel>{resourceErrors.trends}</EmptyPanel>
              ) : model.energyTrend.length === 0 ? (
                <EmptyPanel>Trend data will appear after energy records with timestamps are available.</EmptyPanel>
              ) : (
                <div className="dashboard-chart" role="img" aria-label="Daily measured and estimated whole-device energy trend">
                  <ResponsiveContainer width="100%" height={280}>
                    <AreaChart data={model.energyTrend} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="measuredEnergyFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#1c7c54" stopOpacity={0.28} />
                          <stop offset="95%" stopColor="#1c7c54" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="estimatedEnergyFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#4c91a0" stopOpacity={0.22} />
                          <stop offset="95%" stopColor="#4c91a0" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: "var(--muted)", fontSize: 11 }} />
                      <YAxis tick={{ fill: "var(--muted)", fontSize: 11 }} />
                      <Tooltip />
                      <Area type="monotone" dataKey="measured_whole_device_kwh" name="Measured energy (kWh)" stroke="#1c7c54" strokeWidth={2} fill="url(#measuredEnergyFill)" />
                      <Area type="monotone" dataKey="estimated_whole_device_kwh" name="Estimated energy (kWh)" stroke="#4c91a0" strokeWidth={2} fill="url(#estimatedEnergyFill)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
              <p className="dashboard-footnote">CPU package and unclassified readings are excluded from whole-device energy.</p>
            </article>

            <article className="panel dashboard-panel" aria-labelledby="device-ranking-title">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">Device breakdown</span>
                  <h3 id="device-ranking-title">Highest energy use</h3>
                </div>
                <Link className="panel-link" to="/devices">View devices <ArrowRight aria-hidden="true" /></Link>
              </div>
              {resourceErrors.deviceAnalytics ? (
                <EmptyPanel>{resourceErrors.deviceAnalytics}</EmptyPanel>
              ) : model.topDevices.length === 0 ? (
                <EmptyPanel>Device energy comparisons will appear when whole-device readings are available.</EmptyPanel>
              ) : (
                <div className="dashboard-chart" role="img" aria-label="Highest energy-consuming devices, split by measured and estimated energy">
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={model.topDevices} layout="vertical" margin={{ top: 8, right: 14, left: 4, bottom: 0 }}>
                      <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" tick={{ fill: "var(--muted)", fontSize: 11 }} />
                      <YAxis type="category" dataKey="device_name" width={95} tick={{ fill: "var(--muted)", fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="measuredKwh" name="Measured energy (kWh)" stackId="energy" fill="#1c7c54" radius={[0, 0, 0, 0]} />
                      <Bar dataKey="estimatedKwh" name="Estimated energy (kWh)" stackId="energy" fill="#77b49a" radius={[0, 5, 5, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>
          </section>

          <section className="dashboard-panels" aria-label="Carbon and recommendations">
            <article className="panel dashboard-panel" aria-labelledby="carbon-summary-title">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">Emissions calculation</span>
                  <h3 id="carbon-summary-title">Carbon emissions</h3>
                </div>
                <Link className="panel-link" to="/carbon">Carbon analytics <ArrowRight aria-hidden="true" /></Link>
              </div>
              {regions.length > 0 && (
                <label className="dashboard-region">
                  Reporting region
                  <select value={region} onChange={(event) => setSelectedRegion(event.target.value)}>
                    <option value="">Select a region</option>
                    {regions.map((availableRegion) => (
                      <option key={availableRegion} value={availableRegion}>{availableRegion}</option>
                    ))}
                  </select>
                </label>
              )}
              {resourceErrors.emissionFactors ? (
                <EmptyPanel>{resourceErrors.emissionFactors}</EmptyPanel>
              ) : regions.length === 0 ? (
                <EmptyPanel>
                  Add a reporting region and emission factor in <Link to="/carbon">Carbon analytics</Link> before emissions can be calculated.
                </EmptyPanel>
              ) : carbonLoading ? (
                <EmptyPanel>Calculating emissions for {region}…</EmptyPanel>
              ) : carbonError ? (
                <EmptyPanel>{carbonError}</EmptyPanel>
              ) : model.carbon ? (
                <div className="carbon-summary">
                  <strong>{formatCarbon(model.carbon.totalKg)}</strong>
                  <p>Calculated for {region} from eligible whole-device energy and configured factors.</p>
                  <dl>
                    <div><dt>Measured emissions</dt><dd>{formatNumber(model.carbon.measuredKg)} kg CO₂e</dd></div>
                    <div><dt>Estimated emissions</dt><dd>{formatNumber(model.carbon.estimatedKg)} kg CO₂e</dd></div>
                    <div><dt>Records calculated</dt><dd>{formatNumber(model.carbon.recordCount, 0)}</dd></div>
                  </dl>
                </div>
              ) : carbon?.status === "missing_factor" ? (
                <EmptyPanel>
                  {formatNumber(model.missingFactorRecordCount ?? 0, 0)} eligible record(s) need an effective emission factor for {region}.
                  {" "}<Link to="/carbon">Review reporting factors</Link>
                </EmptyPanel>
              ) : region ? (
                <EmptyPanel>No eligible whole-device energy records are available for a carbon calculation.</EmptyPanel>
              ) : (
                <EmptyPanel>Select a reporting region to calculate emissions.</EmptyPanel>
              )}
              <p className="dashboard-footnote">Measured and estimated emissions are separate; CPU-package and unclassified energy are excluded.</p>
            </article>

            <article className="panel dashboard-panel" aria-labelledby="recent-recommendations-title">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">Potential actions</span>
                  <h3 id="recent-recommendations-title">Recommendations</h3>
                </div>
                <Link className="panel-link" to="/recommendations">View all <ArrowRight aria-hidden="true" /></Link>
              </div>
              {resourceErrors.recommendations ? (
                <EmptyPanel>{resourceErrors.recommendations}</EmptyPanel>
              ) : model.activeRecommendations.length === 0 ? (
                <EmptyPanel>
                  No active recommendations are available yet. Import energy data or run investigation detection.
                  {" "}<Link to="/investigations">Open investigations</Link>
                </EmptyPanel>
              ) : (
                <ul className="dashboard-list">
                  {model.activeRecommendations.slice(0, 4).map((item) => (
                    <li key={item.recommendation_id}>
                      <span className="dashboard-list-icon" aria-hidden="true"><Lightning /></span>
                      <div>
                        <strong>{item.title}</strong>
                        <p>{item.estimated_energy_savings_kwh == null
                          ? "Potential savings not quantified"
                          : `${formatNumber(item.estimated_energy_savings_kwh)} kWh potential savings`}</p>
                      </div>
                      <span className={`priority priority-${item.priority || "low"}`}>{item.priority || "Review"}</span>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </section>

          <section className="panel dashboard-panel" aria-labelledby="recent-insights-title">
            <div className="panel-header">
              <div>
                <span className="eyebrow">Evidence-led findings</span>
                <h3 id="recent-insights-title">Recent insights</h3>
              </div>
              <Link className="panel-link" to="/insights">View insights <ArrowRight aria-hidden="true" /></Link>
            </div>
            {resourceErrors.investigations ? (
              <EmptyPanel>{resourceErrors.investigations}</EmptyPanel>
            ) : model.investigations.length === 0 ? (
              <EmptyPanel>
                No findings yet. Import data, then run detection from <Link to="/investigations">Investigations</Link>.
              </EmptyPanel>
            ) : (
              <ul className="dashboard-list insight-list">
                {model.investigations.slice(0, 5).map((item) => (
                  <li key={item.investigation_id}>
                    <span className={`severity ${String(item.severity || "low").toLowerCase()}`}>
                      {item.severity || "Finding"}
                    </span>
                    <div>
                      <strong>{item.title || item.metric || "Data finding"}</strong>
                      <p>
                        {item.resource_name || item.resource_id || item.resource_type || "Organization data"}
                        {item.metric ? ` · ${item.metric}` : ""}
                        {item.observed_value != null ? ` · Observed ${item.observed_value} ${item.unit || ""}` : ""}
                        {item.baseline_value != null ? ` · Baseline ${item.baseline_value} ${item.unit || ""}` : ""}
                      </p>
                    </div>
                    <span className="status-pill">{item.status || "Open"}</span>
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
