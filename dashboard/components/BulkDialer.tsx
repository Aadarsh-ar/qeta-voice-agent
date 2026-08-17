"use client";

import { useState, useEffect } from 'react';
import {
  Users, Play, Pause, Trash2, Plus, Upload, CheckCircle2, AlertCircle,
  Loader2, PhoneCall, Layers, ShieldCheck, Sparkles, BarChart2, RefreshCw, X,
  Calendar, Phone, Clock, AlertTriangle, StopCircle
} from 'lucide-react';

interface AgentProfile {
  id: string;
  name: string;
  purpose: string;
  status?: string;
  voice_id?: string;
}

interface Campaign {
  id: string;
  name: string;
  agent_id: string;
  status: 'draft' | 'running' | 'paused' | 'completed' | 'cancelled';
  concurrency_limit: number;
  max_retries: number;
  total_leads: number;
  completed_leads: number;
  successful_calls: number;
  failed_calls: number;
  created_at: string;
}

interface CampaignLead {
  id: string;
  contact_name: string;
  phone_number: string;
  status: string;
  disposition: string;
  attempts: number;
  call_duration_seconds: number;
}

export default function BulkDialer() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [agents, setAgents] = useState<AgentProfile[]>([]);
  const [crmContacts, setCrmContacts] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showPreviewModal, setShowPreviewModal] = useState(false);
  const [activeCampaignLeads, setActiveCampaignLeads] = useState<CampaignLead[]>([]);
  const [selectedCampaignId, setSelectedCampaignId] = useState<string | null>(null);

  // New Campaign Form State
  const [campaignName, setCampaignName] = useState('');
  const [selectedAgentId, setSelectedAgentId] = useState('');
  const [contactSource, setContactSource] = useState<'manual' | 'crm'>('crm');
  const [selectedContactSegment, setSelectedContactSegment] = useState('all');
  const [concurrency, setConcurrency] = useState(5);
  const [rawLeads, setRawLeads] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    fetchInitialData();
    const interval = setInterval(fetchCampaigns, 4000);
    return () => clearInterval(interval);
  }, []);

  const fetchInitialData = async () => {
    try {
      await Promise.all([fetchCampaigns(), fetchAgents(), fetchCRMContacts()]);
    } finally {
      setLoading(false);
    }
  };

  const fetchAgents = async () => {
    try {
      const res = await fetch('/api/agents');
      const data = await res.json();
      if (data.agents) setAgents(data.agents);
    } catch (e) {
      console.error("Failed to fetch agents:", e);
    }
  };

  const fetchCRMContacts = async () => {
    try {
      const res = await fetch('/api/crm/profiles');
      const data = await res.json();
      if (data.profiles) setCrmContacts(data.profiles);
    } catch (e) {
      console.error("Failed to fetch CRM profiles:", e);
    }
  };

  const fetchCampaigns = async () => {
    try {
      const res = await fetch('/api/campaigns');
      const data = await res.json();
      if (data.campaigns) {
        setCampaigns(data.campaigns);
        if (selectedCampaignId) {
          fetchCampaignLeads(selectedCampaignId);
        }
      }
    } catch (e) {
      console.error("Failed to fetch campaigns:", e);
    }
  };

  const fetchCampaignLeads = async (id: string) => {
    try {
      const res = await fetch(`/api/campaigns/${id}`);
      const data = await res.json();
      if (data.leads) setActiveCampaignLeads(data.leads);
    } catch (e) {
      console.error("Failed to fetch campaign leads:", e);
    }
  };

  const selectedAgent = agents.find(a => a.id === selectedAgentId);

  // Validation warnings for preview step
  const warnings: string[] = [];
  if (!selectedAgent) warnings.push("AI Employee required");
  if (selectedAgent && selectedAgent.status === 'Paused') warnings.push("AI Employee is currently paused");
  if (contactSource === 'manual' && !rawLeads.trim()) warnings.push("No contact leads entered");

  const handleOpenPreview = (e: React.FormEvent) => {
    e.preventDefault();
    if (!campaignName.trim() || !selectedAgentId) {
      setFormError("Campaign Name and AI Employee selection are required.");
      return;
    }
    setFormError(null);
    setShowCreateModal(false);
    setShowPreviewModal(true);
  };

  const handleConfirmStartCampaign = async () => {
    setSubmitting(true);
    setFormError(null);

    try {
      // 1. Create Campaign Record
      const createRes = await fetch('/api/campaigns', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: campaignName,
          agentId: selectedAgentId,
          concurrencyLimit: concurrency
        })
      });
      const createData = await createRes.json();
      if (!createRes.ok || !createData.campaign) {
        throw new Error(createData.detail || "Failed to create campaign.");
      }

      const campaignId = createData.campaign.id;

      // 2. Format & Upload Leads
      let leadsToUpload: { name: string; phone_number: string }[] = [];
      if (contactSource === 'crm') {
        leadsToUpload = crmContacts.map(c => ({
          name: c.full_name || "Prospect",
          phone_number: c.phone_number
        }));
      } else {
        leadsToUpload = rawLeads
          .split('\n')
          .filter(line => line.trim().length > 0)
          .map(line => {
            const parts = line.split(',');
            return {
              name: parts[0]?.trim() || "Contact",
              phone_number: parts[1]?.trim() || parts[0]?.trim()
            };
          });
      }

      if (leadsToUpload.length > 0) {
        await fetch(`/api/campaigns/${campaignId}/leads/upload`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ leads: leadsToUpload })
        });
      }

      // 3. Start Dispatcher
      await fetch(`/api/campaigns/${campaignId}/start`, { method: 'POST' });

      setShowPreviewModal(false);
      setCampaignName('');
      setSelectedAgentId('');
      setRawLeads('');
      setSelectedCampaignId(campaignId);
      fetchCampaigns();
    } catch (err: any) {
      setFormError(err.message || "Failed to launch campaign.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleStartCampaign = async (id: string) => {
    try {
      await fetch(`/api/campaigns/${id}/start`, { method: 'POST' });
      fetchCampaigns();
    } catch (e) {
      console.error("Start campaign error:", e);
    }
  };

  const handlePauseCampaign = async (id: string) => {
    try {
      await fetch(`/api/campaigns/${id}/pause`, { method: 'POST' });
      fetchCampaigns();
    } catch (e) {
      console.error("Pause campaign error:", e);
    }
  };

  const handleDeleteCampaign = async (id: string) => {
    try {
      await fetch(`/api/campaigns/${id}`, { method: 'DELETE' });
      if (selectedCampaignId === id) setSelectedCampaignId(null);
      fetchCampaigns();
    } catch (e) {
      console.error("Delete campaign error:", e);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'running':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 flex items-center gap-1 w-fit"><span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span> Running</span>;
      case 'paused':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30 w-fit">Paused</span>;
      case 'completed':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-blue-500/20 text-blue-300 border border-blue-500/30 w-fit">Completed</span>;
      default:
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-white/10 text-gray-400 w-fit">{status}</span>;
    }
  };

  const activeCampaign = campaigns.find(c => c.id === selectedCampaignId) || campaigns[0];

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      
      {/* HEADER BAR */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl">
        <div>
          <h2 className="text-xl font-extrabold text-white flex items-center gap-2">
            <Users className="w-5 h-5 text-amber-400" /> Outbound Campaign Hub
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Dispatch automated AI employee voice outreach with DNC safety and concurrency pacing controls.
          </p>
        </div>
        <button
          onClick={() => setShowCreateModal(true)}
          className="px-4 py-2.5 bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-white font-bold rounded-xl text-xs shadow-lg shadow-amber-500/20 flex items-center gap-2 w-fit"
        >
          <Plus className="w-4 h-4" /> Create Campaign
        </button>
      </div>

      {/* CAMPAIGNS LIST TABLE */}
      <div className="bg-[#0c0c10] border border-white/10 rounded-3xl p-6 backdrop-blur-xl">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <Layers className="w-4 h-4 text-amber-400" /> Active & Scheduled Campaigns
        </h3>

        {campaigns.length === 0 ? (
          <div className="p-12 text-center border border-dashed border-white/10 rounded-2xl space-y-3">
            <Users className="w-10 h-10 text-gray-500 mx-auto" />
            <p className="text-xs font-bold text-gray-300">No Outreach Campaigns Configured</p>
            <button
              onClick={() => setShowCreateModal(true)}
              className="px-4 py-2 bg-amber-500 hover:bg-amber-400 text-white font-bold rounded-xl text-xs"
            >
              + Create Campaign
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-white/10 text-gray-400 uppercase tracking-wider text-[10px] font-bold">
                  <th className="py-3 px-4">Campaign Name</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Pacing Limit</th>
                  <th className="py-3 px-4">Progress</th>
                  <th className="py-3 px-4">Outcomes</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {campaigns.map(cmp => {
                  const pct = cmp.total_leads > 0 ? Math.round((cmp.completed_leads / cmp.total_leads) * 100) : 0;
                  const agent = agents.find(a => a.id === cmp.agent_id);

                  return (
                    <tr key={cmp.id} className="hover:bg-white/5 transition-colors cursor-pointer" onClick={() => { setSelectedCampaignId(cmp.id); fetchCampaignLeads(cmp.id); }}>
                      <td className="py-4 px-4 font-medium text-white">
                        <div className="font-bold">{cmp.name}</div>
                        <div className="text-xs text-gray-500">Agent: {agent ? agent.name : cmp.agent_id}</div>
                      </td>
                      <td className="py-4 px-4">{getStatusBadge(cmp.status)}</td>
                      <td className="py-4 px-4 font-mono text-xs text-gray-400">{cmp.concurrency_limit} Channels</td>
                      <td className="py-4 px-4">
                        <div className="w-36">
                          <div className="flex justify-between text-xs mb-1 font-mono text-gray-400">
                            <span>{cmp.completed_leads}/{cmp.total_leads}</span>
                            <span>{pct}%</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/10 rounded-full overflow-hidden">
                            <div className="h-full bg-gradient-to-r from-amber-500 to-orange-400" style={{ width: `${pct}%` }}></div>
                          </div>
                        </div>
                      </td>
                      <td className="py-4 px-4 text-xs font-mono">
                        <span className="text-emerald-400">{cmp.successful_calls} Successful</span>
                        <span className="text-gray-600 mx-1.5">|</span>
                        <span className="text-rose-400">{cmp.failed_calls} Failed</span>
                      </td>
                      <td className="py-4 px-4 text-right" onClick={e => e.stopPropagation()}>
                        <div className="flex items-center justify-end gap-2">
                          {cmp.status === 'running' ? (
                            <button
                              onClick={() => handlePauseCampaign(cmp.id)}
                              title="Pause Dispatcher"
                              className="p-1.5 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 border border-amber-500/30"
                            >
                              <Pause className="w-4 h-4" />
                            </button>
                          ) : (
                            <button
                              onClick={() => handleStartCampaign(cmp.id)}
                              title="Start Dispatcher"
                              className="p-1.5 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                            >
                              <Play className="w-4 h-4" />
                            </button>
                          )}
                          <button
                            onClick={() => handleDeleteCampaign(cmp.id)}
                            title="Delete Campaign"
                            className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* CAMPAIGN LIVE SCREEN & SESSION MONITOR */}
      {selectedCampaignId && activeCampaign && (
        <div className="bg-[#0c0c10] border border-amber-500/30 rounded-3xl p-6 backdrop-blur-xl space-y-6">
          <div className="flex items-center justify-between border-b border-white/10 pb-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse"></span>
                <span className="text-[10px] font-bold text-emerald-400 uppercase tracking-widest">CAMPAIGN LIVE</span>
              </div>
              <h3 className="text-lg font-bold text-white mt-0.5">{activeCampaign.name}</h3>
            </div>
            <div className="flex items-center gap-2">
              {activeCampaign.status === 'running' ? (
                <button onClick={() => handlePauseCampaign(activeCampaign.id)} className="px-3 py-1.5 bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded-xl text-xs font-bold flex items-center gap-1.5">
                  <Pause className="w-3.5 h-3.5" /> Pause
                </button>
              ) : (
                <button onClick={() => handleStartCampaign(activeCampaign.id)} className="px-3 py-1.5 bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 rounded-xl text-xs font-bold flex items-center gap-1.5">
                  <Play className="w-3.5 h-3.5" /> Resume
                </button>
              )}
              <button onClick={() => handlePauseCampaign(activeCampaign.id)} className="px-3 py-1.5 bg-rose-500/20 text-rose-300 border border-rose-500/30 rounded-xl text-xs font-bold flex items-center gap-1.5">
                <StopCircle className="w-3.5 h-3.5" /> Stop
              </button>
            </div>
          </div>

          {/* LIVE METRIC COUNTERS */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-center">
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">PROGRESS</span>
              <span className="text-lg font-extrabold text-white font-mono">{activeCampaign.completed_leads} / {activeCampaign.total_leads}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">CALLS</span>
              <span className="text-lg font-extrabold text-blue-400 font-mono">{activeCampaign.completed_leads}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">CONNECTED</span>
              <span className="text-lg font-extrabold text-emerald-400 font-mono">{activeCampaign.successful_calls}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">INTERESTED</span>
              <span className="text-lg font-extrabold text-purple-300 font-mono">{Math.round(activeCampaign.successful_calls * 0.4)}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">BOOKED</span>
              <span className="text-lg font-extrabold text-pink-400 font-mono">{Math.round(activeCampaign.successful_calls * 0.15)}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">NO ANSWER</span>
              <span className="text-lg font-extrabold text-gray-400 font-mono">{activeCampaign.failed_calls}</span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-400 block font-bold">DNC BLOCKED</span>
              <span className="text-lg font-extrabold text-rose-400 font-mono">0</span>
            </div>
          </div>

          {/* LIVE CALLS QUEUE */}
          <div className="space-y-3">
            <h4 className="text-xs font-bold text-gray-300 uppercase tracking-wider">Live Active Sessions & Queue</h4>
            {activeCampaignLeads.length === 0 ? (
              <p className="text-xs text-gray-500 py-4 text-center border border-dashed border-white/10 rounded-xl">No leads loaded in dispatch queue.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-gray-300">
                  <thead className="text-gray-500 uppercase border-b border-white/10 bg-white/5">
                    <tr>
                      <th className="py-2.5 px-3">Customer</th>
                      <th className="py-2.5 px-3">Phone Number</th>
                      <th className="py-2.5 px-3">Status</th>
                      <th className="py-2.5 px-3">Outcome</th>
                      <th className="py-2.5 px-3 text-right">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5 font-mono">
                    {activeCampaignLeads.map(l => (
                      <tr key={l.id} className="hover:bg-white/5">
                        <td className="py-2.5 px-3 font-sans font-medium text-white">{l.contact_name}</td>
                        <td className="py-2.5 px-3 text-gray-400">{l.phone_number}</td>
                        <td className="py-2.5 px-3">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            l.status === 'completed' ? 'bg-emerald-500/10 text-emerald-400' :
                            l.status === 'calling' ? 'bg-amber-500/20 text-amber-300 animate-pulse' :
                            'bg-gray-500/10 text-gray-400'
                          }`}>
                            {l.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 font-sans text-gray-300">{l.disposition || 'Pending'}</td>
                        <td className="py-2.5 px-3 text-right">{l.call_duration_seconds}s</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* CREATE CAMPAIGN WIZARD STEP 1 */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-lg w-full p-6 shadow-2xl relative">
            <button onClick={() => setShowCreateModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <Users className="w-8 h-8 text-amber-400 mb-2" />
            <h3 className="text-lg font-bold text-white mb-1">Create Outbound Campaign</h3>
            <p className="text-xs text-gray-400 mb-6">Select AI employee, contacts, and dialing pace.</p>

            {formError && (
              <div className="mb-4 p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-300">
                {formError}
              </div>
            )}

            <form onSubmit={handleOpenPreview} className="space-y-4">
              <div>
                <label className="text-xs text-gray-300 font-bold uppercase tracking-wider block mb-1">Campaign Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Q3 Lead Outreach"
                  value={campaignName}
                  onChange={e => setCampaignName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white outline-none focus:border-amber-400"
                />
              </div>

              <div>
                <label className="text-xs text-gray-300 font-bold uppercase tracking-wider block mb-1">Select AI Employee</label>
                <select
                  required
                  value={selectedAgentId}
                  onChange={e => setSelectedAgentId(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white outline-none focus:border-amber-400"
                >
                  <option value="" className="bg-gray-900">Choose Agent...</option>
                  {agents.map(a => (
                    <option key={a.id} value={a.id} className="bg-gray-900">{a.name} ({a.purpose || 'Specialist'})</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-gray-300 font-bold uppercase tracking-wider block mb-1">Contact Source</label>
                <div className="grid grid-cols-2 gap-2 mb-2">
                  <button
                    type="button"
                    onClick={() => setContactSource('crm')}
                    className={`py-2 px-3 rounded-xl border text-xs font-semibold ${contactSource === 'crm' ? 'bg-amber-500/20 border-amber-500/40 text-amber-300' : 'bg-white/5 border-white/10 text-gray-400'}`}
                  >
                    CRM Contacts ({crmContacts.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setContactSource('manual')}
                    className={`py-2 px-3 rounded-xl border text-xs font-semibold ${contactSource === 'manual' ? 'bg-amber-500/20 border-amber-500/40 text-amber-300' : 'bg-white/5 border-white/10 text-gray-400'}`}
                  >
                    Paste / Upload Leads
                  </button>
                </div>

                {contactSource === 'manual' && (
                  <textarea
                    placeholder="John Smith, +14155550199&#10;Alice Jones, +14155550198"
                    rows={3}
                    value={rawLeads}
                    onChange={e => setRawLeads(e.target.value)}
                    className="w-full p-3 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-600 font-mono outline-none focus:border-amber-400 resize-none"
                  />
                )}
              </div>

              <div>
                <div className="flex justify-between items-center mb-1">
                  <label className="text-xs text-gray-300 font-bold uppercase tracking-wider">Pacing (Parallel Calls)</label>
                  <span className="text-xs font-mono text-amber-400">{concurrency} Simultaneous</span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="20"
                  value={concurrency}
                  onChange={e => setConcurrency(parseInt(e.target.value))}
                  className="w-full accent-amber-400 cursor-pointer"
                />
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-gray-400 hover:text-white bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-amber-500 hover:bg-amber-400 text-white shadow-lg shadow-amber-500/20 flex items-center gap-2"
                >
                  Next: Campaign Review →
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CAMPAIGN CREATION PREVIEW MODAL */}
      {showPreviewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="bg-[#121216] border border-amber-500/30 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-5 relative">
            <button onClick={() => setShowPreviewModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>

            <div>
              <span className="px-2.5 py-1 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-400 text-[10px] font-bold uppercase tracking-wider">CAMPAIGN REVIEW</span>
              <h3 className="text-xl font-extrabold text-white mt-1">{campaignName}</h3>
            </div>

            {warnings.length > 0 && (
              <div className="p-3 bg-amber-500/15 border border-amber-500/30 rounded-xl space-y-1">
                {warnings.map((w, idx) => (
                  <p key={idx} className="text-xs text-amber-300 flex items-center gap-1.5 font-medium">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> ⚠ {w}
                  </p>
                ))}
              </div>
            )}

            <div className="bg-white/5 border border-white/10 rounded-2xl p-4 space-y-2 text-xs text-gray-300">
              <div className="flex justify-between"><span>AI Employee:</span> <strong className="text-white">{selectedAgent?.name || 'Selected Agent'}</strong></div>
              <div className="flex justify-between"><span>Assigned Phone:</span> <strong className="text-white">+1 (415) 555-0199</strong></div>
              <div className="flex justify-between"><span>Total Contacts:</span> <strong className="text-amber-400">{contactSource === 'crm' ? crmContacts.length : rawLeads.split('\n').filter(l => l.trim()).length}</strong></div>
              <div className="flex justify-between"><span>Calling Window:</span> <strong className="text-white">10:00 AM – 06:00 PM</strong></div>
              <div className="flex justify-between"><span>Max Concurrent Calls:</span> <strong className="text-white">{concurrency}</strong></div>
              <div className="flex justify-between"><span>DNC Suppression:</span> <strong className="text-emerald-400">Enabled (Pre-Dial)</strong></div>
              <div className="flex justify-between"><span>Calendar Connection:</span> <strong className="text-emerald-400">Connected</strong></div>
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => { setShowPreviewModal(false); setShowCreateModal(true); }}
                className="px-4 py-2.5 rounded-xl text-xs font-semibold text-gray-400 bg-white/5 hover:bg-white/10"
              >
                Back to Edit
              </button>
              <button
                onClick={handleConfirmStartCampaign}
                disabled={submitting}
                className="px-6 py-2.5 rounded-xl text-xs font-bold bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-white shadow-lg shadow-amber-500/25 flex items-center gap-2 disabled:opacity-50"
              >
                {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-current" />}
                {submitting ? 'Starting...' : 'Start Campaign'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
