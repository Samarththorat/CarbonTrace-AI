import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../services/api";

export default function Applications() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get("/analytics/applications")
      .then(({ data: result }) => setData(result))
      .catch(() => setError("Application analytics could not be loaded."));
  }, []);

  if (error) return <div className="notice error">{error}</div>;
  if (!data) return <div className="skeleton-grid"><div /><div /></div>;

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Application attribution</span><h2>Application analytics</h2><p>{data.attribution_note}</p></div><span className="scope-chip">{data.record_count} application records</span></div>
      <article className="panel chart-panel"><div className="panel-header"><div><span className="eyebrow">Attributed energy</span><h3>Application-level energy records</h3></div></div>
        {data.applications.length === 0 ? <p className="empty-copy">No application-attributed records are available. Application energy will not be inferred from device utilization alone.</p> : <ResponsiveContainer width="100%" height={340}><BarChart data={data.applications} layout="vertical" margin={{ left: 16, right: 24 }}><CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number"/><YAxis type="category" dataKey="application_name" width={140}/><Tooltip/><Bar dataKey="measured_whole_device_kwh" name="Measured attributed kWh" stackId="app" fill="#1c7c54"/><Bar dataKey="estimated_whole_device_kwh" name="Estimated attributed kWh" stackId="app" fill="#78b994"/></BarChart></ResponsiveContainer>}
      </article>
      {data.applications.length > 0 && <article className="panel import-panel"><div className="table-scroll"><table className="data-table"><thead><tr><th>Application</th><th>Measured kWh</th><th>Estimated kWh</th><th>CPU package kWh (separate)</th><th>Unclassified kWh</th></tr></thead><tbody>{data.applications.map((app) => <tr key={app.application_name}><td>{app.application_name}</td><td>{app.measured_whole_device_kwh.toLocaleString()}</td><td>{app.estimated_whole_device_kwh.toLocaleString()}</td><td>{app.cpu_package_kwh.toLocaleString()}</td><td>{app.unclassified_kwh.toLocaleString()}</td></tr>)}</tbody></table></div></article>}
    </div>
  );
}
