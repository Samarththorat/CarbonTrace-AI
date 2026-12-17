import { useCallback, useEffect, useState } from "react";
import { Activity, Sliders } from "react-bootstrap-icons";
import api from "../services/api";

const number = (value) => value == null ? "—" : Number(value).toLocaleString(undefined, { maximumFractionDigits: 3 });

export default function Optimization() {
  const [score, setScore] = useState(null);
  const [history, setHistory] = useState([]);
  const [simulations, setSimulations] = useState([]);
  const [reduction, setReduction] = useState("0");
  const [scenario, setScenario] = useState(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const [current, scoreHistory, simulationHistory] = await Promise.all([
        api.get("/green-score"),
        api.get("/green-score/history"),
        api.get("/simulations"),
      ]);
      setScore(current.data);
      setHistory(scoreHistory.data.snapshots);
      setSimulations(simulationHistory.data.simulations);
      setError("");
    } catch {
      setError("Optimization data could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.get("/green-score"),
      api.get("/green-score/history"),
      api.get("/simulations"),
    ])
      .then(([current, scoreHistory, simulationHistory]) => {
        if (active) {
          setScore(current.data);
          setHistory(scoreHistory.data.snapshots);
          setSimulations(simulationHistory.data.simulations);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("Optimization data could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function saveScore() {
    setWorking(true);
    try {
      await api.post("/green-score/snapshots");
      setNotice("Green IT Score snapshot saved.");
      await load();
    } catch {
      setError("The score snapshot could not be saved.");
    } finally {
      setWorking(false);
    }
  }

  async function simulate(event) {
    event.preventDefault();
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post("/simulations", { energy_reduction_percent: Number(reduction) });
      setScenario(data);
      setNotice("Scenario saved. This is a simulation, not a measured outcome or forecast.");
      await load();
    } catch {
      setError("The scenario could not be calculated. Verify the input and available data.");
    } finally {
      setWorking(false);
    }
  }

  if (loading) return <div className="skeleton-grid"><div /><div /><div /><div /></div>;

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Transparent methods</span><h2>Optimization</h2><p>Scores disclose component availability. Scenarios use explicit user assumptions and do not claim measured savings.</p></div></div>
      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}
      <section className="chart-grid">
        <article className="panel score-detail"><div className="panel-header"><div><span className="eyebrow">Green IT Score</span><h3>{score?.score == null ? "Insufficient data" : `${number(score.score)} / 100`}</h3></div><Activity /></div><p>{score?.formula}</p><p className="muted-copy">{score?.measurement_scope}</p><button className="secondary-button" disabled={working} onClick={saveScore}>Save score snapshot</button></article>
        <article className="panel"><div className="panel-header"><div><span className="eyebrow">What-if analysis</span><h3>Energy reduction scenario</h3></div><Sliders /></div><form className="scenario-form" onSubmit={simulate}><label className="form-field">Assumed energy reduction (%)<input type="number" min="0" max="100" step="0.1" value={reduction} onChange={(event) => setReduction(event.target.value)} required /></label><button className="primary-button" disabled={working}>{working ? "Calculating..." : "Run scenario"}</button></form>{scenario && <div className="scenario-result"><strong>{scenario.status === "insufficient_data" ? "Insufficient eligible energy data" : `${number(scenario.simulated_energy_kwh)} kWh simulated`}</strong><span>Baseline {number(scenario.baseline_energy_kwh)} kWh · difference {number(scenario.energy_difference_kwh)} kWh</span><span>Measured baseline {number(scenario.baseline_measured_energy_kwh)} kWh · estimated baseline {number(scenario.baseline_estimated_energy_kwh)} kWh</span><span>Carbon: {scenario.carbon_status}</span><small>{scenario.assumptions?.join(" ")}</small></div>}</article>
      </section>
      <section className="chart-grid">
        <article className="panel"><div className="panel-header"><div><span className="eyebrow">Score history</span><h3>Saved snapshots</h3></div></div>{history.length === 0 ? <p className="empty-copy">No score snapshots saved.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Saved</th><th>Score</th><th>Status</th><th>Region</th></tr></thead><tbody>{history.map((item) => <tr key={item._id || item.created_at}><td>{new Date(item.created_at).toLocaleString()}</td><td>{number(item.score)}</td><td>{item.status}</td><td>{item.reporting_region || "—"}</td></tr>)}</tbody></table></div>}</article>
        <article className="panel"><div className="panel-header"><div><span className="eyebrow">Scenario history</span><h3>Saved simulations</h3></div></div>{simulations.length === 0 ? <p className="empty-copy">No simulations saved.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Created</th><th>Baseline kWh</th><th>Simulated kWh</th><th>Scenario reduction</th></tr></thead><tbody>{simulations.map((item) => <tr key={item.simulation_id}><td>{new Date(item.created_at).toLocaleString()}</td><td>{number(item.baseline_energy_kwh)}</td><td>{number(item.simulated_energy_kwh)}</td><td>{number(item.energy_reduction_percent)}%</td></tr>)}</tbody></table></div>}</article>
      </section>
    </div>
  );
}
