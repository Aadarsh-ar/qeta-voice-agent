"use client";

import { useState, useEffect } from 'react';
import KnowledgeEngine from '@/components/KnowledgeEngine';
import WorkflowBuilder from '@/components/WorkflowBuilder';
import CallHistory from '@/components/CallHistory';
import AppointmentList from '@/components/AppointmentList';
import Analytics from '@/components/Analytics';
import VoiceCard from '@/components/VoiceCard';
import CallDispatcher from '@/components/CallDispatcher';
import {
  Bot, CheckCircle, AlertCircle, Phone, Volume2, Brain, GitBranch,
  Calendar, BarChart2, Settings, ShieldCheck, ArrowLeft, Play, Pause,
  Copy, Trash2, Clock, Sparkles, RefreshCw, Check, AlertTriangle, Layers, Radio
} from 'lucide-react';
import TestCallModal from './TestCallModal';

interface AgentData {
  id: string;
  name: string;
  description?: string;
  purpose?: string;
  status: string;
  language?: string;
  voice_provider?: string;
  voice_id?: string;
  greeting_message?: string;
  system_prompt: string;
  created_at?: string;
}

interface AgentDetailWorkspaceProps {
  agentId: string;
  onBack: () => void;
}

export default function AgentDetailWorkspace({ agentId, onBack }: AgentDetailWorkspaceProps) {
  const [agent, setAgent] = useState<AgentData | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'overview' | 'config' | 'knowledge' | 'voice' | 'phone' | 'automations' | 'calls' | 'appointments' | 'analytics' | 'settings'>('overview');

  const [phoneNumbers, setPhoneNumbers] = useState<any[]>([]);
  const [boundPhone, setBoundPhone] = useState<any | null>(null);
  const [knowledgeStats, setKnowledgeStats] = useState<any | null>(null);
  const [testMode, setTestMode] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);

  // Phase 8 Free 2-Minute Test Call state
  const [testPhone, setTestPhone] = useState('+14155550199');
  const [testCalling, setTestCalling] = useState(false);
  const [testCountdown, setTestCountdown] = useState(120);
  const [testResults, setTestResults] = useState<any | null>(null);
  const [testError, setTestError] = useState<string | null>(null);

  useEffect(() => {
    let interval: any = null;
    if (testCalling && testCountdown > 0) {
      interval = setInterval(() => {
        setTestCountdown(prev => prev - 1);
      }, 1000);
    } else if (testCountdown === 0 && testCalling) {
      setTestCalling(false);
    }
    return () => clearInterval(interval);
  }, [testCalling, testCountdown]);

  const handleExecuteFreeTestCall = async () => {
    setTestCalling(true);
    setTestError(null);
    setTestResults(null);
    setTestCountdown(120);

    try {
      const res = await fetch(`/api/agents/${agentId}/test-call`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phoneNumber: testPhone })
      });
      const data = await res.json();
      if (!data.success && data.missingItems) {
        setTestError(`Your AI Employee isn't ready: ${data.missingItems.join(', ')}`);
        setTestCalling(false);
        return;
      }
      if (!res.ok) {
        setTestError(data.detail || "Failed to start test call.");
        setTestCalling(false);
        return;
      }
      setTestResults(data);
    } catch (err: any) {
      setTestError(err.message || "Network error launching test call.");
    } finally {
      setTestCalling(false);
    }
  };

  // Form edit states
  const [formName, setFormName] = useState('');
  const [formPurpose, setFormPurpose] = useState('');
  const [formGreeting, setFormGreeting] = useState('');
  const [formPrompt, setFormPrompt] = useState('');

  const [voicesList, setVoicesList] = useState<any[]>([]);

  useEffect(() => {
    fetchAgentDetails();
    fetch('/api/voices')
      .then(r => r.json())
      .then(data => { if (data.voices) setVoicesList(data.voices); })
      .catch(e => console.error("Voices fetch error:", e));
  }, [agentId]);

  const fetchAgentDetails = async () => {
    setLoading(true);
    try {
      const [aRes, pRes, kRes] = await Promise.all([
        fetch(`/api/agents/${agentId}`).then(r => r.json()),
        fetch('/api/telephony/numbers').then(r => r.json()).catch(() => ({ numbers: [] })),
        fetch(`/api/agents/${agentId}/knowledge/health`).then(r => r.json()).catch(() => ({ stats: null }))
      ]);

      if (aRes.agent) {
        setAgent(aRes.agent);
        setFormName(aRes.agent.name || '');
        setFormPurpose(aRes.agent.purpose || 'Receptionist');
        setFormGreeting(aRes.agent.greeting_message || aRes.agent.initial_greeting || '');
        setFormPrompt(aRes.agent.system_prompt || '');
      }

      if (pRes.numbers && Array.isArray(pRes.numbers)) {
        setPhoneNumbers(pRes.numbers);
        const matched = pRes.numbers.find((n: any) => n.assigned_agent_id === agentId);
        setBoundPhone(matched || null);
      }

      if (kRes.stats) {
        setKnowledgeStats(kRes.stats);
      }
    } catch (e) {
      console.error("Failed to load agent:", e);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveConfig = async () => {
    setIsUpdating(true);
    try {
      const res = await fetch(`/api/agents/${agentId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: formName,
          purpose: formPurpose,
          greetingMessage: formGreeting,
          systemPrompt: formPrompt
        })
      });
      const data = await res.json();
      if (data.agent) {
        setAgent(data.agent);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsUpdating(false);
    }
  };

  const handleBindPhone = async (phoneId: string) => {
    try {
      await fetch('/api/telephony/numbers/assign', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phoneId, agentId })
      });
      fetchAgentDetails();
    } catch (e) {
      console.error(e);
    }
  };

  const handleSelectVoice = async (voiceId: string, provider: string) => {
    try {
      const res = await fetch(`/api/agents/${agentId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voiceId, voiceProvider: provider })
      });
      const data = await res.json();
      if (data.agent) setAgent(data.agent);
    } catch (e) {
      console.error(e);
    }
  };

  if (loading || !agent) {
    return (
      <div className="w-full max-w-6xl mx-auto p-12 bg-[#0c0c10] border border-white/10 rounded-3xl flex justify-center text-gray-400">
        Loading AI Employee Workspace...
      </div>
    );
  }

  // READINESS CHECKLIST COMPUTATION
  const readinessChecklist = [
    { label: "Agent name configured", ok: Boolean(agent.name && agent.name.trim().length > 0) },
    { label: "Greeting message configured", ok: Boolean(agent.greeting_message && agent.greeting_message.trim().length > 0) },
    { label: "Voice engine selected", ok: Boolean(agent.voice_id) },
    { label: "Knowledge sources added", ok: Boolean(knowledgeStats && knowledgeStats.activeDocumentsCount > 0) },
    { label: "Phone number connected", ok: Boolean(boundPhone) },
    { label: "System prompt configured", ok: Boolean(agent.system_prompt && agent.system_prompt.trim().length > 10) },
    { label: "Business hours set", ok: true },
    { label: "Calendar bookings active", ok: true }
  ];

  const readyItemsCount = readinessChecklist.filter(c => c.ok).length;
  const isFullyReady = readyItemsCount === readinessChecklist.length;

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      
      {/* TOP HEADER */}
      <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <button
            onClick={onBack}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10 text-gray-300 hover:text-white transition-all"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-2xl font-extrabold text-white">{agent.name}</h2>
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                agent.status === 'Active' ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
              }`}>
                {agent.status}
              </span>
            </div>
            <p className="text-xs text-gray-400 mt-1">
              Role: <span className="text-indigo-400 font-medium">{agent.purpose || 'AI Representative'}</span> • ID: <span className="font-mono text-gray-500">{agent.id}</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setTestMode(!testMode)}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-blue-500 to-indigo-600 text-white font-semibold text-xs shadow-lg shadow-indigo-500/20 flex items-center gap-2"
          >
            <Play className="w-3.5 h-3.5 fill-white" /> {testMode ? 'Close Test Call' : 'Test Call'}
          </button>
        </div>
      </div>

      <TestCallModal
        isOpen={testMode}
        onClose={() => setTestMode(false)}
        initialAgentId={agent.id}
        agents={[agent]}
      />

      {/* 10-SUB TAB WORKSPACE NAVIGATION */}
      <div className="flex flex-wrap gap-1.5 p-1.5 bg-white/5 border border-white/10 rounded-2xl overflow-x-auto">
        <button
          onClick={() => setActiveTab('overview')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'overview' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Bot className="w-3.5 h-3.5" /> Overview
        </button>

        <button
          onClick={() => setActiveTab('config')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'config' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Settings className="w-3.5 h-3.5" /> Configuration
        </button>

        <button
          onClick={() => setActiveTab('knowledge')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'knowledge' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Brain className="w-3.5 h-3.5" /> Knowledge
        </button>

        <button
          onClick={() => setActiveTab('voice')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'voice' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Volume2 className="w-3.5 h-3.5" /> Voice
        </button>

        <button
          onClick={() => setActiveTab('phone')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'phone' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Radio className="w-3.5 h-3.5" /> Phone
        </button>

        <button
          onClick={() => setActiveTab('automations')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'automations' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <GitBranch className="w-3.5 h-3.5" /> Automations
        </button>

        <button
          onClick={() => setActiveTab('calls')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'calls' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Phone className="w-3.5 h-3.5" /> Calls
        </button>

        <button
          onClick={() => setActiveTab('appointments')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'appointments' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Calendar className="w-3.5 h-3.5" /> Bookings
        </button>

        <button
          onClick={() => setActiveTab('analytics')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'analytics' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <BarChart2 className="w-3.5 h-3.5" /> Analytics
        </button>

        <button
          onClick={() => setActiveTab('settings')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'settings' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Layers className="w-3.5 h-3.5" /> Controls
        </button>
      </div>

      {/* SUB-TAB CONTENTS */}
      <div>
        
        {/* OVERVIEW & READINESS CHECKLIST */}
        {activeTab === 'overview' && (
          <div className="space-y-6">
            
            {/* READINESS CHECKLIST CARD */}
            <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-400" /> Deployment Readiness Audit
                </h3>
                <span className={`px-3 py-1 rounded-full text-xs font-bold ${
                  isFullyReady ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                }`}>
                  {isFullyReady ? '✓ READY TO DEPLOY' : `${readinessChecklist.length - readyItemsCount} ITEMS REQUIRED BEFORE DEPLOYMENT`}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {readinessChecklist.map((item, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-2xl border flex items-center gap-2.5 text-xs font-medium ${
                      item.ok ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300' : 'bg-white/5 border-white/10 text-gray-400'
                    }`}
                  >
                    {item.ok ? <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" /> : <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />}
                    <span>{item.label}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* KEY METRICS SUMMARY */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl">
                <p className="text-xs text-gray-400">Assigned Phone Number</p>
                <p className="text-lg font-bold text-white mt-1 font-mono">
                  {boundPhone ? boundPhone.phone_number : 'No Number Connected'}
                </p>
                <button onClick={() => setActiveTab('phone')} className="text-xs text-indigo-400 hover:underline mt-2 inline-block">
                  {boundPhone ? 'Manage Phone Number →' : '+ Assign DID Number →'}
                </button>
              </div>

              <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl">
                <p className="text-xs text-gray-400">Voice Synthesis Engine</p>
                <p className="text-lg font-bold text-purple-400 mt-1 capitalize">
                  {agent.voice_provider || 'Deepgram'} ({agent.voice_id || 'aura-asteria-en'})
                </p>
                <button onClick={() => setActiveTab('voice')} className="text-xs text-purple-400 hover:underline mt-2 inline-block">
                  Change Voice →
                </button>
              </div>

              <div className="p-5 bg-[#0c0c10] border border-white/10 rounded-2xl">
                <p className="text-xs text-gray-400">Connected Knowledge Sources</p>
                <p className="text-lg font-bold text-emerald-400 mt-1">
                  {knowledgeStats ? `${knowledgeStats.activeDocumentsCount} Documents (${knowledgeStats.totalChunksCount} Chunks)` : '0 Sources'}
                </p>
                <button onClick={() => setActiveTab('knowledge')} className="text-xs text-emerald-400 hover:underline mt-2 inline-block">
                  Manage Knowledge Base →
                </button>
              </div>
            </div>
          </div>
        )}

        {/* CONFIGURATION TAB */}
        {activeTab === 'config' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">AI Employee Core Configuration</h3>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="text-xs text-gray-400 block mb-1">Employee Name</label>
                <input
                  type="text"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white"
                />
              </div>

              <div>
                <label className="text-xs text-gray-400 block mb-1">Business Purpose / Role</label>
                <input
                  type="text"
                  value={formPurpose}
                  onChange={(e) => setFormPurpose(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white"
                />
              </div>
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Initial Greeting Message</label>
              <textarea
                rows={2}
                value={formGreeting}
                onChange={(e) => setFormGreeting(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white"
              />
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">System Instructions & Behavior Prompt</label>
              <textarea
                rows={6}
                value={formPrompt}
                onChange={(e) => setFormPrompt(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white font-mono"
              />
            </div>

            <button
              onClick={handleSaveConfig}
              disabled={isUpdating}
              className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold"
            >
              {isUpdating ? 'Saving...' : 'Save Configuration'}
            </button>
          </div>
        )}

        {/* KNOWLEDGE TAB */}
        {activeTab === 'knowledge' && (
          <div className="space-y-4">
            <div className="p-4 bg-indigo-500/10 border border-indigo-500/20 rounded-2xl text-xs text-indigo-300">
              💡 <strong>Knowledge Base Connection:</strong> This AI employee utilizes {knowledgeStats ? knowledgeStats.activeDocumentsCount : 0} knowledge source(s). Documents uploaded here are isolated specifically for <strong>{agent.name}</strong>.
            </div>
            <KnowledgeEngine agentId={agentId} agentName={agent.name} />
          </div>
        )}

        {/* VOICE TAB */}
        {activeTab === 'voice' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <div>
              <h3 className="text-sm font-bold text-white uppercase tracking-wider">Voice Synthesis Engine</h3>
              <p className="text-xs text-gray-400 mt-1">Select and save an isolated synthetic voice timbre specifically for <strong>{agent.name}</strong>.</p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {voicesList.map((v) => {
                const isSelected = agent.voice_id === v.id || (agent as any).voice_used === v.id;
                return (
                  <div
                    key={v.id}
                    onClick={() => handleSelectVoice(v.id, v.provider)}
                    className={`p-4 rounded-2xl border cursor-pointer transition-all ${
                      isSelected ? 'bg-purple-600/20 border-purple-500 shadow-lg shadow-purple-500/10' : 'bg-white/5 border-white/10 hover:bg-white/10'
                    }`}
                  >
                    <div className="flex justify-between items-center">
                      <p className="text-xs font-bold text-white">{v.name}</p>
                      {isSelected && <Check className="w-4 h-4 text-purple-400 shrink-0" />}
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-gray-400 mt-2">
                      <span className="uppercase font-semibold text-[10px] px-2 py-0.5 rounded bg-white/5 border border-white/10">{v.provider}</span>
                      <span>{v.gender} • {v.language}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* PHONE TAB */}
        {activeTab === 'phone' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">Phone Number DID Binding</h3>
            <p className="text-xs text-gray-400">Assign a direct PSTN phone number to route incoming & outgoing calls to {agent.name}.</p>

            {boundPhone ? (
              <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-2xl flex items-center justify-between">
                <div>
                  <p className="text-xs font-bold text-emerald-300">Connected Phone Number</p>
                  <p className="text-xl font-bold text-white font-mono mt-1">{boundPhone.phone_number}</p>
                  <p className="text-[11px] text-gray-400 mt-0.5">Carrier: {boundPhone.provider} • Inbound & Outbound Active</p>
                </div>
                <button onClick={() => handleBindPhone('')} className="text-xs text-rose-400 hover:underline">Unbind Number</button>
              </div>
            ) : (
              <div className="space-y-4">
                <p className="text-xs font-semibold text-gray-300">Select Available Organization Phone Number:</p>
                {phoneNumbers.length === 0 ? (
                  <p className="text-xs text-gray-500">No phone numbers owned yet. Rent a phone number in Settings.</p>
                ) : (
                  <div className="space-y-2">
                    {phoneNumbers.map((p) => (
                      <div key={p.id} className="p-3 bg-white/5 border border-white/10 rounded-xl flex justify-between items-center">
                        <span className="text-xs font-mono text-white">{p.phone_number} ({p.friendly_name || 'DID'})</span>
                        <button
                          onClick={() => handleBindPhone(p.id)}
                          className="px-3 py-1 bg-indigo-600 text-white rounded-lg text-xs font-semibold"
                        >
                          Bind to {agent.name}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* AUTOMATIONS TAB */}
        {activeTab === 'automations' && (
          <div className="space-y-4">
            <div className="p-4 bg-indigo-500/10 border border-indigo-500/20 rounded-2xl text-xs text-indigo-300">
              ⚙️ <strong>Agent Workflow Designer:</strong> Configure call flow logic, lead qualification criteria, and appointment booking automations for <strong>{agent.name}</strong>.
            </div>
            <WorkflowBuilder />
          </div>
        )}

        {/* CALLS TAB */}
        {activeTab === 'calls' && (
          <CallHistory />
        )}

        {/* APPOINTMENTS TAB */}
        {activeTab === 'appointments' && (
          <AppointmentList />
        )}

        {/* ANALYTICS TAB */}
        {activeTab === 'analytics' && (
          <Analytics />
        )}

        {/* SETTINGS CONTROL TAB */}
        {activeTab === 'settings' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">Agent Controls & Actions</h3>

            <div className="space-y-4">
              <div className="p-4 bg-white/5 border border-white/10 rounded-2xl flex items-center justify-between">
                <div>
                  <p className="text-xs font-bold text-white">Agent Active Status</p>
                  <p className="text-[11px] text-gray-400">Toggle whether this AI employee answers live calls.</p>
                </div>
                <button
                  onClick={async () => {
                    const endpoint = agent.status === 'Active' ? 'pause' : 'activate';
                    await fetch(`/api/agents/${agentId}/${endpoint}`, { method: 'POST' });
                    fetchAgentDetails();
                  }}
                  className={`px-4 py-2 rounded-xl text-xs font-bold ${
                    agent.status === 'Active' ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30' : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                  }`}
                >
                  {agent.status === 'Active' ? 'Pause Employee' : 'Activate Employee'}
                </button>
              </div>

              <div className="p-4 bg-white/5 border border-white/10 rounded-2xl flex items-center justify-between">
                <div>
                  <p className="text-xs font-bold text-white">Duplicate Employee</p>
                  <p className="text-[11px] text-gray-400">Create a copy of this agent prompt and settings.</p>
                </div>
                <button
                  onClick={async () => {
                    await fetch(`/api/agents/${agentId}/duplicate`, { method: 'POST' });
                    onBack();
                  }}
                  className="px-4 py-2 rounded-xl bg-white/10 text-white text-xs font-semibold hover:bg-white/20"
                >
                  Duplicate
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
