import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, Cpu, Lightning } from "react-bootstrap-icons";
import api from "../services/api";

const number = (value) => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 3 });

export default function EnergyAnalytics() {
  const [data, setData] = useState(null);
  const [trends, setTrends] = useState(null);
  const [deviceData, setDeviceData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get("/analytics/energy"), api.get("/analytics/trends"), api.get("/analytics/devices")])
      .then(([energy, trend, deviceResponse]) => { setData(energy.data); setTrends(trend.data); setDeviceData(deviceResponse.data); })
      .catch(() => setError("Energy analytics could not be loaded."));
  }, []);

  if (error) return <div className="notice error">{error}</div>;
  if (!data || !trends || !deviceData) return <div className="skeleton-grid"><div /><div /><div /><div /></div>;

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Measured data only</span><h2>Energy analytics</h2><p>Whole-device measurements, estimates, CPU package energy, and unclassified readings remain separate.</p></div><span className="scope-chip"><Activity /> {data.record_count} records</span></div>
      <section className="kpi-grid analytics-kpis">
        <article className="kpi-card"><div className="kpi-icon green"><Lightning /></div><div><span>Measured whole-device</span><strong>{number(data.measured_whole_device_kwh)} kWh</strong><small>Suitable for electricity carbon calculation</small></div></article>
        <article className="kpi-card"><div className="kpi-icon teal"><Lightning /></div><div><span>Estimated whole-device</span><strong>{number(data.estimated_whole_device_kwh)} kWh</strong><small>Displayed separately from measured energy</small></div></article>
        <article className="kpi-card"><div className="kpi-icon blue"><Cpu /></div><div><span>CPU package energy</span><strong>{number(data.cpu_package_kwh)} kWh</strong><small>Not whole-device electricity</small></div></article>
        <article className="kpi-card"><div className="kpi-icon amber"><Activity /></div><div><span>Unclassified energy</span><strong>{number(data.unclassified_kwh)} kWh</strong><small>Excluded from carbon totals</small></div></article>
      </section>
      <section className="chart-grid analytics-charts">
        <article className="panel chart-panel span-2"><div className="panel-header"><div><span className="eyebrow">Historical</span><h3>Daily energy by measurement scope</h3></div></div>
          <ResponsiveContainer width="100%" height={280}><BarChart data={trends.daily}><CartesianGrid strokeDasharray="3 3" vertical={false}/><XAxis dataKey="date"/><YAxis/><Tooltip/><Bar dataKey="measured_whole_device_kwh" name="Measured whole-device" stackId="energy" fill="#1c7c54"/><Bar dataKey="estimated_whole_device_kwh" name="Estimated whole-device" stackId="energy" fill="#78b994"/><Bar dataKey="cpu_package_kwh" name="CPU package" fill="#5286a0"/></BarChart></ResponsiveContainer>
        </article>
        <article className="panel chart-panel"><div className="panel-header"><div><span className="eyebrow">Device comparison</span><h3>Whole-device kWh</h3></div></div>
          <ResponsiveContainer width="100%" height={280}><BarChart data={data.devices.slice(0, 8)} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number"/><YAxis type="category" dataKey="device_name" width={90}/><Tooltip/><Bar dataKey="energy_kwh" name="Whole-device kWh" fill="#1c7c54" radius={[0, 5, 5, 0]}/></BarChart></ResponsiveContainer>
        </article>
        <article className="panel chart-panel span-2"><div className="panel-header"><div><span className="eyebrow">Monthly summary</span><h3>Energy by month and measurement scope</h3></div></div>
          <ResponsiveContainer width="100%" height={260}><BarChart data={trends.monthly}><CartesianGrid strokeDasharray="3 3" vertical={false}/><XAxis dataKey="month"/><YAxis/><Tooltip/><Bar dataKey="measured_whole_device_kwh" name="Measured whole-device" stackId="month" fill="#1c7c54"/><Bar dataKey="estimated_whole_device_kwh" name="Estimated whole-device" stackId="month" fill="#78b994"/><Bar dataKey="cpu_package_kwh" name="CPU package" fill="#5286a0"/></BarChart></ResponsiveContainer>
        </article>
      </section>
      <article className="panel import-panel"><div className="panel-header"><div><span className="eyebrow">Device breakdown</span><h3>Utilization, idle time, and energy scopes</h3></div></div>
        {deviceData.devices.length === 0 ? <p className="empty-copy">No device measurements are available. Import a dataset or enroll a monitoring agent.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Device</th><th>Measured kWh</th><th>Estimated kWh</th><th>CPU package kWh</th><th>Average CPU</th><th>Average memory</th><th>Idle seconds</th></tr></thead><tbody>{deviceData.devices.map((device, index) => { const energy = data.devices.find((row) => row.device_id === device.device_id) || {}; return <tr key={`${device.device_id}-${index}`}><td>{device.device_name || device.device_id}</td><td>{number(energy.measured_whole_device_kwh)}</td><td>{number(energy.estimated_whole_device_kwh)}</td><td>{number(energy.cpu_package_kwh)}</td><td>{device.average_cpu_percent == null ? "—" : `${number(device.average_cpu_percent)}%`}</td><td>{device.average_memory_percent == null ? "—" : `${number(device.average_memory_percent)}%`}</td><td>{number(device.idle_seconds)}</td></tr>; })}</tbody></table></div>}
      </article>
    </div>
  );
}
