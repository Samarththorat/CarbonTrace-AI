import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRepeat,
  ArrowRight,
  CheckCircle,
  CloudUpload,
  Download,
  ExclamationCircle,
  FileEarmarkSpreadsheet,
  Upload as UploadIcon,
} from "react-bootstrap-icons";
import api from "../services/api";
import { getImportOutcome, humanizeValidationMessage, summarizeValidation } from "../services/importWorkflow";

const MAX_FILE_BYTES = 8 * 1024 * 1024;
const PREVIEW_LIMIT = 25;

const fields = [
  ["device_name", "Device name"],
  ["device_id", "Device ID"],
  ["timestamp", "Date and time"],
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
const fieldLabels = Object.fromEntries(fields);
const workflowSteps = ["Upload data", "Preview data", "Confirm import", "Analysis ready"];

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (typeof detail?.message === "string") return detail.message;
  if (error?.response?.status === 413) return "This file is larger than the 8 MB upload limit.";
  if (error?.response?.status === 415) return "Choose a CSV, XLSX, or XLS file.";
  return fallback;
}

function explainValidationIssue(issue) {
  return {
    ...issue,
    fieldLabel: fieldLabels[issue.field] || issue.field,
    explanation: humanizeValidationMessage(issue.message),
  };
}

export default function DataImport() {
  const fileInput = useRef(null);
  const operationLocked = useRef(false);
  const [file, setFile] = useState(null);
  const [upload, setUpload] = useState(null);
  const [sheet, setSheet] = useState("");
  const [preview, setPreview] = useState(null);
  const [mapping, setMapping] = useState({});
  const [measurementType, setMeasurementType] = useState("unclassified");
  const [validation, setValidation] = useState(null);
  const [importResult, setImportResult] = useState(null);
  const [currentStep, setCurrentStep] = useState(1);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [allowPartial, setAllowPartial] = useState(false);
  const [confirmReviewed, setConfirmReviewed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [uploadProgress, setUploadProgress] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const validationSummary = useMemo(() => summarizeValidation(validation), [validation]);
  const importOutcome = useMemo(
    () => importResult && getImportOutcome(importResult, validation),
    [importResult, validation],
  );
  const completedSteps = importResult
    ? importOutcome?.success ? 4 : 3
    : Math.max(0, currentStep - 1);
  const validationIssues = (validation?.errors || []).map(explainValidationIssue);
  const visibleIssues = validationIssues.slice(0, 8);
  const missingFields = Object.entries(validation?.missing_counts || {})
    .filter(([, missingCount]) => missingCount > 0)
    .sort((left, right) => right[1] - left[1])
    .slice(0, 8);
  const confirmDisabled = busy
    || !validation
    || !confirmReviewed
    || upload?.status === "confirmed"
    || !Number.isFinite(validationSummary?.importableCount)
    || (validation.error_count > 0 && !allowPartial);

  useEffect(() => {
    let active = true;
    api.get("/uploads/history/list")
      .then(({ data }) => {
        if (active) setHistory(data.imports);
      })
      .catch((requestError) => {
        if (active) setHistoryError(getErrorMessage(requestError, "Import history could not be loaded."));
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function refreshHistory() {
    try {
      const { data } = await api.get("/uploads/history/list");
      setHistory(data.imports);
      setHistoryError("");
    } catch (requestError) {
      setHistoryError(getErrorMessage(requestError, "Import history could not be refreshed."));
    }
  }

  function chooseFile(candidate) {
    if (!candidate || busy) return;
    setError("");
    setNotice(null);
    const extension = candidate.name.split(".").pop()?.toLowerCase();
    if (!["csv", "xlsx", "xls"].includes(extension)) {
      setError("Choose a CSV, XLSX, or XLS file.");
      return;
    }
    if (candidate.size === 0) {
      setError("This file is empty. Add a header row and at least one data row, then try again.");
      return;
    }
    if (candidate.size > MAX_FILE_BYTES) {
      setError("This file is larger than the 8 MB upload limit.");
      return;
    }

    setFile(candidate);
    setUpload(null);
    setSheet("");
    setPreview(null);
    setMapping({});
    setValidation(null);
    setImportResult(null);
    setCurrentStep(1);
    setAllowPartial(false);
    setConfirmReviewed(false);
    setUploadProgress(null);
  }

  function resetWorkflow() {
    if (busy) return;
    setFile(null);
    setUpload(null);
    setSheet("");
    setPreview(null);
    setMapping({});
    setValidation(null);
    setImportResult(null);
    setCurrentStep(1);
    setAllowPartial(false);
    setConfirmReviewed(false);
    setUploadProgress(null);
    setError("");
    setNotice(null);
  }

  function onFileInputChange(event) {
    chooseFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function onFileDrop(event) {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files?.[0]);
  }

  async function requestPreview(targetUpload, selectedSheet) {
    const { data } = await api.post(`/uploads/${targetUpload.upload_id}/preview`, {
      sheet_name: selectedSheet || null,
      limit: PREVIEW_LIMIT,
    });
    setPreview(data);
    setSheet(data.sheet_name || selectedSheet || "");
    setMapping(data.detected_mapping || {});
    setValidation(null);
    setImportResult(null);
    setAllowPartial(false);
    setConfirmReviewed(false);
    setCurrentStep(2);
    return data;
  }

  async function uploadFile(event) {
    event.preventDefault();
    if (!file || operationLocked.current) return;

    operationLocked.current = true;
    setBusy(true);
    setBusyAction("Uploading file");
    setUploadProgress(0);
    setError("");
    setNotice(null);

    const body = new FormData();
    body.append("file", file);
    try {
      const { data: stagedUpload } = await api.post("/uploads", body, {
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total > 0) {
            setUploadProgress(Math.min(100, Math.round((progressEvent.loaded / progressEvent.total) * 100)));
          }
        },
      });
      setUpload(stagedUpload);
      const selectedSheet = stagedUpload.sheet_names?.[0] || "";
      setSheet(selectedSheet);
      setCurrentStep(2);
      setBusyAction("Preparing preview");
      try {
        await requestPreview(stagedUpload, selectedSheet);
        setNotice({ type: "success", text: "Your file is ready to preview and validate." });
      } catch (previewError) {
        setError(getErrorMessage(previewError, "The file uploaded, but its preview could not be loaded. Try again."));
      }
    } catch (uploadError) {
      setError(getErrorMessage(uploadError, "The file could not be uploaded."));
    } finally {
      operationLocked.current = false;
      setBusy(false);
      setBusyAction("");
    }
  }

  async function loadPreview() {
    if (!upload || operationLocked.current) return;
    operationLocked.current = true;
    setBusy(true);
    setBusyAction("Loading preview");
    setError("");
    setNotice(null);
    try {
      await requestPreview(upload, sheet);
    } catch (previewError) {
      setError(getErrorMessage(previewError, "Preview could not be generated."));
    } finally {
      operationLocked.current = false;
      setBusy(false);
      setBusyAction("");
    }
  }

  async function validate() {
    if (!upload || !preview || operationLocked.current) return;
    operationLocked.current = true;
    setBusy(true);
    setBusyAction("Checking records");
    setError("");
    setNotice(null);
    try {
      const cleanMapping = Object.fromEntries(
        Object.entries(mapping).filter(([, sourceColumn]) => sourceColumn),
      );
      const { data } = await api.post(`/uploads/${upload.upload_id}/validate`, {
        sheet_name: sheet || null,
        mapping: cleanMapping,
        measurement_type_default: measurementType,
      });
      setValidation(data);
      setImportResult(null);
      setAllowPartial(false);
      setConfirmReviewed(false);
      setCurrentStep(3);
      setNotice({ type: "info", text: "Review the record counts and validation notes before confirming." });
    } catch (validationError) {
      setError(getErrorMessage(validationError, "Validation could not be completed."));
    } finally {
      operationLocked.current = false;
      setBusy(false);
      setBusyAction("");
    }
  }

  async function confirmImport() {
    if (confirmDisabled || operationLocked.current || !upload) return;
    operationLocked.current = true;
    setBusy(true);
    setBusyAction("Importing records");
    setError("");
    setNotice(null);
    try {
      const { data } = await api.post(`/uploads/${upload.upload_id}/confirm`, {
        allow_partial: allowPartial,
      });
      const outcome = getImportOutcome(data, validation);
      setImportResult(data);
      setUpload((current) => ({ ...current, status: data.status || "confirmed" }));
      setCurrentStep(outcome.success ? 4 : 3);
      setNotice({ type: outcome.success ? "success" : "warning", text: outcome.message });
      await refreshHistory();
    } catch (confirmationError) {
      setError(getErrorMessage(confirmationError, "The import could not be confirmed."));
    } finally {
      operationLocked.current = false;
      setBusy(false);
      setBusyAction("");
    }
  }

  return (
    <div className="workspace-page import-workflow">
      <header className="page-intro">
        <div>
          <span className="eyebrow">Organization data</span>
          <h2>Upload sustainability data</h2>
          <p>Bring in a CSV or spreadsheet. We’ll preview it, check the records, and show exactly what will be imported.</p>
        </div>
        <span className="scope-chip"><FileEarmarkSpreadsheet aria-hidden="true" /> CSV, XLSX, XLS · Max 8 MB</span>
      </header>

      <nav className="import-stepper" aria-label="Import progress">
        {workflowSteps.map((label, index) => {
          const number = index + 1;
          const complete = number <= completedSteps;
          const active = number === currentStep;
          return (
            <div
              className={`import-step ${complete ? "complete" : ""} ${active ? "current" : ""}`}
              key={label}
              aria-current={active ? "step" : undefined}
            >
              <span className="import-step-number" aria-hidden="true">
                {complete ? <CheckCircle /> : number}
              </span>
              <span>{label}</span>
            </div>
          );
        })}
      </nav>
      <div
        className="import-progress-track"
        role="progressbar"
        aria-label="Import workflow progress"
        aria-valuemin={0}
        aria-valuemax={4}
        aria-valuenow={completedSteps}
      >
        <span style={{ width: `${(completedSteps / 4) * 100}%` }} />
      </div>

      {error && <div className="notice error" role="alert"><ExclamationCircle aria-hidden="true" />{error}</div>}
      {notice && (
        <div className={`notice ${notice.type === "success" ? "success" : notice.type === "warning" ? "warning" : ""}`} role="status">
          {notice.type === "success" ? <CheckCircle aria-hidden="true" /> : notice.type === "warning" ? <ExclamationCircle aria-hidden="true" /> : null}
          {notice.text}
        </div>
      )}

      <section className="panel import-panel import-stage" aria-labelledby="upload-step-title">
        <div className="import-stage-heading">
          <span className="eyebrow">Step 1</span>
          <h3 id="upload-step-title">Choose your data file</h3>
          <p>We accept comma-separated files and Excel workbooks. Your file is staged securely in your organization.</p>
        </div>
        <form className="guided-upload-form" onSubmit={uploadFile}>
          <div
            className={`import-dropzone ${dragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              if (!busy) setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onFileDrop}
          >
            <span className="dropzone-icon"><CloudUpload aria-hidden="true" /></span>
            <strong>{dragging ? "Drop your file to select it" : "Drag and drop your file here"}</strong>
            <span>or browse from your computer</span>
            <input
              ref={fileInput}
              className="import-file-input"
              type="file"
              accept=".csv,.xlsx,.xls,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={onFileInputChange}
              aria-label="Choose a CSV, XLSX, or XLS file"
            />
            <button
              type="button"
              className="secondary-button"
              onClick={() => fileInput.current?.click()}
              disabled={busy}
            >
              Browse files
            </button>
            <small>CSV, XLSX, or XLS · Up to 8 MB</small>
          </div>

          {file && (
            <div className="selected-import-file" role="status">
              <FileEarmarkSpreadsheet aria-hidden="true" />
              <div><strong>{file.name}</strong><span>{formatBytes(file.size)}</span></div>
              <button
                type="button"
                className="text-button"
                    onClick={resetWorkflow}
                disabled={busy}
              >
                    Remove file
              </button>
            </div>
          )}

          {busyAction === "Uploading file" && uploadProgress != null && (
            <div className="upload-transfer" role="status" aria-live="polite">
              <div><span>Uploading file</span><strong>{uploadProgress}%</strong></div>
              <progress max="100" value={uploadProgress} aria-label={`Upload progress ${uploadProgress}%`} />
            </div>
          )}

          <div className="upload-actions">
            <a className="template-download" href="/carbontrace-energy-template.xlsx" download>
              <Download aria-hidden="true" /> Download blank Excel template
            </a>
            <button className="primary-button" type="submit" disabled={!file || busy}>
              {busyAction === "Uploading file" ? <><ArrowRepeat className="spin" aria-hidden="true" /> Uploading…</> : <><UploadIcon aria-hidden="true" /> Upload and preview</>}
            </button>
          </div>
          <p className="template-help">
            The template includes column headers only—add your actual records before uploading.
          </p>
        </form>
      </section>

      {upload && (
        <section className="panel import-panel import-stage" aria-labelledby="preview-step-title">
          <div className="import-stage-heading">
            <span className="eyebrow">Step 2</span>
            <h3 id="preview-step-title">Preview your records</h3>
            <p>Check that the right worksheet and columns were detected before we validate the data.</p>
          </div>

          <div className="uploaded-file-summary">
            <FileEarmarkSpreadsheet aria-hidden="true" />
            <div><strong>{upload.filename}</strong><span>{formatBytes(upload.size_bytes || file?.size || 0)} · {upload.status}</span></div>
            {upload.sheet_names?.length > 1 && (
              <label className="sheet-picker">
                Worksheet
                <select
                  value={sheet}
                  onChange={(event) => {
                    setSheet(event.target.value);
                    setPreview(null);
                    setValidation(null);
                    setImportResult(null);
                    setCurrentStep(2);
                  }}
                  disabled={busy}
                >
                  {upload.sheet_names.map((name) => <option key={name} value={name}>{name}</option>)}
                </select>
              </label>
            )}
            {(!preview || upload.sheet_names?.length > 1) && (
              <button className="secondary-button" type="button" onClick={loadPreview} disabled={busy}>
                {busyAction === "Loading preview" ? "Loading…" : preview ? "Load worksheet" : "Load preview"}
              </button>
            )}
          </div>

          {preview ? (
            <>
              <div className="preview-summary">
                <div><strong>{preview.row_count}</strong><span>Total data rows</span></div>
                <div><strong>{preview.columns.length}</strong><span>Detected columns</span></div>
                <div><strong>{preview.preview.length}</strong><span>Rows shown below</span></div>
              </div>

              <div className="detected-columns">
                <h4>Columns we found</h4>
                <div>{preview.columns.map((column) => <span className="column-chip" key={column}>{column}</span>)}</div>
              </div>

              <details className="mapping-details">
                <summary>Review detected field matching</summary>
                <p className="muted-copy">We match your column names to known fields. Change a match only if the preview suggests it is wrong.</p>
                <div className="mapping-grid">
                  {fields.map(([name, label]) => (
                    <label key={name}>
                      {label}
                      <select
                        value={mapping[name] || ""}
                        onChange={(event) => setMapping({ ...mapping, [name]: event.target.value })}
                        disabled={busy}
                      >
                        <option value="">Not present</option>
                        {preview.columns.map((column) => <option key={column} value={column}>{column}</option>)}
                      </select>
                    </label>
                  ))}
                </div>
                <label className="form-field measurement-select">
                  Default measurement type
                  <select
                    value={measurementType}
                    onChange={(event) => setMeasurementType(event.target.value)}
                    disabled={busy}
                  >
                    <option value="unclassified">Unclassified</option>
                    <option value="measured_whole_device">Measured whole-device energy</option>
                    <option value="estimated_whole_device">Estimated whole-device energy</option>
                    <option value="measured_cpu_package">Measured CPU package energy</option>
                  </select>
                  <small>CPU-package energy is kept separate and is not treated as whole-device electricity.</small>
                </label>
              </details>

              {preview.row_count === 0 ? (
                <div className="import-empty-rows" role="status">
                  <ExclamationCircle aria-hidden="true" />
                  <span>This worksheet has column headers but no data rows. Add your records in Excel or choose another sheet.</span>
                </div>
              ) : (
                <div className="table-scroll import-preview-table">
                  <table className="data-table">
                    <caption>Showing {preview.preview.length} of {preview.row_count} data rows.</caption>
                    <thead><tr>{preview.columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead>
                    <tbody>
                      {preview.preview.map((row, rowIndex) => (
                        <tr key={rowIndex}>
                          {preview.columns.map((column) => (
                            <td key={column} className={row[column] == null || row[column] === "" ? "missing-cell" : ""}>
                              {row[column] == null || row[column] === "" ? "Missing" : String(row[column])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="import-stage-actions">
                <span>Next, check missing values and duplicates.</span>
                <button className="primary-button" type="button" onClick={validate} disabled={busy || preview.row_count === 0}>
                  {busyAction === "Checking records" ? "Checking records…" : "Validate records"}
                  <ArrowRight aria-hidden="true" />
                </button>
              </div>
            </>
          ) : (
            <p className="empty-copy">Load the worksheet preview to review its columns and records.</p>
          )}
        </section>
      )}

      {validation && validationSummary && (
        <section className="panel import-panel import-stage" aria-labelledby="confirm-step-title">
          <div className="import-stage-heading">
            <span className="eyebrow">Step 3</span>
            <h3 id="confirm-step-title">Review before importing</h3>
            <p>These counts come from the server’s validation. Invalid rows and duplicates will not be added.</p>
          </div>

          <div className="import-count-grid" aria-label="Validation summary">
            <div><strong>{validationSummary.rowCount ?? "—"}</strong><span>Rows checked</span></div>
            <div><strong>{validationSummary.validCount ?? "—"}</strong><span>Valid unique rows</span></div>
            <div><strong>{validationSummary.invalidCount ?? "—"}</strong><span>Invalid rows</span></div>
            <div><strong>{validationSummary.duplicateCount ?? "—"}</strong><span>Duplicate rows</span></div>
            <div className="import-ready-count"><strong>{validationSummary.importableCount ?? "—"}</strong><span>Ready to import</span></div>
          </div>

          {(validationSummary.validationIssueCount > 0 || validationSummary.invalidCount > 0) && (
            <div className="validation-guidance" role="status">
              <ExclamationCircle aria-hidden="true" />
              <div>
                <strong>
                  {validationSummary.invalidCount ?? "Some"} row(s) need attention
                  {validationSummary.validationIssueCount != null ? ` · ${validationSummary.validationIssueCount} validation issue(s)` : ""}
                </strong>
                <p>Fix these values in your file and upload it again, or choose to import only valid rows.</p>
              </div>
            </div>
          )}

          {missingFields.length > 0 && (
            <div className="missing-summary">
              <strong>Blank values found <span>(some fields are optional)</span></strong>
              <div>
                {missingFields.map(([field, missingCount]) => (
                  <span key={field}>{fieldLabels[field] || field}: {missingCount}</span>
                ))}
              </div>
            </div>
          )}

          {visibleIssues.length > 0 && (
            <div className="validation-issues">
              <h4>What to fix</h4>
              <ul>
                {visibleIssues.map((issue, index) => (
                  <li key={`${issue.row}-${issue.field}-${index}`}>
                    <strong>Row {issue.row} · {issue.fieldLabel}</strong>
                    <span>{issue.explanation}</span>
                  </li>
                ))}
              </ul>
              {validationSummary.validationIssueCount > visibleIssues.length && (
                <p className="muted-copy">
                  Showing the first {visibleIssues.length} issues. {validationSummary.validationIssueCount - visibleIssues.length} more are recorded in the validation summary.
                </p>
              )}
            </div>
          )}

          {validation.error_count > 0 && (
            <label className="checkbox-field partial-import-choice">
              <input
                type="checkbox"
                checked={allowPartial}
                onChange={(event) => {
                  setAllowPartial(event.target.checked);
                  setConfirmReviewed(false);
                }}
                disabled={busy}
              />
              Import only valid rows and skip rows with errors.
            </label>
          )}

          {validationSummary.importableCount === 0 && (
            <div className="import-empty-rows" role="status">
              <ExclamationCircle aria-hidden="true" />
              <span>
                There are no new valid rows ready to import.
                {validationSummary.duplicateCount > 0 ? " The valid rows match records already in your organization or repeat within this file." : ""}
                {validationSummary.invalidCount > 0 ? " Correct the rows listed above to continue." : ""}
              </span>
            </div>
          )}

          <div className="import-confirmation">
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={confirmReviewed}
                onChange={(event) => setConfirmReviewed(event.target.checked)}
                disabled={busy || (validation.error_count > 0 && !allowPartial)}
              />
              I reviewed the summary and confirm this import.
            </label>
            <button className="primary-button" type="button" onClick={confirmImport} disabled={confirmDisabled}>
              {busyAction === "Importing records"
                ? "Importing…"
                : validationSummary.importableCount > 0
                  ? `Import ${validationSummary.importableCount} valid row(s)`
                  : "Finish review — 0 rows ready"}
            </button>
          </div>
        </section>
      )}

      {importResult && importOutcome && (
        <section
          className={`panel import-result-panel ${importOutcome.success ? "import-result-success" : "import-result-zero"}`}
          aria-labelledby="import-result-title"
        >
          <span className="eyebrow">{importOutcome.success ? "Step 4" : "Import outcome"}</span>
          <h3 id="import-result-title">{importOutcome.success ? "Analysis ready" : "No data imported"}</h3>
          <p className="import-result-message" role={importOutcome.success ? "status" : "alert"}>
            {importOutcome.success ? <CheckCircle aria-hidden="true" /> : <ExclamationCircle aria-hidden="true" />}
            {importOutcome.message}
          </p>
          <div className="import-result-counts">
            <span><strong>{importOutcome.importedCount ?? "—"}</strong> records imported</span>
            <span><strong>{importResult.duplicate_count ?? "—"}</strong> duplicates skipped</span>
            <span><strong>{validationSummary?.invalidCount ?? "—"}</strong> invalid rows</span>
          </div>
          {importOutcome.success ? (
            <div className="import-result-actions">
              <Link className="primary-button" to="/dashboard">View Dashboard <ArrowRight aria-hidden="true" /></Link>
              <Link className="secondary-button" to="/energy">View Analytics <ArrowRight aria-hidden="true" /></Link>
            </div>
          ) : (
            <div className="import-result-actions">
              <button className="secondary-button" type="button" onClick={resetWorkflow}>Choose another file</button>
            </div>
          )}
        </section>
      )}

      <section className="panel import-panel import-history" aria-labelledby="import-history-title">
        <div className="panel-header">
          <div><span className="eyebrow">Organization activity</span><h3 id="import-history-title">Import history</h3></div>
          <button className="icon-button" type="button" onClick={refreshHistory} disabled={historyLoading} aria-label="Refresh import history">
            <ArrowRepeat aria-hidden="true" />
          </button>
        </div>
        {historyError && <p className="notice error" role="alert">{historyError}</p>}
        {historyLoading ? (
          <p className="empty-copy" role="status">Loading import history…</p>
        ) : history.length === 0 ? (
          <p className="empty-copy">No import records yet. Your organization’s import activity will appear here.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th scope="col">File</th><th scope="col">Result</th><th scope="col">Imported</th><th scope="col">Duplicates</th><th scope="col">Created</th></tr></thead>
              <tbody>
                {history.map((item) => {
                  const importedCount = typeof item.imported_count === "number" ? item.imported_count : null;
                  const hasImportedRecords = importedCount != null && importedCount > 0;
                  return (
                    <tr key={item.upload_id}>
                      <td>{item.filename}</td>
                      <td>
                        <span className={`status-pill ${hasImportedRecords ? "online" : "stale"}`}>
                          {hasImportedRecords ? "Records imported" : importedCount === 0 ? "No records imported" : "Count unavailable"}
                        </span>
                      </td>
                      <td>{importedCount ?? "—"}</td>
                      <td>{item.duplicate_count ?? "—"}</td>
                      <td>{item.created_at ? new Date(item.created_at).toLocaleString() : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
