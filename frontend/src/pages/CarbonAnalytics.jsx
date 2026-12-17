import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Leaf, PlusCircle } from "react-bootstrap-icons";
import AnalyticsFilters from "../components/AnalyticsFilters";
import api from "../services/api";
import { createAnalyticsParams, getDateRangeError } from "../services/analyticsFilters";

const EMPTY_FILTERS = { startDate: "", endDate: "", deviceId: "", department: "" };

function formatNumber(value) {
  return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 3 });
}

function getErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function ChartEmpty({ children }) {
  return <p className="analytics-empty" role="status">{children}</p>;
}

export default function CarbonAnalytics() {
  const [region, setRegion] = useState("");
  const [data, setData] = useState(null);
  const [factors, setFactors] = useState([]);
  const [devices, setDevices] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [filterOptionsLoading, setFilterOptionsLoading] = useState(true);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [applied, setApplied] = useState(null);
  const [factorForm, setFactorForm] = useState({
    grams_co2e_per_kwh: "",
    source: "",
    effective_from: "",
    methodology: "",
  });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([api.get("/analytics/devices"), api.get("/analytics/energy")])
      .then(([deviceResponse, energyResponse]) => {
        if (!active) return;
        setDevices(deviceResponse.data.devices.filter((device) => device.device_id));
        setDepartments(energyResponse.data.available_departments || []);
      })
      .catch((requestError) => {
        if (active) {
          setError(getErrorMessage(requestError, "Filter options could not be loaded. You can still load results without device or department filters."));
        }
      })
      .finally(() => {
        if (active) setFilterOptionsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!applied) return undefined;
    let active = true;
    const params = {
      region: applied.region,
      ...createAnalyticsParams(applied.filters),
    };

    Promise.all([
      api.get("/analytics/carbon", { params }),
      api.get("/analytics/emission-factors", { params: { region: applied.region } }),
    ])
      .then(([carbon, factorList]) => {
        if (!active) return;
        setData(carbon.data);
        setFactors(factorList.data.emission_factors);
      })
      .catch((requestError) => {
        if (!active) return;
        setData(null);
        setError(getErrorMessage(requestError, "Carbon results could not be loaded. Check your connection and try again."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [applied, reloadKey]);

  function applyFilters() {
    const validationError = getDateRangeError(filters);
    if (validationError) {
      setError(validationError);
      return;
    }
    if (region.trim().length < 2) {
      setError("Enter a reporting region to calculate carbon results.");
      return;
    }
    setError("");
    setNotice("");
    setLoading(true);
    setApplied({ region: region.trim(), filters: { ...filters } });
  }

  function clearFilters() {
    setFilters(EMPTY_FILTERS);
    setError("");
    setNotice("");
    if (region.trim().length >= 2) {
      setLoading(true);
      setApplied({ region: region.trim(), filters: EMPTY_FILTERS });
    } else {
      setLoading(false);
      setApplied(null);
    }
  }

  async function addFactor(event) {
    event.preventDefault();
    if (region.trim().length < 2) {
      setError("Enter a reporting region before saving an emission factor.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/analytics/emission-factors", {
        region: region.trim(),
        grams_co2e_per_kwh: Number(factorForm.grams_co2e_per_kwh),
        source: factorForm.source,
        effective_from: `${factorForm.effective_from}T00:00:00Z`,
        methodology: factorForm.methodology,
      });
      setNotice("Emission factor saved with its source and effective date.");
      if (applied) {
        setLoading(true);
        setReloadKey((key) => key + 1);
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Emission factor could not be saved."));
    } finally {
      setBusy(false);
    }
  }

  async function saveSnapshot() {
    if (!applied) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/analytics/carbon/recalculate", null, {
        params: {
          region: applied.region,
          ...createAnalyticsParams(applied.filters),
        },
      });
      setNotice("Carbon calculation snapshot saved for the selected filters.");
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Snapshot could not be saved."));
    } finally {
      setBusy(false);
    }
  }

  const factorSourceText = data?.factor_sources?.length
    ? data.factor_sources.join(", ")
    : "No factor source was used";

  return (
    <div className="workspace-page analytics-page">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Emissions reporting</span>
          <h2>Carbon analytics</h2>
          <p>Carbon results use whole-device energy and organization-configured regional factors. Measured and estimated results remain separate.</p>
        </div>
        <span className="scope-chip"><Leaf aria-hidden="true" /> CPU-package and unclassified energy are excluded</span>
      </header>

      {error && (
        <div className="notice error" role="alert">
          <span>{error}</span>
          {applied && (
            <button
              className="text-button"
              type="button"
              onClick={() => {
                setLoading(true);
                setError("");
                setReloadKey((key) => key + 1);
              }}
            >
              Try again
            </button>
          )}
        </div>
      )}
      {notice && <div className="notice success" role="status">{notice}</div>}

      <section className="panel analytics-filter-panel">
        <div className="panel-header">
          <div><span className="eyebrow">Reporting inputs</span><h3>Region and filters</h3></div>
        </div>
        <label className="form-field carbon-region-field">
          Reporting region
          <input
            value={region}
            onChange={(event) => {
              setRegion(event.target.value);
              setData(null);
              setFactors([]);
              setNotice("");
            }}
            maxLength={80}
            placeholder="For example, US-CA"
            aria-describedby="carbon-region-help"
          />
          <small id="carbon-region-help">Use the same region key as your emission factor source.</small>
        </label>
        <AnalyticsFilters
          values={filters}
          devices={devices}
          departments={departments}
          onChange={setFilters}
          onApply={applyFilters}
          onReset={clearFilters}
          disabled={loading || filterOptionsLoading}
        />
      </section>

      <section className="panel import-panel">
        <div className="panel-header">
          <div>
            <span className="eyebrow">Factor setup</span>
            <h3>Add an emission factor</h3>
          </div>
        </div>
        <p className="muted-copy">An emission factor describes CO₂e per unit of electricity. Add its source and effective date so results can be checked later.</p>
        <form className="factor-form" onSubmit={addFactor}>
          <label className="form-field">
            Factor (gCO₂e per kWh)
            <input
              required
              type="number"
              min="0.001"
              max="10000"
              step="any"
              value={factorForm.grams_co2e_per_kwh}
              onChange={(event) => setFactorForm({ ...factorForm, grams_co2e_per_kwh: event.target.value })}
            />
          </label>
          <label className="form-field">
            Effective from
            <input
              required
              type="date"
              value={factorForm.effective_from}
              onChange={(event) => setFactorForm({ ...factorForm, effective_from: event.target.value })}
            />
          </label>
          <label className="form-field">
            Source
            <input
              required
              minLength="3"
              value={factorForm.source}
              onChange={(event) => setFactorForm({ ...factorForm, source: event.target.value })}
              placeholder="Source publication or provider"
            />
          </label>
          <label className="form-field">
            Method
            <input
              required
              minLength="3"
              value={factorForm.methodology}
              onChange={(event) => setFactorForm({ ...factorForm, methodology: event.target.value })}
              placeholder="What the factor covers"
            />
          </label>
          <button className="primary-button" disabled={busy || region.trim().length < 2}>
            <PlusCircle aria-hidden="true" /> {busy ? "Saving…" : "Save factor"}
          </button>
        </form>
        {factors.length > 0 && (
          <div className="factor-list" aria-label="Available regional emission factors">
            {factors.map((factor) => (
              <div key={`${factor.region}-${factor.effective_from}`}>
                <strong>{formatNumber(factor.grams_co2e_per_kwh)} gCO₂e/kWh</strong>
                <span>{factor.region} · {factor.source} · effective {new Date(factor.effective_from).toLocaleDateString()}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {loading && <div className="dashboard-loading" role="status" aria-live="polite">Calculating carbon results…</div>}

      {data && !loading && (
        <section className="workspace-page analytics-results" aria-labelledby="carbon-results-title">
          <article className="panel import-panel">
            <div className="panel-header">
              <div><span className="eyebrow">Summary</span><h3 id="carbon-results-title">{data.region} carbon results</h3></div>
              <button className="secondary-button" type="button" onClick={saveSnapshot} disabled={busy || !applied}>
                {busy ? "Saving…" : "Save snapshot"}
              </button>
            </div>

            {data.calculated_record_count === 0 ? (
              <div className="analytics-empty analytics-empty-banner" role="status">
                {data.missing_factor_record_count > 0
                  ? `No emissions were calculated. ${data.missing_factor_record_count} eligible record(s) do not have a factor for the selected date and region.`
                  : "No eligible whole-device energy records match this view. CPU-package, unclassified, and utilization-only data are not used for carbon results."}
              </div>
            ) : data.missing_factor_record_count > 0 ? (
              <div className="notice warning" role="status">
                Results are partial: {data.missing_factor_record_count} eligible record(s) have no effective factor and are not included.
              </div>
            ) : null}

            <div className="quality-grid carbon-kpis">
              <div>
                <strong>{data.calculated_record_count > 0 ? `${formatNumber(data.measured_kg_co2e)} kg` : "—"}</strong>
                <span>Measured-energy emissions</span>
                <small>Based on measured whole-device electricity.</small>
              </div>
              <div>
                <strong>{data.calculated_record_count > 0 ? `${formatNumber(data.estimated_kg_co2e)} kg` : "—"}</strong>
                <span>Estimated-energy emissions</span>
                <small>Based on estimated whole-device electricity.</small>
              </div>
              <div>
                <strong>{formatNumber(data.calculated_record_count)}</strong>
                <span>Records included</span>
                <small>Records with an effective factor.</small>
              </div>
              <div>
                <strong>{formatNumber(data.excluded_cpu_package_record_count + data.excluded_unclassified_record_count)}</strong>
                <span>Records excluded</span>
                <small>CPU-package and unclassified scopes.</small>
              </div>
            </div>

            <p className="dashboard-footnote">
              {data.methodology} Reporting period: {data.reporting_period.start ? new Date(data.reporting_period.start).toLocaleDateString() : "earliest available"} to {data.reporting_period.end ? new Date(data.reporting_period.end).toLocaleDateString() : "latest available"}. Factor source(s): {factorSourceText}.
            </p>
          </article>

          <section className="chart-grid analytics-charts">
            <article className="panel chart-panel" aria-labelledby="carbon-device-title">
              <div className="panel-header">
                <div><span className="eyebrow">By device</span><h3 id="carbon-device-title">Emissions by device</h3></div>
              </div>
              {data.by_device.length === 0 ? (
                <ChartEmpty>No emissions by device are available for this view.</ChartEmpty>
              ) : (
                <div className="analytics-chart" role="img" aria-label="Measured and estimated carbon emissions by device, in kilograms of carbon dioxide equivalent">
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={data.by_device.slice(0, 10)} layout="vertical" accessibilityLayer>
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" />
                      <YAxis type="category" dataKey="device_id" width={100} />
                      <Tooltip formatter={(value, name) => [`${formatNumber(value)} kg CO₂e`, name]} />
                      <Bar dataKey="measured_kg_co2e" name="Measured energy" stackId="carbon" fill="#1c7c54" />
                      <Bar dataKey="estimated_kg_co2e" name="Estimated energy" stackId="carbon" fill="#78b994" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>

            <article className="panel chart-panel" aria-labelledby="carbon-department-title">
              <div className="panel-header">
                <div><span className="eyebrow">By department</span><h3 id="carbon-department-title">Department emissions</h3></div>
              </div>
              {data.by_department.length === 0 ? (
                <ChartEmpty>No department breakdown is available. Add department labels to source records to see this view.</ChartEmpty>
              ) : (
                <div className="analytics-chart" role="img" aria-label="Measured and estimated carbon emissions by department, in kilograms of carbon dioxide equivalent">
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={data.by_department} layout="vertical" accessibilityLayer>
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" />
                      <YAxis type="category" dataKey="department" width={100} />
                      <Tooltip formatter={(value, name) => [`${formatNumber(value)} kg CO₂e`, name]} />
                      <Bar dataKey="measured_kg_co2e" name="Measured energy" stackId="department-carbon" fill="#1c7c54" />
                      <Bar dataKey="estimated_kg_co2e" name="Estimated energy" stackId="department-carbon" fill="#78b994" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
              <p className="dashboard-footnote">These totals only include records with an effective factor; missing-factor records are listed separately.</p>
            </article>
          </section>
        </section>
      )}

      {!data && !loading && applied && (
        <ChartEmpty>No carbon summary is available. Correct the error above and try again.</ChartEmpty>
      )}
    </div>
  );
}
