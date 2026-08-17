"use client";

import React, { useState, useEffect } from 'react';
import {
  Brain,
  Upload,
  Globe,
  FileText,
  Search,
  Plus,
  Trash2,
  RefreshCw,
  CheckCircle,
  AlertTriangle,
  Clock,
  FileCode,
  Sparkles,
  X,
  Eye,
  ShieldCheck,
  Zap,
  HelpCircle,
  Power
} from 'lucide-react';

interface KnowledgeDoc {
  id: string;
  name: string;
  source_type: string;
  source_url_or_path?: string;
  file_size?: number;
  page_count?: number;
  chunk_count?: number;
  status: string;
  error_message?: string;
  uploaded_by?: string;
  version?: number;
  is_active?: number;
  created_at?: string;
  last_indexed_at?: string;
}

interface KnowledgeHealth {
  knowledgeScore: number;
  totalDocuments: number;
  indexedDocuments: number;
  processingDocuments: number;
  failedDocuments: number;
  disabledDocuments: number;
  lastSuccessfulIndex?: string;
}

interface SearchResult {
  answer: string;
  confidence: string;
  sourceDocument: string;
  pageNumber: number;
  type: string;
  timestamp: string;
}

export default function KnowledgeEngine({ agentId, agentName }: { agentId: string; agentName: string }) {
  const [documents, setDocuments] = useState<KnowledgeDoc[]>([]);
  const [health, setHealth] = useState<KnowledgeHealth | null>(null);
  const [loading, setLoading] = useState(true);

  // Modals state
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [showWebsiteModal, setShowWebsiteModal] = useState(false);
  const [showNoteModal, setShowNoteModal] = useState(false);
  const [showSearchModal, setShowSearchModal] = useState(false);

  // Form states
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  useEffect(() => {
    fetchKnowledgeData();
    const interval = setInterval(fetchKnowledgeData, 5000);
    return () => clearInterval(interval);
  }, [agentId]);

  const fetchKnowledgeData = async () => {
    try {
      const [docsRes, healthRes] = await Promise.all([
        fetch(`/api/agents/${agentId}/knowledge/documents`),
        fetch(`/api/agents/${agentId}/knowledge/health`)
      ]);
      const docsData = await docsRes.json();
      const healthData = await healthRes.json();

      if (docsData.documents) setDocuments(docsData.documents);
      if (healthData.health) setHealth(healthData.health);
    } catch (e) {
      console.error("Error fetching knowledge base data:", e);
    } finally {
      setLoading(false);
    }
  };

  const [formError, setFormError] = useState<string | null>(null);

  const handleFileUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setSubmitting(true);
    setFormError(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);

      const res = await fetch(`/api/agents/${agentId}/knowledge/upload`, {
        method: 'POST',
        body: formData
      });

      const data = await res.json().catch(() => ({}));

      if (res.ok) {
        setShowUploadModal(false);
        setSelectedFile(null);
        fetchKnowledgeData();
      } else {
        setFormError(data.error || "Upload failed. Please check file format and try again.");
      }
    } catch (err: any) {
      console.error("Upload error:", err);
      setFormError(err.message || "Failed to upload document.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleWebsiteImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!websiteUrl.trim()) return;
    setSubmitting(true);

    try {
      const res = await fetch(`/api/agents/${agentId}/knowledge/website`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: websiteUrl })
      });

      if (res.ok) {
        setShowWebsiteModal(false);
        setWebsiteUrl('');
        fetchKnowledgeData();
      }
    } catch (err) {
      console.error("Website import error:", err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteTitle.trim() || !noteContent.trim()) return;
    setSubmitting(true);

    try {
      const res = await fetch(`/api/agents/${agentId}/knowledge/notes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: noteTitle, content: noteContent })
      });

      if (res.ok) {
        setShowNoteModal(false);
        setNoteTitle('');
        setNoteContent('');
        fetchKnowledgeData();
      }
    } catch (err) {
      console.error("Manual note error:", err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleKnowledgeSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setIsSearching(true);

    try {
      const res = await fetch(`/api/agents/${agentId}/knowledge/search?q=${encodeURIComponent(searchQuery)}`);
      const data = await res.json();
      if (data.results) setSearchResults(data.results);
    } catch (err) {
      console.error("Search error:", err);
    } finally {
      setIsSearching(false);
    }
  };

  const handleReindex = async (docId: string) => {
    try {
      await fetch(`/api/agents/${agentId}/knowledge/documents/${docId}/reindex`, { method: 'POST' });
      fetchKnowledgeData();
    } catch (e) {
      console.error("Reindex error:", e);
    }
  };

  const handleToggleActive = async (doc: KnowledgeDoc) => {
    try {
      await fetch(`/api/agents/${agentId}/knowledge/documents/${doc.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ isActive: doc.is_active === 1 ? false : true })
      });
      fetchKnowledgeData();
    } catch (e) {
      console.error("Toggle active error:", e);
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    try {
      await fetch(`/api/agents/${agentId}/knowledge/documents/${docId}`, { method: 'DELETE' });
      fetchKnowledgeData();
    } catch (e) {
      console.error("Delete doc error:", e);
    }
  };

  const getStatusBadge = (status: string, isActive?: number) => {
    if (isActive === 0) {
      return <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-gray-500/10 text-gray-400 border border-gray-500/20">Disabled</span>;
    }
    switch (status) {
      case 'completed':
        return <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1.5"><CheckCircle className="w-3 h-3" /> Ready</span>;
      case 'processing':
      case 'queued':
        return <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-purple-500/10 text-purple-300 border border-purple-500/20 flex items-center gap-1.5 animate-pulse"><Sparkles className="w-3 h-3 text-purple-400" /> Building Knowledge...</span>;
      case 'failed':
        return <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-400 border border-rose-500/20 flex items-center gap-1.5"><AlertTriangle className="w-3 h-3" /> Failed</span>;
      default:
        return <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-500/10 text-blue-400 border border-blue-500/20">Learning...</span>;
    }
  };

  return (
    <div className="space-y-6 w-full">
      {/* Knowledge Health Banner */}
      <div className="bg-gradient-to-r from-purple-900/30 via-indigo-900/20 to-blue-900/30 border border-purple-500/30 rounded-3xl p-6 backdrop-blur-md relative overflow-hidden">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 bg-purple-500/20 border border-purple-500/40 rounded-2xl flex items-center justify-center text-purple-300 shadow-inner">
              <Brain className="w-7 h-7" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-white flex items-center gap-2">
                Knowledge Brain
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-purple-500/20 text-purple-300 font-mono border border-purple-500/30">
                  Agent Private
                </span>
              </h2>
              <p className="text-xs text-gray-400 mt-1">
                Private vector knowledge base for <span className="text-white font-semibold">{agentName}</span>.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-6 bg-black/40 border border-white/10 px-5 py-3 rounded-2xl w-full md:w-auto justify-around">
            <div className="text-center">
              <span className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider block">Health Score</span>
              <span className="text-xl font-extrabold text-emerald-400">{health?.knowledgeScore ?? 100}%</span>
            </div>
            <div className="w-px h-8 bg-white/10"></div>
            <div className="text-center">
              <span className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider block">Indexed</span>
              <span className="text-xl font-bold text-white">{health?.indexedDocuments ?? 0}</span>
            </div>
            <div className="w-px h-8 bg-white/10"></div>
            <div className="text-center">
              <span className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider block">Building</span>
              <span className="text-xl font-bold text-purple-300">{health?.processingDocuments ?? 0}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Action Buttons Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white/5 border border-white/10 p-3 rounded-2xl">
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowUploadModal(true)}
            className="px-4 py-2 rounded-xl text-xs font-semibold bg-purple-600 hover:bg-purple-500 text-white flex items-center gap-1.5 shadow-md shadow-purple-600/20 transition-all"
          >
            <Upload className="w-4 h-4" /> Upload Document
          </button>
          <button
            onClick={() => setShowWebsiteModal(true)}
            className="px-4 py-2 rounded-xl text-xs font-semibold bg-white/10 hover:bg-white/15 text-white flex items-center gap-1.5 transition-all border border-white/10"
          >
            <Globe className="w-4 h-4 text-blue-400" /> Import Website
          </button>
          <button
            onClick={() => setShowNoteModal(true)}
            className="px-4 py-2 rounded-xl text-xs font-semibold bg-white/10 hover:bg-white/15 text-white flex items-center gap-1.5 transition-all border border-white/10"
          >
            <FileText className="w-4 h-4 text-emerald-400" /> Add Manual Notes
          </button>
        </div>

        <button
          onClick={() => setShowSearchModal(true)}
          className="px-4 py-2 rounded-xl text-xs font-semibold bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 flex items-center gap-1.5 transition-all"
        >
          <Search className="w-4 h-4" /> Search Knowledge Debugger
        </button>
      </div>

      {/* Documents Table */}
      <div className="bg-white/5 border border-white/10 rounded-3xl overflow-hidden backdrop-blur-md">
        <div className="p-5 border-b border-white/10 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <FileCode className="w-4 h-4 text-purple-400" />
            Document Sources ({documents.length})
          </h3>
        </div>

        {loading ? (
          <div className="p-8 text-center text-gray-500 animate-pulse">Loading Knowledge Base sources...</div>
        ) : documents.length === 0 ? (
          <div className="p-12 text-center flex flex-col items-center justify-center">
            <Brain className="w-12 h-12 text-gray-600 mb-3" />
            <h4 className="text-base font-bold text-white mb-1">No Knowledge Sources Added</h4>
            <p className="text-xs text-gray-400 max-w-sm mb-6">
              Upload PDFs, DOCX, TXT files, import website URLs, or add business notes to train your AI employee.
            </p>
            <button
              onClick={() => setShowUploadModal(true)}
              className="px-5 py-2.5 rounded-xl text-xs font-bold bg-purple-600 hover:bg-purple-500 text-white flex items-center gap-2 shadow-lg shadow-purple-600/20 transition-all"
            >
              <Upload className="w-4 h-4" /> Upload First Source
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-white/10 text-[11px] font-semibold text-gray-400 uppercase tracking-wider bg-black/20">
                  <th className="py-3.5 px-5">Document Name</th>
                  <th className="py-3.5 px-4">Source Type</th>
                  <th className="py-3.5 px-4">Pages / Chunks</th>
                  <th className="py-3.5 px-4">Status</th>
                  <th className="py-3.5 px-4">Created Date</th>
                  <th className="py-3.5 px-5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 text-xs text-gray-300">
                {documents.map(doc => (
                  <tr key={doc.id} className="hover:bg-white/5 transition-colors">
                    <td className="py-3.5 px-5 font-semibold text-white">
                      {doc.name}
                      {doc.error_message && (
                        <p className="text-[10px] text-rose-400 font-normal mt-0.5">{doc.error_message}</p>
                      )}
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-[10px] font-mono text-purple-300 uppercase">
                        {doc.source_type.replace('file_', '')}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-gray-400">
                      {doc.page_count ?? 1} pgs • {doc.chunk_count ?? 0} chunks
                    </td>
                    <td className="py-3.5 px-4">
                      {getStatusBadge(doc.status, doc.is_active)}
                    </td>
                    <td className="py-3.5 px-4 text-gray-400 text-[11px]">
                      {doc.created_at ? doc.created_at.split('T')[0] : 'Today'}
                    </td>
                    <td className="py-3.5 px-5 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => handleReindex(doc.id)}
                          title="Re-index Document"
                          className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-gray-300 transition-colors"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleToggleActive(doc)}
                          title={doc.is_active === 1 ? 'Disable Source' : 'Enable Source'}
                          className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-gray-300 transition-colors"
                        >
                          <Power className={`w-3.5 h-3.5 ${doc.is_active === 1 ? 'text-emerald-400' : 'text-gray-500'}`} />
                        </button>
                        <button
                          onClick={() => handleDeleteDoc(doc.id)}
                          title="Delete Source"
                          className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* UPLOAD DOCUMENT MODAL */}
      {showUploadModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 text-center shadow-2xl relative">
            <button onClick={() => setShowUploadModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <Upload className="w-10 h-10 text-purple-400 mx-auto mb-3" />
            <h3 className="text-lg font-bold text-white mb-1">Upload Document</h3>
            <p className="text-xs text-gray-400 mb-6">Supports PDF, DOCX, TXT, MD, CSV files up to 25MB.</p>

            <form onSubmit={handleFileUpload} className="space-y-4">
              {formError && (
                <div className="p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-300 text-left">
                  {formError}
                </div>
              )}
              <div className="border-2 border-dashed border-white/10 rounded-2xl p-6 bg-white/5 hover:border-purple-500/40 transition-colors cursor-pointer text-center">
                <input
                  type="file"
                  required
                  accept=".pdf,.docx,.txt,.md,.csv"
                  onChange={e => setSelectedFile(e.target.files?.[0] || null)}
                  className="w-full text-xs text-gray-400 file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-purple-500/20 file:text-purple-300 hover:file:bg-purple-500/30"
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowUploadModal(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-gray-400 hover:text-white bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !selectedFile}
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-purple-600 hover:bg-purple-500 text-white shadow-lg shadow-purple-600/20 disabled:opacity-50"
                >
                  {submitting ? 'Uploading...' : 'Start Indexing'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* IMPORT WEBSITE MODAL */}
      {showWebsiteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 text-center shadow-2xl relative">
            <button onClick={() => setShowWebsiteModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <Globe className="w-10 h-10 text-blue-400 mx-auto mb-3" />
            <h3 className="text-lg font-bold text-white mb-1">Import Website Knowledge</h3>
            <p className="text-xs text-gray-400 mb-6">Crawl company websites to extract services, pricing, and policies.</p>

            <form onSubmit={handleWebsiteImport} className="space-y-4">
              <input
                type="url"
                required
                placeholder="https://yourcompany.com"
                value={websiteUrl}
                onChange={e => setWebsiteUrl(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-purple-500"
              />
              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowWebsiteModal(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-gray-400 hover:text-white bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-600/20 disabled:opacity-50"
                >
                  {submitting ? 'Crawling...' : 'Crawl Website'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MANUAL NOTES MODAL */}
      {showNoteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-[#121216] border border-white/10 rounded-3xl max-w-md w-full p-6 shadow-2xl relative">
            <button onClick={() => setShowNoteModal(false)} className="absolute top-5 right-5 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>
            <FileText className="w-8 h-8 text-emerald-400 mb-3" />
            <h3 className="text-lg font-bold text-white mb-1">Add Manual Note</h3>
            <p className="text-xs text-gray-400 mb-4">Add direct business rules, working hours, or special pricing.</p>

            <form onSubmit={handleAddNote} className="space-y-4">
              <input
                type="text"
                required
                placeholder="Note Title (e.g. Holiday Hours)"
                value={noteTitle}
                onChange={e => setNoteTitle(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2 text-xs text-white focus:outline-none focus:border-purple-500"
              />
              <textarea
                rows={4}
                required
                placeholder="Our office is closed every Sunday. Emergency calls route to duty technician..."
                value={noteContent}
                onChange={e => setNoteContent(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white focus:outline-none focus:border-purple-500 resize-none font-mono"
              />
              <div className="flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowNoteModal(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-gray-400 hover:text-white bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-600/20 disabled:opacity-50"
                >
                  {submitting ? 'Saving...' : 'Save Note'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* KNOWLEDGE SEARCH DEBUGGER MODAL */}
      {showSearchModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="bg-[#121216] border border-indigo-500/30 rounded-3xl max-w-2xl w-full p-6 sm:p-8 max-h-[90vh] overflow-y-auto shadow-2xl relative">
            <button onClick={() => setShowSearchModal(false)} className="absolute top-6 right-6 text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-xl font-bold text-white flex items-center gap-2 mb-2">
              <Search className="w-5 h-5 text-indigo-400" />
              Knowledge Search Debugger
            </h3>
            <p className="text-xs text-gray-400 mb-6">
              Test queries against <span className="text-white font-semibold">{agentName}</span>'s vector store to inspect matched excerpts and confidence scores.
            </p>

            <form onSubmit={handleKnowledgeSearch} className="flex gap-2 mb-6">
              <input
                type="text"
                required
                placeholder="e.g. What is your refund policy?"
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500"
              />
              <button
                type="submit"
                disabled={isSearching}
                className="px-5 py-2.5 rounded-xl font-bold bg-indigo-600 hover:bg-indigo-500 text-white shadow-lg shadow-indigo-600/20 text-xs transition-all whitespace-nowrap"
              >
                {isSearching ? 'Searching...' : 'Search'}
              </button>
            </form>

            <div className="space-y-4">
              {searchResults.length === 0 ? (
                <div className="text-center py-8 text-xs text-gray-500">
                  Enter a test query to inspect real-time vector matches.
                </div>
              ) : (
                searchResults.map((res, idx) => (
                  <div key={idx} className="p-4 bg-white/5 border border-white/10 rounded-2xl space-y-2 text-left">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-bold text-indigo-300">{res.sourceDocument} (Page {res.pageNumber})</span>
                      <span className="px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 text-[10px] font-mono border border-indigo-500/30">
                        Confidence: {res.confidence}
                      </span>
                    </div>
                    <p className="text-xs text-gray-200 font-mono italic bg-black/30 p-3 rounded-xl">
                      "{res.answer}"
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
