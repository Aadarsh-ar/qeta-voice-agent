"use client";

import { useState, useEffect, useCallback } from 'react';
import {
  ShieldCheck, ShieldAlert, Shield, CheckCircle2,
  Clock, AlertTriangle, X, Building2, ChevronRight,
  Loader2, RefreshCw, ExternalLink, Globe, Mail
} from 'lucide-react';

interface KYCRecord {
  status: string;
  business_name?: string;
  business_type?: string;
  country?: string;
  rejection_reason?: string;
  widget_url?: string;
  kyc_reference_id?: string;
  submitted_at?: string;
  verified_at?: string;
  expires_at?: string;
}

const STATUS_CONFIG: Record<string, { icon: React.ReactNode; label: string; color: string; bg: string; border: string; description: string }> = {
  NOT_STARTED: {
    icon: <Shield className="w-5 h-5" />,
    label: 'Not Verified',
    color: 'text-gray-400',
    bg: 'bg-gray-500/10',
    border: 'border-gray-500/20',
    description: 'Complete business verification to purchase Indian phone numbers.'
  },
  IN_PROGRESS: {
    icon: <Clock className="w-5 h-5" />,
    label: 'In Progress',
    color: 'text-yellow-300',
    bg: 'bg-yellow-500/10',
    border: 'border-yellow-500/20',
    description: 'Verification session created. Please complete validation on the Vobiz hosted widget.'
  },
  SUBMITTED: {
    icon: <Clock className="w-5 h-5" />,
    label: 'Submitted / In Progress',
    color: 'text-blue-300',
    bg: 'bg-blue-500/10',
    border: 'border-blue-500/20',
    description: 'Verification submitted. Complete steps inside the hosted portal to verify.'
  },
  UNDER_REVIEW: {
    icon: <Clock className="w-5 h-5" />,
    label: 'Under Review',
    color: 'text-indigo-300',
    bg: 'bg-indigo-500/10',
    border: 'border-indigo-500/20',
    description: 'Your documents are being reviewed by the compliance team.'
  },
  VERIFIED: {
    icon: <ShieldCheck className="w-5 h-5" />,
    label: 'Verified',
    color: 'text-emerald-300',
    bg: 'bg-emerald-500/10',
    border: 'border-emerald-500/20',
    description: 'Your business is verified. You can now purchase phone numbers.'
  },
  REJECTED: {
    icon: <ShieldAlert className="w-5 h-5" />,
    label: 'Rejected',
    color: 'text-red-300',
    bg: 'bg-red-500/10',
    border: 'border-red-500/20',
    description: 'Verification was rejected. Please re-submit with correct details.'
  },
  EXPIRED: {
    icon: <AlertTriangle className="w-5 h-5" />,
    label: 'Expired',
    color: 'text-orange-300',
    bg: 'bg-orange-500/10',
    border: 'border-orange-500/20',
    description: 'Your verification has expired. Please re-verify your business.'
  }
};

const BUSINESS_TYPES = [
  { id: 'individual', label: 'Individual / Proprietorship (Aadhaar & PAN)' },
  { id: 'private_limited', label: 'Private Limited Company (PAN & GST)' },
  { id: 'partnership', label: 'Partnership Firm' },
  { id: 'llp', label: 'Limited Liability Partnership (LLP)' },
  { id: 'public_limited', label: 'Public Limited Company' },
  { id: 'trust', label: 'Trust / NGO / Society' },
  { id: 'government', label: 'Government Body' }
];

const COUNTRIES = [
  { code: 'IN', name: 'India' },
  { code: 'US', name: 'United States' },
  { code: 'GB', name: 'United Kingdom' },
  { code: 'SG', name: 'Singapore' },
  { code: 'AU', name: 'Australia' },
];

interface OrgKYCVerificationProps {
  compact?: boolean;
  onVerified?: () => void;
}

