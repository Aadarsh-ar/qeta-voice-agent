"use client";

import React, { useState, useEffect } from 'react';
import KnowledgeEngine from '@/components/KnowledgeEngine';
import { 
  Bot, 
  Plus, 
  Play, 
  Pause, 
  Copy, 
  Trash2, 
  Edit, 
  Volume2, 
  PhoneCall, 
  CheckCircle, 
  AlertCircle, 
  Sparkles, 
  Search, 
  X, 
  Mic, 
  Globe, 
  Layers, 
  BarChart3, 
  Settings, 
  Database, 
  Link, 
  Calendar,
  Phone,
  Radio,
  FileText
} from 'lucide-react';

interface Agent {
  id: string;
  name: string;
  description?: string;
  purpose?: string;
  status?: string;
  language?: string;
  voice_provider?: string;
  voice_id?: string;
  voice_used?: string;
  greeting_message?: string;
  initial_greeting?: string;
  system_prompt: string;
  phone_number?: string;
  created_at?: string;
  last_active_at?: string;
  calls_today?: number;
}

interface Voice {
  id: string;
  name: string;
  provider: string;
  language: string;
  gender: string;
}

const PURPOSE_TEMPLATES = [
  { id: 'Receptionist', title: 'Receptionist', desc: 'Answers calls, provides office info, and routes inquiries.' },
  { id: 'Sales', title: 'Sales Specialist', desc: 'Engages prospective clients and presents solutions.' },
  { id: 'Lead Qualification', title: 'Lead Qualification', desc: 'Qualifies incoming leads using BANT framework.' },
  { id: 'Customer Support', title: 'Customer Support', desc: 'Troubleshoots issues and resolves customer requests.' },
  { id: 'Appointment Booking', title: 'Appointment Booking', desc: 'Schedules calendar appointments and sends reminders.' },
  { id: 'Ecommerce', title: 'Ecommerce Support', desc: 'Assists shoppers with product recommendations and tracking.' },
  { id: 'Order Confirmation', title: 'Order Confirmation', desc: 'Confirms shipping details and order items.' },
  { id: 'Collections', title: 'Collections', desc: 'Assists customers with payment plans and statement inquiries.' },
  { id: 'Custom', title: 'Custom Agent', desc: 'Build an AI agent from scratch with custom instructions.' }
];

interface AgentManagerProps {
  onSelectAgent?: (id: string) => void;
  autoOpenCreate?: boolean;
  onOpenedCreate?: () => void;
}

