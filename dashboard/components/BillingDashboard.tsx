"use client";

import { useState, useEffect, useCallback } from 'react';
import {
  Wallet, TrendingUp, Phone, CreditCard, BarChart3, RefreshCw,
  Plus, Loader2, CheckCircle2, AlertTriangle, Clock, ArrowUpRight,
  ArrowDownRight, Zap, Bot, Shield, ChevronRight, Calendar,
  ToggleLeft, ToggleRight, Info, DollarSign, X, ExternalLink
} from 'lucide-react';

interface BillingData {
  balance: { balance: number; currency: string; auto_recharge_enabled: boolean; auto_recharge_threshold: number; auto_recharge_amount: number };
  usage: {
    calls: { count: number; total_minutes: number; charge: number; currency: string };
    ai_usage: { charge: number; currency: string };
    phone_numbers: { charge: number; active_numbers: any[]; currency: string };
  };
  recent_transactions: any[];
  phone_numbers: any[];
  kyc_status: string;
  plan: string;
  plan_price: number;
  currency: string;
}

const LEDGER_TYPE_CONFIG: Record<string, { label: string; color: string; icon: React.ReactNode }> = {
  CREDIT_PURCHASE: { label: 'Credits Added', color: 'text-emerald-300', icon: <Plus className="w-3.5 h-3.5" /> },
  VOICE_USAGE: { label: 'Voice Call', color: 'text-blue-300', icon: <Phone className="w-3.5 h-3.5" /> },
  AI_USAGE: { label: 'AI Usage', color: 'text-purple-300', icon: <Bot className="w-3.5 h-3.5" /> },
  PHONE_NUMBER: { label: 'Phone Number', color: 'text-amber-300', icon: <Phone className="w-3.5 h-3.5" /> },
  SUBSCRIPTION: { label: 'Subscription', color: 'text-indigo-300', icon: <CreditCard className="w-3.5 h-3.5" /> },
  REFUND: { label: 'Refund', color: 'text-emerald-300', icon: <ArrowUpRight className="w-3.5 h-3.5" /> },
  PROVISIONING_REFUND: { label: 'Provisioning Refund', color: 'text-emerald-300', icon: <ArrowUpRight className="w-3.5 h-3.5" /> },
  ADJUSTMENT: { label: 'Adjustment', color: 'text-gray-300', icon: <ArrowUpRight className="w-3.5 h-3.5" /> },
};

const TABS = ['Overview', 'Usage', 'Transactions', 'Numbers', 'Auto-Recharge'] as const;
type Tab = typeof TABS[number];

