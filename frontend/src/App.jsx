import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AppLayout from "./components/AppLayout";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import DataImport from "./pages/DataImport";
import DataSources from "./pages/DataSources";
import Devices from "./pages/Devices";
import Applications from "./pages/Applications";
import EnergyAnalytics from "./pages/EnergyAnalytics";
import CarbonAnalytics from "./pages/CarbonAnalytics";
import Investigations from "./pages/Investigations";
import Recommendations from "./pages/Recommendations";
import Assistant from "./pages/Assistant";
import Optimization from "./pages/Optimization";
import Reports from "./pages/Reports";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="app-loading">Loading...</div>;
  return user ? children : <Navigate to="/login" replace />;
}

function PublicRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="app-loading">Loading...</div>;
  return user ? <Navigate to="/dashboard" replace /> : children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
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
            <Route path="/investigations" element={<Investigations />} />
            <Route path="/recommendations" element={<Recommendations />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/optimization" element={<Optimization />} />
            <Route path="/reports" element={<Reports />} />
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
