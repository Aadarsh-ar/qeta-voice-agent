"use client";

import { useState, useEffect, useCallback } from 'react';
import {
  Phone, Plus, Server, Bot, Trash2, X, Loader2,
  RefreshCw, Globe, Radio, Search, AlertTriangle, Check, Info, FileText,
  Wallet, ShieldCheck, ShieldAlert, Shield, ChevronRight, CheckCircle2
} from 'lucide-react';
import OrgKYCVerification from './OrgKYCVerification';

interface AgentProfile {
  id: string;
  name: string;
  purpose: string;
}

interface PhoneNumber {
  id: string;
  phone_number: string;
  friendly_name?: string;
  provider: string;
  assigned_agent_id?: string;
  status: string;
  provisioning_status?: string;
  created_at: string;
  voice_enabled?: number | boolean;
  sms_enabled?: number | boolean;
  inbound_enabled?: number | boolean;
  outbound_enabled?: number | boolean;
  provider_cost_monthly?: number;
  qeta_price_monthly?: number;
  setup_cost?: number;
  currency?: string;
  kyc_status?: string;
}

interface SIPTrunk {
  id: string;
  name: string;
  outbound_address: string;
  username?: string;
  auth_realm?: string;
  is_active: number;
  created_at: string;
}

interface AvailableNumber {
  phone_number: string;
  country: string;
  area_code: string;
  number_type: string;
  voice: boolean;
  sms: boolean;
  provider: string;
  provider_cost_monthly?: number;
  qeta_price_monthly?: number;
  setup_cost?: number;
  currency?: string;
}