export default function BillingDashboard() {
  const [activeTab, setActiveTab] = useState<Tab>('Overview');
  const [data, setData] = useState<BillingData | null>(null);
  const [ledger, setLedger] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [ledgerLoading, setLedgerLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Add credits modal
  const [showAddCredits, setShowAddCredits] = useState(false);
  const [creditAmount, setCreditAmount] = useState('');
  const [addingCredits, setAddingCredits] = useState(false);
  const [creditSuccess, setCreditSuccess] = useState(false);

  // Auto-recharge
  const [autoEnabled, setAutoEnabled] = useState(false);
  const [autoThreshold, setAutoThreshold] = useState(300);
  const [autoAmount, setAutoAmount] = useState(1000);
  const [savingAuto, setSavingAuto] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/billing/dashboard');
      if (res.ok) {
        const d = await res.json();
        setData(d);
        setAutoEnabled(d.balance?.auto_recharge_enabled || false);
        setAutoThreshold(d.balance?.auto_recharge_threshold || 300);
        setAutoAmount(d.balance?.auto_recharge_amount || 1000);
      } else { setError('Failed to load billing data.'); }
    } catch (e) { setError('Network error.'); }
    finally { setLoading(false); }
  }, []);

  const fetchLedger = useCallback(async () => {
    setLedgerLoading(true);
    try {
      const res = await fetch('/api/v1/billing/ledger?limit=50');
      if (res.ok) {
        const d = await res.json();
        setLedger(d.ledger || []);
      }
    } catch (e) {} finally { setLedgerLoading(false); }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);
  useEffect(() => { if (activeTab === 'Transactions') fetchLedger(); }, [activeTab, fetchLedger]);

  const handleAddCredits = async () => {
    const amount = parseFloat(creditAmount);
    if (!amount || amount <= 0) return;
    setAddingCredits(true);
    try {
      const res = await fetch('/api/v1/billing/credits/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ amount, description: 'Manual credit top-up' })
      });
      if (res.ok) {
        setCreditSuccess(true);
        setTimeout(() => { setCreditSuccess(false); setShowAddCredits(false); setCreditAmount(''); fetchData(); }, 2000);
      } else {
        const d = await res.json();
        alert(d.detail || 'Failed to add credits.');
      }
    } catch (e) { alert('Network error.'); }
    finally { setAddingCredits(false); }
  };

  const handleSaveAutoRecharge = async () => {
    setSavingAuto(true);
    try {
      await fetch('/api/v1/billing/auto-recharge', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: autoEnabled, threshold: autoThreshold, recharge_amount: autoAmount })
      });
      await fetchData();
    } catch (e) {}
    finally { setSavingAuto(false); }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <Loader2 className="w-6 h-6 text-indigo-400 animate-spin" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-2xl border border-red-500/20 bg-red-500/5 text-center">
        <AlertTriangle className="w-8 h-8 text-red-400 mx-auto mb-2" />
        <p className="text-sm text-red-300">{error}</p>
      </div>
    );
  }

  const bal = data?.balance;
  const usage = data?.usage;
  const numbers = data?.phone_numbers || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Billing</h2>
          <p className="text-sm text-gray-400 mt-0.5">Manage credits, usage, and phone number billing</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={fetchData} className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-400 hover:text-white transition-all">
            <RefreshCw className="w-4 h-4" />
          </button>
          <button
            onClick={() => setShowAddCredits(true)}
            className="px-4 py-2 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/30 text-indigo-300 text-sm font-semibold transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" /> Add Credits
          </button>
        </div>
      </div>

      {/* Balance Hero */}
      <div className="p-6 rounded-2xl border border-indigo-500/20 bg-gradient-to-br from-indigo-500/10 via-purple-500/5 to-transparent">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs text-gray-400 font-medium uppercase tracking-wider mb-1">Qeta Wallet Balance</p>
            <p className="text-4xl font-black text-white">
              ₹{(bal?.balance ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </p>
            <p className="text-xs text-gray-500 mt-1">Credits available for calls, numbers, and AI usage</p>
          </div>
          <div className="p-3 rounded-2xl bg-indigo-500/20 border border-indigo-500/30">
            <Wallet className="w-6 h-6 text-indigo-400" />
          </div>
        </div>
        <div className="mt-4 flex items-center gap-4 text-xs">
          <div className="flex items-center gap-1.5 text-gray-400">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>Secured by Qeta</span>
          </div>
          {bal?.auto_recharge_enabled && (
            <div className="flex items-center gap-1.5 text-emerald-300">
              <Zap className="w-3.5 h-3.5" />
              <span>Auto-recharge ON at ₹{bal.auto_recharge_threshold}</span>
            </div>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 bg-white/5 rounded-xl border border-white/10">
        {TABS.map(tab => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`flex-1 py-2 rounded-lg text-xs font-semibold transition-all ${
              activeTab === tab ? 'bg-indigo-600 text-white shadow-md' : 'text-gray-400 hover:text-white'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Overview Tab */}
      {activeTab === 'Overview' && (
        <div className="space-y-4">
          {/* Stats grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'Plan', value: data?.plan || 'Qeta Business', sub: `₹${data?.plan_price || 799}/mo`, icon: <Shield className="w-4 h-4 text-indigo-400" /> },
              { label: 'Active Numbers', value: numbers.filter((n: any) => n.status === 'active').length, sub: 'Phone numbers', icon: <Phone className="w-4 h-4 text-blue-400" /> },
              { label: 'Calls This Month', value: usage?.calls.count ?? 0, sub: `${usage?.calls.total_minutes.toFixed(1)} min`, icon: <BarChart3 className="w-4 h-4 text-purple-400" /> },
              { label: 'Total Charges', value: `₹${((usage?.calls.charge ?? 0) + (usage?.ai_usage.charge ?? 0)).toFixed(2)}`, sub: 'This month', icon: <TrendingUp className="w-4 h-4 text-amber-400" /> },
            ].map(({ label, value, sub, icon }) => (
              <div key={label} className="p-4 rounded-2xl border border-white/10 bg-white/5">
                <div className="flex items-center gap-2 mb-2">{icon}<span className="text-xs text-gray-400">{label}</span></div>
                <p className="text-lg font-bold text-white">{value}</p>
                <p className="text-xs text-gray-500 mt-0.5">{sub}</p>
              </div>
            ))}
          </div>

          {/* Active numbers */}
          {numbers.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Active Phone Numbers</p>
              <div className="space-y-2">
                {numbers.slice(0, 3).map((n: any) => (
                  <div key={n.id} className="flex items-center justify-between p-3 rounded-xl border border-white/10 bg-white/5">
                    <div className="flex items-center gap-3">
                      <Phone className="w-4 h-4 text-blue-400" />
                      <div>
                        <p className="text-sm font-medium text-white">{n.phone_number}</p>
                        <p className="text-xs text-gray-500">{n.friendly_name || 'Qeta Number'}</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-sm text-white">₹{n.qeta_price_monthly}/mo</p>
                      {n.next_billing_at && (
                        <p className="text-xs text-gray-500">Renews {new Date(n.next_billing_at).toLocaleDateString('en-IN')}</p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Recent transactions preview */}
          {data?.recent_transactions && data.recent_transactions.length > 0 && (
            <div>
              <div className="flex items-center justify-between mb-2">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Recent Transactions</p>
                <button onClick={() => setActiveTab('Transactions')} className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1">
                  View all <ChevronRight className="w-3 h-3" />
                </button>
              </div>
              <div className="space-y-2">
                {data.recent_transactions.slice(0, 5).map((entry: any) => {
                  const conf = LEDGER_TYPE_CONFIG[entry.type] || { label: entry.type, color: 'text-gray-300', icon: null };
                  const isCredit = entry.amount > 0;
                  return (
                    <div key={entry.id} className="flex items-center justify-between p-3 rounded-xl border border-white/10 bg-white/5">
                      <div className="flex items-center gap-3">
                        <div className={`p-1.5 rounded-lg bg-white/5 ${conf.color}`}>{conf.icon}</div>
                        <div>
                          <p className="text-xs font-medium text-white">{conf.label}</p>
                          <p className="text-[11px] text-gray-500">{new Date(entry.created_at).toLocaleDateString('en-IN')}</p>
                        </div>
                      </div>
                      <span className={`text-sm font-semibold ${isCredit ? 'text-emerald-300' : 'text-white'}`}>
                        {isCredit ? '+' : ''}₹{Math.abs(entry.amount).toFixed(2)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Usage Tab */}
      {activeTab === 'Usage' && (
        <div className="space-y-4">
          {[
            {
              icon: <Phone className="w-5 h-5 text-blue-400" />,
              title: 'Voice Calls',
              primary: `${usage?.calls.count ?? 0} calls`,
              secondary: `${usage?.calls.total_minutes.toFixed(1)} minutes`,
              charge: usage?.calls.charge ?? 0,
            },
            {
              icon: <Bot className="w-5 h-5 text-purple-400" />,
              title: 'AI Processing',
              primary: `${usage?.calls.total_minutes.toFixed(1)} AI minutes`,
              secondary: 'Powered by Qeta AI',
              charge: usage?.ai_usage.charge ?? 0,
            },
            {
              icon: <Phone className="w-5 h-5 text-amber-400" />,
              title: 'Phone Numbers',
              primary: `${numbers.filter((n: any) => n.status === 'active').length} active numbers`,
              secondary: 'Monthly rental',
              charge: usage?.phone_numbers.charge ?? 0,
            },
          ].map(({ icon, title, primary, secondary, charge }) => (
            <div key={title} className="p-5 rounded-2xl border border-white/10 bg-white/5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-xl bg-white/5">{icon}</div>
                  <div>
                    <p className="text-sm font-semibold text-white">{title}</p>
                    <p className="text-xs text-gray-400">{primary}</p>
                    <p className="text-xs text-gray-600">{secondary}</p>
                  </div>
                </div>
                <p className="text-lg font-bold text-white">₹{charge.toFixed(2)}</p>
              </div>
            </div>
          ))}
          <div className="p-4 rounded-2xl border border-indigo-500/20 bg-indigo-500/5 flex items-start gap-2">
            <Info className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
            <p className="text-xs text-gray-400">Usage is charged from your Qeta wallet balance. Add credits anytime to continue uninterrupted service.</p>
          </div>
        </div>
      )}

      {/* Transactions Tab */}
      {activeTab === 'Transactions' && (
        <div className="space-y-3">
          {ledgerLoading ? (
            <div className="flex items-center justify-center h-32"><Loader2 className="w-5 h-5 text-indigo-400 animate-spin" /></div>
          ) : ledger.length === 0 ? (
            <div className="p-10 text-center">
              <DollarSign className="w-10 h-10 text-gray-600 mx-auto mb-3" />
              <p className="text-sm text-gray-500">No transactions yet</p>
            </div>
          ) : (
            ledger.map((entry: any) => {
              const conf = LEDGER_TYPE_CONFIG[entry.type] || { label: entry.type, color: 'text-gray-300', icon: null };
              const isCredit = entry.amount > 0;
              return (
                <div key={entry.id} className="p-4 rounded-xl border border-white/10 bg-white/5 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg bg-white/5 ${conf.color}`}>{conf.icon}</div>
                    <div>
                      <p className="text-xs font-semibold text-white">{conf.label}</p>
                      <p className="text-[11px] text-gray-500">{entry.description}</p>
                      <p className="text-[10px] text-gray-600">{new Date(entry.created_at).toLocaleString('en-IN')}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className={`text-sm font-bold ${isCredit ? 'text-emerald-300' : 'text-white'}`}>
                      {isCredit ? '+' : ''}₹{Math.abs(entry.amount).toFixed(2)}
                    </p>
                    <p className="text-[10px] text-gray-600">Balance: ₹{entry.balance_after.toFixed(2)}</p>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Numbers Tab */}
      {activeTab === 'Numbers' && (
        <div className="space-y-3">
          {numbers.length === 0 ? (
            <div className="p-10 text-center">
              <Phone className="w-10 h-10 text-gray-600 mx-auto mb-3" />
              <p className="text-sm text-gray-500">No phone numbers yet</p>
              <p className="text-xs text-gray-600 mt-1">Purchase a Qeta number to start receiving and making calls</p>
            </div>
          ) : numbers.map((n: any) => (
            <div key={n.id} className="p-4 rounded-2xl border border-white/10 bg-white/5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <Phone className="w-4 h-4 text-blue-400" />
                    <p className="text-sm font-bold text-white">{n.phone_number}</p>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                      n.provisioning_status === 'ACTIVE' ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300' :
                      n.provisioning_status === 'PROVISIONING' ? 'bg-blue-500/10 border-blue-500/20 text-blue-300' :
                      n.provisioning_status === 'PROVISIONING_FAILED' ? 'bg-red-500/10 border-red-500/20 text-red-300' :
                      'bg-white/5 border-white/10 text-gray-400'
                    }`}>
                      {n.provisioning_status || n.status}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500">{n.friendly_name || 'Qeta Number'}</p>
                </div>
                <div className="text-right">
                  <p className="text-sm font-bold text-white">₹{n.qeta_price_monthly || 0}/mo</p>
                  {n.next_billing_at && (
                    <p className="text-xs text-gray-500 flex items-center gap-1 justify-end">
                      <Calendar className="w-3 h-3" />
                      Renews {new Date(n.next_billing_at).toLocaleDateString('en-IN')}
                    </p>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Auto-Recharge Tab */}
      {activeTab === 'Auto-Recharge' && (
        <div className="space-y-4">
          <div className="p-5 rounded-2xl border border-white/10 bg-white/5 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-semibold text-white">Auto-Recharge</p>
                <p className="text-xs text-gray-400">Automatically top up when balance falls below threshold</p>
              </div>
              <button
                onClick={() => setAutoEnabled(!autoEnabled)}
                className={`transition-all ${autoEnabled ? 'text-emerald-400' : 'text-gray-600'}`}
              >
                {autoEnabled ? <ToggleRight className="w-8 h-8" /> : <ToggleLeft className="w-8 h-8" />}
              </button>
            </div>

            {autoEnabled && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-gray-300 mb-1.5">Recharge when balance falls below</label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm">₹</span>
                    <input
                      type="number"
                      value={autoThreshold}
                      onChange={e => setAutoThreshold(Number(e.target.value))}
                      className="w-full bg-white/5 border border-white/15 rounded-xl pl-8 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500/50"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-gray-300 mb-1.5">Recharge amount</label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm">₹</span>
                    <input
                      type="number"
                      value={autoAmount}
                      onChange={e => setAutoAmount(Number(e.target.value))}
                      className="w-full bg-white/5 border border-white/15 rounded-xl pl-8 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500/50"
                    />
                  </div>
                </div>
                <div className="flex gap-2 flex-wrap">
                  {[500, 1000, 2000, 5000].map(amt => (
                    <button key={amt} onClick={() => setAutoAmount(amt)}
                      className={`px-3 py-1 rounded-lg text-xs border transition-all ${autoAmount === amt ? 'bg-indigo-500/20 border-indigo-500/30 text-indigo-300' : 'bg-white/5 border-white/10 text-gray-400 hover:text-white'}`}>
                      ₹{amt}
                    </button>
                  ))}
                </div>
              </>
            )}

            <button
              onClick={handleSaveAutoRecharge}
              disabled={savingAuto}
              className="w-full py-2.5 rounded-xl bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 text-sm font-semibold hover:bg-indigo-500/30 transition-all flex items-center justify-center gap-2"
            >
              {savingAuto ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
              Save Settings
            </button>
          </div>

          <div className="p-4 rounded-2xl border border-amber-500/20 bg-amber-500/5 flex items-start gap-2">
            <Zap className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <p className="text-xs text-gray-400">Auto-recharge uses a minute-level idempotency key to prevent duplicate charges — even if triggered multiple times within the same minute.</p>
          </div>
        </div>
      )}

      {/* Add Credits Modal */}
      {showAddCredits && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="w-full max-w-sm bg-[#0c0c14] border border-white/15 rounded-2xl p-6 space-y-5">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white">Add Credits</h3>
              <button onClick={() => setShowAddCredits(false)} className="text-gray-500 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            {creditSuccess ? (
              <div className="text-center py-6">
                <CheckCircle2 className="w-12 h-12 text-emerald-400 mx-auto mb-3" />
                <p className="text-sm text-white font-semibold">Credits Added!</p>
                <p className="text-xs text-gray-400 mt-1">₹{creditAmount} added to your wallet.</p>
              </div>
            ) : (
              <>
                <div>
                  <label className="block text-xs font-semibold text-gray-300 mb-1.5">Amount (₹)</label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">₹</span>
                    <input
                      type="number"
                      value={creditAmount}
                      onChange={e => setCreditAmount(e.target.value)}
                      placeholder="Enter amount"
                      className="w-full bg-white/5 border border-white/15 rounded-xl pl-8 pr-4 py-2.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500/50"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-4 gap-2">
                  {[500, 1000, 2000, 5000].map(amt => (
                    <button key={amt} onClick={() => setCreditAmount(String(amt))}
                      className={`py-2 rounded-lg text-xs border transition-all ${creditAmount === String(amt) ? 'bg-indigo-500/20 border-indigo-500/30 text-indigo-300' : 'bg-white/5 border-white/10 text-gray-400 hover:text-white'}`}>
                      ₹{amt}
                    </button>
                  ))}
                </div>
                <button
                  onClick={handleAddCredits}
                  disabled={addingCredits || !creditAmount}
                  className="w-full py-3 rounded-xl bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 text-sm font-semibold hover:bg-emerald-500/30 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  {addingCredits ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
                  Add ₹{creditAmount || '0'} Credits
                </button>
                <p className="text-xs text-gray-600 text-center">Credits are added to your Qeta wallet instantly.</p>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
