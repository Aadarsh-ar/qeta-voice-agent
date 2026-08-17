"use client";

import { useState, useEffect } from 'react';
import {
  Users, Search, Filter, Plus, ChevronRight, Star, Phone, Mail, Building,
  Clock, FileText, CheckCircle2, X, Loader2, Trash2, ArrowRight, MessageSquare
} from 'lucide-react';

interface CRMProfile {
  id: string;
  phone_number: string;
  full_name: string;
  email?: string;
  company_name?: string;
  lead_score: number;
  stage: 'lead' | 'contacted' | 'demo_scheduled' | 'negotiation' | 'closed_won' | 'closed_lost';
  memory_summary?: string;
  custom_fields?: any;
  created_at: string;
  updated_at: string;
}

interface Activity {
  id: string;
  activity_type: string;
  title: string;
  description?: string;
  created_at: string;
}

const STAGES = [
  { id: 'lead', title: 'New Leads', color: 'from-blue-500/20 to-cyan-500/10 border-blue-500/30 text-blue-400' },
  { id: 'contacted', title: 'Contacted', color: 'from-indigo-500/20 to-purple-500/10 border-indigo-500/30 text-indigo-400' },
  { id: 'demo_scheduled', title: 'Demo Scheduled', color: 'from-amber-500/20 to-orange-500/10 border-amber-500/30 text-amber-400' },
  { id: 'negotiation', title: 'Negotiation', color: 'from-purple-500/20 to-pink-500/10 border-purple-500/30 text-purple-400' },
  { id: 'closed_won', title: 'Closed Won', color: 'from-emerald-500/20 to-teal-500/10 border-emerald-500/30 text-emerald-400' }
];

