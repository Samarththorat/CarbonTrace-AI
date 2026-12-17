import { useCallback, useEffect, useState } from "react";
import { Download, FileEarmarkPdf, ArrowRepeat } from "react-bootstrap-icons";
import api from "../services/api";

function getErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function reportDate(date, endOfDay = false) {
  return date ? `${date}T${endOfDay ? "23:59:59.999" : "00:00:00"}Z` : undefined;
}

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
      return true;
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Report history could not be loaded."));
      return false;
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
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError, "Report history could not be loaded."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function create(event) {
    event.preventDefault();
    if (start && end && start > end) {
      setError("The end date must be the same as or later than the start date.");
      return;
    }
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post("/reports", {
        ...(region.trim() ? { region: region.trim() } : {}),
        ...(start ? { start: reportDate(start) } : {}),
        ...(end ? { end: reportDate(end, true) } : {}),
      });
      setNotice("Your report is ready. The PDF includes a summary, measurement explanations, and charts based on the selected records.");
      await load();
      await download(data.report_id);
    } catch (requestError) {
      setError(getErrorMessage(requestError, "The report could not be created."));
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
    } catch (requestError) {
      setError(getErrorMessage(requestError, "The PDF could not be downloaded."));
    }
  }

  async function refreshHistory() {
    setLoading(true);
    await load();
  }

  return (
    <div className="workspace-page reports-page">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Evidence snapshot</span>
          <h2>Sustainability reports</h2>
          <p>Download a plain-language PDF summary of energy, carbon, and measurement limits for a reporting period.</p>
        </div>
      </header>

      {notice && <div className="notice success" role="status">{notice}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}

      <article className="panel report-create-panel">
        <div className="panel-header">
          <div><span className="eyebrow">Create a PDF</span><h3>Choose reporting dates and region</h3></div>
        </div>
        <p className="muted-copy">
          Measured and estimated energy are shown separately. Carbon results use only eligible whole-device energy with an effective factor.
        </p>
        <form className="report-form" onSubmit={create}>
          <label className="form-field">
            Start date
            <input type="date" value={start} max={end || undefined} onChange={(event) => setStart(event.target.value)} />
          </label>
          <label className="form-field">
            End date
            <input type="date" value={end} min={start || undefined} onChange={(event) => setEnd(event.target.value)} />
          </label>
          <label className="form-field">
            Carbon reporting region (optional)
            <input
              value={region}
              onChange={(event) => setRegion(event.target.value)}
              maxLength={80}
              placeholder="For example, US-CA"
            />
          </label>
          <button className="primary-button" disabled={working}>
            <FileEarmarkPdf aria-hidden="true" /> {working ? "Creating your report…" : "Create and download PDF"}
          </button>
        </form>
      </article>

      <article className="panel report-history-panel">
        <div className="panel-header">
          <div><span className="eyebrow">Organization history</span><h3>Saved report snapshots</h3></div>
          <button className="icon-button" type="button" onClick={refreshHistory} disabled={loading} aria-label="Refresh report history">
            <ArrowRepeat aria-hidden="true" />
          </button>
        </div>
        {loading ? (
          <p className="muted-copy" role="status">Loading saved reports…</p>
        ) : reports.length === 0 ? (
          <p className="dashboard-empty" role="status">
            No sustainability reports are saved yet. Choose a reporting period above to create the first PDF.
          </p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <caption>Saved reports belong to your organization.</caption>
              <thead>
                <tr>
                  <th scope="col">Created</th>
                  <th scope="col">Reporting period</th>
                  <th scope="col">Region</th>
                  <th scope="col">PDF</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((item) => (
                  <tr key={item.report_id}>
                    <td>{new Date(item.created_at).toLocaleString()}</td>
                    <td>
                      {item.reporting_period.start ? new Date(item.reporting_period.start).toLocaleDateString() : "All available data"}
                      {" – "}
                      {item.reporting_period.end ? new Date(item.reporting_period.end).toLocaleDateString() : "present"}
                    </td>
                    <td>{item.region || "Not selected"}</td>
                    <td>
                      <button className="secondary-button" type="button" onClick={() => download(item.report_id)}>
                        <Download aria-hidden="true" /> Download PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>
    </div>
  );
}
