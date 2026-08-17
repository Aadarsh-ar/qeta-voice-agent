"use client";

import { useState } from 'react';
import { Play, MessageSquare, HelpCircle, PhoneForwarded, CheckCircle, Plus, Trash2, Save, MoveRight } from 'lucide-react';

interface Node {
  id: string;
  type: 'start' | 'speak' | 'ask' | 'transfer' | 'end';
  title: string;
  config: string;
}

export default function WorkflowBuilder() {
  const [nodes, setNodes] = useState<Node[]>([
    { id: '1', type: 'start', title: 'Start Call', config: 'Triggers on answer' },
    { id: '2', type: 'speak', title: 'Speak Greeting', config: 'Hi! This is Ria from Acme Corp. Got a minute?' },
    { id: '3', type: 'ask', title: 'Lead Qualification', config: 'Ask: Are you looking to buy or sell a property?' },
    { id: '4', type: 'transfer', title: 'Transfer Call', config: 'Transfer to support line: +1 555-0199' },
    { id: '5', type: 'end', title: 'End Call', config: 'Playout closing thank you message' }
  ]);

  const [selectedNode, setSelectedNode] = useState<Node | null>(nodes[1]);
  const [saveStatus, setSaveStatus] = useState('');

  const addNode = (type: 'speak' | 'ask' | 'transfer' | 'end') => {
    const titles = {
      speak: 'Speak Phrase',
      ask: 'Ask Question',
      transfer: 'Transfer / Forward',
      end: 'End Session'
    };
    const configs = {
      speak: 'Enter spoken response here...',
      ask: 'Enter question text here...',
      transfer: 'Enter phone number...',
      end: 'Thank you for your time. Goodbye!'
    };
    const newNode: Node = {
      id: String(nodes.length + 1),
      type,
      title: titles[type],
      config: configs[type]
    };
    setNodes(prev => [...prev, newNode]);
    setSelectedNode(newNode);
  };

  const deleteNode = (id: string) => {
    setNodes(prev => prev.filter(n => n.id !== id));
    if (selectedNode?.id === id) setSelectedNode(null);
  };

  const updateNodeConfig = (val: string) => {
    if (!selectedNode) return;
    setNodes(prev => prev.map(n => n.id === selectedNode.id ? { ...n, config: val } : n));
    setSelectedNode(prev => prev ? { ...prev, config: val } : null);
  };

  const handleSave = () => {
    setSaveStatus('Saving workflow configuration...');
    setTimeout(() => {
      setSaveStatus('Workflow successfully compiled and saved!');
      setTimeout(() => setSaveStatus(''), 3000);
    }, 1500);
  };

  return (
    <div className="w-full max-w-6xl bg-white/5 border border-white/10 rounded-3xl p-8 backdrop-blur-xl shadow-2xl flex flex-col gap-6">
      
      {/* Header */}
      <div className="flex justify-between items-center border-b border-white/5 pb-6">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Play className="w-6 h-6 text-purple-400" /> Interactive Workflow Designer
          </h2>
          <p className="text-sm text-gray-400 mt-1">Design conversation stages, conditional choices, and automatic tool triggers visually.</p>
        </div>
        <button 
          onClick={handleSave}
          className="flex items-center gap-2 bg-gradient-to-r from-blue-500 to-purple-500 hover:opacity-90 text-white font-bold px-6 py-3 rounded-xl transition"
        >
          <Save className="w-4 h-4" /> Save Workflow
        </button>
      </div>

      {saveStatus && (
        <div className="bg-purple-500/10 border border-purple-500/20 text-purple-300 text-sm py-2.5 px-4 rounded-xl font-mono">
          {saveStatus}
        </div>
      )}

      {/* Main Designer Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Left Bar: Add Elements */}
        <div className="space-y-4">
          <h3 className="text-sm font-bold text-gray-400 uppercase tracking-widest">Workflow Components</h3>
          <div className="grid grid-cols-2 gap-3">
            <button 
              onClick={() => addNode('speak')}
              className="p-4 bg-[#0a0a0a] border border-white/5 hover:border-blue-500/50 rounded-2xl flex flex-col items-center gap-2 text-center text-xs font-semibold text-gray-300 transition"
            >
              <MessageSquare className="w-5 h-5 text-blue-400" /> Speak Phrase
            </button>
            <button 
              onClick={() => addNode('ask')}
              className="p-4 bg-[#0a0a0a] border border-white/5 hover:border-purple-500/50 rounded-2xl flex flex-col items-center gap-2 text-center text-xs font-semibold text-gray-300 transition"
            >
              <HelpCircle className="w-5 h-5 text-purple-400" /> Ask Question
            </button>
            <button 
              onClick={() => addNode('transfer')}
              className="p-4 bg-[#0a0a0a] border border-white/5 hover:border-pink-500/50 rounded-2xl flex flex-col items-center gap-2 text-center text-xs font-semibold text-gray-300 transition"
            >
              <PhoneForwarded className="w-5 h-5 text-pink-400" /> Call Transfer
            </button>
            <button 
              onClick={() => addNode('end')}
              className="p-4 bg-[#0a0a0a] border border-white/5 hover:border-green-500/50 rounded-2xl flex flex-col items-center gap-2 text-center text-xs font-semibold text-gray-300 transition"
            >
              <CheckCircle className="w-5 h-5 text-green-400" /> End Session
            </button>
          </div>
        </div>

        {/* Center Canvas: Visual Pipeline Flow */}
        <div className="lg:col-span-2 space-y-4 bg-black/40 border border-white/5 p-6 rounded-3xl min-h-[400px] flex flex-col justify-start">
          <h3 className="text-sm font-bold text-gray-400 uppercase tracking-widest mb-2">Visual Transition Canvas</h3>
          
          <div className="flex flex-col gap-4">
            {nodes.map((node, index) => (
              <div key={node.id} className="flex flex-col items-center">
                <div 
                  onClick={() => setSelectedNode(node)}
                  className={`w-full max-w-md p-4 rounded-2xl border transition-all duration-300 cursor-pointer flex justify-between items-center ${selectedNode?.id === node.id ? 'border-purple-500 bg-purple-500/10' : 'border-white/5 bg-[#0a0a0a]/80 hover:border-white/20'}`}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-xl bg-white/5 flex items-center justify-center">
                      {node.type === 'start' && <Play className="w-4 h-4 text-green-400" />}
                      {node.type === 'speak' && <MessageSquare className="w-4 h-4 text-blue-400" />}
                      {node.type === 'ask' && <HelpCircle className="w-4 h-4 text-purple-400" />}
                      {node.type === 'transfer' && <PhoneForwarded className="w-4 h-4 text-pink-400" />}
                      {node.type === 'end' && <CheckCircle className="w-4 h-4 text-red-400" />}
                    </div>
                    <div>
                      <h4 className="font-bold text-white text-sm">{node.title}</h4>
                      <p className="text-xs text-gray-400 truncate max-w-[240px]">{node.config}</p>
                    </div>
                  </div>
                  {node.type !== 'start' && node.type !== 'end' && (
                    <button 
                      onClick={(e) => { e.stopPropagation(); deleteNode(node.id); }}
                      className="text-gray-500 hover:text-red-400 p-1"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>

                {index < nodes.length - 1 && (
                  <div className="flex flex-col items-center my-1">
                    <MoveRight className="w-4 h-4 text-purple-500/50 rotate-90 my-1" />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

      </div>

      {/* Editor Drawer: Node Parameter Configuration */}
      {selectedNode && (
        <div className="mt-4 p-6 bg-[#0a0a0a]/80 border border-white/10 rounded-2xl space-y-4 animate-in fade-in slide-in-from-bottom-2 duration-300">
          <h3 className="text-sm font-bold text-white uppercase tracking-widest">
            Configure Element: {selectedNode.title}
          </h3>
          <div className="space-y-2">
            <label className="text-xs text-gray-400">Node Action Details / Prompts</label>
            <textarea
              value={selectedNode.config}
              onChange={e => updateNodeConfig(e.target.value)}
              rows={3}
              className="w-full bg-black border border-white/10 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-purple-500 transition resize-none"
            />
          </div>
        </div>
      )}

    </div>
  );
}
