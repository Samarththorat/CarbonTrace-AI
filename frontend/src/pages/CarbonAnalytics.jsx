import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Leaf, PlusCircle } from "react-bootstrap-icons";
import api from "../services/api";

export default function CarbonAnalytics() {
  const [region, setRegion] = useState("");
  const [data, setData] = useState(null);
  const [factors, setFactors] = useState([]);
  const [factorForm, setFactorForm] = useState({ grams_co2e_per_kwh: "", source: "", effective_from: "", methodology: "" });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async (targetRegion) => {
    if (!targetRegion.trim()) { setData(null); setFactors([]); return; }
    const [carbon, factorList] = await Promise.all([
      api.get("/analytics/carbon", { params: { region: targetRegion } }),
      api.get("/analytics/emission-factors", { params: { region: targetRegion } }),
    ]);
    setData(carbon.data);
    setFactors(factorList.data.emission_factors);
  };

  const loadResults = () => {
    setError("");
    load(region).catch((err) => setError(err.response?.data?.detail || "Carbon results could not be loaded."));
  };

  const addFactor = async (event) => {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await api.post("/analytics/emission-factors", {
        region,
        grams_co2e_per_kwh: Number(factorForm.grams_co2e_per_kwh),
        source: factorForm.source,
        effective_from: `${factorForm.effective_from}T00:00:00Z`,
        methodology: factorForm.methodology,
      });
      await load(region);
      setNotice("Emission factor saved with its source and effective date.");
    } catch (err) {
      setError(err.response?.data?.detail || "Emission factor could not be saved.");
    } finally { setBusy(false); }
  };

  const saveSnapshot = async () => {
    setBusy(true); setError(""); setNotice("");
    try {
      await api.post("/analytics/carbon/recalculate", null, { params: { region } });
      setNotice("Carbon calculation snapshot saved.");
    } catch (err) {
      setError(err.response?.data?.detail || "Snapshot could not be saved.");
    } finally { setBusy(false); }
  };

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Evidence-based reporting</span><h2>Carbon analytics</h2><p>Emissions require eligible whole-device energy and a configured factor for the selected region and period.</p></div><span className="scope-chip"><Leaf /> CPU package and utilization-only data excluded</span></div>
      {error && <div className="notice error">{typeof error === "string" ? error : JSON.stringify(error)}</div>}
      {notice && <div className="notice success">{notice}</div>}
      <section className="panel import-panel">
        <div className="panel-header"><div><span className="eyebrow">Reporting inputs</span><h3>Region and emission factor</h3></div></div>
        <div className="factor-region"><label className="form-field">Region key<input value={region} onChange={(event) => { setRegion(event.target.value); setData(null); setFactors([]); setNotice(""); setError(""); }} placeholder="Enter your reporting region" /></label><button className="secondary-button" onClick={loadResults} disabled={region.trim().length < 2}>Load regional results</button></div>
        <form className="factor-form" onSubmit={addFactor}>
          <label className="form-field">Emission factor (gCO₂e/kWh)<input required type="number" min="0.001" max="10000" step="any" value={factorForm.grams_co2e_per_kwh} onChange={(e) => setFactorForm({ ...factorForm, grams_co2e_per_kwh: e.target.value })} /></label>
          <label className="form-field">Effective from<input required type="date" value={factorForm.effective_from} onChange={(e) => setFactorForm({ ...factorForm, effective_from: e.target.value })} /></label>
          <label className="form-field">Source<input required minLength="3" value={factorForm.source} onChange={(e) => setFactorForm({ ...factorForm, source: e.target.value })} placeholder="Source publication or provider" /></label>
          <label className="form-field">Methodology<input required minLength="3" value={factorForm.methodology} onChange={(e) => setFactorForm({ ...factorForm, methodology: e.target.value })} placeholder="Factor scope and calculation method" /></label>
          <button className="primary-button" disabled={busy || !region.trim()}><PlusCircle /> Save factor</button>
        </form>
        {factors.length > 0 && <div className="factor-list">{factors.map((factor) => <div key={`${factor.region}-${factor.effective_from}`}><strong>{factor.grams_co2e_per_kwh} gCO₂e/kWh</strong><span>{factor.region} · {factor.source} · effective {new Date(factor.effective_from).toLocaleDateString()}</span></div>)}</div>}
      </section>
      {data && (
        <section className="panel import-panel">
          <div className="panel-header"><div><span className="eyebrow">Calculation</span><h3>{data.region} carbon summary</h3></div><button className="secondary-button" onClick={saveSnapshot} disabled={busy}>Save snapshot</button></div>
          {data.status !== "calculated" && <div className="notice warning">No emissions calculated: {data.status === "missing_factor" ? `${data.missing_factor_record_count} eligible record(s) have no effective factor for this period.` : "No eligible whole-device energy records were found."}</div>}
          <div className="quality-grid carbon-kpis"><div><strong>{data.measured_kg_co2e.toLocaleString()} kg</strong><span>Measured energy emissions</span></div><div><strong>{data.estimated_kg_co2e.toLocaleString()} kg</strong><span>Estimated energy emissions</span></div><div><strong>{data.missing_factor_record_count}</strong><span>Missing factor records</span></div><div><strong>{data.excluded_cpu_package_record_count}</strong><span>CPU package records excluded</span></div></div>
          {data.by_device.length > 0 && <ResponsiveContainer width="100%" height={260}><BarChart data={data.by_device} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number"/><YAxis type="category" dataKey="device_id" width={110}/><Tooltip/><Bar dataKey="measured_kg_co2e" name="Measured kgCO₂e" stackId="c" fill="#1c7c54"/><Bar dataKey="estimated_kg_co2e" name="Estimated kgCO₂e" stackId="c" fill="#78b994"/></BarChart></ResponsiveContainer>}
          <p className="muted-copy">Reporting period: {data.reporting_period.start ? new Date(data.reporting_period.start).toLocaleDateString() : "earliest available"} to {data.reporting_period.end ? new Date(data.reporting_period.end).toLocaleDateString() : "latest available"}. {data.methodology} Factor source(s): {data.factor_sources.join(", ") || "none configured"}.</p>
        </section>
      )}
    </div>
  );
}
