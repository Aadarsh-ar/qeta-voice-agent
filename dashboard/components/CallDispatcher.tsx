"use client";

import { useState, useEffect } from 'react';
import { Phone, MessageSquare, Loader2, Sparkles, Mic, User } from 'lucide-react';
import VoiceCard from './VoiceCard';

interface VoiceData {
    id: string;
    name: string;
    provider: string;
    language: string;
    gender: string;
    speed: string;
    description: string;
}

interface AgentProfile {
    id: string;
    name: string;
    system_prompt: string;
    voice_provider: string;
    voice_used: string;
    model_used: string;
}

export default function CallDispatcher() {
    const [phoneNumber, setPhoneNumber] = useState('');
    const [companyName, setCompanyName] = useState('');
    const [agentRole, setAgentRole] = useState('Sales & Lead Qualification');
    const [companyDetails, setCompanyDetails] = useState('');
    const [guidelines, setGuidelines] = useState('');
    const [status, setStatus] = useState<'idle' | 'loading' | 'success' | 'error'>('idle');
    const [message, setMessage] = useState('');
    const [voices, setVoices] = useState<VoiceData[]>([]);
    const [agents, setAgents] = useState<AgentProfile[]>([]);
    const [selectedVoice, setSelectedVoice] = useState('alloy');
    const [modelProvider, setModelProvider] = useState('openai');
    const [selectedAgent, setSelectedAgent] = useState('');

    useEffect(() => {
        const fetchData = async () => {
            try {
                const voicesRes = await fetch('/api/voices');
                const voicesData = await voicesRes.json();
                if (voicesData.voices) setVoices(voicesData.voices);

                const agentsRes = await fetch('/api/agents');
                const agentsData = await agentsRes.json();
                if (agentsData.agents) setAgents(agentsData.agents);
            } catch (e) {
                console.error(e);
            }
        };
        fetchData();
    }, []);

    const handleAgentSelect = (agentId: string) => {
        setSelectedAgent(agentId);
        if (agentId) {
            const profile = agents.find(a => a.id === agentId);
            if (profile) {
                setSelectedVoice(profile.voice_used);
                setModelProvider(profile.model_used);
            }
        }
    };

    const handleDispatch = async (e: React.FormEvent) => {
        e.preventDefault();
        setStatus('loading');
        setMessage('');

        try {
            const combinedPrompt = selectedAgent 
                ? "" 
                : `Company: ${companyName || 'Qeta.in'}
Role/Purpose: ${agentRole}
Company Overview: ${companyDetails}
Guidelines & Script Instructions: ${guidelines}`;

            const res = await fetch('/api/dispatch', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ 
                    phoneNumber, 
                    prompt: combinedPrompt, 
                    modelProvider, 
                    voice: selectedVoice,
                    agentId: selectedAgent || undefined
                }),
            });

            const data = await res.json();

            if (res.ok) {
                setStatus('success');
                setMessage(`Call dispatched to ${phoneNumber}`);
            } else {
                setStatus('error');
                setMessage(data.error || 'Failed to dispatch call');
            }
        } catch (err: any) {
            setStatus('error');
            setMessage(err.message || 'Network error');
        }
    };

    return (
        <div className="relative group w-full max-w-4xl mx-auto">
            {/* Glow Effect */}
            <div className="absolute -inset-0.5 bg-gradient-to-r from-blue-500 to-purple-600 rounded-2xl opacity-75 group-hover:opacity-100 transition duration-1000 group-hover:duration-200 blur-lg animate-tilt"></div>

            <div className="relative p-8 bg-black/80 backdrop-blur-xl border border-white/10 rounded-2xl shadow-2xl">
                <div className="flex items-center justify-between mb-8">
                    <h2 className="text-2xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-purple-400 flex items-center gap-2">
                        <Sparkles className="w-5 h-5 text-purple-400 animate-pulse" /> Deploy Agent
                    </h2>
                </div>

                <form onSubmit={handleDispatch} className="space-y-8">
                    
                    {/* Agent Catalog Selector */}
                    <div className="space-y-2">
                        <label className="text-sm text-gray-400 font-medium flex items-center gap-2">
                            <User className="w-4 h-4 text-purple-400" /> Select Agent Profile
                        </label>
                        <select
                            value={selectedAgent}
                            onChange={e => handleAgentSelect(e.target.value)}
                            className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:ring-2 focus:ring-purple-500 transition-all duration-300 appearance-none cursor-pointer"
                        >
                            <option value="">None / Custom Dynamic Agent Prompt</option>
                            {agents.map(a => (
                                <option key={a.id} value={a.id} className="bg-gray-900">
                                    {a.name} ({a.id})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                        <div className="space-y-2">
                            <label className="text-sm text-gray-400 font-medium flex items-center gap-2">
                                <Phone className="w-4 h-4" /> Phone Number
                            </label>
                            <input
                                type="tel"
                                placeholder="+919876543210"
                                required
                                value={phoneNumber}
                                onChange={(e) => setPhoneNumber(e.target.value)}
                                className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-transparent text-white placeholder-gray-600 outline-none transition-all duration-300"
                            />
                        </div>

                        {!selectedAgent && (
                            <div className="space-y-2">
                                <label className="text-sm text-gray-400 font-medium">Model provider</label>
                                <select
                                    className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:ring-2 focus:ring-blue-500 transition-all duration-300 appearance-none cursor-pointer"
                                    value={modelProvider}
                                    onChange={(e) => setModelProvider(e.target.value)}
                                >
                                    <option value="openai" className="bg-gray-900">OpenAI (GPT-4o Mini)</option>
                                    <option value="groq" className="bg-gray-900">Groq (Llama 3.1 8B)</option>
                                </select>
                            </div>
                        )}
                    </div>

                    {!selectedAgent && (
                        <>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                                <div className="space-y-2">
                                    <label className="text-sm text-gray-400 font-medium">Company Name</label>
                                    <input
                                        type="text"
                                        placeholder="e.g. Qeta.in"
                                        value={companyName}
                                        onChange={(e) => setCompanyName(e.target.value)}
                                        className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl focus:ring-2 focus:ring-purple-500 focus:border-transparent text-white placeholder-gray-600 outline-none transition-all duration-300"
                                    />
                                </div>

                                <div className="space-y-2">
                                    <label className="text-sm text-gray-400 font-medium">Agent Purpose / Role</label>
                                    <select
                                        className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:ring-2 focus:ring-purple-500 transition-all duration-300 appearance-none cursor-pointer"
                                        value={agentRole}
                                        onChange={(e) => setAgentRole(e.target.value)}
                                    >
                                        <option value="Sales & Lead Qualification" className="bg-gray-900">Sales & Lead Qualification</option>
                                        <option value="Customer Support & FAQ" className="bg-gray-900">Customer Support & FAQ</option>
                                        <option value="Appointment Booking" className="bg-gray-900">Appointment Booking</option>
                                        <option value="Feedback & Survey Collector" className="bg-gray-900">Feedback & Survey Collector</option>
                                    </select>
                                </div>
                            </div>

                            <div className="space-y-2">
                                <label className="text-sm text-gray-400 font-medium flex items-center gap-2">
                                    <MessageSquare className="w-4 h-4" /> Company Details & Services
                                </label>
                                <textarea
                                    placeholder="What does your company do? (e.g., We offer AI automation, appointment booking, workflow tools...)"
                                    value={companyDetails}
                                    onChange={(e) => setCompanyDetails(e.target.value)}
                                    className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl focus:ring-2 focus:ring-purple-500 focus:border-transparent text-white placeholder-gray-600 outline-none transition-all duration-300 h-24 resize-none text-sm"
                                />
                            </div>

                            <div className="space-y-2">
                                <label className="text-sm text-gray-400 font-medium flex items-center gap-2">
                                    <Sparkles className="w-4 h-4 text-purple-400" /> Guidelines & Script Instructions
                                </label>
                                <textarea
                                    placeholder="How should the agent speak? Special offer details (e.g. 7-day free trial), target goal, tone, and guidelines..."
                                    value={guidelines}
                                    onChange={(e) => setGuidelines(e.target.value)}
                                    className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-xl focus:ring-2 focus:ring-purple-500 focus:border-transparent text-white placeholder-gray-600 outline-none transition-all duration-300 h-24 resize-none text-sm"
                                />
                            </div>
                        </>
                    )}

                    {!selectedAgent && (
                        <div className="space-y-4">
                            <label className="text-sm text-gray-400 font-medium flex items-center gap-2">
                                <Mic className="w-4 h-4" /> Select Voice
                            </label>
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                                {voices.map(voice => (
                                    <VoiceCard 
                                        key={voice.id} 
                                        voice={voice} 
                                        selected={selectedVoice === voice.id} 
                                        onClick={() => setSelectedVoice(voice.id)} 
                                    />
                                ))}
                                {voices.length === 0 && (
                                    <div className="col-span-full py-8 text-center text-gray-500 text-sm border border-white/5 rounded-xl bg-white/5">
                                        <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
                                        Loading voices...
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={status === 'loading'}
                        className="w-full py-4 px-6 bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white font-bold rounded-xl shadow-lg hover:shadow-blue-500/25 transition-all duration-300 flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed transform hover:-translate-y-0.5 active:translate-y-0 mt-8"
                    >
                        {status === 'loading' ? (
                            <>
                                <Loader2 className="w-5 h-5 animate-spin" /> Dispatching...
                            </>
                        ) : (
                            'Initiate Call'
                        )}
                    </button>

                    {message && (
                        <div className={`p-4 rounded-xl text-sm text-center border animate-in fade-in slide-in-from-bottom-2 ${status === 'success' ? 'bg-green-500/10 text-green-200 border-green-500/20' : 'bg-red-500/10 text-red-200 border-red-500/20'}`}>
                            {message}
                        </div>
                    )}
                </form>
            </div>
        </div>
    );
}
