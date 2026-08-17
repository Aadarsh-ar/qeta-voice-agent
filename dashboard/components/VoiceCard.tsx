"use client";

import { UserCircle, Zap } from 'lucide-react';

interface VoiceData {
    id: string;
    name: string;
    provider: string;
    language: string;
    gender: string;
    speed: string;
    description: string;
}

export default function VoiceCard({ 
    voice, 
    selected, 
    onClick 
}: { 
    voice: VoiceData, 
    selected: boolean, 
    onClick: () => void 
}) {
    const providerColors: Record<string, string> = {
        openai: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
        sarvam: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
        deepgram: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    };

    const colorClass = providerColors[voice.provider] || 'bg-gray-500/20 text-gray-400 border-gray-500/30';

    return (
        <div 
            onClick={onClick}
            className={`cursor-pointer transition-all duration-300 transform hover:scale-[1.02] p-4 rounded-xl border backdrop-blur-sm
            ${selected 
                ? 'bg-white/10 border-purple-500 shadow-[0_0_15px_rgba(168,85,247,0.4)]' 
                : 'bg-white/5 border-white/10 hover:border-white/20 hover:bg-white/10'
            }`}
        >
            <div className="flex justify-between items-start mb-3">
                <h3 className="font-semibold text-white text-lg">{voice.name}</h3>
                <span className={`text-xs px-2 py-1 rounded-full border ${colorClass} capitalize`}>
                    {voice.provider}
                </span>
            </div>
            
            <p className="text-sm text-gray-400 mb-4 h-10 line-clamp-2">{voice.description}</p>
            
            <div className="flex items-center gap-3 text-xs text-gray-500">
                <div className="flex items-center gap-1 capitalize">
                    <UserCircle className="w-3.5 h-3.5" /> {voice.gender}
                </div>
                <div className="flex items-center gap-1">
                    <Zap className="w-3.5 h-3.5" /> {voice.language}
                </div>
            </div>
        </div>
    );
}
