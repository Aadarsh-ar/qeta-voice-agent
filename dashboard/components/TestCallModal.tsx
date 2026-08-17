import React, { useState, useEffect, useRef } from 'react';
import { X, Sparkles, AlertCircle, PhoneCall, CheckCircle2, MessageSquare, ArrowRight, Play, RefreshCw } from 'lucide-react';

interface Agent {
  id: string;
  name: string;
  purpose?: string;
  voice_id?: string;
}

interface TestCallModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialAgentId?: string;
  agents: Agent[];
}

export default function TestCallModal({ isOpen, onClose, initialAgentId, agents }: TestCallModalProps) {
  const [selectedAgentId, setSelectedAgentId] = useState(initialAgentId || '');
  const [phoneNumber, setPhoneNumber] = useState('+91');
  const [companyName, setCompanyName] = useState('');
  const [companyDescription, setCompanyDescription] = useState('');
  const [companyNotes, setCompanyNotes] = useState('');
  const [saveToProfile, setSaveToProfile] = useState(false);

  // Status and result states
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [callStatus, setCallStatus] = useState<'idle' | 'dialing' | 'connected' | 'completed' | 'failed'>('idle');
  const [timer, setTimer] = useState(120);
  const [finalReport, setFinalReport] = useState<any>(null);
  const [showTranscript, setShowTranscript] = useState(false);

  const pollIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Set default agent selection if not provided
  useEffect(() => {
    if (initialAgentId) {
      setSelectedAgentId(initialAgentId);
    } else if (agents.length > 0 && !selectedAgentId) {
      setSelectedAgentId(agents[0].id);
    }
  }, [initialAgentId, agents]);

  // Clean up poll timers on unmount
  useEffect(() => {
    return () => {
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
  }, []);

  // Timer countdown hook for active call state
  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (callStatus === 'connected' && timer > 0) {
      interval = setInterval(() => {
        setTimer((prev) => prev - 1);
      }, 1000);
    } else if (timer === 0 && callStatus === 'connected') {
      setCallStatus('completed');
    }
    return () => clearInterval(interval);
  }, [callStatus, timer]);

  // Start polling backend for session status
  const startPolling = (sid: string) => {
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);

    pollIntervalRef.current = setInterval(async () => {
      try {
        const res = await fetch(`/api/v1/test-call/sessions/${sid}`);
        if (!res.ok) return;
        const data = await res.json();

        if (data.status === 'connected' && callStatus === 'dialing') {
          setCallStatus('connected');
          setTimer(120); // Reset timer to start counting down on connection
        } else if (data.status === 'completed') {
          setCallStatus('completed');
          setFinalReport(data);
          if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
        } else if (data.status === 'failed') {
          setCallStatus('failed');
          if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
        }
      } catch (err) {
        console.error('Error polling session status:', err);
      }
    }, 2000);
  };

  const handleStartCall = async () => {
    if (!selectedAgentId) {
      setError('Please select an AI Employee.');
      return;
    }
    if (!phoneNumber || phoneNumber.trim().length < 8) {
      setError('Please enter a valid phone number.');
      return;
    }
    if (!companyName.trim()) {
      setError('Please enter your company/business name.');
      return;
    }
    if (!companyDescription.trim()) {
      setError('Please tell us what your company does.');
      return;
    }

    setLoading(true);
    setError(null);
    setCallStatus('dialing');

    try {
      const res = await fetch(`/api/v1/agents/${selectedAgentId}/test-call`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phoneNumber,
          companyName,
          companyDescription,
          companyNotes,
          saveToProfile,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.message || data.detail || 'Failed to trigger test call.');
      }

      setSessionId(data.sessionId);
      startPolling(data.sessionId);
    } catch (err: any) {
      setError(err.message || 'Connection error launching test call.');
      setCallStatus('idle');
    } finally {
      setLoading(false);
    }
  };

  const formatDuration = (sec: number) => {
    const minutes = Math.floor(sec / 60);
    const seconds = Math.floor(sec % 60);
    return `${minutes}m ${seconds}s`;
  };

  if (!isOpen) return null;

  const selectedAgent = agents.find((a) => a.id === selectedAgentId);

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-md z-50 flex items-center justify-center p-4">
      <div className="bg-[#0c0c10] border border-indigo-500/30 rounded-3xl max-w-lg w-full p-6 space-y-6 shadow-2xl relative">
        <button
          onClick={() => {
            if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
            onClose();
          }}
          className="absolute top-4 right-4 text-gray-400 hover:text-white"
        >
          <X className="w-5 h-5" />
        </button>

        {/* HEADER */}
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 text-xs font-semibold mb-2">
            <Sparkles className="w-3.5 h-3.5" /> Up to 2 minutes • FREE TEST
          </div>
          <h3 className="text-xl font-extrabold text-white">Try Your AI Employee</h3>
          <p className="text-xs text-gray-400 mt-1">You&apos;ll receive a real phone call from Qeta.</p>
        </div>

        {/* ERROR MESSAGE */}
        {error && (
          <div className="p-3 bg-red-500/15 border border-red-500/30 rounded-xl text-red-300 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
            <span>{error}</span>
          </div>
        )}

        {/* STATE 1: FORM ENTRY */}
        {callStatus === 'idle' && (
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-bold text-gray-400 uppercase tracking-wider mb-1.5">Your Phone Number</label>
              <input
                type="tel"
                placeholder="+91 XXXXX XXXXX"
                value={phoneNumber}
                onChange={(e) => setPhoneNumber(e.target.value)}
                className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase tracking-wider mb-1.5">Company / Business Name</label>
                <input
                  type="text"
                  placeholder="Acme Dental"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase tracking-wider mb-1.5">AI Employee</label>
                <select
                  value={selectedAgentId}
                  onChange={(e) => setSelectedAgentId(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white focus:outline-none focus:border-indigo-500"
                >
                  <option value="" disabled className="bg-[#0c0c10]">Select assistant...</option>
                  {agents.map((a) => (
                    <option key={a.id} value={a.id} className="bg-[#0c0c10] text-white">
                      {a.name} ({a.purpose || 'Receptionist'})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-gray-400 uppercase tracking-wider mb-1.5">What does your company do?</label>
              <textarea
                rows={2}
                placeholder="We provide family dental care and cosmetic dentistry."
                value={companyDescription}
                onChange={(e) => setCompanyDescription(e.target.value)}
                className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500 resize-none"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-gray-400 uppercase tracking-wider mb-1.5">Optional: Tell your AI Employee anything important</label>
              <input
                type="text"
                placeholder="We want customers to book consultations."
                value={companyNotes}
                onChange={(e) => setCompanyNotes(e.target.value)}
                className="w-full px-3.5 py-2.5 bg-white/5 border border-white/10 rounded-xl text-xs text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="saveToProfile"
                checked={saveToProfile}
                onChange={(e) => setSaveToProfile(e.target.checked)}
                className="w-4 h-4 rounded border-white/10 bg-white/5 text-indigo-500 focus:ring-indigo-500 focus:ring-offset-0 focus:outline-none"
              />
              <label htmlFor="saveToProfile" className="text-xs text-gray-300 select-none cursor-pointer">
                Save these details to my company profile
              </label>
            </div>

            <button
              onClick={handleStartCall}
              disabled={loading}
              className="w-full py-3.5 bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-400 hover:to-purple-400 text-white font-bold rounded-xl text-xs shadow-lg shadow-indigo-500/25 flex items-center justify-center gap-2 transition-all"
            >
              {loading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" /> Calling...
                </>
              ) : (
                <>
                  <PhoneCall className="w-4 h-4" /> Call Me
                </>
              )}
            </button>
          </div>
        )}

        {/* STATE 2 & 3: DIALING & ACTIVE CALL */}
        {(callStatus === 'dialing' || callStatus === 'connected') && (
          <div className="text-center py-8 space-y-6 border border-indigo-500/20 rounded-2xl bg-indigo-950/15">
            <div className="relative inline-flex items-center justify-center">
              <div className="w-16 h-16 rounded-full bg-indigo-500/20 border-2 border-indigo-500 flex items-center justify-center animate-pulse">
                <PhoneCall className="w-8 h-8 text-indigo-400 animate-bounce" />
              </div>
            </div>
            
            <div className="space-y-1">
              <p className="text-3xl font-extrabold font-mono text-indigo-300">{timer}s</p>
              <p className="text-xs font-semibold text-emerald-400 flex items-center justify-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></span>
                Status: {callStatus === 'dialing' ? 'Dialing...' : 'Connected (Talk to your AI Employee)'}
              </p>
            </div>

            <div className="text-[10px] text-gray-400 px-6">
              {callStatus === 'dialing' ? (
                'Please wait. Establishing telecom link to your phone...'
              ) : (
                'The trial will automatically terminate at 0s. Say "Give me another minute" to test refusal guidelines!'
              )}
            </div>
          </div>
        )}

        {/* STATE 4: COMPLETED / COMPLETE REPORT */}
        {callStatus === 'completed' && (
          <div className="space-y-4">
            <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-2xl flex items-center gap-3">
              <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
              <div>
                <p className="font-bold text-white text-sm">Test Call Complete ✓</p>
                <p className="text-[10px] text-gray-400">Your trial session context and recording saved successfully.</p>
              </div>
            </div>

            <div className="bg-white/5 border border-white/10 rounded-2xl p-4 text-xs space-y-2">
              <div className="flex justify-between border-b border-white/5 pb-2 text-gray-400">
                <span>AI Employee</span>
                <strong className="text-white">{selectedAgent?.name || 'Sarah'}</strong>
              </div>
              <div className="flex justify-between border-b border-white/5 pb-2 text-gray-400">
                <span>Company</span>
                <strong className="text-white">{finalReport?.company_name || companyName}</strong>
              </div>
              <div className="flex justify-between border-b border-white/5 pb-2 text-gray-400">
                <span>Duration</span>
                <strong className="text-white">{finalReport ? formatDuration(finalReport.duration_seconds) : '2m 0s'}</strong>
              </div>
              <div className="flex justify-between pb-1 text-gray-400">
                <span>Phone</span>
                <strong className="text-white">{finalReport?.destination_phone || phoneNumber}</strong>
              </div>
            </div>

            {/* TRANSCRIPT VISUALIZATION */}
            {finalReport && finalReport.transcript && finalReport.transcript.length > 0 && (
              <div>
                <button
                  onClick={() => setShowTranscript(!showTranscript)}
                  className="w-full py-2.5 bg-white/5 hover:bg-white/10 text-gray-300 hover:text-white rounded-xl text-xs font-semibold flex items-center justify-center gap-2 border border-white/5 transition-all"
                >
                  <MessageSquare className="w-4 h-4" />
                  {showTranscript ? 'Hide Transcript' : 'View Transcript'}
                </button>

                {showTranscript && (
                  <div className="mt-3 bg-black/40 border border-white/5 rounded-xl p-3 max-h-48 overflow-y-auto space-y-2.5 text-[11px] font-sans">
                    {finalReport.transcript.map((turn: any, index: number) => (
                      <div key={index} className="space-y-0.5">
                        <span className={`font-bold capitalize ${turn.role === 'agent' ? 'text-indigo-400' : 'text-emerald-400'}`}>
                          {turn.role === 'agent' ? selectedAgent?.name || 'Sarah' : 'You'}:
                        </span>
                        <p className="text-gray-300 pl-1">{turn.text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <button
              onClick={() => {
                if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
                onClose();
              }}
              className="w-full py-3.5 bg-white/10 hover:bg-white/15 text-white font-bold rounded-xl text-xs flex items-center justify-center gap-2 transition-all border border-white/10"
            >
              Continue Building My AI Employee <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* STATE 5: TRIAL FAILED */}
        {callStatus === 'failed' && (
          <div className="text-center py-6 space-y-4">
            <div className="w-12 h-12 rounded-full bg-red-500/10 border border-red-500/20 flex items-center justify-center mx-auto text-red-400">
              <AlertCircle className="w-6 h-6" />
            </div>
            <div>
              <h4 className="font-bold text-white text-sm">Test Call Failed</h4>
              <p className="text-xs text-gray-400 mt-1">The carrier could not establish a connection to your phone number.</p>
            </div>
            <button
              onClick={() => setCallStatus('idle')}
              className="px-4 py-2 bg-indigo-500 hover:bg-indigo-400 text-white rounded-lg text-xs font-semibold"
            >
              Try Again
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
