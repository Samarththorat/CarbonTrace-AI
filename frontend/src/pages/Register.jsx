import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Leaf } from "react-bootstrap-icons";
import { useAuth } from "../context/useAuth";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", organization: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await register(form);
      navigate("/dashboard");
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to create account.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-panel">
        <Link to="/login" className="auth-brand"><span className="brand-mark"><Leaf /></span><span><strong>CarbonTrace</strong><small>AI</small></span></Link>
        <div className="auth-card">
          <div className="auth-heading">
            <span className="eyebrow">Create workspace</span>
            <h2>Start measuring impact</h2>
            <p>Create an organization account for your team.</p>
          </div>
          {error && <div className="alert alert-danger py-2" role="alert">{error}</div>}
          <form onSubmit={submit}>
            <label>Full name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label>Organization<input required value={form.organization} onChange={(e) => setForm({ ...form, organization: e.target.value })} /></label>
            <label>Work email<input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label>Password<input type="password" required minLength="8" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
            <button className="primary-button w-100" disabled={busy}>{busy ? "Creating workspace..." : "Create account"}</button>
          </form>
          <p className="auth-switch">Already registered? <Link to="/login">Sign in</Link></p>
        </div>
      </section>
      <aside className="auth-visual register-visual">
        <div className="visual-copy">
          <span>Enterprise-ready foundation</span>
          <h2>Make every watt visible.</h2>
        </div>
      </aside>
    </main>
  );
}