export default function OrgKYCVerification({ compact = false, onVerified }: OrgKYCVerificationProps) {
  const [kyc, setKyc] = useState<KYCRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [businessName, setBusinessName] = useState('');
  const [businessType, setBusinessType] = useState('private_limited');
  const [country, setCountry] = useState('IN');
  const [email, setEmail] = useState('');

  const fetchKyc = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/kyc');
      if (res.ok) {
        const data = await res.json();
        setKyc(data.kyc);
        if (data.kyc?.status === 'VERIFIED') {
          if (onVerified) onVerified();
        }
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [onVerified]);

  useEffect(() => {
    fetchKyc();
    // Poll status if KYC is submitted/in progress to update automatically
    const interval = setInterval(() => {
      if (kyc && kyc.status !== 'VERIFIED' && kyc.status !== 'NOT_STARTED') {
        fetchKyc();
      }
    }, 8000);
    return () => clearInterval(interval);
  }, [fetchKyc, kyc?.status]);

  const handleStartSession = async () => {
    if (!businessName.trim() || !businessType || !country || !email.trim()) {
      setError('Please fill in all fields.');
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch('/api/v1/kyc/start-session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          business_name: businessName,
          business_type: businessType,
          country,
          email,
          redirect_url: window.location.href
        })
      });
      const data = await res.json();
      if (res.ok && data.widget_url) {
        // Update local status instantly
        await fetchKyc();
        // Redirect user to the Vobiz hosted KYC widget
        window.open(data.widget_url, '_blank');
        setShowForm(false);
      } else {
        setError(data.message || data.detail || 'Failed to initiate KYC session.');
      }
    } catch (e) {
      setError('Network error. Please check your connection.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 p-4 text-gray-500 text-sm">
        <Loader2 className="w-4 h-4 animate-spin" /> Loading verification status...
      </div>
    );
  }

  const status = kyc?.status || 'NOT_STARTED';
  const config = STATUS_CONFIG[status] || STATUS_CONFIG['NOT_STARTED'];
  const canResubmit = ['NOT_STARTED', 'REJECTED', 'EXPIRED', 'IN_PROGRESS', 'SUBMITTED'].includes(status);

  if (compact && status === 'VERIFIED') return null;

  if (compact) {
    return (
      <div className={`flex items-center gap-3 px-4 py-3 rounded-xl border ${config.bg} ${config.border} mb-4`}>
        <span className={config.color}>{config.icon}</span>
        <div className="flex-1 min-w-0">
          <p className={`text-xs font-semibold ${config.color}`}>Business Verification: {config.label}</p>
          <p className="text-[11px] text-gray-500">{config.description}</p>
          {kyc?.rejection_reason && (
            <p className="text-xs text-red-400 mt-0.5 font-medium">Reason: {kyc.rejection_reason}</p>
          )}
        </div>
        {canResubmit && !showForm && (
          <button
            onClick={() => setShowForm(true)}
            className="px-3 py-1.5 rounded-lg bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 text-xs font-medium hover:bg-indigo-500/30 transition-all whitespace-nowrap"
          >
            {status === 'NOT_STARTED' ? 'Verify Now' : 'Verify'}
          </button>
        )}
        {status === 'SUBMITTED' && kyc?.widget_url && (
          <a
            href={kyc.widget_url}
            target="_blank"
            rel="noopener noreferrer"
            className="px-3 py-1.5 rounded-lg bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 text-xs font-medium hover:bg-emerald-500/30 transition-all whitespace-nowrap flex items-center gap-1"
          >
            Resume <ExternalLink className="w-3 h-3" />
          </a>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Business Verification (eKYC)</h2>
          <p className="text-sm text-gray-400 mt-0.5">Required to purchase and activate Indian phone numbers</p>
        </div>
        <button onClick={fetchKyc} className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-gray-400 hover:text-white transition-all">
          <RefreshCw className="w-4 h-4" />
        </button>
      </div>

      {/* Status Card */}
      <div className={`p-5 rounded-2xl border ${config.bg} ${config.border}`}>
        <div className="flex items-start gap-3">
          <span className={`mt-0.5 ${config.color}`}>{config.icon}</span>
          <div className="flex-1">
            <div className="flex items-center gap-2">
              <h3 className={`text-sm font-bold ${config.color}`}>Status: {config.label}</h3>
              {kyc?.verified_at && (
                <span className="text-[10px] text-gray-500">Verified {new Date(kyc.verified_at).toLocaleDateString()}</span>
              )}
            </div>
            <p className="text-xs text-gray-400 mt-1">{config.description}</p>
            {kyc?.rejection_reason && (
              <div className="mt-2 p-2 rounded-lg bg-red-500/10 border border-red-500/20">
                <p className="text-xs text-red-300"><span className="font-semibold">Rejection reason:</span> {kyc.rejection_reason}</p>
              </div>
            )}
            {kyc?.business_name && (
              <div className="mt-3 flex items-center gap-4 text-xs text-gray-500">
                <span><Building2 className="w-3 h-3 inline mr-1" />{kyc.business_name}</span>
                {kyc.business_type && <span>{kyc.business_type}</span>}
                {kyc.country && <span><Globe className="w-3 h-3 inline mr-1" />{kyc.country}</span>}
              </div>
            )}
            
            {/* Resume button for submitted sessions */}
            {status === 'SUBMITTED' && kyc?.widget_url && (
              <div className="mt-4">
                <a
                  href={kyc.widget_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 text-gray-950 text-xs font-bold hover:bg-emerald-400 transition-all shadow-lg shadow-emerald-500/20"
                >
                  Complete Verification in KYC Portal <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            )}
          </div>
          {canResubmit && !showForm && (
            <button
              onClick={() => {
                if (kyc?.business_name) setBusinessName(kyc.business_name);
                if (kyc?.business_type) setBusinessType(kyc.business_type);
                if (kyc?.country) setCountry(kyc.country);
                setShowForm(true);
              }}
              className="px-4 py-2 rounded-xl bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 text-xs font-semibold hover:bg-indigo-500/30 transition-all"
            >
              {status === 'NOT_STARTED' ? 'Verify Business' : 'Re-verify Business'}
            </button>
          )}
        </div>
      </div>

      {/* KYC Form */}
      {showForm && (
        <div className="p-5 rounded-2xl border border-white/10 bg-white/5 space-y-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Building2 className="w-4 h-4 text-indigo-400" /> Business Details
            </h3>
            <button onClick={() => setShowForm(false)} className="text-gray-500 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-300">
              {error}
            </div>
          )}

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-300 mb-1.5">Business Name *</label>
              <input
                type="text"
                value={businessName}
                onChange={e => setBusinessName(e.target.value)}
                placeholder="Enter registered business name"
                className="w-full bg-white/5 border border-white/15 rounded-xl px-4 py-2.5 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-indigo-500/50"
              />
            </div>
            
            <div>
              <label className="block text-xs font-semibold text-gray-300 mb-1.5">Business Entity Type *</label>
              <select
                value={businessType}
                onChange={e => setBusinessType(e.target.value)}
                className="w-full bg-[#0c0c14] border border-white/15 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500/50"
              >
                {BUSINESS_TYPES.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-300 mb-1.5">Primary Notification Email *</label>
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="email@company.com"
                className="w-full bg-white/5 border border-white/15 rounded-xl px-4 py-2.5 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-indigo-500/50"
              />
              <p className="text-[10px] text-gray-500 mt-1 flex items-center gap-1">
                <Mail className="w-3 h-3" /> Used to dispatch KYC status updates and session tokens.
              </p>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-300 mb-1.5">Country of Operations *</label>
              <select
                value={country}
                onChange={e => setCountry(e.target.value)}
                className="w-full bg-[#0c0c14] border border-white/15 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500/50"
              >
                {COUNTRIES.map(c => <option key={c.code} value={c.code}>{c.name}</option>)}
              </select>
            </div>

            <button
              onClick={handleStartSession}
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-indigo-500 text-gray-950 text-sm font-bold hover:bg-indigo-400 transition-all flex items-center justify-center gap-2"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              Initiate Hosted KYC Session <ChevronRight className="w-4 h-4" />
            </button>
            
            <p className="text-[11px] text-gray-400 text-center leading-relaxed mt-2">
              Note: You will be redirected to the secure hosted KYC portal. You will need your Aadhaar (linked to mobile OTP) or PAN & GST registration certificate.
            </p>
          </div>
        </div>
      )}

      {/* KYC Steps Tracker */}
      {!showForm && status !== 'NOT_STARTED' && (
        <div className="space-y-2.5">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Verification Steps</p>
          {[
            { label: 'Sub-account Configured', done: true },
            { label: 'KYC Session Initiated', done: ['SUBMITTED', 'UNDER_REVIEW', 'VERIFIED'].includes(status) },
            { label: 'DigiLocker / GST Verified', done: status === 'VERIFIED' },
          ].map((step, idx) => (
            <div key={idx} className="flex items-center gap-3">
              <div className={`w-5 h-5 rounded-full flex items-center justify-center shrink-0 ${step.done ? 'bg-emerald-500/20 border border-emerald-500/30' : 'bg-white/5 border border-white/10'}`}>
                {step.done ? <CheckCircle2 className="w-3 h-3 text-emerald-400" /> : <div className="w-1.5 h-1.5 rounded-full bg-gray-600" />}
              </div>
              <span className={`text-xs ${step.done ? 'text-white' : 'text-gray-500'}`}>{step.label}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