export default function TelephonyManager() {
  const [numbers, setNumbers] = useState<PhoneNumber[]>([]);
  const [trunks, setTrunks] = useState<SIPTrunk[]>([]);
  const [agents, setAgents] = useState<AgentProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [showProvisionModal, setShowProvisionModal] = useState(false);
  const [showSipModal, setShowSipModal] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  // KYC modal states
  const [showKycModal, setShowKycModal] = useState(false);
  const [kycNumberId, setKycNumberId] = useState<string | null>(null);
  const [kycDocumentType, setKycDocumentType] = useState('business_license');
  const [kycFile, setKycFile] = useState<File | null>(null);
  const [uploadingKyc, setUploadingKyc] = useState(false);

  // Allowance remaining
  const [allowanceRemaining, setAllowanceRemaining] = useState<number>(1);

  // Org KYC + Wallet State
  const [orgKycStatus, setOrgKycStatus] = useState<string>('NOT_STARTED');
  const [walletBalance, setWalletBalance] = useState<number | null>(null);
  const [showKycPanel, setShowKycPanel] = useState(false);

  // Provisioning Wizard State
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3 | 4>(1);
  const [searchCountry, setSearchCountry] = useState('IN');
  const [searchType, setSearchType] = useState('local');
  const [searchAreaCode, setSearchAreaCode] = useState('');
  const [searchingNumbers, setSearchingNumbers] = useState(false);
  const [availableNumbers, setAvailableNumbers] = useState<AvailableNumber[]>([]);
  const [selectedNumber, setSelectedNumber] = useState<AvailableNumber | null>(null);
  const [selectedAgentId, setSelectedAgentId] = useState<string>('');
  const [friendlyName, setFriendlyName] = useState('');
  const [submittingProvision, setSubmittingProvision] = useState(false);
  const [provisionSuccess, setProvisionSuccess] = useState<any | null>(null);
  const [wizardError, setWizardError] = useState<string | null>(null);
  const [wizardConfigError, setWizardConfigError] = useState<boolean>(false);
  const [searchPage, setSearchPage] = useState<number>(1);
  const [hasMoreNumbers, setHasMoreNumbers] = useState<boolean>(false);

  // SIP Trunk Form State
  const [trunkName, setTrunkName] = useState('');
  const [outboundAddr, setOutboundAddr] = useState('');
  const [sipUsername, setSipUsername] = useState('');
  const [sipRealm, setSipRealm] = useState('');
  const [submittingSip, setSubmittingSip] = useState(false);

  // Telephony Connection State
  const [providerConnection, setProviderConnection] = useState<any>(null);
  const [loadingConnection, setLoadingConnection] = useState(true);
  const [showConnectModal, setShowConnectModal] = useState(false);
  const [connectProvider, setConnectProvider] = useState('vobiz');
  const [authId, setAuthId] = useState('');
  const [authToken, setAuthToken] = useState('');
  const [sandboxMode, setSandboxMode] = useState(true);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [submittingConnection, setSubmittingConnection] = useState(false);

  useEffect(() => {
    fetchInitialData();
  }, []);

  const fetchInitialData = async () => {
    try {
      await Promise.all([
        fetchNumbers(),
        fetchTrunks(),
        fetchAgents(),
        fetchAllowance(),
        fetchOrgKyc(),
        fetchWallet(),
        fetchConnection()
      ]);
    } finally {
      setLoading(false);
    }
  };


  const fetchAllowance = async () => {
    try {
      const res = await fetch('/api/phone-numbers/allowance');
      if (res.ok) {
        const data = await res.json();
        if (typeof data.remaining === 'number') {
          setAllowanceRemaining(data.remaining);
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  const fetchOrgKyc = async () => {
    try {
      const res = await fetch('/api/v1/kyc');
      if (res.ok) {
        const data = await res.json();
        setOrgKycStatus(data.kyc?.status || 'NOT_STARTED');
      }
    } catch (e) {}
  };

  const fetchWallet = async () => {
    try {
      const res = await fetch('/api/v1/billing/balance');
      if (res.ok) {
        const data = await res.json();
        setWalletBalance(data.balance ?? 0);
      }
    } catch (e) {}
  };

  const fetchConnection = async () => {
    try {
      const res = await fetch('/api/v1/telephony/provider');
      if (res.ok) {
        const data = await res.json();
        setProviderConnection(data);
      }
    } catch (e) {
      console.error("Failed to fetch provider connection:", e);
    } finally {
      setLoadingConnection(false);
    }
  };

  const handleConnectProvider = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authId || !authToken) {
      setConnectError("API Credentials are required.");
      return;
    }
    setSubmittingConnection(true);
    setConnectError(null);
    try {
      const res = await fetch('/api/v1/telephony/provider/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: connectProvider,
          credentials: {
            auth_id: authId,
            auth_token: authToken,
            sandbox_mode: sandboxMode
          }
        })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || data.message || "Failed to connect.");
      }
      setShowConnectModal(false);
      setAuthId('');
      setAuthToken('');
      await fetchConnection();
    } catch (err: any) {
      setConnectError(err.message || "Failed to verify and connect provider.");
    } finally {
      setSubmittingConnection(false);
    }
  };

  const handleDisconnectProvider = async () => {
    const activeNums = numbers.filter(n => n.status === 'active');
    let msg = "Disconnect this telephony provider? Any active phone numbers will stop routing calls.";
    if (activeNums.length > 0) {
      msg = `These phone numbers are currently active: ${activeNums.map(n => n.phone_number).join(', ')}. Disconnecting the provider will stop incoming and outgoing calls. Do you want to proceed?`;
    }
    if (!confirm(msg)) return;

    try {
      const res = await fetch('/api/v1/telephony/provider/disconnect?force=true', {
        method: 'POST'
      });
      if (res.ok) {
        await fetchConnection();
      } else {
        const err = await res.json();
        alert(err.detail || err.message || "Failed to disconnect.");
      }
    } catch (e) {
      console.error(e);
    }
  };

  const fetchNumbers = async () => {

    try {
      const res = await fetch('/api/telephony/numbers');
      const data = await res.json();
      if (data.numbers) setNumbers(data.numbers);
    } catch (e) {
      console.error("Failed to fetch phone numbers:", e);
    }
  };

  const fetchTrunks = async () => {
    try {
      const res = await fetch('/api/telephony/sip-trunks');
      const data = await res.json();
      if (data.trunks) setTrunks(data.trunks);
    } catch (e) {
      console.error("Failed to fetch SIP trunks:", e);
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

  const executeSearchNumbers = async (pageNumber: number, append: boolean) => {
    setSearchingNumbers(true);
    setWizardError(null);
    setWizardConfigError(false);
    try {
      const params = new URLSearchParams({
        country: searchCountry,
        number_type: searchType,
        page: pageNumber.toString(),
        page_size: '15'
      });
      if (searchAreaCode) {
        params.append('area_code', searchAreaCode);
      }
      const res = await fetch(`/api/phone-numbers/available?${params.toString()}`);
      if (res.status === 503) {
        setWizardConfigError(true);
        setWizardError("Real telephony provider credentials are required to provision real numbers.");
        return;
      }
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || data.message || "Failed to search numbers.");
      }
      
      const newNumbers = data.numbers || [];
      if (append) {
        setAvailableNumbers(prev => [...prev, ...newNumbers]);
      } else {
        setAvailableNumbers(newNumbers);
      }
      
      setSearchPage(pageNumber);
      
      const total = data.total || 0;
      const loaded = (append ? availableNumbers.length : 0) + newNumbers.length;
      setHasMoreNumbers(loaded < total);
      
      if (!append) {
        setWizardStep(2);
      }
    } catch (e: any) {
      setWizardError(e.message || "Unable to search phone numbers. Please try again.");
    } finally {
      setSearchingNumbers(false);
    }
  };

  const handleSearchNumbers = async (e: React.FormEvent) => {
    e.preventDefault();
    await executeSearchNumbers(1, false);
  };

  const handleLoadMoreNumbers = async () => {
    await executeSearchNumbers(searchPage + 1, true);
  };


  const handleSelectNumber = (num: AvailableNumber) => {
    setSelectedNumber(num);
    // KYC gate for India
    if (num.country === 'IN' && orgKycStatus !== 'VERIFIED') {
      setWizardStep(4); // Show KYC requirement step
    } else {
      setWizardStep(3);
    }
  };

  const handlePurchaseNumber = async () => {
    if (!selectedNumber) return;
    setSubmittingProvision(true);
    setWizardError(null);
    setProvisionSuccess(null);
    try {
      // Use the full purchase flow: debit wallet → Vobiz provision → ACTIVE
      const idempotency_key = `purch_${Date.now()}_${selectedNumber.phone_number.replace(/[^0-9]/g, '')}`;
      const res = await fetch('/api/v1/phone-numbers/purchase', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phone_number: selectedNumber.phone_number,
          country: selectedNumber.country,
          number_type: selectedNumber.number_type,
          area_code: selectedNumber.area_code || undefined,
          friendly_name: friendlyName || undefined,
          agent_id: selectedAgentId || undefined,
          idempotency_key
        })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || data.message || data.error || 'Purchase failed.');
      }
      setProvisionSuccess(data);
      await fetchNumbers();
      await fetchWallet();
      // Auto-close after 3 seconds
      setTimeout(() => { setShowProvisionModal(false); resetWizard(); }, 3000);
    } catch (e: any) {
      setWizardError(e.message || 'Purchase failed. Please try again.');
    } finally {
      setSubmittingProvision(false);
    }
  };

  // Legacy fallback for non-purchase provisioning (admin use)
  const handleConfirmProvision = async () => {
    await handlePurchaseNumber();
  };

  const resetWizard = () => {
    setWizardStep(1);
    setAvailableNumbers([]);
    setSelectedNumber(null);
    setSearchAreaCode('');
    setFriendlyName('');
    setSelectedAgentId('');
    setProvisionSuccess(null);
    setWizardError(null);
    setWizardConfigError(false);
  };

  const handleAssignAgent = async (phoneId: string, agentId: string) => {
    try {
      await fetch('/api/telephony/numbers/assign', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phoneId,
          agentId: agentId || null
        })
      });
      fetchNumbers();
    } catch (e) {
      console.error("Failed to assign agent:", e);
    }
  };

  const handleReleaseNumber = async (id: string) => {
    if (!confirm("Release this phone number? Outbound & inbound calls will immediately stop routing.")) return;
    try {
      const res = await fetch(`/api/phone-numbers/${id}`, { method: 'DELETE' });
      if (res.ok) {
        fetchNumbers();
      } else {
        const err = await res.json();
        alert(`Failed to release number: ${err.message || err.error}`);
      }
    } catch (e) {
      console.error("Failed to release number:", e);
    }
  };

  const handleCreateSipTrunk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!trunkName || !outboundAddr) return;
    setSubmittingSip(true);
    try {
      const res = await fetch('/api/telephony/sip-trunks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: trunkName,
          outboundAddress: outboundAddr,
          username: sipUsername || undefined,
          authRealm: sipRealm || undefined
        })
      });
      if (res.ok) {
        setShowSipModal(false);
        setTrunkName(''); setOutboundAddr(''); setSipUsername(''); setSipRealm('');
        fetchTrunks();
      }
    } finally {
      setSubmittingSip(false);
    }
  };

  const handleDeleteTrunk = async (id: string) => {
    try {
      await fetch(`/api/telephony/sip-trunks/${id}`, { method: 'DELETE' });
      fetchTrunks();
    } catch (e) {
      console.error("Failed to delete trunk:", e);
    }
  };

  const handleOpenKycUpload = (id: string) => {
    setKycNumberId(id);
    setShowKycModal(true);
  };

  const handleKycSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!kycNumberId || !kycFile) return;
    setUploadingKyc(true);
    try {
      const formData = new FormData();
      formData.append('documentType', kycDocumentType);
      formData.append('file', kycFile);
      
      const res = await fetch(`/api/v1/phone-numbers/${kycNumberId}/kyc`, {
        method: 'POST',
        body: formData
      });
      if (res.ok) {
        setShowKycModal(false);
        setKycFile(null);
        fetchNumbers();
      } else {
        const err = await res.json();
        alert(err.message || "Failed to upload KYC");
      }
    } catch (e) {
      console.error("KYC upload failed:", e);
    } finally {
      setUploadingKyc(false);
    }
  };

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      
      {/* HEADER BAR */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl shadow-2xl">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Phone className="w-5 h-5 text-teal-400" /> {"Phone Numbers & Voice Routing"}
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Provision real phone numbers, route incoming calls to AI Employees, and manage enterprise SIP integrations.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => setShowSipModal(true)}
            className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-white font-semibold text-xs flex items-center gap-1.5 transition-all"
          >
            <Server className="w-4 h-4 text-blue-400" /> Add BYO SIP Trunk
          </button>

          <button
            onClick={() => { resetWizard(); setShowProvisionModal(true); }}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-teal-500 to-emerald-500 hover:from-teal-400 hover:to-emerald-400 text-white font-semibold text-xs shadow-lg shadow-teal-500/20 flex items-center gap-1.5 transition-all"
          >
            <Plus className="w-4 h-4" /> Get a Qeta Number
          </button>
        </div>
      </div>

      {/* Org KYC Banner */}
      <OrgKYCVerification
        compact={true}
        onVerified={() => { setOrgKycStatus('VERIFIED'); fetchOrgKyc(); }}
      />

      {/* Wallet Balance Bar */}
      {walletBalance !== null && (
        <div className="flex items-center gap-3 px-4 py-3 bg-[#0c0c10] border border-white/10 rounded-2xl">
          <Wallet className="w-4 h-4 text-indigo-400" />
          <span className="text-xs text-gray-400">Qeta Wallet Balance:</span>
          <span className="text-sm font-bold text-white">₹{walletBalance.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
          {walletBalance < 799 && (
            <span className="ml-auto text-xs text-amber-300 flex items-center gap-1">
              <AlertTriangle className="w-3.5 h-3.5" /> Low balance — <a href="#billing" className="underline hover:text-amber-200">Add credits</a>
            </span>
          )}
        </div>
      )}

      {/* PHONE SERVICE CONNECTION STATUS */}
      <div className="bg-[#0c0c10] border border-white/10 rounded-3xl p-6 backdrop-blur-xl space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-white/5">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
            <Server className="w-4 h-4 text-indigo-400" /> Phone Service
          </h3>
          {providerConnection?.connected && (
            <button
              onClick={handleDisconnectProvider}
              className="px-3.5 py-1.5 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/20 text-xs font-semibold transition-all"
            >
              Disconnect Provider
            </button>
          )}
        </div>

        {loadingConnection ? (
          <div className="flex items-center gap-2 text-xs text-gray-400 py-2">
            <Loader2 className="w-4 h-4 animate-spin text-indigo-400" /> Loading telephony connection...
          </div>
        ) : providerConnection?.connected ? (
          <div className="grid grid-cols-1 md:grid-cols-5 gap-4 text-xs font-sans">
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-500 block font-sans">Connected</span>
              <span className="text-emerald-400 font-bold flex items-center gap-1 mt-1 font-sans">
                <CheckCircle2 className="w-3.5 h-3.5" /> Yes
              </span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-500 block font-sans">Provider</span>
              <span className="text-white font-bold uppercase mt-1 block font-mono">
                {providerConnection.provider}
              </span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-500 block font-sans">Connection Status</span>
              <span className="text-emerald-400 font-semibold mt-1 flex items-center gap-1 font-sans">
                Active & Verified
              </span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-500 block font-sans">Last Verified</span>
              <span className="text-gray-300 font-mono mt-1 block">
                {providerConnection.last_verified_at ? new Date(providerConnection.last_verified_at).toLocaleString() : 'N/A'}
              </span>
            </div>
            <div className="p-3 bg-white/5 border border-white/10 rounded-2xl">
              <span className="text-[10px] text-gray-500 block font-sans">Available Capabilities</span>
              <span className="text-white font-semibold mt-1 block font-sans">
                Voice (Inbound/Outbound), SMS
              </span>
            </div>
          </div>
        ) : (
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 py-2 text-xs font-sans">
            <div className="space-y-1">
              <p className="text-gray-300 font-medium">Connect your phone provider to use real phone numbers with your AI Employees.</p>
              <p className="text-gray-500 text-[11px]">Configure your carrier credentials to start searching for and provisioning numbers.</p>
            </div>
            <button
              onClick={() => { setConnectError(null); setShowConnectModal(true); }}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold shadow-lg shadow-indigo-600/20 shrink-0 transition-all font-sans"
            >
              Connect Provider
            </button>
          </div>
        )}
      </div>

      {/* PHONE NUMBERS CATALOG TABLE */}
      <div className="bg-[#0c0c10] border border-white/10 rounded-3xl p-6 backdrop-blur-xl">

        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
            <Radio className="w-4 h-4 text-teal-400" /> Active Phone Numbers ({numbers.length})
          </h3>
          <div className="flex items-center gap-2">
            <button 
              onClick={() => setShowAdvanced(!showAdvanced)} 
              className="text-xs text-gray-400 hover:text-white px-2.5 py-1 rounded bg-white/5 border border-white/10"
            >
              {showAdvanced ? "Hide Advanced Settings" : "Show Advanced Settings"}
            </button>
            <button onClick={fetchInitialData} className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-12 text-gray-400 text-sm gap-2">
            <Loader2 className="w-5 h-5 animate-spin text-teal-400" /> Loading phone inventory...
          </div>
        ) : numbers.length === 0 ? (
          <div className="text-center py-12 text-gray-500 text-sm space-y-3">
            <Phone className="w-10 h-10 mx-auto text-gray-600" />
            <p>No phone numbers provisioned yet. Click <strong>Get a Qeta Number</strong> above to get started.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-gray-300 text-xs">
              <thead className="text-[10px] text-gray-500 uppercase border-b border-white/10 bg-white/5">
                <tr>
                  <th className="py-3.5 px-4">{"Phone Number & Name"}</th>
                  {showAdvanced && <th className="py-3.5 px-4 font-sans">Carrier Provider</th>}
                  <th className="py-3.5 px-4 font-sans">Monthly Subscription</th>
                  <th className="py-3.5 px-4 font-sans">Assigned AI Employee</th>
                  <th className="py-3.5 px-4 font-sans">Capabilities</th>
                  <th className="py-3.5 px-4 font-sans">Status</th>
                  <th className="py-3.5 px-4 text-right font-sans">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 font-mono">
                {numbers.map(num => (
                  <tr key={num.id} className="hover:bg-white/5 transition-colors">
                    <td className="py-4 px-4 font-medium text-white font-sans">
                      <div className="font-mono text-teal-300 font-semibold">{num.phone_number}</div>
                      <div className="text-xs text-gray-500">{num.friendly_name || 'Business Line'}</div>
                      {num.kyc_status === 'PENDING' && (
                        <div className="mt-1 flex items-center gap-1.5">
                          <span className="px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 text-[9px] border border-amber-500/20 font-sans font-bold">KYC REQUIRED</span>
                          <button
                            onClick={() => handleOpenKycUpload(num.id)}
                            className="text-teal-400 hover:text-teal-300 text-[9px] font-sans font-semibold flex items-center gap-0.5 font-bold"
                          >
                            <FileText className="w-2.5 h-2.5" /> Upload KYC
                          </button>
                        </div>
                      )}
                    </td>
                    {showAdvanced && (
                      <td className="py-4 px-4 text-xs font-sans capitalize">
                        <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-gray-300 uppercase font-mono text-[9px]">
                          {num.provider}
                        </span>
                      </td>
                    )}
                    <td className="py-4 px-4 text-xs font-sans">
                      <span className="text-teal-300 font-bold font-mono">
                        {num.qeta_price_monthly ? (
                          `${num.currency === 'INR' ? '₹' : '$'}${num.qeta_price_monthly}/mo`
                        ) : (
                          '₹799/mo'
                        )}
                      </span>
                    </td>
                    <td className="py-4 px-4 font-sans" onClick={e => e.stopPropagation()}>
                      <select
                        value={num.assigned_agent_id || ''}
                        onChange={e => handleAssignAgent(num.id, e.target.value)}
                        disabled={num.kyc_status === 'PENDING'}
                        className="px-3 py-1.5 bg-gray-900 border border-white/10 rounded-xl text-xs text-white outline-none focus:border-teal-400 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        <option value="" className="bg-gray-900">Unassigned (No Agent Binding)</option>
                        {agents.map(a => (
                          <option key={a.id} value={a.id} className="bg-gray-900">🤖 {a.name} ({a.purpose})</option>
                        ))}
                      </select>
                    </td>
                    <td className="py-4 px-4 font-sans text-xs">
                      <div className="flex gap-2">
                        <span className={`px-2 py-0.5 rounded text-[10px] ${num.voice_enabled !== false ? 'bg-teal-500/10 text-teal-400 border border-teal-500/20' : 'bg-gray-500/10 text-gray-500'}`}>Voice</span>
                        <span className={`px-2 py-0.5 rounded text-[10px] ${num.sms_enabled !== false ? 'bg-teal-500/10 text-teal-400 border border-teal-500/20' : 'bg-gray-500/10 text-gray-500'}`}>SMS</span>
                      </div>
                    </td>
                    <td className="py-4 px-4 font-sans text-xs">
                      {num.kyc_status === 'PENDING' ? (
                        <span className="px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center gap-1 w-fit font-bold">
                          PENDING KYC
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1 w-fit">
                          <span className="w-1 h-1 rounded-full bg-emerald-400 animate-pulse"></span> Active
                        </span>
                      )}
                    </td>
                    <td className="py-4 px-4 text-right font-sans">
                      <button
                        onClick={() => handleReleaseNumber(num.id)}
                        title="Release Number"
                        className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* BYO SIP TRUNKS PANEL */}
      <div className="bg-[#0c0c10] border border-white/10 rounded-3xl p-6 backdrop-blur-xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
            <Server className="w-4 h-4 text-blue-400" /> Enterprise BYO SIP Trunks ({trunks.length})
          </h3>
        </div>

        {(showAdvanced || trunks.length > 0) && (
          trunks.length === 0 ? (
            <p className="text-xs text-gray-500 text-center py-6">No custom SIP trunks registered. Click <strong>Add BYO SIP Trunk</strong> to connect enterprise PBX.</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {trunks.map(t => (
                <div key={t.id} className="p-4 bg-white/5 border border-white/10 rounded-2xl space-y-2 relative">
                  <button onClick={() => handleDeleteTrunk(t.id)} className="absolute top-4 right-4 text-gray-500 hover:text-rose-400">
                    <Trash2 className="w-4 h-4" />
                  </button>
                  <h4 className="text-sm font-bold text-white flex items-center gap-2"><Server className="w-4 h-4 text-blue-400" /> {t.name}</h4>
                  <p className="text-xs font-mono text-gray-400">Address: {t.outbound_address}</p>
                  {t.username && <p className="text-xs font-mono text-gray-500">User: {t.username} | Realm: {t.auth_realm || 'Default'}</p>}
                </div>
              ))}
            </div>
          )
        )}
      </div>

      {/* PROVISION PHONE NUMBER MODAL */}
      {showProvisionModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative space-y-4">
            
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-2 border-b border-white/5">
              <div className="flex items-center gap-2">
                <Globe className="w-5 h-5 text-teal-400" />
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">Get your Qeta Business Number</h3>
              </div>
              <button onClick={() => setShowProvisionModal(false)} className="text-gray-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Allowance Remaining Indicator */}
            {allowanceRemaining > 0 && (
              <div className="p-3 bg-teal-500/10 border border-teal-500/20 rounded-xl flex items-center gap-2.5 text-teal-400 text-xs">
                <Info className="w-4 h-4 shrink-0" />
                <span>You have <strong>{allowanceRemaining}</strong> free test call remaining in your account.</span>
              </div>
            )}

            {/* ERROR DISPLAY */}
            {wizardError && (
              <div className="p-4 bg-rose-500/10 border border-rose-500/20 rounded-xl flex items-start gap-3 text-rose-400 text-xs">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold block">Configuration Required</span>
                  <span>{wizardError}</span>
                  {wizardConfigError && (
                    <span className="block mt-2 text-gray-400 font-sans">
                      Please contact your platform administrator to set up active telephony provider credentials.
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* STEP 1: Search Parameters */}
            {wizardStep === 1 && !wizardConfigError && (
              !providerConnection?.connected ? (
                <div className="space-y-4 py-4 text-center font-sans text-xs">
                  <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto" />
                  <p className="text-gray-300 font-semibold">Connect a phone provider to search for numbers.</p>
                  <p className="text-gray-500">Go to Settings &gt; Phone and connect your telephony provider (Vobiz) first.</p>
                  <div className="flex justify-center pt-2">
                    <button type="button" onClick={() => setShowProvisionModal(false)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5 font-semibold">Close</button>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleSearchNumbers} className="space-y-4 text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-gray-400 font-medium block mb-1">Country</label>
                      <select
                        value={searchCountry}
                        onChange={e => setSearchCountry(e.target.value)}
                        className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                      >
                        <option value="IN" className="bg-gray-900">India (IN)</option>
                        <option value="US" className="bg-gray-900">United States (US)</option>
                        <option value="CA" className="bg-gray-900">Canada (CA)</option>
                        <option value="GB" className="bg-gray-900">United Kingdom (GB)</option>
                      </select>
                    </div>

                    <div>
                      <label className="text-gray-400 font-medium block mb-1">Number Type</label>
                      <select
                        value={searchType}
                        onChange={e => setSearchType(e.target.value)}
                        className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                      >
                        <option value="local" className="bg-gray-900">Local Number</option>
                        <option value="tollFree" className="bg-gray-900">Toll-Free</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label className="text-gray-400 font-medium block mb-1">Area Code (Optional)</label>
                    <input
                      type="text"
                      maxLength={3}
                      placeholder="e.g. 40"
                      value={searchAreaCode}
                      onChange={e => setSearchAreaCode(e.target.value.replace(/\D/g, ''))}
                      className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400 font-mono text-center text-sm tracking-wider"
                    />
                  </div>

                  <div className="flex justify-end gap-2 pt-2 border-t border-white/5">
                    <button type="button" onClick={() => setShowProvisionModal(false)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                    <button 
                      type="submit" 
                      disabled={searchingNumbers}
                      className="px-5 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-white font-bold disabled:opacity-50 flex items-center gap-1.5"
                    >
                      {searchingNumbers && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Search Available Numbers
                    </button>
                  </div>
                </form>
              )
            )}


            {/* STEP 2: Show available results */}
            {wizardStep === 2 && (
              <div className="space-y-4 text-xs">
                <p className="text-gray-400">Select one of the available numbers below:</p>

                {availableNumbers.length === 0 ? (
                  <div className="text-center py-6 text-gray-500">
                    No available numbers matching your search filters. Please try another area code.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                    {availableNumbers.map((num, idx) => (
                      <div 
                        key={idx} 
                        className="p-3 bg-white/5 border border-white/10 rounded-2xl flex items-center justify-between hover:bg-white/10 hover:border-teal-500/50 transition-all"
                      >
                        <div>
                          <div className="font-mono text-white text-sm font-semibold">{num.phone_number}</div>
                          <div className="text-[10px] text-gray-500">Local Area Code: {num.area_code} ({num.country})</div>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="text-teal-300 font-bold font-mono text-xs">
                            {num.qeta_price_monthly ? (
                              `${num.currency === 'INR' ? '₹' : '$'}${num.qeta_price_monthly}/mo`
                            ) : (
                              '₹799/mo'
                            )}
                          </span>
                          <button 
                            onClick={() => handleSelectNumber(num)}
                            className="px-3 py-1.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-white font-bold"
                          >
                            Select
                          </button>
                        </div>
                      </div>
                    ))}
                    {hasMoreNumbers && (
                      <div className="pt-2 text-center">
                        <button
                          type="button"
                          onClick={handleLoadMoreNumbers}
                          disabled={searchingNumbers}
                          className="px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10 text-gray-300 font-semibold text-xs flex items-center justify-center gap-1 mx-auto"
                        >
                          {searchingNumbers && <Loader2 className="w-3 h-3 animate-spin" />}
                          Load More Numbers
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex justify-between items-center pt-2 border-t border-white/5">
                  <button type="button" onClick={() => setWizardStep(1)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5">Back</button>
                  <button type="button" onClick={() => setShowProvisionModal(false)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                </div>
              </div>
            )}

            {/* STEP 3: Confirm and Purchase */}
            {wizardStep === 3 && selectedNumber && (
              <div className="space-y-4 text-xs">
                {/* Success state */}
                {provisionSuccess ? (
                  <div className="text-center py-6 space-y-3">
                    <CheckCircle2 className="w-12 h-12 text-emerald-400 mx-auto" />
                    <p className="text-sm font-bold text-white">Number Provisioned!</p>
                    <p className="font-mono text-teal-300 text-lg">{provisionSuccess.number?.phone_number}</p>
                    <p className="text-xs text-gray-400">{provisionSuccess.message}</p>
                    <p className="text-xs text-gray-600">Closing automatically...</p>
                  </div>
                ) : (
                  <>
                    <div className="p-4 bg-white/5 border border-white/10 rounded-2xl space-y-3">
                      <div className="text-center">
                        <span className="text-gray-500 uppercase tracking-widest text-[10px] block">Selected phone number</span>
                        <span className="font-mono text-teal-300 text-xl font-bold block mt-1">{selectedNumber.phone_number}</span>
                      </div>

                      <div className="border-t border-white/5 pt-3 space-y-2 font-sans text-xs">
                        <div className="flex justify-between">
                          <span className="text-gray-400">Monthly subscription:</span>
                          <span className="text-teal-300 font-bold font-mono">
                            {selectedNumber.qeta_price_monthly ? (
                              `${selectedNumber.currency === 'INR' ? '₹' : '$'}${selectedNumber.qeta_price_monthly}/month`
                            ) : (
                              '₹799/month'
                            )}
                          </span>
                        </div>
                        {selectedNumber.setup_cost ? (
                          <div className="flex justify-between">
                            <span className="text-gray-400">One-time setup fee:</span>
                            <span className="text-white font-bold font-mono">
                              {selectedNumber.currency === 'INR' ? '₹' : '$'}{selectedNumber.setup_cost}
                            </span>
                          </div>
                        ) : null}
                        <div className="flex justify-between">
                          <span className="text-gray-400">Capabilities:</span>
                          <span className="text-white font-semibold">Voice ✓, SMS ✓</span>
                        </div>
                        {/* Wallet balance check */}
                        {walletBalance !== null && (
                          <div className={`flex justify-between pt-1 border-t border-white/5 ${walletBalance < (selectedNumber.qeta_price_monthly || 799) ? 'text-red-300' : 'text-emerald-300'}`}>
                            <span className="text-gray-400">Your wallet balance:</span>
                            <span className="font-bold font-mono">₹{walletBalance.toFixed(2)}</span>
                          </div>
                        )}
                      </div>
                    </div>

                    {walletBalance !== null && walletBalance < (selectedNumber.qeta_price_monthly || 799) && (
                      <div className="p-3 bg-red-500/10 border border-red-500/20 text-red-300 rounded-xl text-xs flex items-start gap-2">
                        <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                        <span>Insufficient balance. Please add credits to your Qeta wallet before purchasing.</span>
                      </div>
                    )}

                    {selectedNumber.country === 'IN' && (
                      <div className="p-3 bg-amber-500/10 border border-amber-500/20 text-amber-400 rounded-xl text-xs space-y-1">
                        <span className="font-bold flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5" /> India DID Regulatory Notice</span>
                        <p className="text-[10px] leading-relaxed text-gray-400 font-sans">
                          Indian local numbers require business verification (eKYC) to activate inbound routing. Payment will be charged from your Qeta wallet immediately.
                        </p>
                      </div>
                    )}

                    <div>
                      <label className="text-gray-400 font-medium block mb-1">Friendly Label / Name</label>
                      <input
                        type="text"
                        placeholder="e.g. Receptionist Hotline"
                        value={friendlyName}
                        onChange={e => setFriendlyName(e.target.value)}
                        className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                      />
                    </div>

                    <div>
                      <label className="text-gray-400 font-medium block mb-1">Assign to AI Employee (Optional)</label>
                      <select
                        value={selectedAgentId}
                        onChange={e => setSelectedAgentId(e.target.value)}
                        className="w-full px-3 py-2 bg-[#0c0c14] border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                      >
                        <option value="">Don't assign yet</option>
                        {agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
                      </select>
                    </div>

                    <div className="flex justify-between items-center pt-2 border-t border-white/5">
                      <button type="button" onClick={() => setWizardStep(2)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5">Back</button>
                      <div className="flex gap-2">
                        <button type="button" onClick={() => setShowProvisionModal(false)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                        <button
                          onClick={handlePurchaseNumber}
                          disabled={submittingProvision || (walletBalance !== null && walletBalance < (selectedNumber.qeta_price_monthly || 799))}
                          className="px-5 py-2 rounded-xl bg-gradient-to-r from-teal-500 to-emerald-500 hover:from-teal-400 hover:to-emerald-400 text-white font-bold disabled:opacity-50 flex items-center gap-1.5 shadow-lg shadow-teal-500/20"
                        >
                          {submittingProvision && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                          Confirm & Purchase
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {/* STEP 4: KYC gate — India number selected but KYC not verified */}
            {wizardStep === 4 && selectedNumber && (
              <div className="space-y-4">
                <div className="text-center space-y-2">
                  <ShieldAlert className="w-10 h-10 text-amber-400 mx-auto" />
                  <p className="text-sm font-bold text-white">Business Verification Required</p>
                  <p className="text-xs text-gray-400">Indian phone numbers require your business to be verified first.</p>
                </div>
                <div className="p-4 bg-amber-500/10 border border-amber-500/20 rounded-xl space-y-2">
                  <p className="text-xs text-amber-300 font-semibold">You selected: {selectedNumber.phone_number}</p>
                  <p className="text-xs text-gray-400">Complete your business verification (eKYC), then return here to purchase this number.</p>
                </div>
                <OrgKYCVerification
                  compact={false}
                  onVerified={() => { setOrgKycStatus('VERIFIED'); fetchOrgKyc(); setWizardStep(3); }}
                />
                <div className="flex gap-3 pt-2 border-t border-white/5">
                  <button onClick={() => setWizardStep(2)} className="flex-1 px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5 text-xs">← Back to numbers</button>
                  <button onClick={() => setShowProvisionModal(false)} className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5 text-xs">Cancel</button>
                </div>
              </div>
            )}

          </div>
        </div>
      )}

      {/* CONNECT TELEPHONY PROVIDER MODAL */}

      {showConnectModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative space-y-4 font-sans text-xs">
            
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-2 border-b border-white/5">
              <div className="flex items-center gap-2">
                <Server className="w-5 h-5 text-indigo-400" />
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">Connect Phone Provider</h3>
              </div>
              <button onClick={() => setShowConnectModal(false)} className="text-gray-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            {connectError && (
              <div className="p-3 bg-rose-500/10 border border-rose-500/20 text-rose-400 rounded-xl">
                {connectError}
              </div>
            )}

            <form onSubmit={handleConnectProvider} className="space-y-4">
              <div>
                <label className="text-gray-400 font-medium block mb-1">Choose your phone provider</label>
                <div className="grid grid-cols-3 gap-2">
                  <button
                    type="button"
                    onClick={() => setConnectProvider('vobiz')}
                    className={`p-3 rounded-2xl border text-center font-bold transition-all ${
                      connectProvider === 'vobiz'
                        ? 'bg-indigo-600/10 border-indigo-500 text-indigo-400 shadow'
                        : 'bg-white/5 border-white/5 text-gray-400 hover:border-white/10'
                    }`}
                  >
                    Vobiz
                  </button>
                  <button
                    type="button"
                    disabled
                    className="p-3 rounded-2xl bg-white/5 border border-white/5 text-gray-600 cursor-not-allowed text-center"
                  >
                    Twilio
                    <span className="block text-[8px] text-gray-500 font-normal mt-0.5">Coming soon</span>
                  </button>
                  <button
                    type="button"
                    disabled
                    className="p-3 rounded-2xl bg-white/5 border border-white/5 text-gray-600 cursor-not-allowed text-center"
                  >
                    Telnyx
                    <span className="block text-[8px] text-gray-500 font-normal mt-0.5">Coming soon</span>
                  </button>
                </div>
              </div>

              {connectProvider === 'vobiz' && (
                <div className="space-y-3">
                  <div>
                    <label className="text-gray-400 font-medium block mb-1 font-sans">Vobiz Auth ID / Username *</label>
                    <input
                      type="text"
                      required
                      placeholder="e.g. VBZ12345"
                      value={authId}
                      onChange={e => setAuthId(e.target.value)}
                      className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-indigo-500 font-mono"
                    />
                  </div>

                  <div>
                    <label className="text-gray-400 font-medium block mb-1 font-sans">Vobiz Auth Token / Password *</label>
                    <input
                      type="password"
                      required
                      placeholder="••••••••••••••••"
                      value={authToken}
                      onChange={e => setAuthToken(e.target.value)}
                      className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-indigo-500 font-mono"
                    />
                  </div>

                  <div className="flex items-center gap-2 pt-1">
                    <input
                      type="checkbox"
                      id="sandboxMode"
                      checked={sandboxMode}
                      onChange={e => setSandboxMode(e.target.checked)}
                      className="w-4 h-4 rounded bg-white/5 border-white/10 focus:ring-0 cursor-pointer"
                    />
                    <label htmlFor="sandboxMode" className="text-gray-400 font-sans cursor-pointer select-none">
                      Use Sandbox / Test Mode
                    </label>
                  </div>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2 border-t border-white/5 font-sans">
                <button
                  type="button"
                  onClick={() => setShowConnectModal(false)}
                  className="px-4 py-2 rounded-xl text-gray-400 hover:text-white bg-white/5 font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingConnection}
                  className="px-5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold disabled:opacity-50 flex items-center gap-1.5 shadow-lg shadow-indigo-600/20"
                >
                  {submittingConnection && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Connect & Verify
                </button>
              </div>
            </form>

          </div>
        </div>
      )}




      {/* KYC DOCUMENT UPLOAD MODAL */}
      {showKycModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative space-y-4">
            <button onClick={() => setShowKycModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2">
              <FileText className="w-5 h-5 text-teal-400" />
              <h3 className="text-base font-bold text-white">Upload Regulatory KYC</h3>
            </div>
            
            <form onSubmit={handleKycSubmit} className="space-y-4 text-xs font-sans">
              <div>
                <label className="text-gray-400 font-medium block mb-1">Document Type *</label>
                <select
                  value={kycDocumentType}
                  onChange={e => setKycDocumentType(e.target.value)}
                  className="w-full px-3 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-teal-400"
                >
                  <option value="business_license" className="bg-gray-900 font-sans">Certificate of Incorporation / GST Registry</option>
                  <option value="utility_bill" className="bg-gray-900 font-sans">Company Utility Bill (last 3 months)</option>
                  <option value="identity_proof" className="bg-gray-900 font-sans">Authorized Signatory Passport / Aadhaar Card</option>
                </select>
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1 font-sans">Upload File (PDF / Image) *</label>
                <input
                  type="file"
                  required
                  accept=".pdf,.png,.jpg,.jpeg"
                  onChange={e => setKycFile(e.target.files ? e.target.files[0] : null)}
                  className="w-full text-gray-300 bg-white/5 border border-white/10 rounded-xl p-2 cursor-pointer focus:border-teal-400 outline-none"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowKycModal(false)} className="px-3 py-1.5 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                <button 
                  type="submit" 
                  disabled={uploadingKyc || !kycFile} 
                  className="px-4 py-1.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-white font-bold flex items-center gap-1"
                >
                  {uploadingKyc && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Submit Regulatory Documents
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CREATE SIP TRUNK MODAL */}
      {showSipModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative">
            <button onClick={() => setShowSipModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <Server className="w-8 h-8 text-blue-400 mb-2" />
            <h3 className="text-base font-bold text-white mb-4">Register BYO-Carrier SIP Trunk</h3>

            <form onSubmit={handleCreateSipTrunk} className="space-y-3 text-xs">
              <div>
                <label className="text-gray-400 font-medium block mb-1">Trunk Profile Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Cisco PBX Office Trunk"
                  value={trunkName}
                  onChange={e => setTrunkName(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-blue-400"
                />
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1">Outbound Gateway Address (IP/Host) *</label>
                <input
                  type="text"
                  required
                  placeholder="sip.mycompany.com:5060"
                  value={outboundAddr}
                  onChange={e => setOutboundAddr(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-blue-400 font-mono"
                />
              </div>

              <div>
                <label className="text-gray-400 font-medium block mb-1">SIP Auth Username</label>
                <input
                  type="text"
                  placeholder="sip_user"
                  value={sipUsername}
                  onChange={e => setSipUsername(e.target.value)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-xl text-white outline-none focus:border-blue-400 font-mono"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowSipModal(false)} className="px-3 py-1.5 rounded-xl text-gray-400 hover:text-white bg-white/5">Cancel</button>
                <button type="submit" disabled={submittingSip || !trunkName || !outboundAddr} className="px-4 py-1.5 rounded-xl bg-blue-500 hover:bg-blue-400 text-white font-bold disabled:opacity-50">
                  {submittingSip ? 'Registering...' : 'Register Trunk'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
