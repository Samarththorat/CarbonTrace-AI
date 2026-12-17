import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import api from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState("");

  const recoverSession = useCallback(async () => {
    const token = localStorage.getItem("carbontrace_token");
    if (!token) {
      setSessionError("");
      setUser(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    setSessionError("");
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch (error) {
      if (error.response?.status === 401) {
        localStorage.removeItem("carbontrace_token");
        setUser(null);
      } else {
        setSessionError("Unable to verify your session. Check your connection and try again.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    recoverSession();
  }, [recoverSession]);

  const login = async (credentials) => {
    const { data } = await api.post("/auth/login", credentials);
    localStorage.setItem("carbontrace_token", data.access_token);
    setUser(data.user);
    setSessionError("");
  };

  const register = async (details) => {
    const { data } = await api.post("/auth/register", details);
    localStorage.setItem("carbontrace_token", data.access_token);
    setUser(data.user);
    setSessionError("");
  };

  const logout = () => {
    localStorage.removeItem("carbontrace_token");
    setUser(null);
    setSessionError("");
  };

  const value = useMemo(
    () => ({ user, loading, sessionError, recoverSession, login, register, logout }),
    [user, loading, sessionError, recoverSession],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
