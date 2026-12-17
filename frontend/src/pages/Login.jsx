import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Leaf, ShieldCheck } from "react-bootstrap-icons";
import { useAuth } from "../context/useAuth";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(form);
      navigate("/dashboard");
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to sign in.");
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
            <span className="eyebrow">Organization workspace</span>
            <h2>Welcome back</h2>
            <p>Sign in to monitor your organization's footprint.</p>
          </div>
          {error && <div className="alert alert-danger py-2" role="alert">{error}</div>}
          <form onSubmit={submit}>
            <label>Email address<input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label>Password<input type="password" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
            <button className="primary-button w-100" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</button>
          </form>
          <p className="auth-switch">New to CarbonTrace? <Link to="/register">Create an account</Link></p>
        </div>
      </section>
      <aside className="auth-visual">
        <div className="visual-orbit"><Leaf /></div>
        <div className="visual-copy">
          <ShieldCheck />
          <span>Secure sustainability intelligence</span>
          <h2>Turn infrastructure data into measurable impact.</h2>
        </div>
      </aside>
    </main>
  );
}
