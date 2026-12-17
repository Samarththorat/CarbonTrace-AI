import { useEffect, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Cpu, Lightning } from "react-bootstrap-icons";
import AnalyticsFilters from "../components/AnalyticsFilters";
import api from "../services/api";
import { createAnalyticsParams, getDateRangeError } from "../services/analyticsFilters";

const EMPTY_FILTERS = { startDate: "", endDate: "", deviceId: "", department: "" };

function formatNumber(value) {
  return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 3 });
}

function getErrorMessage(error) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : "Energy analytics could not be loaded. Check your connection and try again.";
}

function Metric({ label, value, explanation, icon: Icon, tone }) {
  return (
    <article className="kpi-card analytics-metric">
      <div className={`kpi-icon ${tone}`} aria-hidden="true"><Icon /></div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
        <small>{explanation}</small>
      </div>
    </article>
  );
}

function ChartEmpty({ children }) {
  return <p className="analytics-empty" role="status">{children}</p>;
}

export default function EnergyAnalytics() {
  const [data, setData] = useState(null);
  const [trends, setTrends] = useState(null);
  const [deviceData, setDeviceData] = useState(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState(EMPTY_FILTERS);
  const [filterOptions, setFilterOptions] = useState({ devices: [], departments: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const optionsLoaded = useRef(false);

  useEffect(() => {
    let active = true;
    const params = createAnalyticsParams(appliedFilters);

    Promise.all([
      api.get("/analytics/energy", { params }),
      api.get("/analytics/trends", { params }),
      api.get("/analytics/devices", { params }),
    ])
      .then(([energy, trend, devices]) => {
        if (!active) return;
        setData(energy.data);
        setTrends(trend.data);
        setDeviceData(devices.data);
        if (!optionsLoaded.current) {
          optionsLoaded.current = true;
          setFilterOptions({
            devices: devices.data.devices.filter((device) => device.device_id),
            departments: energy.data.available_departments || [],
          });
        }
      })
      .catch((requestError) => {
        if (!active) return;
        setData(null);
        setTrends(null);
        setDeviceData(null);
        setError(getErrorMessage(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [appliedFilters, reloadKey]);

  function applyFilters() {
    const validationError = getDateRangeError(filters);
    if (validationError) {
      setError(validationError);
      return;
    }
    setLoading(true);
    setError("");
    setAppliedFilters({ ...filters });
  }

  function clearFilters() {
    setLoading(true);
    setFilters(EMPTY_FILTERS);
    setAppliedFilters(EMPTY_FILTERS);
    setError("");
  }

  function retryLoad() {
    setLoading(true);
    setError("");
    setReloadKey((key) => key + 1);
  }

  const wholeDeviceRows = (data?.devices || []).filter(
    (device) => device.measured_whole_device_kwh + device.estimated_whole_device_kwh > 0,
  ).slice(0, 10);
  const hasEnergyRecords = (data?.record_count || 0) > 0;

  return (
    <div className="workspace-page analytics-page">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Energy use</span>
          <h2>Energy analytics</h2>
          <p>See how much whole-device energy was measured or estimated. Processor-only and unclassified readings stay separate.</p>
        </div>
        {data && <span className="scope-chip"><Activity aria-hidden="true" /> {data.record_count} records in this view</span>}
      </header>

      <section className="panel analytics-filter-panel">
        <div className="panel-header">
          <div><span className="eyebrow">Narrow your view</span><h3>Filter energy records</h3></div>
        </div>
        <AnalyticsFilters
          values={filters}
          devices={filterOptions.devices}
          departments={filterOptions.departments}
          onChange={setFilters}
          onApply={applyFilters}
          onReset={clearFilters}
          disabled={loading}
        />
      </section>

      {error && (
        <div className="notice error" role="alert">
          <span>{error}</span>
          <button className="text-button" type="button" onClick={retryLoad}>
            Try again
          </button>
        </div>
      )}

      {loading ? (
        <div className="dashboard-loading" role="status" aria-live="polite">Loading energy records…</div>
      ) : data && trends && deviceData ? (
        <>
          {!hasEnergyRecords && (
            <div className="analytics-empty analytics-empty-banner" role="status">
              No energy records match this view. Try clearing filters or import energy data to see totals and charts.
            </div>
          )}

          <section className="kpi-grid analytics-kpis" aria-label="Energy totals">
            <Metric
              label="Measured whole-device"
              value={hasEnergyRecords ? `${formatNumber(data.measured_whole_device_kwh)} kWh` : "—"}
              explanation="Recorded by a whole-device source; kept separate from estimates."
              icon={Lightning}
              tone="green"
            />
            <Metric
              label="Estimated whole-device"
              value={hasEnergyRecords ? `${formatNumber(data.estimated_whole_device_kwh)} kWh` : "—"}
              explanation="Calculated estimates; not combined with measured energy."
              icon={Lightning}
              tone="teal"
            />
            <Metric
              label="CPU package"
              value={hasEnergyRecords ? `${formatNumber(data.cpu_package_kwh)} kWh` : "—"}
              explanation="Processor-only energy, not total device electricity."
              icon={Cpu}
              tone="blue"
            />
            <Metric
              label="Unclassified"
              value={hasEnergyRecords ? `${formatNumber(data.unclassified_kwh)} kWh` : "—"}
              explanation="Energy without a known scope; excluded from whole-device totals."
              icon={Activity}
              tone="amber"
            />
          </section>

          <section className="chart-grid analytics-charts">
            <article className="panel chart-panel span-2" aria-labelledby="daily-energy-title">
              <div className="panel-header">
                <div><span className="eyebrow">Over time</span><h3 id="daily-energy-title">Daily whole-device energy</h3></div>
              </div>
              {trends.daily.length === 0 ? (
                <ChartEmpty>No dated whole-device energy records are available for this view.</ChartEmpty>
              ) : (
                <div className="analytics-chart" role="img" aria-label="Daily measured and estimated whole-device energy, in kilowatt-hours">
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={trends.daily} accessibilityLayer>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="date" />
                      <YAxis label={{ value: "kWh", angle: -90, position: "insideLeft" }} />
                      <Tooltip formatter={(value, name) => [`${formatNumber(value)} kWh`, name]} />
                      <Bar dataKey="measured_whole_device_kwh" name="Measured" stackId="energy" fill="#1c7c54" />
                      <Bar dataKey="estimated_whole_device_kwh" name="Estimated" stackId="energy" fill="#78b994" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
              <p className="dashboard-footnote">Each day shows measured and estimated energy separately. CPU-package and unclassified readings are not included here.</p>
            </article>

            <article className="panel chart-panel" aria-labelledby="device-energy-title">
              <div className="panel-header">
                <div><span className="eyebrow">By device</span><h3 id="device-energy-title">Whole-device energy</h3></div>
              </div>
              {wholeDeviceRows.length === 0 ? (
                <ChartEmpty>No measured or estimated whole-device energy is available by device.</ChartEmpty>
              ) : (
                <div className="analytics-chart" role="img" aria-label="Measured and estimated whole-device energy by device, in kilowatt-hours">
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={wholeDeviceRows} layout="vertical" accessibilityLayer>
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" />
                      <YAxis type="category" dataKey="device_name" width={100} />
                      <Tooltip formatter={(value, name) => [`${formatNumber(value)} kWh`, name]} />
                      <Bar dataKey="measured_whole_device_kwh" name="Measured" stackId="device-energy" fill="#1c7c54" />
                      <Bar dataKey="estimated_whole_device_kwh" name="Estimated" stackId="device-energy" fill="#78b994" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
              <p className="dashboard-footnote">Only the 10 devices with the highest combined measured and estimated whole-device energy are shown.</p>
            </article>
          </section>

          <article className="panel import-panel">
            <div className="panel-header">
              <div><span className="eyebrow">Device details</span><h3>Energy and operating signals</h3></div>
            </div>
            {deviceData.devices.length === 0 ? (
              <ChartEmpty>No device measurements are available. Import a dataset or enroll a monitoring agent.</ChartEmpty>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <caption>Energy scopes are separate. CPU and memory are utilization signals, not energy measurements.</caption>
                  <thead>
                    <tr>
                      <th scope="col">Device</th>
                      <th scope="col">Measured whole-device (kWh)</th>
                      <th scope="col">Estimated whole-device (kWh)</th>
                      <th scope="col">CPU package (kWh)</th>
                      <th scope="col">Average CPU</th>
                      <th scope="col">Average memory</th>
                      <th scope="col">Idle time (seconds)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {deviceData.devices.map((device, index) => {
                      const energy = data.devices.find((row) => row.device_id === device.device_id) || {};
                      return (
                        <tr key={`${device.device_id}-${index}`}>
                          <td>{device.device_name || device.device_id}</td>
                          <td>{formatNumber(energy.measured_whole_device_kwh)}</td>
                          <td>{formatNumber(energy.estimated_whole_device_kwh)}</td>
                          <td>{formatNumber(energy.cpu_package_kwh)}</td>
                          <td>{device.average_cpu_percent == null ? "—" : `${formatNumber(device.average_cpu_percent)}%`}</td>
                          <td>{device.average_memory_percent == null ? "—" : `${formatNumber(device.average_memory_percent)}%`}</td>
                          <td>{formatNumber(device.idle_seconds)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </article>
        </>
      ) : null}
    </div>
  );
}
