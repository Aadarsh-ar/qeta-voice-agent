"use client";

import { useState, useEffect } from 'react';
import { Sparkles, ArrowRight, ArrowLeft, CheckCircle, PhoneCall, Globe, Briefcase, Play, User } from 'lucide-react';

interface Voice {
  id: string;
  name: string;
  provider: string;
  language: string;
  gender: string;
}

export default function OnboardingWizard() {
  const [step, setStep] = useState(1);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [isCompiling, setIsCompiling] = useState(false);
  const [compiledAgent, setCompiledAgent] = useState<any>(null);
  
  // Dialer test state
  const [phoneNumber, setPhoneNumber] = useState('');
  const [isCalling, setIsCalling] = useState(false);
  const [callMessage, setCallMessage] = useState('');

  // Form parameters
  const [companyName, setCompanyName] = useState('');
  const [industry, setIndustry] = useState('Real Estate');
  const [website, setWebsite] = useState('');
  const [description, setDescription] = useState('');
  const [services, setServices] = useState('');
  const [selectedVoice, setSelectedVoice] = useState('aura-asteria-en');
  const [style, setStyle] = useState('Professional');
  const [greetingStyle, setGreetingStyle] = useState('Formal');
  const [objectives, setObjectives] = useState('Appointment Booking');

  useEffect(() => {
    fetch('http://localhost:8080/api/voices')
      .then(res => res.json())
      .then(data => {
        if (data && data.voices) setVoices(data.voices);
      })
      .catch(err => console.error("Error loading voices:", err));
  }, []);

  const handleNext = () => setStep(prev => Math.min(prev + 1, 4));
  const handleBack = () => setStep(prev => Math.max(prev - 1, 1));

  const handleCompile = async () => {
    setIsCompiling(true);
    const agentId = `emp-${companyName.toLowerCase().replace(/\s+/g, '-')}-${Math.floor(1000 + Math.random() * 9000)}`;
    
    try {
      const res = await fetch('http://localhost:8080/api/v1/wizard/compile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: agentId,
          companyName,
          industry,
          website,
          description,
          services,
          voice: selectedVoice,
          style,
          greetingStyle,
          objectives
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setCompiledAgent(data.agent);
        setStep(4);
      } else {
        alert("Compilation failed. Please verify configurations.");
      }
    } catch (err) {
      console.error(err);
      alert("Error contacting the compilation service.");
    } finally {
      setIsCompiling(false);
    }
  };

  const handleDialTest = async () => {
    if (!phoneNumber) return;
    setIsCalling(true);
    setCallMessage('Initiating outbound test call...');
    
    try {
      const res = await fetch('http://localhost:8080/api/dispatch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phoneNumber,
          agentId: compiledAgent.id,
          modelProvider: 'groq',
          voice: compiledAgent.voice
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setCallMessage(`Call placed successfully! Room: ${data.roomName}`);
      } else {
        setCallMessage('Failed to place call. Check SIP balance.');
      }
    } catch (err) {
      setCallMessage('Failed to connect to API gateway.');
    } finally {
      setIsCalling(false);
    }
  };

  return (
    <div className="w-full max-w-4xl bg-white/5 border border-white/10 rounded-3xl p-8 backdrop-blur-xl shadow-2xl relative overflow-hidden">
      
      {/* Step Indicator Progress Bar */}
      <div className="flex justify-between items-center mb-8 border-b border-white/5 pb-6">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-purple-400" /> Create AI Employee
          </h2>
          <p className="text-sm text-gray-400 mt-1">Configure your business parameters to automatically compile a custom voice agent.</p>
        </div>
        <div className="flex gap-2">
          {[1, 2, 3, 4].map(s => (
            <div 
              key={s}
              className={`h-2.5 w-8 rounded-full transition-all duration-500 ${step >= s ? 'bg-gradient-to-r from-blue-500 to-purple-500' : 'bg-white/10'}`}
            />
          ))}
        </div>
      </div>

      {/* Step 1: Business Identity */}
      {step === 1 && (
        <div className="space-y-6 animate-in fade-in slide-in-from-right-4 duration-300">
          <h3 className="text-lg font-semibold text-white flex items-center gap-2">
            <Briefcase className="w-5 h-5 text-blue-400" /> Step 1: Business Profile
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <label className="text-sm font-medium text-gray-300">Company Name</label>
              <input 
                type="text" 
                value={companyName}
                onChange={e => setCompanyName(e.target.value)}
                placeholder="e.g. Acme Realty"
                className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium text-gray-300">Industry</label>
              <select 
                value={industry}
                onChange={e => setIndustry(e.target.value)}
                className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
              >
                <option value="Real Estate">Real Estate</option>
                <option value="Healthcare">Healthcare</option>
                <option value="E-commerce">E-commerce</option>
                <option value="Finance & Insurance">Finance & Insurance</option>
                <option value="Automotive">Automotive</option>
                <option value="SaaS & Tech">SaaS & Tech</option>
              </select>
            </div>
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium text-gray-300">Website URL (Optional)</label>
            <input 
              type="text" 
              value={website}
              onChange={e => setWebsite(e.target.value)}
              placeholder="e.g. www.acmerealty.com"
              className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium text-gray-300">Business Description</label>
            <textarea 
              value={description}
              onChange={e => setDescription(e.target.value)}
              rows={4}
              placeholder="What does your business do? Describe the products, focus, and company mission..."
              className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition resize-none"
            />
          </div>
        </div>
      )}

      {/* Step 2: Employee Offerings & Objectives */}
      {step === 2 && (
        <div className="space-y-6 animate-in fade-in slide-in-from-right-4 duration-300">
          <h3 className="text-lg font-semibold text-white flex items-center gap-2">
            <Globe className="w-5 h-5 text-purple-400" /> Step 2: Employee Focus & Objectives
          </h3>
          <div className="space-y-2">
            <label className="text-sm font-medium text-gray-300">Key Offerings / Pricing Detail</label>
            <textarea 
              value={services}
              onChange={e => setServices(e.target.value)}
              rows={3}
              placeholder="List services, products, prices, or core policies the AI must explain..."
              className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition resize-none"
            />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <label className="text-sm font-medium text-gray-300">Primary Call Objective</label>
              <select 
                value={objectives}
                onChange={e => setObjectives(e.target.value)}
                className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
              >
                <option value="Lead Qualification & Demo Booking">Lead Qualification</option>
                <option value="Appointment Booking & Scheduling">Appointment Booking</option>
                <option value="Customer Support & Question Resolution">Customer Support</option>
                <option value="Collection Reminders & Status Updates">Payment Collections</option>
              </select>
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium text-gray-300">Tone & Personality</label>
              <select 
                value={style}
                onChange={e => setStyle(e.target.value)}
                className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
              >
                <option value="Professional, polite, and detail-oriented">Professional</option>
                <option value="Warm, friendly, enthusiastic, and direct">Friendly</option>
                <option value="Bold, persuasive, and highly consultative">Persuasive</option>
              </select>
            </div>
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium text-gray-300">Greeting Style</label>
            <select 
              value={greetingStyle}
              onChange={e => setGreetingStyle(e.target.value)}
              className="w-full bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition"
            >
              <option value="Formal">Formal ("Hello, this is Ria calling from...")</option>
              <option value="Friendly">Friendly ("Hey there! This is Ria from...")</option>
            </select>
          </div>
        </div>
      )}

      {/* Step 3: Voice Selection */}
      {step === 3 && (
        <div className="space-y-6 animate-in fade-in slide-in-from-right-4 duration-300">
          <h3 className="text-lg font-semibold text-white flex items-center gap-2">
            <User className="w-5 h-5 text-pink-400" /> Step 3: Preferred Employee Voice
          </h3>
          <p className="text-sm text-gray-400">Choose the voice profile that matches your company's branding. You can adjust this later in the settings catalog.</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 max-h-[300px] overflow-y-auto pr-2">
            {voices.map(voice => (
              <div 
                key={voice.id}
                onClick={() => setSelectedVoice(voice.id)}
                className={`p-4 rounded-2xl border transition-all duration-300 cursor-pointer flex justify-between items-center ${selectedVoice === voice.id ? 'border-purple-500 bg-purple-500/10' : 'border-white/5 bg-[#0a0a0a]/50 hover:border-white/20'}`}
              >
                <div>
                  <h4 className="font-bold text-white text-sm">{voice.name}</h4>
                  <p className="text-xs text-gray-400 mt-1 uppercase">{voice.provider} • {voice.gender}</p>
                </div>
                <button className={`w-8 h-8 rounded-full flex items-center justify-center ${selectedVoice === voice.id ? 'bg-purple-500 text-white' : 'bg-white/5 text-gray-400'}`}>
                  <Play className="w-3.5 h-3.5 fill-current" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Step 4: Preview & Test dial */}
      {step === 4 && compiledAgent && (
        <div className="space-y-6 animate-in fade-in slide-in-from-right-4 duration-300">
          <div className="text-center space-y-2 py-4">
            <CheckCircle className="w-12 h-12 text-green-400 mx-auto" />
            <h3 className="text-xl font-bold text-white">AI Employee Compiled Successfully!</h3>
            <p className="text-sm text-gray-400">Your AI Employee "{compiledAgent.name}" is now online and ready to handle customer calls.</p>
          </div>
          
          <div className="p-4 bg-[#0a0a0a] border border-white/5 rounded-2xl space-y-3">
            <h4 className="text-xs font-bold text-purple-300 uppercase tracking-widest">Compiled Instructions Preview</h4>
            <div className="text-xs text-gray-400 leading-relaxed max-h-[150px] overflow-y-auto pr-2 font-mono">
              {compiledAgent.systemPrompt}
            </div>
          </div>

          <div className="p-6 bg-gradient-to-r from-blue-900/20 via-purple-900/20 to-pink-900/20 border border-white/10 rounded-2xl space-y-4">
            <h4 className="text-sm font-bold text-white flex items-center gap-2">
              <PhoneCall className="w-4 h-4 text-green-400" /> Dial Your Handset for a Live Trial Call
            </h4>
            <div className="flex gap-2">
              <input 
                type="tel"
                value={phoneNumber}
                onChange={e => setPhoneNumber(e.target.value)}
                placeholder="e.g. +919999999999"
                className="flex-1 bg-[#0a0a0a] border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-green-500 transition"
              />
              <button 
                onClick={handleDialTest}
                disabled={isCalling || !phoneNumber}
                className="bg-green-500 hover:bg-green-600 disabled:bg-gray-700 disabled:text-gray-400 text-black font-bold px-6 rounded-xl flex items-center gap-2 transition"
              >
                {isCalling ? 'Dialing...' : 'Place Call'}
              </button>
            </div>
            {callMessage && (
              <p className="text-xs text-green-400 mt-2 font-mono">{callMessage}</p>
            )}
          </div>
        </div>
      )}

      {/* Control Buttons */}
      <div className="flex justify-between items-center mt-8 pt-6 border-t border-white/5">
        {step < 4 && step > 1 ? (
          <button 
            onClick={handleBack}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-gray-400 hover:text-white hover:bg-white/5 border border-white/5 transition"
          >
            <ArrowLeft className="w-4 h-4" /> Back
          </button>
        ) : <div />}

        {step < 3 && (
          <button 
            onClick={handleNext}
            disabled={step === 1 && !companyName}
            className="flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-blue-500 to-purple-500 hover:from-blue-600 hover:to-purple-600 disabled:opacity-40 text-white text-sm font-bold rounded-xl shadow-md transition duration-300"
          >
            Next <ArrowRight className="w-4 h-4" />
          </button>
        )}

        {step === 3 && (
          <button 
            onClick={handleCompile}
            disabled={isCompiling}
            className="flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-blue-500 via-purple-500 to-pink-500 hover:opacity-90 disabled:opacity-40 text-black text-sm font-extrabold rounded-xl shadow-md transition duration-300"
          >
            {isCompiling ? 'Compiling Agent...' : 'Compile AI Employee'}
          </button>
        )}

        {step === 4 && (
          <button 
            onClick={() => {
              setStep(1);
              setCompanyName('');
              setDescription('');
              setServices('');
              setCompiledAgent(null);
              setCallMessage('');
              setPhoneNumber('');
            }}
            className="px-6 py-3 bg-white/5 border border-white/10 hover:bg-white/10 text-white text-sm font-bold rounded-xl transition"
          >
            Build Another Employee
          </button>
        )}
      </div>
    </div>
  );
}
