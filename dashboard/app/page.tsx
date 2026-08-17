"use client";

import { useState, useEffect } from 'react';
import GlobalHeader from '@/components/GlobalHeader';
import UnifiedDashboard from '@/components/UnifiedDashboard';
import AgentManager from '@/components/AgentManager';
import AgentDetailWorkspace from '@/components/AgentDetailWorkspace';
import CRMManager from '@/components/CRMManager';
import CallHistory from '@/components/CallHistory';
import AppointmentList from '@/components/AppointmentList';
import BulkDialer from '@/components/BulkDialer';
import KnowledgeEngine from '@/components/KnowledgeEngine';
import Analytics from '@/components/Analytics';
import SettingsView from '@/components/SettingsView';
import OnboardingWizard from '@/components/OnboardingWizard';
import AuthContainer from '@/components/AuthContainer';

import FollowUpsManager from '@/components/FollowUpsManager';
import BillingDashboard from '@/components/BillingDashboard';


import {
  LayoutDashboard, Bot, Contact, PhoneCall, Calendar, Megaphone,
  Brain, BarChart3, Settings, Menu, X, ChevronRight, Sparkles, Clock, Wallet
} from 'lucide-react';

export default function Home() {
  const [activeTab, setActiveTab] = useState<
    'dashboard' | 'agents' | 'crm' | 'calls' | 'appointments' | 'campaigns' | 'knowledge' | 'analytics' | 'settings' | 'wizard' | 'followups' | 'billing'
  >('dashboard');

  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [autoOpenCreateAgent, setAutoOpenCreateAgent] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [agentCount, setAgentCount] = useState<number | null>(null);

  useEffect(() => {
    // Check initial agent count for dynamic onboarding visibility
    fetch('/api/agents')
      .then(r => r.json())
      .then(data => {
        if (data.agents && Array.isArray(data.agents)) {
          setAgentCount(data.agents.length);
          if (data.agents.length === 0) {
            // Show Onboarding for brand-new organization
            setActiveTab('wizard');
          }
        }
      })
      .catch(e => console.error(e));
  }, []);

  const handleNavigate = (tab: string, subId?: string) => {
    if (tab === 'agents_create') {
      setSelectedAgentId(null);
      setAutoOpenCreateAgent(true);
      setActiveTab('agents');
    } else if (tab === 'agents' && subId) {
      setSelectedAgentId(subId);
      setActiveTab('agents');
    } else {
      setSelectedAgentId(null);
      setActiveTab(tab as any);
    }
  };

  return (
    <main className="min-h-screen bg-[#050508] text-white flex relative overflow-x-hidden selection:bg-indigo-500/30">
      <AuthContainer>

        {/* Ambient Lights */}
        <div className="fixed top-0 left-0 w-full h-full overflow-hidden pointer-events-none z-0">
          <div className="absolute top-[-10vh] left-[10vw] w-[40vh] h-[40vh] bg-indigo-600/15 rounded-full blur-[128px]"></div>
          <div className="absolute bottom-[-10vh] right-[10vw] w-[50vh] h-[50vh] bg-purple-600/10 rounded-full blur-[128px]"></div>
        </div>

        {/* B2B SAAS COLLAPSIBLE SIDEBAR */}
        <aside
          className={`fixed lg:sticky top-0 h-screen w-64 bg-[#08080c] border-r border-white/10 z-40 flex flex-col shrink-0 transition-all duration-300 ${
            sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
          }`}
        >
          {/* BRAND LOGO HEADER */}
          <div className="h-16 border-b border-white/10 px-6 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-indigo-500 to-purple-500 flex items-center justify-center font-black text-white text-sm shadow-lg shadow-indigo-500/20">
                Q
              </div>
              <span className="font-extrabold text-lg tracking-tight text-white">Qeta<span className="text-indigo-400">.in</span></span>
            </div>
            <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* SIDEBAR NAVIGATION GROUPS */}
          <div className="flex-1 py-6 px-4 space-y-7 overflow-y-auto">
            
            {/* WORKSPACE CLUSTER */}
            <div>
              <p className="px-3 text-[10px] font-bold text-gray-500 uppercase tracking-widest mb-2.5">Workspace</p>
              <div className="space-y-1">
                <button
                  onClick={() => handleNavigate('dashboard')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'dashboard' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <LayoutDashboard className="w-4 h-4 text-purple-400" /> Dashboard
                </button>
                <button
                  onClick={() => handleNavigate('agents')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'agents' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Bot className="w-4 h-4 text-indigo-400" /> AI Employees (Agents)
                </button>
                <button
                  onClick={() => handleNavigate('knowledge')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'knowledge' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Brain className="w-4 h-4 text-teal-400" /> Knowledge Base
                </button>
              </div>
            </div>

            {/* COMMUNICATIONS & CRM */}
            <div>
              <p className="px-3 text-[10px] font-bold text-gray-500 uppercase tracking-widest mb-2.5">Outreach & CRM</p>
              <div className="space-y-1">
                <button
                  onClick={() => handleNavigate('campaigns')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'campaigns' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Megaphone className="w-4 h-4 text-amber-400" /> Campaigns
                </button>
                <button
                  onClick={() => handleNavigate('crm')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'crm' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Contact className="w-4 h-4 text-emerald-400" /> Contacts (CRM)
                </button>
                <button
                  onClick={() => handleNavigate('followups')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'followups' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Clock className="w-4 h-4 text-violet-400" /> Follow-ups
                </button>
                <button
                  onClick={() => handleNavigate('appointments')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'appointments' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Calendar className="w-4 h-4 text-pink-400" /> Appointments
                </button>
                <button
                  onClick={() => handleNavigate('calls')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'calls' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <PhoneCall className="w-4 h-4 text-blue-400" /> Call History
                </button>
              </div>
            </div>

            {/* MANAGEMENT & SETTINGS */}
            <div>
              <p className="px-3 text-[10px] font-bold text-gray-500 uppercase tracking-widest mb-2.5">Management</p>
              <div className="space-y-1">
                <button
                  onClick={() => handleNavigate('analytics')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'analytics' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <BarChart3 className="w-4 h-4 text-purple-400" /> Analytics
                </button>
                <button
                  onClick={() => handleNavigate('billing')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'billing' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Wallet className="w-4 h-4 text-indigo-400" /> Billing & Credits
                </button>
                <button
                  onClick={() => handleNavigate('settings')}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                    activeTab === 'settings' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <Settings className="w-4 h-4 text-gray-400" /> Settings & DIDs
                </button>
              </div>
            </div>
          </div>
        </aside>


        {/* MAIN BODY AREA */}
        <div className="flex-1 flex flex-col min-w-0 min-h-screen">
          
          {/* HEADER BAR WITH GLOBAL SEARCH & NOTIFICATIONS */}
          <GlobalHeader onNavigate={handleNavigate} />

          {/* MAIN PAGE CONTENT */}
          <div className="p-4 sm:p-6 flex-1 z-10 overflow-y-auto">
            
            {activeTab === 'dashboard' && (
              <UnifiedDashboard onNavigate={handleNavigate} />
            )}

            {activeTab === 'agents' && (
              selectedAgentId ? (
                <AgentDetailWorkspace agentId={selectedAgentId} onBack={() => setSelectedAgentId(null)} />
              ) : (
                <AgentManager 
                  onSelectAgent={(id) => setSelectedAgentId(id)} 
                  autoOpenCreate={autoOpenCreateAgent}
                  onOpenedCreate={() => setAutoOpenCreateAgent(false)}
                />
              )
            )}

            {activeTab === 'crm' && (
              <CRMManager />
            )}

            {activeTab === 'calls' && (
              <CallHistory />
            )}

            {activeTab === 'appointments' && (
              <AppointmentList />
            )}

            {activeTab === 'campaigns' && (
              <BulkDialer />
            )}

            {activeTab === 'knowledge' && (
              <KnowledgeEngine agentId="default_agent" agentName="Global AI Knowledge Hub" />
            )}

            {activeTab === 'analytics' && (
              <Analytics />
            )}

            {activeTab === 'settings' && (
              <SettingsView />
            )}

            {activeTab === 'followups' && (
              <FollowUpsManager />
            )}

            {activeTab === 'billing' && (
              <div className="p-6 max-w-3xl mx-auto w-full">
                <BillingDashboard />
              </div>
            )}

            {activeTab === 'wizard' && (
              <OnboardingWizard />
            )}
          </div>
        </div>
      </AuthContainer>
    </main>
  );
}
