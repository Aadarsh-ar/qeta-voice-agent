"use client";

import { useState, useEffect } from 'react';
import TelephonyManager from '@/components/TelephonyManager';
import OrgKYCVerification from '@/components/OrgKYCVerification';
import { 
  Radio, Shield, Key, Users, CreditCard, Layers, PhoneOff, Trash2, Plus, 
  RefreshCw, CheckCircle, Copy, AlertTriangle, Loader2, DollarSign, TrendingUp, Cpu
} from 'lucide-react';

interface BillingSummary {
  plan: string;
  planPrice: number;
  numbersSub: number;
  callUsage: number;
  aiUsage: number;
  total: number;
  status: string;
  activeSubscriptions: Array<{
    phone_number: string;
    qeta_price_monthly: number;
    status: string;
  }>;
}

interface AdminStats {
  revenue: number;
  cogs: number;
  grossProfit: number;
  grossMarginPct: number;
  mrr: number;
  telephonySpend: number;
  aiSpend: number;
}

interface AdminPricing {
  phone_pricing: Array<{
    id: string;
    provider: string;
    country: string;
    number_type: string;
    provider_cost_monthly: number;
    qeta_price_monthly: number;
    setup_cost: number;
    currency: string;
    active: number;
  }>;
  call_pricing: Array<{
    id: string;
    provider: string;
    direction: string;
    destination_country: string;
    provider_cost_per_minute: number;
    qeta_cost_per_minute: number;
    customer_charge_per_minute: number;
    currency: string;
  }>;
}

