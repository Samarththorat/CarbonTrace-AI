import { useCallback, useEffect, useMemo, useState } from "react";
import api from "../services/api";
import { AuthContext } from "./auth-context";

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(() => Boolean(localStorage.getItem("carbontrace_token")));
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
    if (!localStorage.getItem("carbontrace_token")) return undefined;
    let active = true;
    api.get("/auth/me")
      .then(({ data }) => {
        if (active) setUser(data);
      })
      .catch((error) => {
        if (!active) return;
        if (error.response?.status === 401) {
          localStorage.removeItem("carbontrace_token");
          setUser(null);
        } else {
          setSessionError("Unable to verify your session. Check your connection and try again.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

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
