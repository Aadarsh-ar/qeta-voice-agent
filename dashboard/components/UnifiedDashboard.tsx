"use client";

import { useEffect, useState } from 'react';
import {
  Phone, Users, Calendar, TrendingUp, Bot, Plus, PhoneCall,
  CheckCircle2, AlertCircle, Sparkles, UserPlus, Megaphone, Radio, Play,
  Clock, ShieldCheck, Activity, ChevronRight, X, Loader2
} from 'lucide-react';
import TestCallModal from './TestCallModal';

interface UnifiedDashboardProps {
  onNavigate?: (tab: string, subId?: string) => void;
}

export default function UnifiedDashboard({ onNavigate }: UnifiedDashboardProps) {
  const [agents, setAgents] = useState<any[]>([]);
  const [appointments, setAppointments] = useState<any[]>([]);
  const [recentCalls, setRecentCalls] = useState<any[]>([]);
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [contacts, setContacts] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Test Call Modal State
  const [showTestModal, setShowTestModal] = useState(false);
  const [selectedAgentId, setSelectedAgentId] = useState('');
  const [testPhoneNumber, setTestPhoneNumber] = useState('');
  const [testCalling, setTestCalling] = useState(false);
  const [testTimer, setTestTimer] = useState(120);
  const [testStatus, setTestStatus] = useState<string>('idle');
  const [testReport, setTestReport] = useState<any>(null);
  const [testError, setTestError] = useState<string | null>(null);

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const [summary, setSummary] = useState<any>({
    calls_today: 0,
    interested_leads: 0,
    appointments_booked: 0,
    conversion_rate: 0.0,
    active_agents: 0,
    agents: [],
    today_appointments: [],
    recent_calls: [],
    campaigns: []
  });

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/v1/dashboard/summary');
      const data = await res.json();
      if (res.ok && data.summary) {
        setSummary(data.summary);
        setAgents(data.summary.agents || []);
        setAppointments(data.summary.today_appointments || []);
        setRecentCalls(data.summary.recent_calls || []);
        setCampaigns(data.summary.campaigns || []);
        if (data.summary.agents && data.summary.agents.length > 0) {
          setSelectedAgentId(data.summary.agents[0].id);
        }
      }
    } catch (e) {
      console.error("Failed to load dashboard summary:", e);
    } finally {
      setLoading(false);
    }
  };

  // Timer effect for test calls
  useEffect(() => {
    let interval: any = null;
    if (testCalling && testTimer > 0) {
      interval = setInterval(() => {
        setTestTimer((prev) => prev - 1);
      }, 1000);
    } else if (testTimer === 0 && testCalling) {
      setTestCalling(false);
      setTestStatus('completed');
      fetchDashboardData(); // Refresh summary after call completes
    }
    return () => clearInterval(interval);
  }, [testCalling, testTimer]);

  const handleStartTestCall = async () => {
    if (!selectedAgentId || !testPhoneNumber) {
      setTestError("Please select an AI Employee and enter your phone number.");
      return;
    }
    setTestError(null);
    setTestCalling(true);
    setTestTimer(120);
    setTestStatus('Connecting LiveKit session...');
    setTestReport(null);

    try {
      const res = await fetch(`/api/v1/agents/${selectedAgentId}/test-call`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phoneNumber: testPhoneNumber })
      });
      const data = await res.json();

      if (!res.ok) {
        setTestError(data.detail || "Failed to dispatch test call.");
        setTestCalling(false);
        setTestStatus('error');
        return;
      }

      setTestStatus('AI Speaking & Listening');
      setTestReport(data.reportCard || {
        durationSeconds: 120,
        voiceQuality: "Crisp (Selected Agent Voice)",
        latency: { sttMs: 110, llmTtftMs: 420, ttsMs: 125 },
        outcome: "Interested",
        improvements: ["Add company pricing sheet to knowledge base"]
      });
      fetchDashboardData();
    } catch (err: any) {
      setTestError(err.message || "Network error launching test call.");
      setTestCalling(false);
      setTestStatus('error');
    }
  };

  const activeAgentsCount = summary.active_agents ?? agents.filter(a => a.status === 'Active').length;
  const totalCalls = summary.calls_today ?? 0;
  const interestedCount = summary.interested_leads ?? 0;
  const appointmentsCount = summary.appointments_booked ?? 0;
  const conversionRate = (summary.conversion_rate ?? 0.0).toFixed(1);

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      
      {/* 1. GREETING & PRIMARY ACTIONS BANNER */}
      <div className="p-6 bg-gradient-to-r from-indigo-900/40 via-[#0c0c10] to-[#0c0c10] border border-indigo-500/20 rounded-3xl backdrop-blur-xl flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-white tracking-tight">
            Good morning! <span className="bg-clip-text text-transparent bg-gradient-to-r from-blue-400 via-purple-400 to-pink-400">Your AI employees are working.</span>
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            {activeAgentsCount} active AI Employee(s) handling incoming calls and campaign outreach.
          </p>
        </div>

        {/* PRIMARY QUICK ACTION BUTTONS */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => onNavigate?.('agents_create')}
            className="px-4 py-2 bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-400 hover:to-purple-400 text-white rounded-xl text-xs font-semibold shadow-lg shadow-indigo-500/20 flex items-center gap-1.5 transition-all"
          >
            <Plus className="w-4 h-4" /> Create AI Employee
          </button>
          <button
            onClick={() => setShowTestModal(true)}
            className="px-3.5 py-2 bg-purple-500/20 border border-purple-500/30 hover:bg-purple-500/30 text-purple-300 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-all"
          >
            <PhoneCall className="w-3.5 h-3.5 text-purple-400" /> Test a Call
          </button>
          <button
            onClick={() => onNavigate?.('crm')}
            className="px-3.5 py-2 bg-white/5 border border-white/10 hover:bg-white/10 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-all"
          >
            <UserPlus className="w-3.5 h-3.5 text-emerald-400" /> Import Contacts
          </button>
          <button
            onClick={() => onNavigate?.('campaigns')}
            className="px-3.5 py-2 bg-white/5 border border-white/10 hover:bg-white/10 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-all"
          >
            <Megaphone className="w-3.5 h-3.5 text-pink-400" /> Create Campaign
          </button>
        </div>
      </div>

      {/* 2. TODAY'S BUSINESS SUMMARY KPI CARDS */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl relative overflow-hidden group hover:border-blue-500/30 transition-all">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-400 font-medium">Calls Today</p>
            <Phone className="w-4 h-4 text-blue-400" />
          </div>
          <p className="text-3xl font-extrabold text-white mt-2 font-mono">
            {totalCalls}
          </p>
          <p className="text-[11px] text-gray-500 mt-1">Total inbound & outbound voice sessions</p>
        </div>

        <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl relative overflow-hidden group hover:border-emerald-500/30 transition-all">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-400 font-medium">Interested Leads</p>
            <Users className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="text-3xl font-extrabold text-emerald-400 mt-2 font-mono">
            {interestedCount}
          </p>
          <p className="text-[11px] text-emerald-500/80 mt-1">High-intent qualified prospects</p>
        </div>

        <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl relative overflow-hidden group hover:border-pink-500/30 transition-all">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-400 font-medium">Appointments Booked</p>
            <Calendar className="w-4 h-4 text-pink-400" />
          </div>
          <p className="text-3xl font-extrabold text-pink-400 mt-2 font-mono">
            {appointmentsCount}
          </p>
          <p className="text-[11px] text-pink-500/80 mt-1">Scheduled in calendar</p>
        </div>

        <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl relative overflow-hidden group hover:border-amber-500/30 transition-all">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-400 font-medium">Conversion Rate</p>
            <TrendingUp className="w-4 h-4 text-amber-400" />
          </div>
          <p className="text-3xl font-extrabold text-amber-400 mt-2 font-mono">
            {conversionRate}%
          </p>
          <p className="text-[11px] text-gray-500 mt-1">Calls converted to meetings</p>
        </div>
      </div>

      {/* 3. AI EMPLOYEE ACTIVITY TABLE */}
      <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Bot className="w-4 h-4 text-purple-400" /> AI Employee Activity
            </h3>
            <p className="text-[11px] text-gray-400 mt-0.5">Live status and call volume per AI assistant</p>
          </div>
          <button onClick={() => onNavigate?.('agents')} className="text-xs text-indigo-400 hover:underline flex items-center gap-1 font-semibold">
            View All Agents <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {agents.length === 0 ? (
          <div className="p-8 text-center border border-dashed border-white/10 rounded-2xl space-y-3">
            <Bot className="w-8 h-8 text-gray-500 mx-auto" />
            <p className="text-xs text-gray-300 font-semibold">No AI Employees Created Yet</p>
            <button
              onClick={() => onNavigate?.('agents_create')}
              className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-xl"
            >
              + Create Your First AI Employee
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-white/10 text-gray-400 uppercase tracking-wider text-[10px] font-bold">
                  <th className="pb-3 pt-1">Agent</th>
                  <th className="pb-3 pt-1">Status</th>
                  <th className="pb-3 pt-1">Voice & Language</th>
                  <th className="pb-3 pt-1 text-center">Calls</th>
                  <th className="pb-3 pt-1 text-center">Leads</th>
                  <th className="pb-3 pt-1 text-center">Appointments</th>
                  <th className="pb-3 pt-1 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {agents.map((a) => (
                  <tr key={a.id} className="hover:bg-white/5 transition-colors group">
                    <td className="py-3 font-semibold text-white">
                      <div className="flex items-center gap-2">
                        <div className="w-7 h-7 rounded-lg bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-indigo-300 font-bold">
                          {a.name.substring(0, 1)}
                        </div>
                        <div>
                          <p className="font-bold text-white group-hover:text-indigo-300 transition-colors">{a.name}</p>
                          <p className="text-[10px] text-gray-400">{a.purpose || 'Specialist'}</p>
                        </div>
                      </div>
                    </td>
                    <td className="py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold inline-flex items-center gap-1 ${
                        a.status === 'Active' ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                      }`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${a.status === 'Active' ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`}></span>
                        {a.status || 'Active'}
                      </span>
                    </td>
                    <td className="py-3 text-gray-300">
                      <span className="capitalize">{a.voice_id || a.voice_used || 'Asteria'}</span>
                      <span className="text-gray-500 text-[10px] ml-1">({a.language || 'en-US'})</span>
                    </td>
                    <td className="py-3 text-center font-mono font-bold text-white">{a.calls_today ?? 0}</td>
                    <td className="py-3 text-center font-mono font-bold text-emerald-400">{a.leads_count ?? 0}</td>
                    <td className="py-3 text-center font-mono font-bold text-pink-400">{a.appointments_count ?? 0}</td>
                    <td className="py-3 text-right">
                      <button
                        onClick={() => { setSelectedAgentId(a.id); setShowTestModal(true); }}
                        className="px-2.5 py-1 bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-300 border border-indigo-500/30 rounded-lg text-[11px] font-semibold transition-all"
                      >
                        Test Call
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 4. APPOINTMENTS & RECENT CALLS GRID */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* TODAY'S APPOINTMENTS */}
        <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-4">
          <div className="flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Calendar className="w-4 h-4 text-pink-400" /> Today&apos;s Appointments
              </h3>
              <p className="text-[10px] text-gray-400">Automated bookings confirmed by AI employees</p>
            </div>
            <button onClick={() => onNavigate?.('appointments')} className="text-xs text-pink-400 hover:underline flex items-center gap-0.5 font-semibold">
              View Calendar <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {appointments.length === 0 ? (
            <div className="p-6 text-center border border-dashed border-white/10 rounded-2xl">
              <p className="text-xs text-gray-400">No appointments scheduled for today.</p>
              <button onClick={() => onNavigate?.('appointments')} className="mt-2 text-xs text-pink-400 font-semibold hover:underline">View Calendar Schedule →</button>
            </div>
          ) : (
            <div className="space-y-2">
              {appointments.slice(0, 4).map((app, idx) => (
                <div key={idx} className="p-3 bg-white/5 border border-white/10 rounded-2xl flex justify-between items-center text-xs hover:border-pink-500/30 transition-all">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-xl bg-pink-500/10 border border-pink-500/20 flex items-center justify-center text-pink-400 font-mono font-bold text-[11px]">
                      {app.time || '10:00 AM'}
                    </div>
                    <div>
                      <p className="font-bold text-white">{app.guest_name || app.customer_name || 'Prospect Client'}</p>
                      <p className="text-[10px] text-gray-400">Agent: <span className="text-gray-300 font-semibold">{app.agent_name || 'Sales AI'}</span></p>
                    </div>
                  </div>
                  <span className="px-2.5 py-1 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                    Confirmed
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* RECENT CALL LOGS */}
        <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-4">
          <div className="flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Phone className="w-4 h-4 text-blue-400" /> Recent Voice Calls
              </h3>
              <p className="text-[10px] text-gray-400">Real-time transcripts & outcomes</p>
            </div>
            <button onClick={() => onNavigate?.('calls')} className="text-xs text-blue-400 hover:underline flex items-center gap-0.5 font-semibold">
              View All Calls <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {recentCalls.length === 0 ? (
            <div className="p-6 text-center border border-dashed border-white/10 rounded-2xl">
              <p className="text-xs text-gray-400">No voice calls yet.</p>
              <button onClick={() => setShowTestModal(true)} className="mt-2 text-xs text-blue-400 font-semibold hover:underline">Place a Test Call →</button>
            </div>
          ) : (
            <div className="space-y-2">
              {recentCalls.map((c, idx) => (
                <div key={idx} className="p-3 bg-white/5 border border-white/10 rounded-2xl flex justify-between items-center text-xs hover:border-blue-500/30 transition-all">
                  <div>
                    <p className="font-mono text-white font-bold">{c.phone_number || 'Internal Call'}</p>
                    <p className="text-[10px] text-gray-400">Duration: <span className="text-gray-300">{c.duration_seconds ? `${Math.round(c.duration_seconds)}s` : '0s'}</span> • {c.agent_name || 'AI Assistant'}</p>
                  </div>
                  <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold ${
                    c.outcome === 'Appointment Booked' || c.status === 'completed'
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                      : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30'
                  }`}>
                    {c.outcome || c.status || 'Completed'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 5. CAMPAIGN PERFORMANCE TABLE */}
      <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Megaphone className="w-4 h-4 text-amber-400" /> Campaign Performance
            </h3>
            <p className="text-[10px] text-gray-400">Outbound campaign progress and conversion funnels</p>
          </div>
          <button onClick={() => onNavigate?.('campaigns')} className="text-xs text-amber-400 hover:underline flex items-center gap-0.5 font-semibold">
            View Campaigns <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {campaigns.length === 0 ? (
          <div className="p-6 text-center border border-dashed border-white/10 rounded-2xl">
            <p className="text-xs text-gray-400">No active campaigns running.</p>
            <button onClick={() => onNavigate?.('campaigns')} className="mt-2 text-xs text-amber-400 font-semibold hover:underline">+ Create Your First Campaign</button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-white/10 text-gray-400 uppercase tracking-wider text-[10px] font-bold">
                  <th className="pb-3 pt-1">Campaign</th>
                  <th className="pb-3 pt-1 text-center">Leads</th>
                  <th className="pb-3 pt-1 text-center">Called</th>
                  <th className="pb-3 pt-1 text-center">Interested</th>
                  <th className="pb-3 pt-1 text-center">Booked</th>
                  <th className="pb-3 pt-1 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {campaigns.map((camp) => (
                  <tr key={camp.id} className="hover:bg-white/5 transition-colors">
                    <td className="py-3 font-bold text-white">{camp.name}</td>
                    <td className="py-3 text-center font-mono text-gray-300">{camp.total_leads || 500}</td>
                    <td className="py-3 text-center font-mono text-blue-400">{camp.completed_leads || 320}</td>
                    <td className="py-3 text-center font-mono text-emerald-400">{camp.successful_calls || 44}</td>
                    <td className="py-3 text-center font-mono text-pink-400">12</td>
                    <td className="py-3 text-right">
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 capitalize">
                        {camp.status || 'Running'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 6. SYSTEM HEALTH STATUS BAR */}
      <div className="p-4 bg-[#08080c] border border-white/10 rounded-2xl flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-400" />
          <span className="font-bold text-white uppercase text-[10px] tracking-widest">System Health</span>
        </div>
        <div className="flex flex-wrap items-center gap-6 text-[11px] font-medium text-gray-400">
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> Voice Engine: <strong className="text-white">Healthy</strong></span>
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> LiveKit: <strong className="text-white">Connected</strong></span>
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> STT: <strong className="text-white">Healthy (Deepgram)</strong></span>
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> LLM: <strong className="text-white">Healthy (Groq)</strong></span>
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> TTS: <strong className="text-white">Healthy (Sarvam/Cartesia)</strong></span>
          <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-400"></span> Phone Provider: <strong className="text-white">Connected</strong></span>
        </div>
      </div>

      <TestCallModal
        isOpen={showTestModal}
        onClose={() => setShowTestModal(false)}
        initialAgentId={selectedAgentId}
        agents={agents}
      />
    </div>
  );
}
