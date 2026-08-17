"use client";

import { useState, useEffect } from 'react';
import { useUser, UserButton } from '@clerk/nextjs';
import { Search, Bell, X, Bot, Contact, Calendar, PhoneCall, Megaphone, FileText, CheckCircle, AlertTriangle, Sparkles } from 'lucide-react';

interface SearchResult {
  type: 'agent' | 'contact' | 'call' | 'appointment' | 'campaign' | 'knowledge';
  id: string;
  title: string;
  subtitle: string;
  actionKey: string;
}

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  type: string;
  link_to?: string;
  is_read: number;
  created_at: string;
}

interface GlobalHeaderProps {
  onNavigate: (tab: string, subId?: string) => void;
}

export default function GlobalHeader({ onNavigate }: GlobalHeaderProps) {
  const { user } = useUser();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [showSearchModal, setShowSearchModal] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notifLoading, setNotifLoading] = useState(false);

  const unreadCount = notifications.filter(n => !n.is_read).length;

  const fetchNotifications = async () => {
    try {
      const res = await fetch('/api/v1/notifications?limit=20');
      if (res.ok) {
        const data = await res.json();
        setNotifications(data.notifications || []);
      }
    } catch (e) { /* silent fail */ }
  };

  useEffect(() => {
    fetchNotifications();
    const interval = setInterval(fetchNotifications, 30000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!query.trim()) {
      setResults([]);
      setIsSearching(false);
      return;
    }

    setIsSearching(true);
    const timer = setTimeout(async () => {
      try {
        const [aRes, cRes, pRes] = await Promise.all([
          fetch('/api/agents').then(r => r.json()).catch(() => ({ agents: [] })),
          fetch('/api/crm/profiles').then(r => r.json()).catch(() => ({ profiles: [] })),
          fetch('/api/appointments').then(r => r.json()).catch(() => ([]))
        ]);

        const searchLower = query.toLowerCase();
        const found: SearchResult[] = [];

        // Search Agents
        if (aRes.agents && Array.isArray(aRes.agents)) {
          aRes.agents.forEach((a: any) => {
            if (a.name?.toLowerCase().includes(searchLower) || a.purpose?.toLowerCase().includes(searchLower)) {
              found.push({
                type: 'agent',
                id: a.id,
                title: a.name,
                subtitle: `AI Employee • ${a.purpose || 'Agent'}`,
                actionKey: `agent_${a.id}`
              });
            }
          });
        }

        // Search CRM Contacts
        if (cRes.profiles && Array.isArray(cRes.profiles)) {
          cRes.profiles.forEach((c: any) => {
            if (c.full_name?.toLowerCase().includes(searchLower) || c.phone_number?.includes(searchLower) || c.email?.toLowerCase().includes(searchLower)) {
              found.push({
                type: 'contact',
                id: c.id,
                title: c.full_name || c.phone_number,
                subtitle: `Customer Contact • ${c.stage || 'Lead'}`,
                actionKey: 'crm'
              });
            }
          });
        }

        // Search Appointments
        if (Array.isArray(pRes)) {
          pRes.forEach((app: any) => {
            if (app.guest_name?.toLowerCase().includes(searchLower) || app.guest_phone?.includes(searchLower)) {
              found.push({
                type: 'appointment',
                id: String(app.id),
                title: `${app.guest_name} Booking`,
                subtitle: `${app.date} at ${app.time}`,
                actionKey: 'appointments'
              });
            }
          });
        }

        setResults(found);
      } catch (e) {
        console.error("Search error:", e);
      } finally {
        setIsSearching(false);
      }
    }, 250);

    return () => clearTimeout(timer);
  }, [query]);

  const handleSelectResult = (item: SearchResult) => {
    setShowSearchModal(false);
    setQuery('');
    if (item.type === 'agent') {
      onNavigate('agents', item.id);
    } else if (item.type === 'contact') {
      onNavigate('crm');
    } else if (item.type === 'appointment') {
      onNavigate('appointments');
    }
  };

  const markAllRead = async () => {
    try {
      await fetch('/api/v1/notifications/read-all', { method: 'PATCH' });
      setNotifications(prev => prev.map(n => ({ ...n, is_read: 1 })));
    } catch (e) {
      // Optimistic update anyway
      setNotifications(prev => prev.map(n => ({ ...n, is_read: 1 })));
    }
  };

  const markOneRead = async (id: string) => {
    try {
      await fetch(`/api/v1/notifications/${id}/read`, { method: 'PATCH' });
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: 1 } : n));
    } catch (e) {
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: 1 } : n));
    }
  };

  return (
    <header className="w-full h-16 bg-[#09090d]/80 backdrop-blur-xl border-b border-white/10 px-4 sm:px-6 flex items-center justify-between z-30 sticky top-0">
      
      {/* GLOBAL SEARCH INPUT */}
      <div className="relative w-full max-w-md">
        <div className="relative flex items-center">
          <Search className="w-4 h-4 text-gray-400 absolute left-3.5 pointer-events-none" />
          <input
            type="text"
            placeholder="Search AI employees, contacts, calls, bookings, knowledge..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setShowSearchModal(true);
            }}
            onFocus={() => setShowSearchModal(true)}
            className="w-full bg-white/5 border border-white/10 rounded-xl pl-10 pr-8 py-2 text-xs text-white placeholder-gray-400 focus:outline-none focus:border-indigo-500/50 focus:ring-1 focus:ring-indigo-500/30 transition-all"
          />
          {query && (
            <button
              onClick={() => { setQuery(''); setResults([]); }}
              className="absolute right-2.5 text-gray-400 hover:text-white"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* SEARCH RESULTS DROPDOWN */}
        {showSearchModal && query.trim().length > 0 && (
          <div className="absolute left-0 right-0 top-12 bg-[#0c0c12] border border-white/10 rounded-2xl shadow-2xl overflow-hidden max-h-96 overflow-y-auto z-50">
            <div className="p-2.5 border-b border-white/5 text-[11px] font-semibold text-gray-400 uppercase tracking-wider flex justify-between items-center">
              <span>Search Results</span>
              {isSearching && <span className="text-indigo-400 animate-pulse">Searching...</span>}
            </div>

            {results.length === 0 && !isSearching ? (
              <div className="p-6 text-center text-xs text-gray-400">
                No matching AI employees, contacts, or bookings found for &quot;{query}&quot;.
              </div>
            ) : (
              <div className="p-1 space-y-1">
                {results.map((r, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSelectResult(r)}
                    className="w-full p-2.5 rounded-xl hover:bg-white/5 flex items-center gap-3 text-left transition-colors group"
                  >
                    <div className="p-2 rounded-lg bg-white/5 border border-white/10 group-hover:border-indigo-500/30">
                      {r.type === 'agent' && <Bot className="w-4 h-4 text-purple-400" />}
                      {r.type === 'contact' && <Contact className="w-4 h-4 text-emerald-400" />}
                      {r.type === 'appointment' && <Calendar className="w-4 h-4 text-pink-400" />}
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-white">{r.title}</p>
                      <p className="text-[11px] text-gray-400">{r.subtitle}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* NOTIFICATIONS & PROFILE ACTIONS */}
      <div className="flex items-center gap-3">
        {/* LIVE ENGINE STATUS BADGE */}
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs font-medium">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
          </span>
          Live Engine
        </div>

        {/* NOTIFICATION BELL */}
        <div className="relative">
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10 text-gray-300 hover:text-white transition-all relative"
          >
            <Bell className="w-4 h-4" />
            {unreadCount > 0 && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-500 animate-pulse"></span>
            )}
          </button>

          {/* NOTIFICATION DRAWER */}
          {showNotifications && (
            <div className="absolute right-0 top-12 w-80 sm:w-96 bg-[#0c0c12] border border-white/10 rounded-2xl shadow-2xl overflow-hidden z-50 animate-in fade-in slide-in-from-top-2 duration-200">
              <div className="p-3.5 border-b border-white/10 flex items-center justify-between bg-white/5">
                <div className="flex items-center gap-2">
                  <Bell className="w-4 h-4 text-indigo-400" />
                  <span className="text-xs font-bold text-white">Notifications</span>
                  {unreadCount > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 text-[10px] font-bold">
                      {unreadCount} new
                    </span>
                  )}
                </div>
                {unreadCount > 0 && (
                  <button
                    onClick={markAllRead}
                    className="text-[11px] text-indigo-400 hover:underline"
                  >
                    Mark all read
                  </button>
                )}
              </div>

              <div className="p-2 space-y-2 max-h-80 overflow-y-auto">
                {notifications.length === 0 && (
                  <div className="p-6 text-center">
                    <Bell className="w-8 h-8 text-gray-600 mx-auto mb-2" />
                    <p className="text-xs text-gray-500">No notifications yet</p>
                  </div>
                )}
                {notifications.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => {
                      markOneRead(n.id);
                      if (n.link_to) window.location.hash = n.link_to;
                    }}
                    className={`w-full p-3 rounded-xl border text-left transition-all ${
                      n.is_read ? 'bg-white/5 border-white/5 opacity-70' : 'bg-indigo-500/10 border-indigo-500/20'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs font-semibold text-white">{n.title}</p>
                      <span className="text-[10px] text-gray-500 whitespace-nowrap">
                        {new Date(n.created_at).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'})}
                      </span>
                    </div>
                    <p className="text-xs text-gray-300 mt-1 line-clamp-2">{n.message}</p>
                    {!n.is_read && (
                      <span className="inline-block mt-1.5 w-1.5 h-1.5 rounded-full bg-indigo-400"></span>
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* CLERK USER AUTHENTICATION PILL */}
        {user && (
          <div className="flex items-center gap-2 bg-white/5 border border-white/10 rounded-xl px-2.5 py-1 backdrop-blur-md">
            <span className="hidden md:inline-block text-xs text-gray-300 font-medium max-w-[140px] truncate">
              {user.primaryEmailAddress?.emailAddress}
            </span>
            <UserButton />
          </div>
        )}
      </div>
    </header>
  );
}