export default function AgentManager({ onSelectAgent, autoOpenCreate, onOpenedCreate }: AgentManagerProps = {}) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [selectedPurposeFilter, setSelectedPurposeFilter] = useState('All');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Modals state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDetailModal, setShowDetailModal] = useState<Agent | null>(null);
  const [showTestModal, setShowTestModal] = useState<Agent | null>(null);
  const [deleteConfirmAgent, setDeleteConfirmAgent] = useState<Agent | null>(null);

  // Form State
  const [editAgentId, setEditAgentId] = useState<string | null>(null);
  const [formName, setFormName] = useState('');
  const [formPurpose, setFormPurpose] = useState('Receptionist');
  const [formLanguage, setFormLanguage] = useState('en-US');
  const [formVoiceProvider, setFormVoiceProvider] = useState('deepgram');
  const [formVoiceId, setFormVoiceId] = useState('aura-asteria-en');
  const [formGreeting, setFormGreeting] = useState('');
  const [formPrompt, setFormPrompt] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formStatus, setFormStatus] = useState('Draft');
  const [submitting, setSubmitting] = useState(false);

  // Detail Modal Tab
  const [activeTab, setActiveTab] = useState('Overview');

  // Voice Preview State
  const [playingVoice, setPlayingVoice] = useState<string | null>(null);

  // Test Session State
  const [testSession, setTestSession] = useState<{ roomName: string; agentName: string; greeting: string } | null>(null);
  const [isTestConnecting, setIsTestConnecting] = useState(false);
  const [testActive, setTestActive] = useState(false);

  // Phone Tab State
  const [agentPhoneNumbers, setAgentPhoneNumbers] = useState<any[]>([]);
  const [selectedPhoneId, setSelectedPhoneId] = useState<string>('');
  const [loadingPhone, setLoadingPhone] = useState(false);
  const [savingPhone, setSavingPhone] = useState(false);

  const fetchAgentPhoneNumbers = async () => {
    setLoadingPhone(true);
    try {
      const res = await fetch('/api/telephony/numbers');
      const data = await res.json();
      if (data.numbers) {
        setAgentPhoneNumbers(data.numbers);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingPhone(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'Phone' && showDetailModal) {
      fetchAgentPhoneNumbers();
    }
  }, [activeTab, showDetailModal]);

  useEffect(() => {
    if (showDetailModal) {
      const assigned = agentPhoneNumbers.find(n => n.assigned_agent_id === showDetailModal.id);
      setSelectedPhoneId(assigned?.id || '');
    }
  }, [agentPhoneNumbers, showDetailModal]);

  const handleSavePhoneAssignment = async () => {
    if (!showDetailModal) return;
    setSavingPhone(true);
    try {
      const currentlyAssigned = agentPhoneNumbers.find(n => n.assigned_agent_id === showDetailModal.id);
      if (currentlyAssigned && currentlyAssigned.id !== selectedPhoneId) {
        await fetch('/api/telephony/numbers/assign', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ phoneId: currentlyAssigned.id, agentId: null })
        });
      }
      if (selectedPhoneId) {
        await fetch('/api/telephony/numbers/assign', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ phoneId: selectedPhoneId, agentId: showDetailModal.id })
        });
      }
      await fetchAgentPhoneNumbers();
      alert("Phone assignment updated successfully.");
    } catch (e) {
      console.error(e);
      alert("Failed to update phone assignment.");
    } finally {
      setSavingPhone(false);
    }
  };

  useEffect(() => {
    fetchAgents();
    fetchVoices();
  }, []);

  useEffect(() => {
    if (autoOpenCreate) {
      handleOpenCreate();
      onOpenedCreate?.();
    }
  }, [autoOpenCreate]);

  const fetchAgents = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/agents');
      const data = await res.json();
      if (data.agents) setAgents(data.agents);
    } catch (e) {
      console.error('Error fetching agents:', e);
    } finally {
      setLoading(false);
    }
  };

  const fetchVoices = async () => {
    try {
      const res = await fetch('/api/voices');
      const data = await res.json();
      if (data.voices) setVoices(data.voices);
    } catch (e) {
      console.error('Error fetching voices:', e);
    }
  };

  const handleOpenCreate = () => {
    setEditAgentId(null);
    setFormName('');
    setFormPurpose('Receptionist');
    setFormLanguage('en-US');
    setFormVoiceProvider('deepgram');
    setFormVoiceId('aura-asteria-en');
    setFormGreeting('Hello! Welcome to our office. How may I direct your call today?');
    setFormPrompt('You are an articulate, professional AI Receptionist. Answer questions politely, assist callers, and transfer calls appropriately.');
    setFormDescription('');
    setFormStatus('Draft');
    setShowCreateModal(true);
  };

  const handleOpenEdit = (agent: Agent) => {
    setEditAgentId(agent.id);
    setFormName(agent.name);
    setFormPurpose(agent.purpose || 'Receptionist');
    setFormLanguage(agent.language || 'en-US');
    setFormVoiceProvider(agent.voice_provider || 'deepgram');
    setFormVoiceId(agent.voice_id || agent.voice_used || 'aura-asteria-en');
    setFormGreeting(agent.greeting_message || agent.initial_greeting || '');
    setFormPrompt(agent.system_prompt || '');
    setFormDescription(agent.description || '');
    setFormStatus(agent.status || 'Draft');
    setShowCreateModal(true);
  };

  const handleSaveAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formName.trim() || submitting) return;
    setSubmitting(true);
    setErrorMsg(null);

    try {
      if (editAgentId) {
        // Update existing agent
        const res = await fetch(`/api/agents/${editAgentId}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: formName,
            purpose: formPurpose,
            language: formLanguage,
            voiceProvider: formVoiceProvider,
            voiceId: formVoiceId,
            greetingMessage: formGreeting,
            systemPrompt: formPrompt,
            description: formDescription,
            status: formStatus
          })
        });
        const data = await res.json();
        if (res.ok && data.agent) {
          setShowCreateModal(false);
          await fetchAgents();
        } else {
          setErrorMsg(data.detail || "Could not update AI employee. Please try again.");
        }
      } else {
        // Create new agent
        const res = await fetch('/api/agents', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: formName,
            purpose: formPurpose,
            language: formLanguage,
            voiceProvider: formVoiceProvider,
            voiceId: formVoiceId,
            greetingMessage: formGreeting,
            systemPrompt: formPrompt,
            description: formDescription
          })
        });
        const data = await res.json();
        if (res.ok && data.agent) {
          setShowCreateModal(false);
          await fetchAgents();
          if (onSelectAgent && data.agent.id) {
            onSelectAgent(data.agent.id);
          }
        } else {
          setErrorMsg(data.detail || "Could not create AI employee. Please try again.");
        }
      }
    } catch (err: any) {
      console.error('Save error:', err);
      setErrorMsg(err.message || "Network error. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDuplicate = async (agent: Agent) => {
    try {
      const res = await fetch(`/api/agents/${agent.id}?action=duplicate`, { method: 'POST' });
      if (res.ok) fetchAgents();
    } catch (e) {
      console.error('Duplicate error:', e);
    }
  };

  const handleToggleStatus = async (agent: Agent) => {
    const action = agent.status === 'Active' ? 'pause' : 'activate';
    try {
      const res = await fetch(`/api/agents/${agent.id}?action=${action}`, { method: 'POST' });
      if (res.ok) fetchAgents();
    } catch (e) {
      console.error('Status error:', e);
    }
  };

  const handleDelete = async (agent: Agent) => {
    try {
      const res = await fetch(`/api/agents/${agent.id}`, { method: 'DELETE' });
      if (res.ok) {
        setDeleteConfirmAgent(null);
        fetchAgents();
      }
    } catch (e) {
      console.error('Delete error:', e);
    }
  };

  const handleStartTest = async (agent: Agent) => {
    setShowTestModal(agent);
    setIsTestConnecting(true);
    setTestActive(false);
    try {
      const res = await fetch(`/api/agents/${agent.id}?action=test`, { method: 'POST' });
      const data = await res.json();
      if (data.testSession) {
        setTestSession(data.testSession);
        setTimeout(() => {
          setIsTestConnecting(false);
          setTestActive(true);
        }, 1200);
      }
    } catch (e) {
      setIsTestConnecting(false);
    }
  };

  const previewVoiceAudio = (voiceId: string) => {
    setPlayingVoice(voiceId);
    // Simulate Web Audio API synthesis preview
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      const text = formGreeting || "Hello! This is a live voice preview for your AI agent.";
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.onend = () => setPlayingVoice(null);
      utterance.onerror = () => setPlayingVoice(null);
      window.speechSynthesis.speak(utterance);
    } else {
      setTimeout(() => setPlayingVoice(null), 2500);
    }
  };

  // Metrics calculation
  const totalAgents = agents.length;
  const activeAgents = agents.filter(a => a.status === 'Active').length;
  const pausedAgents = agents.filter(a => a.status === 'Paused').length;
  const callsToday = agents.reduce((acc, a) => acc + (a.calls_today || 0), 0);

  const filteredAgents = agents.filter(a => {
    const matchesSearch = a.name.toLowerCase().includes(search.toLowerCase()) || 
                          (a.purpose && a.purpose.toLowerCase().includes(search.toLowerCase()));
    const matchesPurpose = selectedPurposeFilter === 'All' || a.purpose === selectedPurposeFilter;
    return matchesSearch && matchesPurpose;
  });

  return (
    <div className="space-y-8 w-full max-w-7xl mx-auto">
      {/* Top Header & Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Bot className="w-7 h-7 text-purple-400" />
            AI Agents
          </h1>
          <p className="text-sm text-gray-400 mt-1">
            Configure, deploy, and manage your multi-tenant AI employees.
          </p>
        </div>
        <button
          onClick={handleOpenCreate}
          className="px-5 py-2.5 rounded-xl font-semibold bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white flex items-center justify-center gap-2 shadow-lg shadow-purple-500/20 transition-all active:scale-95"
        >
          <Plus className="w-5 h-5" />
          Create Agent
        </button>
      </div>

      {/* Summary Metrics Bar */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white/5 border border-white/10 rounded-2xl p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-gray-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Agents</span>
            <Bot className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold text-white">{totalAgents}</div>
        </div>

        <div className="bg-white/5 border border-white/10 rounded-2xl p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-gray-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Active Agents</span>
            <CheckCircle className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-emerald-400">{activeAgents}</div>
        </div>

        <div className="bg-white/5 border border-white/10 rounded-2xl p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-gray-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Paused Agents</span>
            <Pause className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-amber-400">{pausedAgents}</div>
        </div>

        <div className="bg-white/5 border border-white/10 rounded-2xl p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-gray-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Calls Today</span>
            <PhoneCall className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-bold text-blue-400">{callsToday}</div>
        </div>
      </div>

      {/* Filters & Search */}
      {agents.length > 0 && (
        <div className="flex flex-col sm:flex-row items-center justify-between gap-4 bg-white/5 border border-white/10 p-3 rounded-2xl">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-gray-400 absolute left-3.5 top-3" />
            <input
              type="text"
              placeholder="Search by agent name or purpose..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full bg-white/5 border border-white/10 rounded-xl pl-10 pr-4 py-2 text-sm text-white focus:outline-none focus:border-purple-500 transition-colors"
            />
          </div>
          <div className="flex items-center gap-2 overflow-x-auto w-full sm:w-auto pb-1 sm:pb-0">
            {['All', 'Receptionist', 'Sales', 'Customer Support', 'Appointment Booking'].map(purpose => (
              <button
                key={purpose}
                onClick={() => setSelectedPurposeFilter(purpose)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all whitespace-nowrap ${selectedPurposeFilter === purpose ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40' : 'text-gray-400 hover:text-white bg-white/5'}`}
              >
                {purpose}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3].map(i => (
            <div key={i} className="h-64 bg-white/5 border border-white/10 rounded-3xl animate-pulse p-6"></div>
          ))}
        </div>
      ) : agents.length === 0 ? (
        /* Empty State */
        <div className="bg-white/5 border border-white/10 rounded-3xl p-12 text-center flex flex-col items-center justify-center min-h-[380px] backdrop-blur-md relative overflow-hidden">
          <div className="w-16 h-16 bg-purple-500/10 rounded-2xl flex items-center justify-center text-purple-400 mb-6 border border-purple-500/20 shadow-inner">
            <Bot className="w-8 h-8" />
          </div>
          <h2 className="text-xl font-bold text-white mb-2">Create your first AI Agent</h2>
          <p className="text-sm text-gray-400 max-w-md mb-8 leading-relaxed">
            Build an AI employee that can talk to customers, answer questions, qualify leads, and book appointments automatically.
          </p>
          <button
            onClick={handleOpenCreate}
            className="px-6 py-3 rounded-xl font-bold bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white flex items-center gap-2 shadow-lg shadow-purple-500/20 transition-all"
          >
            <Plus className="w-5 h-5" />
            + Create AI Agent
          </button>
        </div>
      ) : (
        /* Agent Cards Grid */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredAgents.map(agent => {
            const statusColor = 
              agent.status === 'Active' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' :
              agent.status === 'Paused' ? 'bg-amber-500/10 text-amber-400 border-amber-500/20' :
              agent.status === 'Error' ? 'bg-rose-500/10 text-rose-400 border-rose-500/20' :
              'bg-gray-500/10 text-gray-400 border-gray-500/20';

            return (
              <div 
                key={agent.id}
                className="bg-white/5 border border-white/10 rounded-3xl p-6 backdrop-blur-md hover:border-purple-500/40 transition-all flex flex-col justify-between group relative overflow-hidden"
              >
                <div>
                  <div className="flex items-start justify-between mb-4">
                    <div>
                      <button 
                        onClick={() => onSelectAgent ? onSelectAgent(agent.id) : setShowDetailModal(agent)}
                        className="font-bold text-lg text-white hover:text-purple-300 transition-colors text-left line-clamp-1"
                      >
                        {agent.name}
                      </button>
                      <div className="flex items-center gap-2 mt-1">
                        <span className="text-xs px-2.5 py-0.5 rounded-full bg-purple-500/15 border border-purple-500/30 text-purple-300 font-medium">
                          {agent.purpose || 'Receptionist'}
                        </span>
                        <span className={`text-xs px-2.5 py-0.5 rounded-full border font-medium ${statusColor}`}>
                          {agent.status || 'Draft'}
                        </span>
                      </div>
                    </div>
                  </div>

                  <p className="text-xs text-gray-400 line-clamp-2 mb-4 italic bg-white/5 p-3 rounded-xl border border-white/5">
                    "{agent.greeting_message || agent.initial_greeting || 'No greeting set.'}"
                  </p>

                  <div className="space-y-2 text-xs text-gray-300 mb-6">
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500">Voice Character:</span>
                      <span className="font-mono text-purple-300">{agent.voice_id || agent.voice_used || 'aura-asteria-en'}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500">Language:</span>
                      <span>{agent.language || 'en-US'}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500">Phone Number:</span>
                      <span className="font-mono">{agent.phone_number || 'Unassigned'}</span>
                    </div>
                  </div>
                </div>

                {/* Actions Row */}
                <div className="pt-4 border-t border-white/10 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleStartTest(agent)}
                      title="Test Agent"
                      className="p-2 rounded-xl bg-purple-500/10 hover:bg-purple-500/20 border border-purple-500/30 text-purple-300 transition-colors"
                    >
                      <Mic className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleToggleStatus(agent)}
                      title={agent.status === 'Active' ? 'Pause Agent' : 'Activate Agent'}
                      className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-300 transition-colors"
                    >
                      {agent.status === 'Active' ? <Pause className="w-4 h-4 text-amber-400" /> : <Play className="w-4 h-4 text-emerald-400" />}
                    </button>
                    <button
                      onClick={() => handleOpenEdit(agent)}
                      title="Edit Agent"
                      className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-300 transition-colors"
                    >
                      <Edit className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleDuplicate(agent)}
                      title="Duplicate Agent"
                      className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-300 transition-colors"
                    >
                      <Copy className="w-4 h-4" />
                    </button>
                  </div>
                  <button
                    onClick={() => setDeleteConfirmAgent(agent)}
                    title="Delete Agent"
                    className="p-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* CREATE / EDIT AGENT MODAL */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-2xl w-full p-6 sm:p-8 max-h-[90vh] overflow-y-auto shadow-2xl relative">
            <button
              onClick={() => setShowCreateModal(false)}
              className="absolute top-6 right-6 text-gray-400 hover:text-white p-1 rounded-lg hover:bg-white/10 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            <h2 className="text-xl font-bold text-white flex items-center gap-2 mb-4">
              <Sparkles className="w-5 h-5 text-purple-400" />
              {editAgentId ? 'Edit AI Agent' : 'Create AI Agent'}
            </h2>

            {errorMsg && (
              <div className="mb-4 p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-300 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            <form onSubmit={handleSaveAgent} className="space-y-6">
              {/* Purpose Template Selector */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Select Agent Purpose</label>
                <div className="grid grid-cols-3 gap-2 max-h-36 overflow-y-auto pr-1">
                  {PURPOSE_TEMPLATES.map(p => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        setFormPurpose(p.id);
                        if (!editAgentId) {
                          if (p.id === 'Receptionist') {
                            setFormGreeting("Hello! Welcome to our office. How may I direct your call today?");
                            setFormPrompt("You are an articulate, professional AI Receptionist. Answer questions politely, assist callers, and transfer calls appropriately.");
                          } else if (p.id === 'Sales') {
                            setFormGreeting("Hi there! Thanks for reaching out. I'd love to share how our solutions can help grow your business.");
                            setFormPrompt("You are a high-performing AI Sales Specialist. Engage prospective clients, understand pain points, and pitch value propositions.");
                          } else if (p.id === 'Appointment Booking') {
                            setFormGreeting("Hi! I can help you schedule an appointment with our team. What date and time works best for you?");
                            setFormPrompt("You are an efficient AI Appointment Booking Assistant. Check availability and collect guest details for scheduled slots.");
                          }
                        }
                      }}
                      className={`p-3 rounded-xl border text-left transition-all flex flex-col justify-between ${formPurpose === p.id ? 'bg-purple-500/20 border-purple-500/50 text-white' : 'bg-white/5 border-white/10 text-gray-400 hover:border-white/20'}`}
                    >
                      <span className="font-bold text-xs">{p.title}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Agent Name</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Ria - Receptionist"
                    value={formName}
                    onChange={e => setFormName(e.target.value)}
                    className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-purple-500 transition-colors"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Language</label>
                  <select
                    value={formLanguage}
                    onChange={e => setFormLanguage(e.target.value)}
                    className="w-full bg-[#18181f] border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-purple-500 transition-colors"
                  >
                    <option value="en-US">English (US)</option>
                    <option value="hi-IN">Hindi (India)</option>
                    <option value="es-ES">Spanish (Spain)</option>
                  </select>
                </div>
              </div>

              {/* Voice Selector & Preview */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Voice Character</label>
                  <select
                    value={formVoiceId}
                    onChange={e => {
                      const vId = e.target.value;
                      setFormVoiceId(vId);
                      const matched = voices.find(v => v.id === vId);
                      if (matched) setFormVoiceProvider(matched.provider);
                    }}
                    className="w-full bg-[#18181f] border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-purple-500 transition-colors"
                  >
                    {voices.map(v => (
                      <option key={v.id} value={v.id}>
                        {v.name} ({v.provider})
                      </option>
                    ))}
                    {voices.length === 0 && <option value="aura-asteria-en">Asteria (English - Deepgram)</option>}
                  </select>
                </div>
                <button
                  type="button"
                  onClick={() => previewVoiceAudio(formVoiceId)}
                  className="w-full py-2.5 rounded-xl border border-purple-500/30 bg-purple-500/10 hover:bg-purple-500/20 text-purple-300 text-sm font-semibold flex items-center justify-center gap-2 transition-all"
                >
                  <Volume2 className={`w-4 h-4 ${playingVoice ? 'animate-bounce text-purple-400' : ''}`} />
                  {playingVoice ? 'Playing Preview...' : 'Preview Voice'}
                </button>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Greeting Message</label>
                <input
                  type="text"
                  placeholder="Phrase spoken immediately when call connects..."
                  value={formGreeting}
                  onChange={e => setFormGreeting(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-purple-500 transition-colors"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">System Instructions / Prompt</label>
                <textarea
                  rows={4}
                  placeholder="Define role guidelines, constraints, and objectives..."
                  value={formPrompt}
                  onChange={e => setFormPrompt(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm text-white font-mono focus:outline-none focus:border-purple-500 transition-colors resize-none"
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-4 border-t border-white/10">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-5 py-2.5 rounded-xl text-sm font-medium text-gray-400 hover:text-white bg-white/5 hover:bg-white/10 transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-6 py-2.5 rounded-xl text-sm font-bold bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-lg shadow-purple-500/20 hover:from-purple-500 hover:to-indigo-500 transition-all disabled:opacity-50"
                >
                  {submitting ? 'Saving...' : editAgentId ? 'Save Changes' : 'Create Agent'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* AGENT DETAIL COCKPIT MODAL */}
      {showDetailModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-4xl w-full p-6 sm:p-8 max-h-[90vh] overflow-y-auto shadow-2xl relative">
            <button
              onClick={() => setShowDetailModal(null)}
              className="absolute top-6 right-6 text-gray-400 hover:text-white p-1 rounded-lg hover:bg-white/10 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-6">
              <div className="w-12 h-12 bg-purple-500/10 border border-purple-500/30 rounded-2xl flex items-center justify-center text-purple-400">
                <Bot className="w-6 h-6" />
              </div>
              <div>
                <h2 className="text-xl font-bold text-white">{showDetailModal.name}</h2>
                <p className="text-xs text-gray-400 font-mono">Agent ID: {showDetailModal.id}</p>
              </div>
            </div>

            {/* Navigation Tabs */}
            <div className="flex items-center gap-2 border-b border-white/10 pb-3 mb-6 overflow-x-auto">
              {['Overview', 'Agent', 'Voice', 'Knowledge', 'Phone', 'Integrations', 'Calls', 'Analytics', 'Settings'].map(tab => (
                <button
                  key={tab}
                  onClick={() => setActiveTab(tab)}
                  className={`px-4 py-2 rounded-xl text-xs font-semibold transition-all whitespace-nowrap ${activeTab === tab ? 'bg-purple-500/20 text-purple-300 border border-purple-500/30' : 'text-gray-400 hover:text-white'}`}
                >
                  {tab}
                </button>
              ))}
            </div>

            {/* Tab Contents */}
            {activeTab === 'Overview' && (
              <div className="space-y-6">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                  <div className="p-4 bg-white/5 border border-white/10 rounded-2xl">
                    <span className="text-xs text-gray-400 block mb-1">Status</span>
                    <span className="font-bold text-emerald-400 text-sm">{showDetailModal.status || 'Draft'}</span>
                  </div>
                  <div className="p-4 bg-white/5 border border-white/10 rounded-2xl">
                    <span className="text-xs text-gray-400 block mb-1">Purpose</span>
                    <span className="font-bold text-purple-300 text-sm">{showDetailModal.purpose || 'Receptionist'}</span>
                  </div>
                  <div className="p-4 bg-white/5 border border-white/10 rounded-2xl">
                    <span className="text-xs text-gray-400 block mb-1">Voice</span>
                    <span className="font-bold text-white text-sm font-mono">{showDetailModal.voice_id || showDetailModal.voice_used || 'aura-asteria-en'}</span>
                  </div>
                  <div className="p-4 bg-white/5 border border-white/10 rounded-2xl">
                    <span className="text-xs text-gray-400 block mb-1">Language</span>
                    <span className="font-bold text-white text-sm">{showDetailModal.language || 'en-US'}</span>
                  </div>
                </div>

                <div className="bg-white/5 border border-white/10 rounded-2xl p-5">
                  <h3 className="text-sm font-bold text-white mb-2">Greeting Message</h3>
                  <p className="text-xs text-gray-300 italic">"{showDetailModal.greeting_message || showDetailModal.initial_greeting || 'Not set'}"</p>
                </div>

                <div className="bg-white/5 border border-white/10 rounded-2xl p-5">
                  <h3 className="text-sm font-bold text-white mb-2">System Instructions</h3>
                  <pre className="text-xs text-gray-300 font-mono whitespace-pre-wrap max-h-40 overflow-y-auto">{showDetailModal.system_prompt}</pre>
                </div>
              </div>
            )}

            {activeTab === 'Knowledge' && (
              <KnowledgeEngine agentId={showDetailModal.id} agentName={showDetailModal.name} />
            )}

            {activeTab === 'Phone' && (
              <div className="p-6 bg-white/5 border border-white/10 rounded-2xl space-y-6 text-xs text-gray-300">
                <div>
                  <h3 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
                    <Phone className="w-4 h-4 text-purple-400" /> AI Employee Phone Number Assignment
                  </h3>
                  <p className="text-xs text-gray-400">
                    Assign an active Qeta phone number to this AI Employee. Incoming calls to this number will route to this agent automatically.
                  </p>
                </div>

                {loadingPhone ? (
                  <div className="flex items-center justify-center py-6 text-gray-400 gap-2 font-medium">
                    <Radio className="w-4 h-4 animate-spin text-purple-400" /> Loading active numbers...
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="space-y-2">
                      <label className="text-gray-400 font-medium block">Assigned Phone Number</label>
                      <div className="flex flex-col sm:flex-row gap-3">
                        <select
                          value={selectedPhoneId}
                          onChange={e => setSelectedPhoneId(e.target.value)}
                          className="flex-1 px-3 py-2 bg-gray-900 border border-white/10 rounded-xl text-white outline-none focus:border-purple-400 cursor-pointer"
                        >
                          <option value="">Unassigned (No incoming routing)</option>
                          {agentPhoneNumbers
                            .filter(n => !n.assigned_agent_id || n.assigned_agent_id === showDetailModal.id)
                            .map(n => (
                              <option key={n.id} value={n.id}>
                                📞 {n.phone_number} {n.friendly_name ? `(${n.friendly_name})` : ''}
                              </option>
                            ))}
                        </select>

                        <button
                          onClick={handleSavePhoneAssignment}
                          disabled={savingPhone}
                          className="px-5 py-2.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white font-bold disabled:opacity-50 flex items-center gap-1.5"
                        >
                          {savingPhone && <Radio className="w-3.5 h-3.5 animate-spin" />}
                          Save Assignment
                        </button>
                      </div>
                    </div>

                    <div className="p-4 bg-purple-500/10 border border-purple-500/20 rounded-xl flex items-start gap-3">
                      <Sparkles className="w-4 h-4 text-purple-300 mt-0.5 shrink-0" />
                      <div>
                        <span className="font-semibold text-purple-200 block mb-1">Need a new phone number?</span>
                        <p className="text-[11px] text-gray-400 mb-2">
                          You can provision a new PSTN number in seconds directly from the Organization settings page.
                        </p>
                        <span className="text-purple-300 font-bold">
                          {"To get a Qeta phone number, go to Settings -> Phone Numbers & SIP tab and click 'Get a Qeta Number'."}
                        </span>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            {activeTab !== 'Overview' && activeTab !== 'Knowledge' && activeTab !== 'Phone' && (
              <div className="p-8 text-center bg-white/5 border border-white/10 rounded-2xl text-gray-400 text-sm">
                <Settings className="w-8 h-8 text-purple-400 mx-auto mb-3 animate-spin-slow" />
                <span>{activeTab} tab settings for {showDetailModal.name} are coming in future releases.</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TEST AGENT MODAL */}
      {showTestModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="bg-[#121216] border border-purple-500/30 rounded-3xl max-w-lg w-full p-6 text-center shadow-2xl relative">
            <button
              onClick={() => {
                setShowTestModal(null);
                setTestActive(false);
              }}
              className="absolute top-6 right-6 text-gray-400 hover:text-white p-1 rounded-lg hover:bg-white/10 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="w-16 h-16 bg-purple-500/20 border border-purple-500/40 rounded-full flex items-center justify-center text-purple-300 mx-auto mb-4 animate-pulse">
              <Mic className="w-8 h-8" />
            </div>

            <h2 className="text-xl font-bold text-white mb-1">Testing {showTestModal.name}</h2>
            <p className="text-xs text-gray-400 mb-6">Real-Time In-Browser Voice Simulation</p>

            {isTestConnecting ? (
              <div className="p-6 bg-white/5 border border-white/10 rounded-2xl text-sm text-purple-300 flex items-center justify-center gap-3">
                <Radio className="w-5 h-5 animate-spin" />
                <span>Connecting WebRTC test channel...</span>
              </div>
            ) : testActive ? (
              <div className="space-y-4">
                <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-2xl text-emerald-400 text-xs font-semibold flex items-center justify-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></span>
                  Active Voice Session Connected
                </div>
                <div className="p-4 bg-white/5 border border-white/10 rounded-2xl text-left space-y-2 text-xs font-mono text-gray-300 max-h-48 overflow-y-auto">
                  <p className="text-purple-400">[Agent]: "{testSession?.greeting}"</p>
                  <p className="text-gray-500">[System]: Listening for microphone input...</p>
                </div>
                <button
                  onClick={() => {
                    setShowTestModal(null);
                    setTestActive(false);
                  }}
                  className="w-full py-2.5 rounded-xl font-bold bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border border-rose-500/30 transition-all"
                >
                  End Test Session
                </button>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* DELETE CONFIRMATION MODAL */}
      {deleteConfirmAgent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-rose-500/30 rounded-3xl max-w-md w-full p-6 text-center shadow-2xl">
            <AlertCircle className="w-12 h-12 text-rose-400 mx-auto mb-4" />
            <h3 className="text-lg font-bold text-white mb-2">Delete AI Agent?</h3>
            <p className="text-xs text-gray-400 mb-6">
              Are you sure you want to delete <span className="text-white font-bold">{deleteConfirmAgent.name}</span>? This action cannot be undone.
            </p>
            <div className="flex items-center gap-3">
              <button
                onClick={() => setDeleteConfirmAgent(null)}
                className="w-full py-2.5 rounded-xl text-xs font-medium text-gray-400 bg-white/5 hover:bg-white/10 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => handleDelete(deleteConfirmAgent)}
                className="w-full py-2.5 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-500 text-white shadow-lg shadow-rose-600/20 transition-all"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
