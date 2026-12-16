import { useEffect, useMemo, useState } from "react";
import { CheckCircle, CloudUpload, FileEarmarkSpreadsheet } from "react-bootstrap-icons";
import api from "../services/api";

const fields = [
  ["device_name", "Device name"],
  ["device_id", "Device ID"],
  ["timestamp", "Timestamp"],
  ["cpu_utilization_percent", "CPU utilization (%)"],
  ["memory_utilization_percent", "Memory utilization (%)"],
  ["gpu_utilization_percent", "GPU utilization (%)"],
  ["cpu_energy_joules", "CPU package energy (J)"],
  ["energy_kwh", "Energy (kWh)"],
  ["energy_wh", "Energy (Wh)"],
  ["energy_joules", "Energy (J)"],
  ["application_name", "Application"],
  ["power_source", "Power source"],
  ["measurement_type", "Measurement type"],
  ["department", "Department"],
  ["idle_seconds", "Idle time (s)"],
];

export default function DataImport() {
  const [file, setFile] = useState(null);
  const [upload, setUpload] = useState(null);
  const [sheet, setSheet] = useState("");
  const [columns, setColumns] = useState([]);
  const [mapping, setMapping] = useState({});
  const [measurementType, setMeasurementType] = useState("unclassified");
  const [previewRows, setPreviewRows] = useState([]);
  const [validation, setValidation] = useState(null);
  const [history, setHistory] = useState([]);
  const [allowPartial, setAllowPartial] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const mappedCount = useMemo(() => Object.values(mapping).filter(Boolean).length, [mapping]);

  const loadHistory = () => api.get("/uploads/history/list").then(({ data }) => setHistory(data.imports));
  useEffect(() => {
    loadHistory().catch(() => setError("Import history could not be loaded."));
  }, []);

  const uploadFile = async (event) => {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setNotice("");
    setValidation(null);
    setPreviewRows([]);
    const body = new FormData();
    body.append("file", file);
    try {
      const { data } = await api.post("/uploads", body);
      setUpload(data);
      setSheet(data.sheet_names[0] || "");
      setColumns([]);
      setMapping({});
      setNotice("File staged in your organization workspace.");
    } catch (err) {
      setError(err.response?.data?.detail || "The file could not be uploaded.");
    } finally {
      setBusy(false);
    }
  };

  const loadPreview = async () => {
    if (!upload) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post(`/uploads/${upload.upload_id}/preview`, { sheet_name: sheet || null, limit: 10 });
      setColumns(data.columns);
      setMapping(data.detected_mapping);
      setPreviewRows(data.preview);
      setValidation(null);
    } catch (err) {
      setError(err.response?.data?.detail || "Preview could not be generated.");
    } finally {
      setBusy(false);
    }
  };

  const validate = async () => {
    if (!upload) return;
    setBusy(true);
    setError("");
    try {
      const cleanMapping = Object.fromEntries(Object.entries(mapping).filter(([, value]) => value));
      const { data } = await api.post(`/uploads/${upload.upload_id}/validate`, {
        sheet_name: sheet || null,
        mapping: cleanMapping,
        measurement_type_default: measurementType,
      });
      setValidation(data);
      setNotice("Validation finished. Review data quality before import.");
    } catch (err) {
      setError(err.response?.data?.detail || "Validation failed.");
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    if (!upload || !validation) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post(`/uploads/${upload.upload_id}/confirm`, { allow_partial: allowPartial });
      setNotice(`${data.imported_count} valid record(s) imported. Duplicates skipped: ${data.duplicate_count}.`);
      setUpload({ ...upload, status: "confirmed" });
      await loadHistory();
    } catch (err) {
      setError(err.response?.data?.detail?.message || err.response?.data?.detail || "Import could not be confirmed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="workspace-page">
      <div className="page-intro">
        <div><span className="eyebrow">Organization data</span><h2>Import energy data</h2><p>Upload a CSV or spreadsheet, review its structure, then validate before importing.</p></div>
        <span className="scope-chip"><FileEarmarkSpreadsheet /> 8 MB maximum · CSV, XLSX, XLS</span>
      </div>
      {error && <div className="notice error">{error}</div>}
      {notice && <div className="notice success"><CheckCircle />{notice}</div>}

      <section className="panel import-panel">
        <div className="panel-header"><div><span className="eyebrow">Step 1</span><h3>Select a data file</h3></div></div>
        <form className="upload-form" onSubmit={uploadFile}>
          <label className="file-drop">
            <CloudUpload />
            <strong>{file?.name || "Choose a CSV or Excel file"}</strong>
            <span>Files are staged securely within your organization.</span>
            <input type="file" accept=".csv,.xlsx,.xls" onChange={(event) => setFile(event.target.files?.[0] || null)} />
          </label>
          <button className="primary-button" disabled={!file || busy}>{busy ? "Uploading..." : "Upload file"}</button>
        </form>
      </section>

      {upload && (
        <section className="panel import-panel">
          <div className="panel-header"><div><span className="eyebrow">Step 2</span><h3>Preview and map columns</h3></div><span className="scope-chip">{upload.filename}</span></div>
          <div className="mapping-toolbar">
            {upload.sheet_names.length > 1 && <label>Worksheet<select value={sheet} onChange={(event) => { setSheet(event.target.value); setValidation(null); }}><option value="">Select worksheet</option>{upload.sheet_names.map((name) => <option key={name}>{name}</option>)}</select></label>}
            <button className="secondary-button" onClick={loadPreview} disabled={busy}>{busy ? "Loading..." : "Preview worksheet"}</button>
          </div>
          {columns.length > 0 && (
            <>
              <p className="muted-copy">{mappedCount} field(s) mapped automatically. Review or correct any mapping.</p>
              <div className="mapping-grid">
                {fields.map(([name, label]) => (
                  <label key={name}>{label}<select value={mapping[name] || ""} onChange={(event) => setMapping({ ...mapping, [name]: event.target.value })}>
                    <option value="">Not present</option>{columns.map((column) => <option key={column} value={column}>{column}</option>)}
                  </select></label>
                ))}
              </div>
              <label className="form-field measurement-select">Default energy scope
                <select value={measurementType} onChange={(event) => setMeasurementType(event.target.value)}>
                  <option value="unclassified">Unclassified (excluded from carbon totals)</option>
                  <option value="measured_whole_device">Measured whole-device electricity</option>
                  <option value="estimated_whole_device">Estimated whole-device energy</option>
                  <option value="measured_cpu_package">Measured CPU package energy</option>
                </select>
                <small>CPU-package readings remain separate and are never treated as whole-device electricity.</small>
              </label>
              {previewRows.length > 0 && <div className="table-scroll"><table className="data-table"><thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{previewRows.map((row, index) => <tr key={index}>{columns.map((column) => <td key={column}>{String(row[column] ?? "—")}</td>)}</tr>)}</tbody></table></div>}
              <div className="action-row"><button className="primary-button" onClick={validate} disabled={busy}>{busy ? "Validating..." : "Validate data"}</button></div>
            </>
          )}
        </section>
      )}

      {validation && (
        <section className="panel import-panel">
          <div className="panel-header"><div><span className="eyebrow">Step 3</span><h3>Data quality results</h3></div><strong className="quality-score">{validation.quality_score}% valid</strong></div>
          <div className="quality-grid">
            <div><strong>{validation.row_count}</strong><span>Rows reviewed</span></div>
            <div><strong>{validation.valid_count}</strong><span>Valid rows</span></div>
            <div><strong>{validation.duplicate_count}</strong><span>Duplicates</span></div>
            <div><strong>{validation.error_count}</strong><span>Validation errors</span></div>
          </div>
          <div className="missing-summary"><strong>Missing values detected</strong><div>{Object.entries(validation.missing_counts || {}).filter(([, count]) => count > 0).slice(0, 8).map(([field, count]) => <span key={field}>{field}: {count}</span>)}</div></div>
          {validation.errors?.length > 0 && <div className="validation-errors">{validation.errors.slice(0, 8).map((item, index) => <div key={index}>Row {item.row}: {item.field} — {item.message}</div>)}</div>}
          {validation.error_count > 0 && <label className="checkbox-field"><input type="checkbox" checked={allowPartial} onChange={(event) => setAllowPartial(event.target.checked)} /> Import only valid rows and explicitly skip invalid rows</label>}
          <button className="primary-button" onClick={confirm} disabled={busy || upload.status === "confirmed" || (validation.error_count > 0 && !allowPartial)}>{upload.status === "confirmed" ? "Import complete" : busy ? "Importing..." : "Confirm import"}</button>
        </section>
      )}

      <section className="panel import-panel">
        <div className="panel-header"><div><span className="eyebrow">Organization activity</span><h3>Import history</h3></div></div>
        {history.length === 0 ? <p className="empty-copy">No imports have been confirmed yet.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>File</th><th>Status</th><th>Imported</th><th>Duplicates</th><th>Created</th></tr></thead><tbody>{history.map((item) => <tr key={item.upload_id}><td>{item.filename}</td><td><span className="status-pill">{item.status}</span></td><td>{item.imported_count}</td><td>{item.duplicate_count}</td><td>{new Date(item.created_at).toLocaleString()}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
  );
}
