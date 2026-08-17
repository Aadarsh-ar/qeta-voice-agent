"use client";

import { useState, useEffect, useCallback } from 'react';
import {
  Phone, Clock, Calendar, CheckCircle2, XCircle, RefreshCw,
  Loader2, ChevronDown, Pencil, Trash2, Plus, Filter, AlertTriangle,
  PhoneCall, TimerOff, UserX, ArrowUpCircle
} from 'lucide-react';

interface FollowUp {
  id: string;
  contact_id: string;
  organization_id: string;
  agent_id: string;
  campaign_id?: string;
  source_call_id?: string;
  scheduled_at: string;
  timezone: string;
  reason?: string;
  status: string;
  attempt_number: number;
  created_by: string;
  customer_requested: number;
  created_at: string;
  updated_at?: string;
}

const STATUS_COLORS: Record<string, string> = {
  SCHEDULED: 'text-blue-300 bg-blue-500/10 border-blue-500/20',
  RESCHEDULED: 'text-yellow-300 bg-yellow-500/10 border-yellow-500/20',
  IN_PROGRESS: 'text-purple-300 bg-purple-500/10 border-purple-500/20',
  COMPLETED: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/20',
  FAILED: 'text-red-300 bg-red-500/10 border-red-500/20',
  CANCELLED: 'text-gray-400 bg-white/5 border-white/10',
  DO_NOT_CONTACT: 'text-rose-300 bg-rose-500/10 border-rose-500/20',
};

const STATUS_ICONS: Record<string, React.ReactNode> = {
  SCHEDULED: <Clock className="w-3 h-3" />,
  RESCHEDULED: <RefreshCw className="w-3 h-3" />,
  IN_PROGRESS: <PhoneCall className="w-3 h-3" />,
  COMPLETED: <CheckCircle2 className="w-3 h-3" />,
  FAILED: <AlertTriangle className="w-3 h-3" />,
  CANCELLED: <XCircle className="w-3 h-3" />,
  DO_NOT_CONTACT: <UserX className="w-3 h-3" />,
};

