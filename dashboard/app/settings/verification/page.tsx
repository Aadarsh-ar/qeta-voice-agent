"use client";

import { useState } from 'react';
import GlobalHeader from '@/components/GlobalHeader';
import OrgKYCVerification from '@/components/OrgKYCVerification';
import AuthContainer from '@/components/AuthContainer';
import Link from 'next/link';
import { Shield, ChevronLeft } from 'lucide-react';

export default function VerificationSettingsPage() {
  const [sidebarOpen, setSidebarOpen] = useState(true);

  return (
    <main className="min-h-screen bg-[#050508] text-white flex relative overflow-x-hidden selection:bg-indigo-500/30">
      <AuthContainer>
        {/* Ambient Lights */}
        <div className="fixed top-0 left-0 w-full h-full overflow-hidden pointer-events-none z-0">
          <div className="absolute top-[-10vh] left-[10vw] w-[40vh] h-[40vh] bg-indigo-600/15 rounded-full blur-[128px]"></div>
          <div className="absolute bottom-[-10vh] right-[10vw] w-[50vh] h-[50vh] bg-purple-600/10 rounded-full blur-[128px]"></div>
        </div>

        {/* Main Work Area */}
        <div className="flex-1 flex flex-col min-w-0 min-h-screen z-10">
          {/* Header Bar */}
          <div className="border-b border-white/5 bg-black/20 backdrop-blur-xl flex items-center justify-between px-6 py-4">
            <Link 
              href="/"
              className="flex items-center gap-2 text-xs font-semibold text-gray-400 hover:text-white transition-all"
            >
              <ChevronLeft className="w-4 h-4" /> Back to Dashboard
            </Link>
            <div className="flex items-center gap-2">
              <Shield className="w-4 h-4 text-indigo-400" />
              <span className="text-xs font-bold text-gray-300">Qeta Verification Portal</span>
            </div>
          </div>

          {/* Central Workspace Container */}
          <div className="p-6 max-w-3xl mx-auto w-full flex-1 flex flex-col justify-center">
            <div className="p-6 bg-[#0c0c10]/80 border border-white/10 rounded-3xl shadow-2xl backdrop-blur-2xl">
              <OrgKYCVerification />
            </div>
          </div>
        </div>
      </AuthContainer>
    </main>
  );
}
