import { useEffect, useState } from "react";
import { CheckCircle, Cloud, Database, ExclamationCircle, Laptop, Upload } from "react-bootstrap-icons";
import { Link } from "react-router-dom";
import api from "../services/api";

function SourceStatus({ title, description, connected, icon: Icon, action }) {
  return (
    <article className="source-card">
      <div className="source-icon"><Icon /></div>
      <div className="source-description"><strong>{title}</strong><span>{description}</span></div>
      <span className={`status-pill ${connected ? "online" : "stale"}`}>{connected ? "Connected" : "Not connected"}</span>
      {action}
    </article>
  );
}

export default function DataSources() {
  const [health, setHealth] = useState(null);
  const [devices, setDevices] = useState([]);
  const [uploads, setUploads] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get("/health"), api.get("/devices"), api.get("/uploads")])
      .then(([status, deviceResponse, uploadResponse]) => {
        setHealth(status.data);
        setDevices(deviceResponse.data.devices);
        setUploads(uploadResponse.data.uploads);
      })
      .catch(() => setError("Source connection status could not be checked."));
  }, []);

  const hasImported = uploads.some((upload) => upload.status === "confirmed");
  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Integration status</span><h2>Data sources</h2><p>Connections are shown only when the backend has verified an active source.</p></div></div>
      {error && <div className="notice error">{error}</div>}
      <div className="source-list">
        <SourceStatus title="Excel / CSV uploads" description={hasImported ? `${uploads.filter((item) => item.status === "confirmed").length} completed import(s)` : "No files have been imported yet"} connected={hasImported} icon={Upload} action={<Link className="secondary-button" to="/data-import">Open imports</Link>} />
        <SourceStatus title="Laptop / desktop agent" description={`${devices.length} device(s) registered`} connected={devices.some((device) => device.status === "online")} icon={Laptop} action={<Link className="secondary-button" to="/devices">Manage devices</Link>} />
        <SourceStatus title="MongoDB" description={health?.persistent ? "Persistent database connection verified" : health?.storage === "memory" ? "Development memory fallback (not persistent)" : "Connection not verified"} connected={health?.persistent === true} icon={Database} />
        <SourceStatus title="AWS" description="Provider API integration is not configured" connected={false} icon={Cloud} />
        <SourceStatus title="Azure" description="Provider API integration is not configured" connected={false} icon={Cloud} />
        <SourceStatus title="Google Cloud" description="Provider API integration is not configured" connected={false} icon={Cloud} />
      </div>
      {health?.storage === "memory" && <div className="notice warning"><ExclamationCircle /> Data stored in development memory is not durable and will be lost on backend restart.</div>}
      {health?.persistent && <p className="muted-copy"><CheckCircle /> Backend database health was verified by `/api/health`.</p>}
    </div>
  );
}
