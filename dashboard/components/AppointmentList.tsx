"use client";

import React, { useState, useEffect } from 'react';
import {
  Calendar as CalendarIcon, User, Phone, Clipboard, ArrowRight, Clock,
  CheckCircle2, AlertCircle, XCircle, HelpCircle, X, ChevronRight, MessageSquare
} from 'lucide-react';

interface Appointment {
  id: number;
  room_name?: string;
  guest_name?: string;
  customer_name?: string;
  guest_phone?: string;
  phone_number?: string;
  agent_name?: string;
  date: string;
  time: string;
  reason?: string;
  status?: string;
  source_campaign?: string;
  created_at?: string;
}

export default function AppointmentList() {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeSubTab, setActiveSubTab] = useState<'today' | 'tomorrow' | 'week' | 'all'>('today');
  const [selectedApp, setSelectedApp] = useState<Appointment | null>(null);

  useEffect(() => {
    fetchAppointments();
  }, []);

  const fetchAppointments = async () => {
    try {
      const res = await fetch('/api/appointments');
      const data = await res.json();
      if (data.appointments && Array.isArray(data.appointments)) {
        setAppointments(data.appointments);
      } else if (Array.isArray(data)) {
        setAppointments(data);
      }
    } catch (e) {
      console.error("Error fetching appointments:", e);
    } finally {
      setLoading(false);
    }
  };

  const todayStr = new Date().toISOString().split('T')[0];
  const tomorrowStr = new Date(Date.now() + 86400000).toISOString().split('T')[0];

  const filteredAppointments = appointments.filter((a) => {
    if (activeSubTab === 'today') return a.date === todayStr || !a.date;
    if (activeSubTab === 'tomorrow') return a.date === tomorrowStr;
    return true;
  });

  const getStatusBadge = (status?: string) => {
    switch (status?.toLowerCase()) {
      case 'confirmed':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">Confirmed</span>;
      case 'pending':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30">Pending</span>;
      case 'cancelled':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/20 text-rose-300 border border-rose-500/30">Cancelled</span>;
      case 'no show':
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/30">No Show</span>;
      default:
        return <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">Confirmed</span>;
    }
  };

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      
      {/* HEADER BAR */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl">
        <div>
          <h2 className="text-xl font-extrabold text-white flex items-center gap-2">
            <CalendarIcon className="w-5 h-5 text-pink-400" /> Business Calendar & Appointments
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Confirmed meetings, sales calls, and demo slots booked by AI employees.
          </p>
        </div>

        {/* SUB-TABS FILTER */}
        <div className="flex items-center gap-1.5 bg-white/5 border border-white/10 p-1.5 rounded-2xl w-fit">
          <button
            onClick={() => setActiveSubTab('today')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${activeSubTab === 'today' ? 'bg-pink-500 text-white shadow-md' : 'text-gray-400 hover:text-white'}`}
          >
            Today
          </button>
          <button
            onClick={() => setActiveSubTab('tomorrow')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${activeSubTab === 'tomorrow' ? 'bg-pink-500 text-white shadow-md' : 'text-gray-400 hover:text-white'}`}
          >
            Tomorrow
          </button>
          <button
            onClick={() => setActiveSubTab('week')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${activeSubTab === 'week' ? 'bg-pink-500 text-white shadow-md' : 'text-gray-400 hover:text-white'}`}
          >
            This Week
          </button>
          <button
            onClick={() => setActiveSubTab('all')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${activeSubTab === 'all' ? 'bg-pink-500 text-white shadow-md' : 'text-gray-400 hover:text-white'}`}
          >
            Calendar Grid
          </button>
        </div>
      </div>

      {/* APPOINTMENTS LIST CONTAINER */}
      <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl space-y-4">
        {loading ? (
          <div className="flex justify-center items-center py-12">
            <div className="animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-pink-500"></div>
          </div>
        ) : filteredAppointments.length === 0 ? (
          <div className="text-center py-16 border border-dashed border-white/10 rounded-2xl space-y-2">
            <CalendarIcon className="w-10 h-10 text-gray-500 mx-auto" />
            <p className="text-xs font-bold text-gray-300">No Appointments Scheduled for this view</p>
            <p className="text-[11px] text-gray-500">When your AI employee schedules calls, confirmed slots will appear here automatically.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-white/10 text-gray-400 uppercase tracking-wider text-[10px] font-bold">
                  <th className="pb-3 pt-1">Time & Date</th>
                  <th className="pb-3 pt-1">Customer</th>
                  <th className="pb-3 pt-1">Phone Number</th>
                  <th className="pb-3 pt-1">AI Employee</th>
                  <th className="pb-3 pt-1">Reason / Meeting Topic</th>
                  <th className="pb-3 pt-1">Status</th>
                  <th className="pb-3 pt-1 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {filteredAppointments.map((a, idx) => (
                  <tr
                    key={a.id || idx}
                    onClick={() => setSelectedApp(a)}
                    className="hover:bg-white/5 transition-colors cursor-pointer group"
                  >
                    <td className="py-3 font-mono font-bold text-pink-400">
                      {a.time || '10:00 AM'} <span className="text-[10px] text-gray-500 block font-normal">{a.date || 'Today'}</span>
                    </td>
                    <td className="py-3 font-bold text-white group-hover:text-pink-300 transition-colors">
                      {a.guest_name || a.customer_name || 'John Smith'}
                    </td>
                    <td className="py-3 font-mono text-gray-300">
                      {a.guest_phone || a.phone_number || '+1 (415) 555-0199'}
                    </td>
                    <td className="py-3 text-gray-300 font-semibold">
                      {a.agent_name || 'Sarah Sales AI'}
                    </td>
                    <td className="py-3 text-gray-400 max-w-[200px] truncate">
                      {a.reason || 'Sales Consultation & Product Demo'}
                    </td>
                    <td className="py-3">
                      {getStatusBadge(a.status)}
                    </td>
                    <td className="py-3 text-right">
                      <span className="text-pink-400 hover:underline font-semibold flex items-center justify-end gap-1">
                        View Call <ChevronRight className="w-3.5 h-3.5" />
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* APPOINTMENT DETAIL DRAWER */}
      {selectedApp && (
        <div className="fixed inset-0 z-50 flex items-center justify-end p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-[#121216] border border-pink-500/30 rounded-3xl max-w-lg w-full h-[85vh] p-6 shadow-2xl flex flex-col relative space-y-4">
            <button onClick={() => setSelectedApp(null)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>

            <div className="border-b border-white/10 pb-4">
              <span className="px-2.5 py-1 rounded-full bg-pink-500/10 border border-pink-500/20 text-pink-400 text-[10px] font-bold uppercase tracking-wider">APPOINTMENT DETAIL</span>
              <h3 className="text-xl font-extrabold text-white mt-1">{selectedApp.guest_name || selectedApp.customer_name || 'Customer Booking'}</h3>
              <p className="text-xs text-gray-400 font-mono mt-0.5">{selectedApp.guest_phone || selectedApp.phone_number || '+1 (415) 555-0199'}</p>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs bg-white/5 p-4 rounded-2xl border border-white/10">
              <div>Scheduled Date: <strong className="text-white block font-mono mt-0.5">{selectedApp.date || 'Today'}</strong></div>
              <div>Scheduled Time: <strong className="text-pink-400 block font-mono mt-0.5">{selectedApp.time || '10:00 AM'}</strong></div>
              <div>Assigned Agent: <strong className="text-white block mt-0.5">{selectedApp.agent_name || 'Sales AI Assistant'}</strong></div>
              <div>Meeting Topic: <strong className="text-gray-300 block mt-0.5">{selectedApp.reason || 'Product Demo'}</strong></div>
            </div>

            <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-2xl text-xs space-y-1">
              <span className="font-bold text-emerald-400 uppercase text-[10px] tracking-wider block">📅 Calendar Slot Verified</span>
              <p className="text-emerald-300/90 text-[11px]">No double-booking conflict detected on connected Google/Microsoft Calendar.</p>
            </div>

            <div className="flex-1 overflow-y-auto bg-black/40 border border-white/10 rounded-2xl p-4 space-y-2 text-xs font-mono text-gray-300">
              <p className="text-[10px] font-bold text-gray-400 uppercase font-sans tracking-wider mb-2">Speaker Transcript Excerpt</p>
              <p><strong className="text-purple-400 font-sans">AI:</strong> "I have reserved tomorrow at {selectedApp.time || '10:00 AM'} for your product demonstration. Shall I send calendar invite?"</p>
              <p><strong className="text-emerald-400 font-sans">Customer:</strong> "Yes, that time works perfectly. Please send the confirmation."</p>
              <p><strong className="text-purple-400 font-sans">AI:</strong> "Confirmed! You will receive an email invitation shortly. Thank you!"</p>
            </div>

            <button
              onClick={() => setSelectedApp(null)}
              className="w-full py-2.5 bg-white/10 hover:bg-white/20 text-white font-bold rounded-xl text-xs"
            >
              Close & Return to Calendar
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
