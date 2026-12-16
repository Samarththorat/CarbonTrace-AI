import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis
} from "recharts";
import { CloudCheck, Cpu, ExclamationTriangle, GraphUp, Leaf, Lightning } from "react-bootstrap-icons";
import api from "../services/api";

const chartColors = ["#1c7c54", "#67b58b", "#9ccbb0", "#d1e4d8", "#2f6e82"];

function KpiCard({ label, value, detail, icon: Icon, tone }) {
  return (
    <article className="kpi-card">
      <div className={`kpi-icon ${tone}`}><Icon /></div>
      <div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>
    </article>
  );
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/dashboard")
      .then(({ data: dashboard }) => setData(dashboard))
      .catch(() => setError("Dashboard data could not be loaded."));
  }, []);

  if (error) return <div className="error-state">{error}</div>;
  if (!data) return <div className="skeleton-grid"><div /><div /><div /><div /></div>;

  const kpis = data.kpis;
  return (
    <div className="dashboard">
      {data.demo && <div className="demo-banner"><CloudCheck /><span><strong>Demo workspace</strong> Connect a data source to replace sample values.</span><Link to="/data-sources">Configure source</Link></div>}
      <section className="kpi-grid">
        <KpiCard label="Energy consumption" value={`${kpis.energy_kwh.toLocaleString()} kWh`} detail="+8.4% vs previous period" icon={Lightning} tone="green" />
        <KpiCard label="Carbon emissions" value={`${kpis.carbon_kg.toLocaleString()} kgCO₂e`} detail="Based on configured factor" icon={Leaf} tone="teal" />
        <KpiCard label="Monitored devices" value={kpis.devices} detail="Across 4 infrastructure groups" icon={Cpu} tone="blue" />
        <KpiCard label="Detected anomalies" value={kpis.anomalies} detail="Requires investigation" icon={ExclamationTriangle} tone="amber" />
      </section>

      <section className="chart-grid">
        <article className="panel chart-panel span-2">
          <div className="panel-header"><div><span className="eyebrow">Consumption</span><h3>Energy trend</h3></div><button className="period-button">Last 6 months</button></div>
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={data.energy_trend} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
              <defs><linearGradient id="energyFill" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#1c7c54" stopOpacity={0.25}/><stop offset="95%" stopColor="#1c7c54" stopOpacity={0}/></linearGradient></defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="month" /><YAxis /><Tooltip />
              <Area type="monotone" dataKey="kwh" name="Energy (kWh)" stroke="#1c7c54" strokeWidth={3} fill="url(#energyFill)" />
            </AreaChart>
          </ResponsiveContainer>
        </article>

        <article className="panel score-panel">
          <div className="panel-header"><div><span className="eyebrow">Performance</span><h3>Green IT score</h3></div></div>
          <div className="score-ring" style={{ "--score": `${kpis.green_score * 3.6}deg` }}>
            <div><strong>{kpis.green_score}</strong><span>/ 100</span></div>
          </div>
          <p><GraphUp /> 4 points improvement</p>
        </article>

        <article className="panel chart-panel">
          <div className="panel-header"><div><span className="eyebrow">Allocation</span><h3>Energy by device</h3></div></div>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.devices} layout="vertical" margin={{ top: 5, right: 20, left: 8, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" /><YAxis type="category" dataKey="name" width={72} /><Tooltip />
              <Bar dataKey="kwh" name="kWh" radius={[0, 5, 5, 0]}>{data.devices.map((_, i) => <Cell key={i} fill={chartColors[i]} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        </article>

        <article className="panel chart-panel">
          <div className="panel-header"><div><span className="eyebrow">Estimates</span><h3>Top applications</h3></div></div>
          <ResponsiveContainer width="100%" height={260}>
            <PieChart><Pie data={data.applications} dataKey="kwh" nameKey="name" innerRadius={58} outerRadius={92} paddingAngle={3}>
              {data.applications.map((_, i) => <Cell key={i} fill={chartColors[i]} />)}
            </Pie><Tooltip /></PieChart>
          </ResponsiveContainer>
        </article>

        <article className="panel chart-panel">
          <div className="panel-header"><div><span className="eyebrow">Organization</span><h3>Department comparison</h3></div></div>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.departments} margin={{ top: 5, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" /><YAxis /><Tooltip />
              <Bar dataKey="kwh" name="kWh" fill="#67b58b" radius={[5, 5, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </article>
      </section>

      <section className="insight-grid">
        <article className="panel">
          <div className="panel-header"><div><span className="eyebrow">AI investigation</span><h3>Recent findings</h3></div><button className="text-button">View all</button></div>
          {data.findings.map((finding) => <div className="finding" key={finding.title}><span className={`severity ${finding.severity.toLowerCase()}`}>{finding.severity}</span><div><strong>{finding.title}</strong><small>{finding.device}</small></div></div>)}
        </article>
        <article className="panel">
          <div className="panel-header"><div><span className="eyebrow">Opportunity</span><h3>Potential savings</h3></div><span className="saving-value">{kpis.potential_savings_kwh} kWh</span></div>
          {data.recommendations.map((item) => <div className="recommendation" key={item.title}><span className="recommendation-icon"><Lightning /></span><div><strong>{item.title}</strong><small>{item.saving}</small></div><span className="priority">{item.priority}</span></div>)}
        </article>
      </section>
    </div>
  );
}
