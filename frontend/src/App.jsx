import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { lazy, Suspense } from "react";
import { AuthProvider } from "./context/AuthContext";
import { useAuth } from "./context/useAuth";
import AppLayout from "./components/AppLayout";
const Login = lazy(() => import("./pages/Login"));
const Register = lazy(() => import("./pages/Register"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const DataImport = lazy(() => import("./pages/DataImport"));
const DataSources = lazy(() => import("./pages/DataSources"));
const Devices = lazy(() => import("./pages/Devices"));
const Applications = lazy(() => import("./pages/Applications"));
const EnergyAnalytics = lazy(() => import("./pages/EnergyAnalytics"));
const CarbonAnalytics = lazy(() => import("./pages/CarbonAnalytics"));
const Insights = lazy(() => import("./pages/Insights"));
const Investigations = lazy(() => import("./pages/Investigations"));
const Recommendations = lazy(() => import("./pages/Recommendations"));
const Assistant = lazy(() => import("./pages/Assistant"));
const Optimization = lazy(() => import("./pages/Optimization"));
const Reports = lazy(() => import("./pages/Reports"));

function ProtectedRoute({ children }) {
  const { user, loading, sessionError, recoverSession } = useAuth();
  if (loading) return <div className="app-loading">Loading...</div>;
  if (sessionError) {
    return (
      <div className="app-loading" role="alert">
        <p>{sessionError}</p>
        <button className="secondary-button" onClick={recoverSession}>Retry session check</button>
      </div>
    );
  }
  return user ? children : <Navigate to="/login" replace />;
}

function RouteLoading() {
  return <div className="app-loading" role="status" aria-live="polite">Loading page...</div>;
}

function PublicRoute({ children }) {
  const { user, loading, sessionError, recoverSession } = useAuth();
  if (loading) return <div className="app-loading">Loading...</div>;
  if (sessionError) {
    return (
      <div className="app-loading" role="alert">
        <p>{sessionError}</p>
        <button className="secondary-button" onClick={recoverSession}>Retry session check</button>
      </div>
    );
  }
  return user ? <Navigate to="/dashboard" replace /> : children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<RouteLoading />}>
          <Routes>
          <Route path="/login" element={<PublicRoute><Login /></PublicRoute>} />
          <Route path="/register" element={<PublicRoute><Register /></PublicRoute>} />
          <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/data-sources" element={<DataSources />} />
            <Route path="/data-import" element={<DataImport />} />
            <Route path="/devices" element={<Devices />} />
            <Route path="/applications" element={<Applications />} />
            <Route path="/energy" element={<EnergyAnalytics />} />
            <Route path="/carbon" element={<CarbonAnalytics />} />
            <Route path="/insights" element={<Insights />} />
            <Route path="/investigations" element={<Investigations />} />
            <Route path="/recommendations" element={<Recommendations />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/optimization" element={<Optimization />} />
            <Route path="/reports" element={<Reports />} />
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