export default function SettingsView() {
  const [activeSubTab, setActiveSubTab] = useState<'telephony' | 'verification' | 'integrations' | 'dnc' | 'apikeys' | 'billing'>('telephony');

  // Phase 8 DNC State
  const [dncList, setDncList] = useState<any[]>([]);
  const [newDncPhone, setNewDncPhone] = useState('');
  const [newDncReason, setNewDncReason] = useState('opt_out');
  const [dncLoading, setDncLoading] = useState(false);

  // Phase 8 API Keys State
  const [apiKeys, setApiKeys] = useState<any[]>([]);
  const [newKeyName, setNewKeyName] = useState('');
  const [createdSecretKey, setCreatedSecretKey] = useState<string | null>(null);
  const [keysLoading, setKeysLoading] = useState(false);

  // White-Label Customer Billing State
  const [billingSummary, setBillingSummary] = useState<BillingSummary | null>(null);
  const [billingLoading, setBillingLoading] = useState(false);

  // Platform Admin Finance Dashboard States
  const [isAdmin, setIsAdmin] = useState(false);
  const [adminStats, setAdminStats] = useState<AdminStats | null>(null);
  const [adminPricing, setAdminPricing] = useState<AdminPricing | null>(null);
  const [reconciling, setReconciling] = useState(false);

  // Admin Pricing Input State
  const [priceProvider, setPriceProvider] = useState('vobiz');
  const [priceCountry, setPriceCountry] = useState('IN');
  const [priceNumType, setPriceNumType] = useState('local');
  const [priceCost, setPriceCost] = useState('499');
  const [priceQeta, setPriceQeta] = useState('799');
  const [updatingPricing, setUpdatingPricing] = useState(false);

  useEffect(() => {
    if (activeSubTab === 'dnc') fetchDNCList();
    if (activeSubTab === 'apikeys') fetchAPIKeys();
    if (activeSubTab === 'billing') {
      fetchBillingSummary();
      checkAdminStatusAndStats();
    }
  }, [activeSubTab]);

  const fetchDNCList = async () => {
    setDncLoading(true);
    try {
      const res = await fetch('/api/v1/dnc');
      const data = await res.json();
      if (data.suppressionList) setDncList(data.suppressionList);
    } catch (e) {
      console.error(e);
    } finally {
      setDncLoading(false);
    }
  };

  const handleAddDNC = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newDncPhone.trim()) return;
    try {
      await fetch('/api/v1/dnc', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phoneNumber: newDncPhone, reason: newDncReason })
      });
      setNewDncPhone('');
      fetchDNCList();
    } catch (e) {
      console.error(e);
    }
  };

  const handleRemoveDNC = async (id: string) => {
    try {
      await fetch(`/api/v1/dnc/${id}`, { method: 'DELETE' });
      fetchDNCList();
    } catch (e) {
      console.error(e);
    }
  };

  const fetchAPIKeys = async () => {
    setKeysLoading(true);
    try {
      const res = await fetch('/api/v1/settings/api-keys');
      const data = await res.json();
      if (data.apiKeys) setApiKeys(data.apiKeys);
    } catch (e) {
      console.error(e);
    } finally {
      setKeysLoading(false);
    }
  };

  const handleCreateAPIKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    try {
      const res = await fetch('/api/v1/settings/api-keys', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newKeyName })
      });
      const data = await res.json();
      if (data.apiKey?.apiKeySecret) {
        setCreatedSecretKey(data.apiKey.apiKeySecret);
      }
      setNewKeyName('');
      fetchAPIKeys();
    } catch (e) {
      console.error(e);
    }
  };

  const handleRevokeAPIKey = async (id: string) => {
    try {
      await fetch(`/api/v1/settings/api-keys/${id}`, { method: 'DELETE' });
      fetchAPIKeys();
    } catch (e) {
      console.error(e);
    }
  };

  const fetchBillingSummary = async () => {
    setBillingLoading(true);
    try {
      const res = await fetch('/api/v1/billing/summary');
      const data = await res.json();
      if (res.ok) setBillingSummary(data);
    } catch (e) {
      console.error(e);
    } finally {
      setBillingLoading(false);
    }
  };

  const checkAdminStatusAndStats = async () => {
    try {
      const res = await fetch('/api/v1/admin/telephony/stats');
      if (res.ok) {
        setIsAdmin(true);
        const data = await res.json();
        setAdminStats(data);
        
        // Also fetch pricing rules catalog
        const pricingRes = await fetch('/api/v1/admin/telephony/pricing');
        if (pricingRes.ok) {
          const pricingData = await pricingRes.json();
          setAdminPricing(pricingData);
        }
      } else {
        setIsAdmin(false);
      }
    } catch (e) {
      setIsAdmin(false);
    }
  };

  const handleRunReconcile = async () => {
    setReconciling(true);
    try {
      const res = await fetch('/api/v1/admin/telephony/reconcile', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        alert(`Reconciliation job complete. Checked: ${data.reconciled_count}. Anomalies: ${data.anomalies_detected.length}`);
        fetchBillingSummary();
        checkAdminStatusAndStats();
      }
    } catch (e) {
      console.error(e);
    } finally {
      setReconciling(false);
    }
  };

  const handleAddPricingRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setUpdatingPricing(true);
    try {
      const res = await fetch('/api/v1/admin/telephony/pricing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: priceProvider,
          country: priceCountry,
          numberType: priceNumType,
          providerCostMonthly: parseFloat(priceCost),
          qetaPriceMonthly: parseFloat(priceQeta),
          setupCost: 0.0,
          currency: priceCountry === 'IN' ? 'INR' : 'USD'
        })
      });
      if (res.ok) {
        alert("Pricing rule updated successfully.");
        // refresh stats
        checkAdminStatusAndStats();
      }
    } catch (e) {
      console.error(e);
    } finally {
      setUpdatingPricing(false);
    }
  };

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 bg-[#0c0c10] border border-white/10 rounded-3xl backdrop-blur-xl">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Shield className="w-5 h-5 text-indigo-400" /> Organization Settings & Infrastructure
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Manage phone numbers, BYO SIP trunks, DNC suppression, scoped API keys, and billing usage.
          </p>
        </div>
      </div>

      {/* SUB TAB NAVIGATION */}
      <div className="flex flex-wrap gap-2 p-1.5 bg-white/5 border border-white/10 rounded-2xl">
        <button
          onClick={() => setActiveSubTab('telephony')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'telephony' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Radio className="w-3.5 h-3.5" /> Phone Numbers & SIP
        </button>

        <button
          onClick={() => setActiveSubTab('verification')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'verification' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Shield className="w-3.5 h-3.5" /> Business Verification (eKYC)
        </button>

        <button
          onClick={() => setActiveSubTab('dnc')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'dnc' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <PhoneOff className="w-3.5 h-3.5" /> DNC Suppression List
        </button>

        <button
          onClick={() => setActiveSubTab('apikeys')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'apikeys' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Key className="w-3.5 h-3.5" /> Scoped API Keys
        </button>

        <button
          onClick={() => setActiveSubTab('integrations')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'integrations' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <Layers className="w-3.5 h-3.5" /> Integrations
        </button>

        <button
          onClick={() => setActiveSubTab('billing')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSubTab === 'billing' ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white hover:bg-white/5'
          }`}
        >
          <CreditCard className="w-3.5 h-3.5" /> Billing & Usage
        </button>
      </div>

      {/* TAB CONTENT */}
      <div>
        {activeSubTab === 'telephony' && <TelephonyManager />}
        {activeSubTab === 'verification' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl">
            <OrgKYCVerification />
          </div>
        )}

        {activeSubTab === 'dnc' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">Do-Not-Call (DNC) Suppression List</h3>
                <p className="text-xs text-gray-400 mt-1">Numbers on this suppression list are automatically blocked from all campaign & outbound agent calls.</p>
              </div>
            </div>

            <form onSubmit={handleAddDNC} className="flex flex-col sm:flex-row gap-3">
              <input
                type="text"
                value={newDncPhone}
                onChange={(e) => setNewDncPhone(e.target.value)}
                placeholder="Phone number (+1 / +91...)"
                className="flex-1 bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white"
              />
              <select
                value={newDncReason}
                onChange={(e) => setNewDncReason(e.target.value)}
                className="bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white text-gray-300"
              >
                <option value="opt_out" className="bg-gray-950">Opt-Out / Unsubscribe</option>
                <option value="legal" className="bg-gray-950">Legal Compliance</option>
                <option value="manual" className="bg-gray-950">Manual Suppression</option>
              </select>
              <button type="submit" className="px-5 py-2.5 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold flex items-center gap-2">
                <Plus className="w-4 h-4" /> Add DNC Number
              </button>
            </form>

            {dncLoading ? (
              <div className="py-8 text-center text-xs text-gray-400">Loading DNC suppression list...</div>
            ) : dncList.length === 0 ? (
              <div className="py-8 text-center text-xs text-gray-500">No numbers on DNC suppression list.</div>
            ) : (
              <div className="space-y-2">
                {dncList.map(item => (
                  <div key={item.id} className="p-3 bg-white/5 border border-white/10 rounded-xl flex items-center justify-between text-xs">
                    <div>
                      <span className="font-bold text-white font-mono">{item.phone_number}</span>
                      <span className="ml-3 text-gray-400">Reason: {item.reason}</span>
                    </div>
                    <button onClick={() => handleRemoveDNC(item.id)} className="text-rose-400 hover:text-rose-300">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeSubTab === 'apikeys' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">Scoped Control Plane API Keys</h3>
                <p className="text-xs text-gray-400 mt-1">Hashed API keys for authenticating external applications with strict permission scopes.</p>
              </div>
            </div>

            <form onSubmit={handleCreateAPIKey} className="flex gap-3">
              <input
                type="text"
                value={newKeyName}
                onChange={(e) => setNewKeyName(e.target.value)}
                placeholder="Key Description (e.g. Production Backend)"
                className="flex-1 bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white"
              />
              <button type="submit" className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold flex items-center gap-2">
                <Plus className="w-4 h-4" /> Generate Secret Key
              </button>
            </form>

            {createdSecretKey && (
              <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 rounded-2xl space-y-2">
                <div className="flex items-center justify-between text-xs font-bold text-emerald-300">
                  <span>API KEY CREATED — COPY IMMEDIATELY:</span>
                </div>
                <div className="p-3 bg-black/60 rounded-xl text-xs font-mono text-emerald-200 break-all select-all">
                  {createdSecretKey}
                </div>
                <p className="text-[11px] text-gray-400">This key will never be shown again.</p>
              </div>
            )}

            {keysLoading ? (
              <div className="py-8 text-center text-xs text-gray-400">Loading API keys...</div>
            ) : apiKeys.length === 0 ? (
              <div className="py-8 text-center text-xs text-gray-500">No active API keys found.</div>
            ) : (
              <div className="space-y-2">
                {apiKeys.map(k => (
                  <div key={k.id} className="p-4 bg-white/5 border border-white/10 rounded-2xl flex items-center justify-between text-xs">
                    <div>
                      <p className="font-bold text-white">{k.name}</p>
                      <p className="font-mono text-gray-400 text-[11px] mt-0.5">{k.key_prefix || k.keyPrefix}****************</p>
                      <div className="flex gap-1.5 mt-2">
                        {(k.scopes || []).map((s: string) => (
                          <span key={s} className="px-2 py-0.5 bg-white/10 text-indigo-300 rounded text-[10px] font-mono">{s}</span>
                        ))}
                      </div>
                    </div>
                    <button onClick={() => handleRevokeAPIKey(k.id)} className="text-xs text-rose-400 hover:underline">
                      Revoke Key
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeSubTab === 'integrations' && (
          <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-4">
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">Enterprise Stack Integrations</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 bg-white/5 border border-white/10 rounded-2xl flex justify-between items-center">
                <div>
                  <p className="text-xs font-bold text-white font-sans">Clerk Enterprise SSO</p>
                  <p className="text-[11px] text-emerald-400 mt-0.5 font-sans">Connected • Multi-tenant JWT active</p>
                </div>
                <span className="px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px] font-bold font-sans">Active</span>
              </div>

              <div className="p-4 bg-white/5 border border-white/10 rounded-2xl flex justify-between items-center">
                <div>
                  <p className="text-xs font-bold text-white font-sans">LiveKit Real-Time WebRTC</p>
                  <p className="text-[11px] text-blue-400 mt-0.5 font-sans">Connected • WebSocket Audio Pipe</p>
                </div>
                <span className="px-2.5 py-1 rounded-full bg-blue-500/20 text-blue-300 text-[10px] font-bold font-sans">Connected</span>
              </div>
            </div>
          </div>
        )}

        {activeSubTab === 'billing' && (
          <div className="space-y-6">
            {/* Customer Billing Breakdown View */}
            <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
              <div className="flex justify-between items-center border-b border-white/5 pb-4">
                <div>
                  <h3 className="text-sm font-bold text-white uppercase tracking-wider">Customer Invoice Summary</h3>
                  <p className="text-xs text-gray-400 mt-1">Details on your subscription plan, provisioned numbers, and real-time usage metrics.</p>
                </div>
                <span className="px-3 py-1 rounded-full bg-teal-500/10 text-teal-400 text-xs font-bold border border-teal-500/20 font-sans">
                  {billingSummary?.status || "Billing infrastructure ready"}
                </span>
              </div>

              {billingLoading ? (
                <div className="py-8 text-center text-xs text-gray-400 flex items-center justify-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-teal-400" /> Fetching billing metrics...
                </div>
              ) : billingSummary ? (
                <div className="space-y-6">
                  {/* Summary Metric Cards */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                    <div className="p-5 bg-white/5 border border-white/10 rounded-2xl">
                      <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Plan</p>
                      <p className="text-lg font-bold text-white mt-1 font-sans">{billingSummary.plan}</p>
                      <p className="text-[10px] text-gray-500 mt-1 font-mono">₹{billingSummary.planPrice}/mo</p>
                    </div>

                    <div className="p-5 bg-white/5 border border-white/10 rounded-2xl">
                      <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Numbers Subscribed</p>
                      <p className="text-lg font-bold text-teal-300 mt-1 font-mono">₹{billingSummary.numbersSub}</p>
                      <p className="text-[10px] text-gray-500 mt-1 font-sans">{billingSummary.activeSubscriptions.length} active DIDs</p>
                    </div>

                    <div className="p-5 bg-white/5 border border-white/10 rounded-2xl">
                      <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Voice Traffic Used</p>
                      <p className="text-lg font-bold text-indigo-400 mt-1 font-mono">₹{billingSummary.callUsage}</p>
                      <p className="text-[10px] text-gray-500 mt-1 font-sans">Metered E.164 call seconds</p>
                    </div>

                    <div className="p-5 bg-white/5 border border-white/10 rounded-2xl">
                      <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">AI employee synthesis</p>
                      <p className="text-lg font-bold text-pink-400 mt-1 font-mono">₹{billingSummary.aiUsage}</p>
                      <p className="text-[10px] text-gray-500 mt-1 font-sans">LLM, STT, and TTS seconds</p>
                    </div>

                    <div className="p-5 bg-gradient-to-br from-indigo-900/30 to-purple-900/30 border border-indigo-500/20 rounded-2xl">
                      <p className="text-[10px] text-indigo-300 font-sans font-bold uppercase tracking-wider">Estimated Invoice Total</p>
                      <p className="text-xl font-black text-white mt-1 font-mono">₹{billingSummary.total}</p>
                      <p className="text-[10px] text-indigo-400 mt-1 font-sans">Current billing period</p>
                    </div>
                  </div>

                  {/* Active Subscriptions Breakdown List */}
                  <div className="p-5 bg-white/5 border border-white/10 rounded-2xl space-y-3 font-sans">
                    <h4 className="text-xs font-bold text-gray-300 uppercase tracking-wider flex items-center gap-1.5">
                      <Plus className="w-3.5 h-3.5 text-teal-400" /> Phone Subscriptions Breakdown ({billingSummary.activeSubscriptions.length})
                    </h4>
                    {billingSummary.activeSubscriptions.length === 0 ? (
                      <p className="text-xs text-gray-500 py-3">No active phone subscriptions for this organization.</p>
                    ) : (
                      <div className="divide-y divide-white/5 text-xs">
                        {billingSummary.activeSubscriptions.map((sub, idx) => (
                          <div key={idx} className="py-2.5 flex justify-between items-center font-mono">
                            <span className="text-gray-300">{sub.phone_number}</span>
                            <span className="text-teal-400 font-bold">₹{sub.qeta_price_monthly}/month</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="py-8 text-center text-xs text-gray-500">Failed to load customer invoice summary.</div>
              )}
            </div>

            {/* Platform Admin Finance & Profit Dashboard */}
            {isAdmin && (
              <div className="p-6 bg-[#0c0c10] border border-white/10 rounded-3xl space-y-6">
                <div className="flex flex-col sm:flex-row justify-between sm:items-center border-b border-white/5 pb-4 gap-4">
                  <div>
                    <h3 className="text-sm font-bold text-indigo-400 uppercase tracking-wider flex items-center gap-2">
                      <Shield className="w-4 h-4" /> Platform Admin Finance & Profit Dashboard
                    </h3>
                    <p className="text-xs text-gray-400 mt-1">Track wholesale carrier cost, markups, gross margins, and MRR. Locked to platform operators.</p>
                  </div>
                  <button
                    onClick={handleRunReconcile}
                    disabled={reconciling}
                    className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold text-xs flex items-center gap-1.5 transition-all shadow-lg shadow-indigo-600/20"
                  >
                    {reconciling ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                    Run Reconciliation Job
                  </button>
                </div>

                {adminStats && (
                  <div className="space-y-6">
                    {/* Admin Finance Cards */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                      <div className="p-5 bg-white/5 border border-white/10 rounded-2xl relative overflow-hidden">
                        <DollarSign className="absolute top-4 right-4 w-10 h-10 text-white/5 pointer-events-none" />
                        <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Gross Platform Revenue</p>
                        <p className="text-xl font-bold text-white mt-1 font-mono">₹{adminStats.revenue}</p>
                        <p className="text-[10px] text-emerald-400 mt-1 font-sans flex items-center gap-0.5"><TrendingUp className="w-3 h-3" /> Includes MRR & Call charge</p>
                      </div>

                      <div className="p-5 bg-white/5 border border-white/10 rounded-2xl relative overflow-hidden">
                        <AlertTriangle className="absolute top-4 right-4 w-10 h-10 text-white/5 pointer-events-none" />
                        <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Total COGS (Wholesale Cost)</p>
                        <p className="text-xl font-bold text-rose-400 mt-1 font-mono">₹{adminStats.cogs}</p>
                        <p className="text-[10px] text-gray-500 mt-1 font-sans">Telephony & AI wholesale spend</p>
                      </div>

                      <div className="p-5 bg-gradient-to-br from-indigo-900/20 to-teal-900/20 border border-emerald-500/20 rounded-2xl relative overflow-hidden">
                        <TrendingUp className="absolute top-4 right-4 w-10 h-10 text-white/5 pointer-events-none" />
                        <p className="text-[10px] text-teal-300 font-sans font-bold uppercase tracking-wider">Net Gross Profit Margin</p>
                        <p className="text-xl font-black text-emerald-400 mt-1 font-mono">₹{adminStats.grossProfit}</p>
                        <p className="text-[10px] text-teal-400 mt-1 font-sans">Gross Margin: <strong>{adminStats.grossMarginPct}%</strong></p>
                      </div>

                      <div className="p-5 bg-white/5 border border-white/10 rounded-2xl relative overflow-hidden">
                        <Cpu className="absolute top-4 right-4 w-10 h-10 text-white/5 pointer-events-none" />
                        <p className="text-[10px] text-gray-400 font-sans font-semibold uppercase tracking-wider">Wholesale Spend Splittings</p>
                        <p className="text-sm font-semibold text-gray-300 mt-1 font-mono">Carrier: ₹{adminStats.telephonySpend}</p>
                        <p className="text-sm font-semibold text-gray-300 font-mono">AI Infra: ₹{adminStats.aiSpend}</p>
                      </div>
                    </div>

                    {/* Admin Pricing Configure & Rules Listing */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6 font-sans">
                      {/* Add/Edit pricing markup rule */}
                      <form onSubmit={handleAddPricingRule} className="p-5 bg-white/5 border border-white/10 rounded-2xl space-y-4">
                        <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1"><Plus className="w-4 h-4 text-indigo-400" /> Create / Edit Markup pricing</h4>
                        
                        <div className="grid grid-cols-3 gap-2 text-xs">
                          <div>
                            <label className="text-gray-400 block mb-1">Provider</label>
                            <select
                              value={priceProvider}
                              onChange={e => setPriceProvider(e.target.value)}
                              className="w-full bg-gray-950 border border-white/10 rounded-xl px-2 py-1.5 text-white"
                            >
                              <option value="vobiz">Vobiz</option>
                              <option value="twilio">Twilio</option>
                            </select>
                          </div>
                          <div>
                            <label className="text-gray-400 block mb-1">Country</label>
                            <select
                              value={priceCountry}
                              onChange={e => setPriceCountry(e.target.value)}
                              className="w-full bg-gray-950 border border-white/10 rounded-xl px-2 py-1.5 text-white"
                            >
                              <option value="IN">IN</option>
                              <option value="US">US</option>
                            </select>
                          </div>
                          <div>
                            <label className="text-gray-400 block mb-1">Type</label>
                            <select
                              value={priceNumType}
                              onChange={e => setPriceNumType(e.target.value)}
                              className="w-full bg-gray-950 border border-white/10 rounded-xl px-2 py-1.5 text-white"
                            >
                              <option value="local">Local</option>
                              <option value="tollFree">Toll-Free</option>
                            </select>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 gap-3 text-xs">
                          <div>
                            <label className="text-gray-400 block mb-1">Provider cost/month</label>
                            <input
                              type="number"
                              required
                              value={priceCost}
                              onChange={e => setPriceCost(e.target.value)}
                              className="w-full bg-gray-950 border border-white/10 rounded-xl px-3 py-1.5 text-white font-mono"
                            />
                          </div>
                          <div>
                            <label className="text-indigo-300 block mb-1">Qeta Price/month (Markup)</label>
                            <input
                              type="number"
                              required
                              value={priceQeta}
                              onChange={e => setPriceQeta(e.target.value)}
                              className="w-full bg-gray-950 border border-white/10 rounded-xl px-3 py-1.5 text-white font-mono"
                            />
                          </div>
                        </div>

                        <button
                          type="submit"
                          disabled={updatingPricing}
                          className="w-full py-2 bg-indigo-600 hover:bg-indigo-500 rounded-xl font-bold text-xs text-white flex items-center justify-center gap-1"
                        >
                          {updatingPricing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                          Update Markup Settings
                        </button>
                      </form>

                      {/* Display pricing catalog */}
                      {adminPricing && (
                        <div className="p-5 bg-white/5 border border-white/10 rounded-2xl space-y-4">
                          <h4 className="text-xs font-bold text-indigo-400 uppercase tracking-wider flex items-center gap-1"><Layers className="w-4 h-4" /> Configured Markups Inventory</h4>
                          <div className="space-y-2 max-h-56 overflow-y-auto pr-1 text-[11px] font-mono">
                            {adminPricing.phone_pricing.map(item => (
                              <div key={item.id} className="p-2.5 bg-white/5 border border-white/5 rounded-xl flex justify-between items-center">
                                <div>
                                  <span className="text-white uppercase font-bold">{item.provider}</span>
                                  <span className="text-gray-400 ml-1.5">[{item.country} / {item.number_type}]</span>
                                </div>
                                <div className="text-right">
                                  <div className="text-rose-400">Cost: {item.currency === 'INR' ? '₹' : '$'}{item.provider_cost_monthly}/mo</div>
                                  <div className="text-emerald-400 font-bold">Sell: {item.currency === 'INR' ? '₹' : '$'}{item.qeta_price_monthly}/mo</div>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
