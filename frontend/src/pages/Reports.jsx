import { useCallback, useEffect, useState } from "react";
import { Download, FileEarmarkPdf } from "react-bootstrap-icons";
import api from "../services/api";

export default function Reports() {
  const [reports, setReports] = useState([]);
  const [region, setRegion] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/reports");
      setReports(data.reports);
      setError("");
    } catch {
      setError("Report history could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    let active = true;
    api.get("/reports")
      .then(({ data }) => {
        if (active) {
          setReports(data.reports);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("Report history could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function create(event) {
    event.preventDefault();
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post("/reports", {
        ...(region.trim() ? { region: region.trim() } : {}),
        ...(start ? { start: new Date(start).toISOString() } : {}),
        ...(end ? { end: new Date(end).toISOString() } : {}),
      });
      setNotice("Report snapshot created. It is based on available records and configured factors only.");
      await load();
      await download(data.report_id);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || "The report could not be created.");
    } finally {
      setWorking(false);
    }
  }

  async function download(reportId) {
    try {
      const { data } = await api.get(`/reports/${reportId}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `carbontrace-${reportId}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      setError("The PDF could not be downloaded.");
    }
  }

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Evidence snapshot</span><h2>Sustainability reports</h2><p>PDF exports distinguish measured and estimated energy, omit unclassified readings from attribution, and document missing factors.</p></div></div>
      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}
      <article className="panel"><div className="panel-header"><div><span className="eyebrow">Create report</span><h3>Reporting period and region</h3></div></div>
        <form className="report-form" onSubmit={create}><label className="form-field">Start date<input type="date" value={start} onChange={(event) => setStart(event.target.value)} /></label><label className="form-field">End date<input type="date" value={end} onChange={(event) => setEnd(event.target.value)} /></label><label className="form-field">Carbon reporting region (optional)<input value={region} onChange={(event) => setRegion(event.target.value)} maxLength={80} placeholder="e.g. US-CA" /></label><button className="primary-button" disabled={working}><FileEarmarkPdf /> {working ? "Creating..." : "Create PDF report"}</button></form>
      </article>
      <article className="panel"><div className="panel-header"><div><span className="eyebrow">Organization history</span><h3>Saved report snapshots</h3></div></div>{loading ? <p className="muted-copy">Loading reports...</p> : reports.length === 0 ? <p className="empty-copy">No sustainability reports are saved yet.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Created</th><th>Period</th><th>Region</th><th>File</th></tr></thead><tbody>{reports.map((item) => <tr key={item.report_id}><td>{new Date(item.created_at).toLocaleString()}</td><td>{item.reporting_period.start ? new Date(item.reporting_period.start).toLocaleDateString() : "All available data"} – {item.reporting_period.end ? new Date(item.reporting_period.end).toLocaleDateString() : "present"}</td><td>{item.region || "Not selected"}</td><td><button className="secondary-button" onClick={() => download(item.report_id)}><Download /> Download PDF</button></td></tr>)}</tbody></table></div>}</article>
    </div>
  );
}
