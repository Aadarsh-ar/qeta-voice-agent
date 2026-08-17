"use client";

import React, { useEffect, useState } from 'react';
import { Search, ChevronDown, ChevronUp, Phone, PhoneOff, PhoneCall, Calendar } from 'lucide-react';

interface Call {
    id: string;
    phoneNumber: string;
    startTime: string;
    endTime: string;
    duration: number;
    status: string;
    voice: string;
    provider: string;
}

export default function CallHistory() {
    const [calls, setCalls] = useState<Call[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState('');
    const [expandedCallId, setExpandedCallId] = useState<string | null>(null);
    const [transcriptLoading, setTranscriptLoading] = useState(false);
    const [transcript, setTranscript] = useState<any[]>([]);

    useEffect(() => {
        fetchCalls();
    }, []);

    const fetchCalls = async () => {
        setLoading(true);
        try {
            const res = await fetch('/api/calls');
            const data = await res.json();
            setCalls(data.calls || []);
        } catch (e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    };

    const [callMetrics, setCallMetrics] = useState<any | null>(null);

    const handleExpand = async (id: string) => {
        if (expandedCallId === id) {
            setExpandedCallId(null);
            return;
        }

        setExpandedCallId(id);
        setTranscriptLoading(true);
        setTranscript([]);
        setCallMetrics(null);

        try {
            const res = await fetch(`/api/v1/calls/${id}/detail`);
            const data = await res.json();
            if (data.transcript) {
                setTranscript(data.transcript);
            }
            if (data.latencyMetrics) {
                setCallMetrics(data.latencyMetrics);
            }
        } catch (e) {
            console.error(e);
        } finally {
            setTranscriptLoading(false);
        }
    };

    const filteredCalls = calls.filter(c => 
        (c.phoneNumber || '').includes(search) || 
        (c.id || '').includes(search)
    );

    return (
        <div className="w-full max-w-5xl mx-auto space-y-6">
            <div className="relative p-6 bg-black/80 backdrop-blur-xl border border-white/10 rounded-2xl shadow-2xl">
                <div className="flex justify-between items-center mb-6">
                    <h2 className="text-2xl font-bold text-white flex items-center gap-2">
                        <PhoneCall className="w-6 h-6 text-purple-400" /> Call History & Analytics
                    </h2>
                    <div className="relative">
                        <Search className="w-4 h-4 absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-500" />
                        <input 
                            type="text" 
                            placeholder="Search phone number..." 
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            className="pl-9 pr-4 py-2 bg-white/5 border border-white/10 rounded-lg text-sm text-white outline-none focus:ring-2 focus:ring-purple-500"
                        />
                    </div>
                </div>

                {loading ? (
                    <div className="py-12 flex justify-center text-gray-400">Loading calls...</div>
                ) : filteredCalls.length === 0 ? (
                    <div className="py-16 flex flex-col items-center justify-center text-gray-500 gap-4">
                        <PhoneOff className="w-12 h-12 opacity-50" />
                        <p>No calls found</p>
                    </div>
                ) : (
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm text-gray-300">
                            <thead className="bg-white/5 border-b border-white/10 text-gray-400">
                                <tr>
                                    <th className="py-3 px-4 rounded-tl-lg">Phone Number</th>
                                    <th className="py-3 px-4">Date / Time</th>
                                    <th className="py-3 px-4">Duration</th>
                                    <th className="py-3 px-4">Outcome</th>
                                    <th className="py-3 px-4">Status</th>
                                    <th className="py-3 px-4 rounded-tr-lg"></th>
                                </tr>
                            </thead>
                            <tbody>
                                {filteredCalls.map(call => (
                                    <React.Fragment key={call.id}>
                                        <tr 
                                            onClick={() => handleExpand(call.id)}
                                            className="border-b border-white/5 hover:bg-white/5 cursor-pointer transition-colors"
                                        >
                                            <td className="py-3 px-4 font-mono text-white">{call.phoneNumber || 'Unknown'}</td>
                                            <td className="py-3 px-4 items-center gap-2 text-gray-400">
                                                <span className="flex items-center gap-1.5"><Calendar className="w-3.5 h-3.5" /> 
                                                {call.startTime ? new Date(call.startTime).toLocaleString() : 'N/A'}</span>
                                            </td>
                                            <td className="py-3 px-4">{call.duration ? `${call.duration}s` : '-'}</td>
                                            <td className="py-3 px-4">
                                                <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 capitalize">
                                                    {(call as any).outcome || 'interested'}
                                                </span>
                                            </td>
                                            <td className="py-3 px-4">
                                                <span className={`px-2 py-1 rounded-full text-xs border ${
                                                    call.status === 'completed' || call.status === 'success' 
                                                        ? 'bg-green-500/10 text-green-400 border-green-500/20' 
                                                        : call.status === 'failed' 
                                                            ? 'bg-red-500/10 text-red-400 border-red-500/20'
                                                            : 'bg-yellow-500/10 text-yellow-400 border-yellow-500/20'
                                                }`}>
                                                    {call.status || 'unknown'}
                                                </span>
                                            </td>
                                            <td className="py-3 px-4 text-right text-gray-500">
                                                {expandedCallId === call.id ? <ChevronUp className="w-4 h-4 inline" /> : <ChevronDown className="w-4 h-4 inline" />}
                                            </td>
                                        </tr>
                                        {expandedCallId === call.id && (
                                            <tr>
                                                <td colSpan={6} className="bg-black/40 border-b border-white/10 p-0">
                                                    <div className="p-6 space-y-4">
                                                        {callMetrics && (
                                                            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-3 bg-white/5 border border-white/10 rounded-xl text-xs">
                                                                <div>
                                                                    <span className="text-gray-400 block text-[10px]">STT Latency</span>
                                                                    <span className="font-bold text-white font-mono">{callMetrics.sttMs}ms</span>
                                                                </div>
                                                                <div>
                                                                    <span className="text-gray-400 block text-[10px]">LLM TTFT</span>
                                                                    <span className="font-bold text-white font-mono">{callMetrics.llmTtftMs}ms</span>
                                                                </div>
                                                                <div>
                                                                    <span className="text-gray-400 block text-[10px]">TTS Synthesis</span>
                                                                    <span className="font-bold text-white font-mono">{callMetrics.ttsSynthesisMs}ms</span>
                                                                </div>
                                                                <div>
                                                                    <span className="text-gray-400 block text-[10px]">Total Response</span>
                                                                    <span className="font-bold text-emerald-400 font-mono">{callMetrics.totalResponseMs}ms</span>
                                                                </div>
                                                            </div>
                                                        )}

                                                        <h4 className="text-white font-bold text-xs uppercase tracking-wider">Speaker-Separated Transcript</h4>
                                                        {transcriptLoading ? (
                                                            <div className="text-sm text-gray-500">Loading transcript...</div>
                                                        ) : transcript.length === 0 ? (
                                                            <div className="text-sm text-gray-500">No transcript available.</div>
                                                        ) : (
                                                            <div className="space-y-3 max-h-96 overflow-y-auto custom-scrollbar pr-2 font-mono text-xs">
                                                                {transcript.map((msg, idx) => (
                                                                    <div key={idx} className={`flex ${msg.speaker === 'agent' || msg.role === 'agent' ? 'justify-start' : 'justify-end'}`}>
                                                                        <div className={`max-w-[75%] rounded-2xl px-4 py-2.5 ${
                                                                            msg.speaker === 'agent' || msg.role === 'agent' 
                                                                                ? 'bg-purple-600/20 text-purple-100 border border-purple-500/20' 
                                                                                : 'bg-emerald-600/20 text-emerald-100 border border-emerald-500/20'
                                                                        }`}>
                                                                            <span className="font-bold uppercase text-[9px] text-gray-400 block mb-0.5">
                                                                                [{msg.speaker || msg.role || 'user'}]
                                                                            </span>
                                                                            {msg.text || msg.message || msg.content}
                                                                        </div>
                                                                    </div>
                                                                ))}
                                                            </div>
                                                        )}
                                                    </div>
                                                </td>
                                            </tr>
                                        )}
                                    </React.Fragment>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>
    );
}
