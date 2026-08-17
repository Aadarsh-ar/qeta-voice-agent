"use client";

import { useEffect, useState } from 'react';
import { useAuth, useUser, SignIn, SignUp, UserButton } from '@clerk/nextjs';
import { Shield } from 'lucide-react';

interface AuthContainerProps {
  children: React.ReactNode;
}

export default function AuthContainer({ children }: AuthContainerProps) {
  const { isLoaded, isSignedIn, userId, getToken } = useAuth();
  const { user } = useUser();
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [synced, setSynced] = useState(false);
  const [activeUserId, setActiveUserId] = useState<string | null>(null);

  useEffect(() => {
    if (userId !== activeUserId) {
      setSynced(false);
      setActiveUserId(userId || null);
    }
  }, [userId, activeUserId]);

  useEffect(() => {
    async function syncBackendOrg() {
      if (isSignedIn && userId && !synced) {
        try {
          const token = await getToken();
          const email = user?.primaryEmailAddress?.emailAddress || '';
          const res = await fetch('/api/auth/clerk-sync', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Authorization': token ? `Bearer ${token}` : ''
            },
            body: JSON.stringify({
              clerkUserId: userId,
              email: email
            })
          });
          if (res.ok) {
            setSynced(true);
          } else {
            console.error('Clerk sync failed on backend.');
          }
        } catch (e) {
          console.error('Error syncing Clerk session with backend:', e);
        }
      }
    }
    syncBackendOrg();
  }, [isSignedIn, userId, user, getToken, synced]);

  if (!isLoaded) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#050505] text-white">
        <div className="flex flex-col items-center gap-4">
          <div className="w-8 h-8 border-4 border-t-purple-500 border-white/10 rounded-full animate-spin"></div>
          <p className="text-xs text-gray-400">Initializing Clerk Live Authentication...</p>
        </div>
      </div>
    );
  }

  if (isSignedIn && !synced) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#050505] text-white">
        <div className="flex flex-col items-center gap-4">
          <div className="w-8 h-8 border-4 border-t-purple-500 border-white/10 rounded-full animate-spin"></div>
          <p className="text-xs text-gray-400">Synchronizing Clerk session and workspace...</p>
        </div>
      </div>
    );
  }

  // Authenticated State: Render App Shell
  if (isSignedIn && synced) {
    return (
      <div className="w-full min-h-screen flex relative bg-[#050508] text-white">
        {children}
      </div>
    );
  }

  // Unauthenticated State: Render Official Clerk SignIn / SignUp components
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#050505] text-white px-4 py-12">
      <div className="flex flex-col items-center gap-6 z-10">
        <div className="flex items-center gap-2 px-4 py-1.5 rounded-full bg-purple-500/10 border border-purple-500/30 text-purple-400 text-xs font-semibold">
          <Shield className="w-4 h-4 animate-pulse" />
          <span>Secured via Live Clerk Identity</span>
        </div>

        {mode === 'signin' ? (
          <SignIn 
            routing="hash" 
            appearance={{
              elements: {
                card: 'bg-[#111115]/90 border border-white/10 shadow-2xl backdrop-blur-xl',
                headerTitle: 'text-white font-bold',
                headerSubtitle: 'text-gray-400 text-xs',
                socialButtonsBlockButton: 'bg-white/5 border-white/10 text-white hover:bg-white/10',
                formFieldLabel: 'text-gray-300 text-xs',
                formFieldInput: 'bg-black/50 border-white/10 text-white text-sm focus:border-purple-500',
                formButtonPrimary: 'bg-gradient-to-r from-blue-500 via-purple-500 to-pink-500 hover:brightness-110 text-white font-semibold',
                footerActionLink: 'text-purple-400 hover:text-purple-300 font-semibold'
              }
            }}
          />
        ) : (
          <SignUp 
            routing="hash"
            appearance={{
              elements: {
                card: 'bg-[#111115]/90 border border-white/10 shadow-2xl backdrop-blur-xl',
                headerTitle: 'text-white font-bold',
                headerSubtitle: 'text-gray-400 text-xs',
                socialButtonsBlockButton: 'bg-white/5 border-white/10 text-white hover:bg-white/10',
                formFieldLabel: 'text-gray-300 text-xs',
                formFieldInput: 'bg-black/50 border-white/10 text-white text-sm focus:border-purple-500',
                formButtonPrimary: 'bg-gradient-to-r from-blue-500 via-purple-500 to-pink-500 hover:brightness-110 text-white font-semibold',
                footerActionLink: 'text-purple-400 hover:text-purple-300 font-semibold'
              }
            }}
          />
        )}

        <button 
          onClick={() => setMode(mode === 'signin' ? 'signup' : 'signin')}
          className="text-xs text-purple-400 hover:text-purple-300 transition-colors font-medium cursor-pointer"
        >
          {mode === 'signin' ? "Don't have an account? Sign Up" : "Already have an account? Sign In"}
        </button>
      </div>
    </div>
  );
}
