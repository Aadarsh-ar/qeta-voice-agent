"use client";

import React, { createContext, useContext, useState, useEffect } from 'react';

interface ClerkUser {
  id: string;
  email: string;
  fullName?: string;
}

interface ClerkContextType {
  userId: string | null;
  orgId: string | null;
  token: string | null;
  user: ClerkUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  signIn: (email: string, password: string) => Promise<boolean>;
  signUp: (email: string, password: string) => Promise<boolean>;
  signOut: () => Promise<void>;
  getToken: () => Promise<string | null>;
}

const ClerkContext = createContext<ClerkContextType | undefined>(undefined);

export function ClerkProvider({ children }: { children: React.ReactNode }) {
  const [userId, setUserId] = useState<string | null>(null);
  const [orgId, setOrgId] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<ClerkUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const savedUserId = localStorage.getItem('clerk_user_id');
    const savedEmail = localStorage.getItem('clerk_email');
    const savedToken = localStorage.getItem('clerk_token');
    const savedOrgId = localStorage.getItem('clerk_org_id');

    if (savedUserId && savedEmail) {
      setUserId(savedUserId);
      setUser({ id: savedUserId, email: savedEmail });
      setToken(savedToken || `clerk_jwt_${savedUserId}`);
      setOrgId(savedOrgId || 'org_default_clerk');
    }
    setIsLoading(false);
  }, []);

  const getToken = async () => {
    return token;
  };

  const syncUserSession = async (email: string) => {
    let mockClerkId = localStorage.getItem('clerk_user_id');
    if (!mockClerkId) {
      mockClerkId = `user_${Math.random().toString(36).substring(2, 10)}`;
    }
    const mockToken = `clerk_jwt_${mockClerkId}_${Date.now()}`;
    let fetchedOrgId = 'org_default_clerk';

    try {
      const res = await fetch('/api/auth/clerk-sync', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${mockToken}`
        },
        body: JSON.stringify({
          clerkUserId: mockClerkId,
          email: email
        })
      });
      if (res.ok) {
        const data = await res.json();
        if (data.orgId) fetchedOrgId = data.orgId;
      }
    } catch (e) {
      console.warn('Backend sync warning, proceeding with local session:', e);
    }

    localStorage.setItem('clerk_user_id', mockClerkId);
    localStorage.setItem('clerk_email', email);
    localStorage.setItem('clerk_token', mockToken);
    localStorage.setItem('clerk_org_id', fetchedOrgId);

    setUserId(mockClerkId);
    setUser({ id: mockClerkId, email });
    setToken(mockToken);
    setOrgId(fetchedOrgId);
    return true;
  };

  const signIn = async (email: string, password: string): Promise<boolean> => {
    setIsLoading(true);
    try {
      return await syncUserSession(email);
    } finally {
      setIsLoading(false);
    }
  };

  const signUp = async (email: string, password: string): Promise<boolean> => {
    setIsLoading(true);
    try {
      return await syncUserSession(email);
    } finally {
      setIsLoading(false);
    }
  };

  const signOut = async () => {
    localStorage.removeItem('clerk_user_id');
    localStorage.removeItem('clerk_email');
    localStorage.removeItem('clerk_token');
    localStorage.removeItem('clerk_org_id');
    setUserId(null);
    setUser(null);
    setToken(null);
    setOrgId(null);
  };

  return (
    <ClerkContext.Provider value={{
      userId,
      orgId,
      token,
      user,
      isAuthenticated: !!userId,
      isLoading,
      signIn,
      signUp,
      signOut,
      getToken
    }}>
      {children}
    </ClerkContext.Provider>
  );
}

export function useClerkAuth() {
  const context = useContext(ClerkContext);
  if (!context) {
    throw new Error('useClerkAuth must be used within a ClerkProvider');
  }
  return context;
}
