import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { clearToken, getToken, login as apiLogin, register as apiRegister, setToken } from "../api/client";

type AuthState = {
  token: string | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTok] = useState<string | null>(() => getToken());

  const login = useCallback(async (email: string, password: string) => {
    const r = await apiLogin(email, password);
    setToken(r.access_token);
    setTok(r.access_token);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    await apiRegister(email, password);
    const r = await apiLogin(email, password);
    setToken(r.access_token);
    setTok(r.access_token);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setTok(null);
  }, []);

  const value = useMemo(
    () => ({
      token,
      isAuthenticated: Boolean(token),
      login,
      register,
      logout,
    }),
    [token, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