export default function FollowUpsManager() {
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [rescheduleId, setRescheduleId] = useState<string | null>(null);
  const [rescheduleDate, setRescheduleDate] = useState('');
  const [rescheduleTime, setRescheduleTime] = useState('');
  const [rescheduleLoading, setRescheduleLoading] = useState(false);
  const [cancelLoading, setCancelLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchFollowUps = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/followups');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setFollowUps(data.followUps || []);
    } catch (e: any) {
      setError(e.message || 'Failed to load follow-ups');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchFollowUps();
    const interval = setInterval(fetchFollowUps, 30000);
    return () => clearInterval(interval);
  }, [fetchFollowUps]);

  const handleCancel = async (id: string) => {
    if (!confirm('Cancel this follow-up call?')) return;
    setCancelLoading(id);
    try {
      const res = await fetch(`/api/v1/followups/${id}`, { method: 'DELETE' });
      if (res.ok) {
        setFollowUps(prev => prev.map(fw => fw.id === id ? { ...fw, status: 'CANCELLED' } : fw));
      }
    } catch (e) {
      alert('Failed to cancel follow-up.');
    } finally {
      setCancelLoading(null);
    }
  };

  const handleReschedule = async () => {
    if (!rescheduleId || !rescheduleDate || !rescheduleTime) return;
    setRescheduleLoading(true);
    const scheduled_at = `${rescheduleDate}T${rescheduleTime}:00`;
    try {
      const res = await fetch(`/api/v1/followups/${rescheduleId}/reschedule`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scheduled_at, timezone: 'Asia/Kolkata' })
      });
      if (res.ok) {
        setFollowUps(prev => prev.map(fw => fw.id === rescheduleId
          ? { ...fw, scheduled_at, status: 'RESCHEDULED' }
          : fw
        ));
        setRescheduleId(null);
        setRescheduleDate('');
        setRescheduleTime('');
      }
    } catch (e) {
      alert('Failed to reschedule follow-up.');
    } finally {
      setRescheduleLoading(false);
    }
  };

  const filtered = statusFilter === 'ALL'
    ? followUps
    : followUps.filter(fw => fw.status === statusFilter);

  const counts = followUps.reduce((acc, fw) => {
    acc[fw.status] = (acc[fw.status] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  const formatDateTime = (iso: string) => {
    try {
      return new Date(iso).toLocaleString('en-IN', {
        day: '2-digit', month: 'short', year: 'numeric',
        hour: '2-digit', minute: '2-digit'
      });
    } catch { return iso; }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Follow-up Queue</h2>
          <p className="text-sm text-gray-400 mt-0.5">
            Manage scheduled callbacks and AI-driven follow-up calls
          </p>
        </div>
        <button
          onClick={fetchFollowUps}
          className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-400 hover:text-white transition-all"
        >
          <RefreshCw className="w-4 h-4" />
        </button>
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { label: 'Scheduled', key: 'SCHEDULED', icon: <Clock className="w-4 h-4 text-blue-400" />, color: 'text-blue-300' },
          { label: 'Completed', key: 'COMPLETED', icon: <CheckCircle2 className="w-4 h-4 text-emerald-400" />, color: 'text-emerald-300' },
          { label: 'Failed', key: 'FAILED', icon: <AlertTriangle className="w-4 h-4 text-red-400" />, color: 'text-red-300' },
          { label: 'DNC', key: 'DO_NOT_CONTACT', icon: <UserX className="w-4 h-4 text-rose-400" />, color: 'text-rose-300' },
        ].map(({ label, key, icon, color }) => (
          <button
            key={key}
            onClick={() => setStatusFilter(statusFilter === key ? 'ALL' : key)}
            className={`p-4 rounded-2xl border bg-white/5 hover:bg-white/8 transition-all text-left ${
              statusFilter === key ? 'border-indigo-500/40 bg-indigo-500/10' : 'border-white/10'
            }`}
          >
            <div className="flex items-center gap-2 mb-1">{icon}<span className="text-xs text-gray-400">{label}</span></div>
            <p className={`text-2xl font-bold ${color}`}>{counts[key] || 0}</p>
          </button>
        ))}
      </div>

      {/* Filter bar */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-gray-500 mr-1">Filter:</span>
        {['ALL', 'SCHEDULED', 'RESCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'CANCELLED'].map(s => (
          <button
            key={s}
            onClick={() => setStatusFilter(s)}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-all ${
              statusFilter === s
                ? 'bg-indigo-500/20 border-indigo-500/40 text-indigo-300'
                : 'bg-white/5 border-white/10 text-gray-400 hover:text-white'
            }`}
          >
            {s === 'ALL' ? `All (${followUps.length})` : s}
          </button>
        ))}
      </div>

      {/* Content */}
      {loading ? (
        <div className="flex items-center justify-center h-40">
          <Loader2 className="w-6 h-6 text-indigo-400 animate-spin" />
        </div>
      ) : error ? (
        <div className="p-6 rounded-2xl border border-red-500/20 bg-red-500/5 text-center">
          <AlertTriangle className="w-8 h-8 text-red-400 mx-auto mb-2" />
          <p className="text-sm text-red-300">{error}</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="p-10 rounded-2xl border border-white/10 bg-white/5 text-center">
          <TimerOff className="w-10 h-10 text-gray-600 mx-auto mb-3" />
          <p className="text-sm text-gray-400">No follow-ups {statusFilter !== 'ALL' ? `with status "${statusFilter}"` : 'found'}</p>
          <p className="text-xs text-gray-600 mt-1">Follow-ups are auto-created when a customer requests a callback during an AI call.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map(fw => (
            <div
              key={fw.id}
              className="p-4 rounded-2xl border border-white/10 bg-white/5 hover:bg-white/8 transition-all"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-2">
                    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${STATUS_COLORS[fw.status] || 'text-gray-400 bg-white/5 border-white/10'}`}>
                      {STATUS_ICONS[fw.status]} {fw.status}
                    </span>
                    {fw.customer_requested === 1 && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border bg-violet-500/10 border-violet-500/20 text-violet-300">
                        <ArrowUpCircle className="w-2.5 h-2.5" /> Customer Requested
                      </span>
                    )}
                    <span className="text-xs text-gray-500">Attempt #{fw.attempt_number}</span>
                  </div>

                  <div className="flex items-center gap-1.5 text-sm text-white font-medium mb-1">
                    <Calendar className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                    {formatDateTime(fw.scheduled_at)}
                    <span className="text-xs text-gray-500">({fw.timezone})</span>
                  </div>

                  {fw.reason && (
                    <p className="text-xs text-gray-400 mt-1 line-clamp-1">
                      <span className="text-gray-500">Reason:</span> {fw.reason}
                    </p>
                  )}

                  <p className="text-[10px] text-gray-600 mt-1.5">
                    ID: {fw.id} · Created by: {fw.created_by === 'AI' ? '🤖 AI Agent' : fw.created_by}
                  </p>
                </div>

                {/* Actions */}
                {(fw.status === 'SCHEDULED' || fw.status === 'RESCHEDULED') && (
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      onClick={() => {
                        setRescheduleId(fw.id);
                        const dt = new Date(fw.scheduled_at);
                        setRescheduleDate(dt.toISOString().split('T')[0]);
                        setRescheduleTime(dt.toTimeString().slice(0, 5));
                      }}
                      className="p-2 rounded-lg bg-white/5 hover:bg-indigo-500/20 border border-white/10 hover:border-indigo-500/30 text-gray-400 hover:text-indigo-300 transition-all"
                      title="Reschedule"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleCancel(fw.id)}
                      disabled={cancelLoading === fw.id}
                      className="p-2 rounded-lg bg-white/5 hover:bg-red-500/20 border border-white/10 hover:border-red-500/30 text-gray-400 hover:text-red-300 transition-all"
                      title="Cancel"
                    >
                      {cancelLoading === fw.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                )}
              </div>

              {/* Reschedule Inline Form */}
              {rescheduleId === fw.id && (
                <div className="mt-3 pt-3 border-t border-white/10 flex items-center gap-2 flex-wrap">
                  <input
                    type="date"
                    value={rescheduleDate}
                    onChange={e => setRescheduleDate(e.target.value)}
                    className="bg-white/5 border border-white/15 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500/50"
                  />
                  <input
                    type="time"
                    value={rescheduleTime}
                    onChange={e => setRescheduleTime(e.target.value)}
                    className="bg-white/5 border border-white/15 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500/50"
                  />
                  <button
                    onClick={handleReschedule}
                    disabled={rescheduleLoading}
                    className="px-4 py-1.5 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/30 text-indigo-300 text-xs font-medium transition-all flex items-center gap-1.5"
                  >
                    {rescheduleLoading ? <Loader2 className="w-3 h-3 animate-spin" /> : <CheckCircle2 className="w-3 h-3" />}
                    Confirm
                  </button>
                  <button
                    onClick={() => setRescheduleId(null)}
                    className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-400 text-xs transition-all"
                  >
                    Cancel
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