export default function CRMManager() {
  const [profiles, setProfiles] = useState<CRMProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedProfile, setSelectedProfile] = useState<CRMProfile | null>(null);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [showAddModal, setShowAddModal] = useState(false);
  const [newNote, setNewNote] = useState('');

  // Add Form state
  const [phone, setPhone] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [company, setCompany] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchProfiles();
  }, [searchQuery]);

  const fetchProfiles = async () => {
    try {
      const url = searchQuery ? `/api/crm/profiles?search=${encodeURIComponent(searchQuery)}` : '/api/crm/profiles';
      const res = await fetch(url);
      const data = await res.json();
      if (data.profiles) setProfiles(data.profiles);
    } catch (e) {
      console.error("Failed to fetch CRM profiles:", e);
    } finally {
      setLoading(false);
    }
  };

  const fetchProfileDetails = async (id: string) => {
    try {
      const res = await fetch(`/api/crm/profiles/${id}`);
      const data = await res.json();
      if (data.profile) setSelectedProfile(data.profile);
      if (data.activities) setActivities(data.activities);
    } catch (e) {
      console.error("Failed to fetch profile details:", e);
    }
  };

  const handleCreateProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!phone) return;
    setSubmitting(true);
    try {
      const res = await fetch('/api/crm/profiles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phoneNumber: phone,
          fullName: fullName || "New Prospect",
          email,
          companyName: company,
          stage: 'lead'
        })
      });
      if (res.ok) {
        setShowAddModal(false);
        setPhone(''); setFullName(''); setEmail(''); setCompany('');
        fetchProfiles();
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleStageChange = async (profileId: string, newStage: string) => {
    try {
      await fetch(`/api/crm/profiles/${profileId}/stage`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ stage: newStage })
      });
      fetchProfiles();
      if (selectedProfile && selectedProfile.id === profileId) {
        fetchProfileDetails(profileId);
      }
    } catch (e) {
      console.error("Failed to update stage:", e);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedProfile || !newNote.trim()) return;
    try {
      await fetch(`/api/crm/profiles/${selectedProfile.id}/notes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note: newNote })
      });
      setNewNote('');
      fetchProfileDetails(selectedProfile.id);
    } catch (e) {
      console.error("Failed to add note:", e);
    }
  };

  const handleDeleteProfile = async (id: string) => {
    try {
      await fetch(`/api/crm/profiles/${id}`, { method: 'DELETE' });
      setSelectedProfile(null);
      fetchProfiles();
    } catch (e) {
      console.error("Failed to delete profile:", e);
    }
  };

  const getScoreBadge = (score: number) => {
    if (score >= 75) return <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 text-[11px] font-semibold flex items-center gap-1"><Star className="w-3 h-3 fill-emerald-400" /> {score} High Interest</span>;
    if (score >= 40) return <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-400 border border-amber-500/30 text-[11px] font-semibold flex items-center gap-1"><Star className="w-3 h-3 fill-amber-400" /> {score} Medium</span>;
    return <span className="px-2 py-0.5 rounded-full bg-gray-500/20 text-gray-400 border border-gray-500/30 text-[11px] font-semibold flex items-center gap-1"><Star className="w-3 h-3" /> {score} New</span>;
  };

  return (
    <div className="w-full max-w-7xl mx-auto space-y-6">
      
      {/* HEADER & CONTROLS */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl shadow-2xl">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Users className="w-5 h-5 text-teal-400" /> Enterprise Lead Pipeline & CRM Brain
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Automated customer memory summaries, lead scoring, and pipeline stage management.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
            <input
              type="text"
              placeholder="Search leads, phone, company..."
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              className="pl-9 pr-4 py-2 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-500 outline-none focus:border-teal-400 w-64"
            />
          </div>

          <button
            onClick={() => setShowAddModal(true)}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-teal-500 to-emerald-500 hover:from-teal-400 hover:to-emerald-400 text-white font-semibold text-xs shadow-lg shadow-teal-500/20 flex items-center gap-1.5 transition-all"
          >
            <Plus className="w-4 h-4" /> Add Prospect
          </button>
        </div>
      </div>

      {/* KANBAN PIPELINE BOARD */}
      {loading ? (
        <div className="flex items-center justify-center py-20 text-gray-400 text-sm gap-2">
          <Loader2 className="w-5 h-5 animate-spin text-teal-400" /> Loading CRM Pipeline...
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {STAGES.map(stage => {
            const stageProfiles = profiles.filter(p => p.stage === stage.id);

            return (
              <div key={stage.id} className="bg-[#0c0c10] border border-white/10 rounded-2xl p-4 flex flex-col h-[650px] shadow-xl">
                {/* Column Header */}
                <div className={`p-3 rounded-xl bg-gradient-to-br ${stage.color} border mb-3 flex items-center justify-between`}>
                  <span className="text-xs font-bold uppercase tracking-wider">{stage.title}</span>
                  <span className="px-2 py-0.5 rounded-full bg-black/40 text-[11px] font-mono">{stageProfiles.length}</span>
                </div>

                {/* Lead Cards List */}
                <div className="flex-1 overflow-y-auto space-y-3 pr-1 custom-scrollbar">
                  {stageProfiles.length === 0 ? (
                    <div className="h-32 flex items-center justify-center border border-dashed border-white/5 rounded-xl text-gray-600 text-xs">
                      No Leads
                    </div>
                  ) : (
                    stageProfiles.map(p => (
                      <div
                        key={p.id}
                        onClick={() => { setSelectedProfile(p); fetchProfileDetails(p.id); }}
                        className="p-4 bg-white/5 hover:bg-white/10 border border-white/10 hover:border-teal-500/40 rounded-xl cursor-pointer transition-all duration-200 space-y-2 group shadow-md"
                      >
                        <div className="flex items-start justify-between">
                          <div>
                            <h4 className="text-sm font-semibold text-white group-hover:text-teal-300 transition-colors">{p.full_name}</h4>
                            <p className="text-xs text-gray-400 flex items-center gap-1 mt-0.5 font-mono"><Phone className="w-3 h-3" /> {p.phone_number}</p>
                          </div>
                        </div>

                        {p.company_name && (
                          <p className="text-xs text-gray-400 flex items-center gap-1"><Building className="w-3 h-3 text-gray-500" /> {p.company_name}</p>
                        )}

                        <div className="pt-1 flex items-center justify-between border-t border-white/5">
                          {getScoreBadge(p.lead_score)}
                          <ChevronRight className="w-4 h-4 text-gray-500 group-hover:text-teal-400 group-hover:translate-x-0.5 transition-all" />
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* LEAD PROFILE DRAWER MODAL */}
      {selectedProfile && (
        <div className="fixed inset-0 z-50 flex items-center justify-end p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-lg w-full h-[90vh] p-6 shadow-2xl flex flex-col relative animate-in slide-in-from-right duration-300">
            <button onClick={() => setSelectedProfile(null)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>

            {/* Profile Header */}
            <div className="border-b border-white/10 pb-4 mb-4">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-teal-500 to-emerald-600 flex items-center justify-center text-white font-bold text-lg shadow-lg">
                  {selectedProfile.full_name[0]?.toUpperCase() || 'P'}
                </div>
                <div>
                  <h3 className="text-lg font-bold text-white">{selectedProfile.full_name}</h3>
                  <p className="text-xs text-gray-400 font-mono">{selectedProfile.phone_number}</p>
                </div>
              </div>

              {/* Stage Move Controls */}
              <div className="mt-4 flex items-center justify-between bg-white/5 p-2 rounded-xl border border-white/10">
                <span className="text-xs text-gray-400 font-medium">Pipeline Stage:</span>
                <select
                  value={selectedProfile.stage}
                  onChange={e => handleStageChange(selectedProfile.id, e.target.value)}
                  className="px-3 py-1 bg-gray-900 border border-white/10 rounded-lg text-xs text-teal-300 font-semibold outline-none cursor-pointer"
                >
                  {STAGES.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
                </select>
              </div>
            </div>

            {/* AI Memory Summary */}
            <div className="mb-4 p-4 bg-gradient-to-br from-teal-500/10 to-emerald-500/5 border border-teal-500/20 rounded-2xl">
              <h4 className="text-xs font-bold text-teal-300 uppercase tracking-wider flex items-center gap-1.5 mb-2">
                🧠 AI Customer Memory Summary
              </h4>
              <p className="text-xs text-gray-300 whitespace-pre-line leading-relaxed">
                {selectedProfile.memory_summary || "No conversation memory logged yet. Complete an AI Voice session with this lead to build automatic memory."}
              </p>
            </div>

            {/* Activity Timeline */}
            <div className="flex-1 overflow-y-auto space-y-3 mb-4 custom-scrollbar">
              <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider">Activity Timeline</h4>
              {activities.length === 0 ? (
                <p className="text-xs text-gray-500 py-4 text-center">No logged activities.</p>
              ) : (
                activities.map(a => (
                  <div key={a.id} className="p-3 bg-white/5 border border-white/5 rounded-xl text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-white">{a.title}</span>
                      <span className="text-[10px] text-gray-500">{new Date(a.created_at).toLocaleDateString()}</span>
                    </div>
                    {a.description && <p className="text-gray-400 text-[11px]">{a.description}</p>}
                  </div>
                ))
              )}
            </div>

            {/* Add Team Note Form */}
            <form onSubmit={handleAddNote} className="space-y-2 border-t border-white/10 pt-4">
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Add internal team note..."
                  value={newNote}
                  onChange={e => setNewNote(e.target.value)}
                  className="flex-1 px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-xs text-white outline-none focus:border-teal-400"
                />
                <button type="submit" className="px-3 py-2 bg-teal-500 hover:bg-teal-400 text-white rounded-xl text-xs font-bold">
                  Save Note
                </button>
              </div>

              <button
                type="button"
                onClick={() => handleDeleteProfile(selectedProfile.id)}
                className="w-full py-2 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 text-xs font-semibold rounded-xl border border-rose-500/30 flex items-center justify-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" /> Delete Prospect Profile
              </button>
            </form>
          </div>
        </div>
      )}

      {/* CREATE NEW PROSPECT MODAL */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative">
            <button onClick={() => setShowAddModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <Users className="w-8 h-8 text-teal-400 mb-2" />
            <h3 className="text-base font-bold text-white mb-4">Add New CRM Prospect</h3>

            <form onSubmit={handleCreateProfile} className="space-y-3 text-xs">
              <div>
                <label className="text-gray-400 font-medium block mb-1">Phone Number *</label>
                <input
                  type="text"
                  required
                  placeholder="+919391536082"
                  value={phone}
                  onChange={e => setPhone(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400 font-mono"
                />
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1">Full Name</label>
                <input
                  type="text"
                  placeholder="e.g. John Doe"
                  value={fullName}
                  onChange={e => setFullName(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                />
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1">Email Address</label>
                <input
                  type="email"
                  placeholder="john@company.com"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                />
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1">Company Name</label>
                <input
                  type="text"
                  placeholder="Acme Corp"
                  value={company}
                  onChange={e => setCompany(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowAddModal(false)} className="px-3 py-1.5 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                <button type="submit" disabled={submitting || !phone} className="px-4 py-1.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-white font-bold disabled:opacity-50">
                  {submitting ? 'Creating...' : 'Create Lead'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
