import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import type { DietType, UserProfile } from '../types';

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    city: string;
    delivery_address: string;
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) => Promise<void>;
  startEvalSession: (payload: { diet: DietType; allergens: string[]; city: string; budget?: number | null }) => Promise<void>;
  updateProfile: (payload: Partial<UserProfile>) => Promise<UserProfile>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('twiggy_token'));
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadUser = useCallback(async () => {
    const saved = localStorage.getItem('twiggy_token');
    if (!saved) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await api.getProfile();
      setUser(profile);
      setToken(saved);
    } catch {
      localStorage.removeItem('twiggy_token');
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUser();
  }, [loadUser]);

  useEffect(() => {
    const handleUnauthorized = () => {
      localStorage.removeItem('twiggy_token');
      setToken(null);
      setUser(null);
    };
    window.addEventListener('twiggy:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('twiggy:unauthorized', handleUnauthorized);
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem('twiggy_token', res.access_token);
    setToken(res.access_token);
    setUser(res.user);
  };

  const register = async (payload: Parameters<AuthContextValue['register']>[0]) => {
    const res = await api.register(payload);
    localStorage.setItem('twiggy_token', res.access_token);
    setToken(res.access_token);
    setUser(res.user);
  };

  const startEvalSession = async (payload: Parameters<AuthContextValue['startEvalSession']>[0]) => {
    const res = await api.createEvalToken(payload);
    localStorage.setItem('twiggy_token', res.token);
    try {
      const profile = await api.getProfile();
      setToken(res.token);
      setUser(profile);
    } catch (err) {
      localStorage.removeItem('twiggy_token');
      setToken(null);
      setUser(null);
      throw err;
    }
  };

  const updateProfile = async (payload: Partial<UserProfile>) => {
    const updated = await api.updateProfile(payload);
    setUser(updated);
    return updated;
  };

  const logout = () => {
    if (localStorage.getItem('twiggy_token')) {
      void api.logout().catch(() => undefined);
    }
    localStorage.removeItem('twiggy_token');
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, startEvalSession, updateProfile, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

