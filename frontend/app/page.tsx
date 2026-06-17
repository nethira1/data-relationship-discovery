"use client";

import React, { useState, useEffect } from 'react';
import { 
  Database, 
  UploadCloud, 
  Play, 
  MessageSquare, 
  Cpu, 
  LineChart, 
  Search, 
  GitFork, 
  CheckCircle, 
  AlertCircle, 
  Clock, 
  DollarSign, 
  ShieldAlert,
  Server,
  Layers,
  ArrowRight,
  RefreshCw,
  Plus
} from 'lucide-react';

import { useRouter } from 'next/navigation';

const API_BASE = "http://localhost:8000";
const WS_BASE = "ws://localhost:8000";

export default function Dashboard() {
  const router = useRouter();
  
  const apiFetch = async (url: string, options: RequestInit = {}) => {
    const token = typeof window !== 'undefined' ? localStorage.getItem('dc_token') : null;
    if (!token) {
      router.push('/login');
      return new Response(null, { status: 401 });
    }
    const headers = { ...options.headers, 'Authorization': `Bearer ${token}` };
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401 || res.status === 403) {
      localStorage.removeItem('dc_token');
      router.push('/login');
    }
    return res;
  };

  const [datasets, setDatasets] = useState<any[]>([]);
  const [relationships, setRelationships] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'overview' | 'relationships' | 'ml' | 'traces'>('overview');
  
  // File upload state
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  
  // Chat state
  const [chatInput, setChatInput] = useState("");
  const [chatHistory, setChatHistory] = useState<any[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [activeTraces, setActiveTraces] = useState<any[]>([]);
  
  // Observability & Traces state
  const [usageStats, setUsageStats] = useState<any>({ total_calls: 0, total_cost_usd: 0, average_latency_ms: 0 });
  const [costLogs, setCostLogs] = useState<any[]>([]);
  const [agentRuns, setAgentRuns] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  
  // ML state
  const [churnData, setChurnData] = useState<any>(null);
  const [segmentData, setSegmentData] = useState<any>(null);
  const [selectedSegmentDataset, setSelectedSegmentDataset] = useState("");
  
  const [discovering, setDiscovering] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    fetchInitialData();
  }, []);

  const fetchInitialData = async () => {
    setRefreshing(true);
    try {
      await Promise.all([
        fetchDatasets(),
        fetchRelationships(),
        fetchObservability()
      ]);
    } catch (e) {
      console.error(e);
    } finally {
      setRefreshing(false);
    }
  };

  const fetchDatasets = async () => {
    try {
      const res = await apiFetch(`${API_BASE}/api/datasets`);
      const data = await res.json();
      if (Array.isArray(data)) {
        setDatasets(data);
        if (data.length > 0 && !selectedSegmentDataset) {
          setSelectedSegmentDataset(data[0].id);
        }
      }
    } catch (e) {
      console.error("Failed to fetch datasets", e);
    }
  };

  const fetchRelationships = async () => {
    try {
      const res = await apiFetch(`${API_BASE}/api/relationships`);
      const data = await res.json();
      if (Array.isArray(data)) setRelationships(data);
    } catch (e) {
      console.error("Failed to fetch relationships", e);
    }
  };

  const fetchObservability = async () => {
    try {
      const res = await apiFetch(`${API_BASE}/api/observability/traces`);
      const data = await res.json();
      if (data.aggregated_usage) setUsageStats(data.aggregated_usage);
      if (data.token_costs) setCostLogs(data.token_costs);
      if (data.agent_execution_chain) setAgentRuns(data.agent_execution_chain);
      if (data.audit_logs) setAuditLogs(data.audit_logs);
    } catch (e) {
      console.error("Failed to fetch observability logs", e);
    }
  };

  // --- Handlers ---

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setUploadError("");
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await apiFetch(`${API_BASE}/api/datasets/upload`, {
        method: "POST",
        body: formData
      });
      const data = await res.json();
      if (res.ok) {
        // Poll for changes
        fetchDatasets();
        setTimeout(() => fetchDatasets(), 3000);
        setTimeout(() => fetchDatasets(), 6000);
      } else {
        setUploadError(data.detail || "Upload error");
      }
    } catch (err) {
      setUploadError("Could not connect to API gateway.");
    } finally {
      setUploading(false);
    }
  };

  const handleDiscover = async () => {
    if (datasets.length === 0) return;
    setDiscovering(true);
    const ids = datasets.map(d => d.id);
    try {
      const res = await apiFetch(`${API_BASE}/api/datasets/discover`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset_ids: ids })
      });
      if (res.ok) {
        setTimeout(async () => {
          await fetchRelationships();
          await fetchObservability();
          setDiscovering(false);
        }, 4000);
      } else {
        setDiscovering(false);
      }
    } catch (e) {
      setDiscovering(false);
    }
  };

  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatInput.trim()) return;

    const userMsg = { role: "user", content: chatInput };
    setChatHistory(prev => [...prev, userMsg]);
    setChatLoading(true);
    const tempInput = chatInput;
    setChatInput("");

    // Create a new assistant message placeholder in history
    setChatHistory(prev => [...prev, { role: "assistant", content: "", traces: [] }]);

    try {
      const ws = new WebSocket(`${WS_BASE}/ws/chat`);
      
      ws.onopen = () => {
        ws.send(JSON.stringify({ prompt: tempInput }));
      };

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        
        if (data.type === "token") {
          setChatHistory(prev => {
            const newHistory = [...prev];
            const lastMsg = newHistory[newHistory.length - 1];
            if (lastMsg.role === "assistant") {
              lastMsg.content += data.content;
            }
            return newHistory;
          });
        } else if (data.type === "done") {
          fetchObservability();
          setChatLoading(false);
          ws.close();
        } else if (data.type === "error") {
          setChatHistory(prev => {
            const newHistory = [...prev];
            const lastMsg = newHistory[newHistory.length - 1];
            lastMsg.content = `Error: ${data.message}`;
            return newHistory;
          });
          setChatLoading(false);
          ws.close();
        }
      };

      ws.onerror = () => {
        setChatHistory(prev => {
          const newHistory = [...prev];
          const lastMsg = newHistory[newHistory.length - 1];
          lastMsg.content = "Network error: Connection to streaming websocket failed.";
          return newHistory;
        });
        setChatLoading(false);
      };

    } catch (err) {
      setChatHistory(prev => [...prev, { role: "assistant", content: "Network error: Failed to initialize WebSocket." }]);
      setChatLoading(false);
    }
  };

  const loadChurnML = async () => {
    try {
      const res = await apiFetch(`${API_BASE}/api/analytics/churn`);
      const data = await res.json();
      if (res.ok) {
        setChurnData(data);
      } else {
        alert(data.detail || "Failed to load churn models.");
      }
    } catch (e) {
      alert("Failed to connect to ML worker.");
    }
  };

  const loadSegmentationML = async () => {
    if (!selectedSegmentDataset) return;
    try {
      const res = await apiFetch(`${API_BASE}/api/analytics/segmentation?dataset_id=${selectedSegmentDataset}`);
      const data = await res.json();
      if (res.ok) {
        setSegmentData(data);
      } else {
        alert(data.detail || "Failed to load segmentation models.");
      }
    } catch (e) {
      alert("Failed to connect to ML clustering worker.");
    }
  };

  return (
    <div className="flex-1 flex flex-col h-screen overflow-hidden bg-background text-foreground">
      {/* Top Header */}
      <header className="flex items-center justify-between px-6 py-3 border-b border-border bg-[#09090b]">
        <div className="flex items-center space-x-3">
          <Database className="w-5 h-5 text-white" />
          <span className="font-semibold text-sm tracking-wider uppercase text-white">
            DATA RELATIONSHIP DISCOVERY COPILOT
          </span>
          <span className="text-[10px] bg-zinc-800 text-zinc-400 px-2 py-0.5 rounded font-mono">v1.0.0-prod</span>
        </div>
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-2 text-xs text-zinc-400">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <span className="font-mono">GATEWAY: ONLINE</span>
          </div>
          <button 
            onClick={fetchInitialData}
            className="p-1 text-zinc-400 hover:text-white transition-colors"
            title="Refresh All Data"
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </header>

      {/* Main Workspace Workspace */}
      <div className="flex-1 flex overflow-hidden">
        
        {/* LEFT COLUMN: Dataset Management Panel */}
        <div className="w-80 border-r border-border bg-[#09090b] flex flex-col justify-between">
          <div className="flex-1 overflow-y-auto p-4 space-y-6">
            
            {/* Upload Area */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider">DATASETS</h3>
                <label className="cursor-pointer text-xs flex items-center space-x-1 text-white hover:underline">
                  <Plus className="w-3.5 h-3.5" />
                  <span>UPLOAD</span>
                  <input 
                    type="file" 
                    onChange={handleFileUpload} 
                    className="hidden" 
                    accept=".csv,.xlsx,.json,.parquet" 
                    disabled={uploading}
                  />
                </label>
              </div>

              {uploading && (
                <div className="text-xs text-zinc-400 p-3 bg-zinc-900 border border-border rounded flex items-center space-x-2">
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Uploading and securing payload...</span>
                </div>
              )}

              {uploadError && (
                <div className="text-xs text-red-400 p-2 bg-red-950/20 border border-red-900/50 rounded flex items-center space-x-1.5">
                  <AlertCircle className="w-3.5 h-3.5" />
                  <span>{uploadError}</span>
                </div>
              )}

              {/* Dataset Lists */}
              <div className="space-y-2 mt-3">
                {datasets.length === 0 ? (
                  <div className="text-xs text-zinc-500 py-4 text-center border border-dashed border-border rounded">
                    No active datasets uploaded yet.
                  </div>
                ) : (
                  datasets.map((d) => (
                    <div 
                      key={d.id} 
                      className="p-3 border border-border rounded bg-zinc-900/40 hover:bg-zinc-900 transition-colors space-y-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-medium text-white truncate max-w-[150px]">{d.name}</span>
                        <span className={`text-[9px] px-1.5 py-0.5 rounded font-mono ${
                          d.status === 'READY' ? 'bg-emerald-950 text-emerald-400 border border-emerald-900/40' :
                          d.status === 'FAILED' ? 'bg-red-950 text-red-400' : 'bg-zinc-800 text-zinc-400 animate-pulse'
                        }`}>
                          {d.status}
                        </span>
                      </div>
                      
                      {/* Meta stats */}
                      <div className="flex items-center justify-between text-[10px] text-zinc-500 font-mono">
                        <span>{round(d.file_size/1024, 1)} KB</span>
                        <span>{d.schema ? Object.keys(d.schema).length : 0} COLS</span>
                      </div>

                      {/* Lineage Collapse */}
                      {d.lineage && d.lineage.length > 0 && (
                        <div className="border-t border-border/50 pt-1.5 mt-1.5">
                          <span className="text-[9px] text-zinc-500 font-mono block mb-1">LINEAGE STEPS:</span>
                          <div className="space-y-1">
                            {d.lineage.map((l: any, i: number) => (
                              <div key={i} className="text-[9px] text-zinc-400 font-mono truncate" title={l.reason}>
                                - {l.action} ({l.column || 'file'})
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Run Auto-Discovery Trigger */}
            {datasets.length > 0 && (
              <div className="border-t border-border pt-4">
                <button
                  onClick={handleDiscover}
                  disabled={discovering || datasets.some(d => d.status !== 'READY')}
                  className="w-full bg-zinc-900 border border-border hover:bg-zinc-800 text-white rounded p-2.5 text-xs font-semibold flex items-center justify-center space-x-2 transition-all disabled:opacity-50"
                >
                  {discovering ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>MINING SCHEMAS...</span>
                    </>
                  ) : (
                    <>
                      <Play className="w-3.5 h-3.5 text-success" />
                      <span>DISCOVER RELATIONSHIPS</span>
                    </>
                  )}
                </button>
                <span className="text-[10px] text-zinc-500 block text-center mt-2 leading-relaxed">
                  Extracts support/lift rules via Apriori & FP-Growth and constructs Graph nodes.
                </span>
              </div>
            )}

          </div>

          {/* User Limits Indicator */}
          <div className="p-4 border-t border-border bg-[#09090b]">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[10px] font-semibold text-zinc-500 uppercase">MONTHLY COST USAGE</span>
              <span className="text-[10px] font-mono text-white">${usageStats.total_cost_usd} / $10</span>
            </div>
            <div className="w-full bg-zinc-800 h-1 rounded overflow-hidden">
              <div 
                className="bg-white h-full transition-all duration-300"
                style={{ width: `${Math.min(100, (usageStats.total_cost_usd / 10) * 100)}%` }}
              ></div>
            </div>
          </div>
        </div>

        {/* MIDDLE COLUMN: Tabs Content */}
        <div className="flex-1 flex flex-col bg-background">
          {/* Navigation Tabs */}
          <div className="flex items-center px-4 border-b border-border bg-[#09090b] space-x-4">
            <button
              onClick={() => setActiveTab('overview')}
              className={`py-3 text-xs font-semibold border-b-2 px-1 transition-all ${
                activeTab === 'overview' ? 'border-white text-white' : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              Overview & Schemas
            </button>
            <button
              onClick={() => setActiveTab('relationships')}
              className={`py-3 text-xs font-semibold border-b-2 px-1 transition-all ${
                activeTab === 'relationships' ? 'border-white text-white' : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              Discovered Mappings ({relationships.length})
            </button>
            <button
              onClick={() => setActiveTab('ml')}
              className={`py-3 text-xs font-semibold border-b-2 px-1 transition-all ${
                activeTab === 'ml' ? 'border-white text-white' : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              ML Predictions
            </button>
            <button
              onClick={() => setActiveTab('traces')}
              className={`py-3 text-xs font-semibold border-b-2 px-1 transition-all ${
                activeTab === 'traces' ? 'border-white text-white' : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              Observability Dashboard
            </button>
          </div>

          {/* Active Tab Screen */}
          <div className="flex-1 overflow-y-auto p-6">
            
            {/* 1. OVERVIEW & SCHEMAS TAB */}
            {activeTab === 'overview' && (
              <div className="space-y-6">
                <div className="grid grid-cols-3 gap-4">
                  <div className="border border-border p-4 bg-zinc-900/20 rounded">
                    <span className="text-[10px] text-zinc-500 font-semibold block mb-1">TOTAL DATASETS</span>
                    <span className="text-xl font-bold text-white">{datasets.length}</span>
                  </div>
                  <div className="border border-border p-4 bg-zinc-900/20 rounded">
                    <span className="text-[10px] text-zinc-500 font-semibold block mb-1">DISCOVERED RELATIONSHIPS</span>
                    <span className="text-xl font-bold text-white">{relationships.length}</span>
                  </div>
                  <div className="border border-border p-4 bg-zinc-900/20 rounded">
                    <span className="text-[10px] text-zinc-500 font-semibold block mb-1">AVG ENGINE LATENCY</span>
                    <span className="text-xl font-bold text-white">{usageStats.average_latency_ms} ms</span>
                  </div>
                </div>

                {/* Dense Schema Grid */}
                <div>
                  <h3 className="text-xs font-semibold text-zinc-400 mb-3 uppercase tracking-wider">SCHEMA PROFILE INDEX</h3>
                  <div className="space-y-4">
                    {datasets.map((d) => {
                      if (!d.schema) return null;
                      return (
                        <div key={d.id} className="border border-border rounded overflow-hidden">
                          <div className="bg-zinc-900 px-4 py-2 border-b border-border flex items-center justify-between">
                            <span className="text-xs font-semibold text-white">{d.name} ({d.id})</span>
                            <span className="text-[10px] text-zinc-400 font-mono">TABLE SCAN SUMMARY</span>
                          </div>
                          <table className="w-full text-left text-xs font-mono">
                            <thead>
                              <tr className="border-b border-border text-zinc-500 uppercase text-[9px] bg-zinc-900/10">
                                <th className="px-4 py-2">Column Name</th>
                                <th className="px-4 py-2">Inferred Type</th>
                                <th className="px-4 py-2">Null Percentage</th>
                                <th className="px-4 py-2">Unique Values</th>
                              </tr>
                            </thead>
                            <tbody>
                              {Object.entries(d.schema).map(([k, v]: any) => (
                                <tr key={k} className="border-b border-border/40 hover:bg-zinc-900/30">
                                  <td className="px-4 py-2 font-medium text-white">{k}</td>
                                  <td className="px-4 py-2 text-zinc-400">{v.inferred_type}</td>
                                  <td className="px-4 py-2 text-zinc-400">{v.null_percentage}%</td>
                                  <td className="px-4 py-2 text-zinc-400">{v.unique_count}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )
                    })}
                  </div>
                </div>
              </div>
            )}

            {/* 2. RELATIONSHIPS TAB */}
            {activeTab === 'relationships' && (
              <div className="space-y-6">
                <div>
                  <h3 className="text-xs font-semibold text-zinc-400 mb-3 uppercase tracking-wider">
                    DISCOVERED SEMANTIC & PROBABILISTIC MAPPINGS
                  </h3>
                  
                  {relationships.length === 0 ? (
                    <div className="border border-border rounded p-6 text-center text-xs text-zinc-500">
                      No relationship keys indexed yet. Trigger Discovery on the left panel.
                    </div>
                  ) : (
                    <div className="border border-border rounded overflow-hidden">
                      <table className="w-full text-left text-xs font-mono">
                        <thead>
                          <tr className="border-b border-border bg-zinc-900 text-zinc-500 uppercase text-[9px]">
                            <th className="px-4 py-2.5">Source Node / Key</th>
                            <th className="px-4 py-2.5">Mapping Type</th>
                            <th className="px-4 py-2.5">Target Node / Key</th>
                            <th className="px-4 py-2.5">Confidence</th>
                            <th className="px-4 py-2.5">Provenance Details</th>
                          </tr>
                        </thead>
                        <tbody>
                          {relationships.map((r) => (
                            <tr key={r.id} className="border-b border-border/40 hover:bg-zinc-900/30">
                              <td className="px-4 py-3 font-semibold text-white">
                                {r.source_dataset_id}.{r.source_column}
                              </td>
                              <td className="px-4 py-3">
                                <span className={`px-1.5 py-0.5 rounded text-[10px] ${
                                  r.relationship_type === 'DIRECT_FK' ? 'bg-indigo-950 text-indigo-400 border border-indigo-900' :
                                  r.relationship_type === 'ASSOCIATION_RULE' ? 'bg-amber-950 text-amber-400 border border-amber-900' :
                                  'bg-zinc-800 text-zinc-300'
                                }`}>
                                  {r.relationship_type}
                                </span>
                              </td>
                              <td className="px-4 py-3 font-semibold text-zinc-300">
                                {r.target_dataset_id ? `${r.target_dataset_id}.${r.target_column}` : 'None (Behavioral)'}
                              </td>
                              <td className="px-4 py-3 text-emerald-400 font-bold">
                                {round(r.confidence_score * 100, 1)}%
                              </td>
                              <td className="px-4 py-3 text-zinc-400 text-[11px] leading-relaxed max-w-xs truncate" title={r.details.provenance}>
                                {r.details.algorithm ? `[${r.details.algorithm}] Lift:${r.details.lift || 0}` : r.details.provenance}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* 3. ML PREDICTIONS TAB */}
            {activeTab === 'ml' && (
              <div className="space-y-6">
                
                {/* Segmentations */}
                <div className="border border-border p-4 bg-zinc-900/10 rounded space-y-4">
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <div>
                      <h3 className="text-xs font-semibold text-white uppercase tracking-wider">K-Means Customer Segmentation</h3>
                      <p className="text-[11px] text-zinc-500">Groups demographic distributions automatically into dynamic centroids.</p>
                    </div>
                    <div className="flex items-center space-x-3">
                      <select 
                        value={selectedSegmentDataset}
                        onChange={(e) => setSelectedSegmentDataset(e.target.value)}
                        className="bg-zinc-900 border border-border rounded text-xs p-1.5 text-white"
                      >
                        <option value="">Select Dataset...</option>
                        {datasets.map(d => (
                          <option key={d.id} value={d.id}>{d.name}</option>
                        ))}
                      </select>
                      <button
                        onClick={loadSegmentationML}
                        className="bg-white text-black text-xs font-semibold px-3 py-1.5 rounded hover:bg-zinc-200 transition-colors"
                      >
                        RUN SEGMENTATION
                      </button>
                    </div>
                  </div>

                  {segmentData && segmentData.status === 'SUCCESS' && (
                    <div className="grid grid-cols-3 gap-4 pt-2">
                      {segmentData.clusters.map((c: any) => (
                        <div key={c.cluster_id} className="border border-border p-3 rounded bg-zinc-900/30">
                          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">CLUSTER COHORT {c.cluster_id}</span>
                          <span className="text-sm font-bold text-white block mb-2">{c.record_count} Records</span>
                          <div className="space-y-1 text-[11px] font-mono text-zinc-500">
                            {Object.entries(c.means).map(([k, v]: any) => (
                              <div key={k} className="flex justify-between">
                                <span>Mean {k}:</span>
                                <span className="text-zinc-300 font-bold">{v}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Churn Prediction */}
                <div className="border border-border p-4 bg-zinc-900/10 rounded space-y-4">
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <div>
                      <h3 className="text-xs font-semibold text-white uppercase tracking-wider">Predictive Churn Risk Analytics</h3>
                      <p className="text-[11px] text-zinc-500">Builds a Scikit-Learn RandomForestClassifier mapping demographics to churn markers.</p>
                    </div>
                    <button
                      onClick={loadChurnML}
                      className="bg-white text-black text-xs font-semibold px-3 py-1.5 rounded hover:bg-zinc-200 transition-colors"
                    >
                      RUN CHURN PREDICTION
                    </button>
                  </div>

                  {churnData && churnData.status === 'SUCCESS' && (
                    <div className="grid grid-cols-2 gap-6 pt-2">
                      {/* Importance */}
                      <div>
                        <h4 className="text-[11px] font-bold text-zinc-400 uppercase mb-2">Feature Relative Importance Weights</h4>
                        <div className="space-y-2">
                          {churnData.feature_importance.map((f: any) => (
                            <div key={f.feature} className="space-y-1">
                              <div className="flex justify-between text-[11px] font-mono">
                                <span className="text-zinc-400">{f.feature}</span>
                                <span className="text-white font-bold">{round(f.importance * 100, 2)}%</span>
                              </div>
                              <div className="w-full bg-zinc-800 h-1 rounded overflow-hidden">
                                <div className="bg-emerald-500 h-full" style={{ width: `${f.importance * 100}%` }}></div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Churn Risk Scores */}
                      <div>
                        <h4 className="text-[11px] font-bold text-zinc-400 uppercase mb-2">High-Risk Customer Profiles Identified</h4>
                        <div className="border border-border rounded overflow-hidden">
                          <table className="w-full text-left text-xs font-mono">
                            <thead>
                              <tr className="bg-zinc-900 border-b border-border text-[9px] text-zinc-500 uppercase">
                                <th className="px-3 py-1.5">ID</th>
                                <th className="px-3 py-1.5">Risk Score</th>
                                <th className="px-3 py-1.5">Risk Tier</th>
                              </tr>
                            </thead>
                            <tbody>
                              {churnData.sample_risk_scores.map((r: any) => (
                                <tr key={r.customer_id} className="border-b border-border/40 hover:bg-zinc-900/30">
                                  <td className="px-3 py-2 text-white font-bold">{r.customer_id}</td>
                                  <td className="px-3 py-2 text-zinc-300 font-bold">{round(r.churn_risk_probability * 100, 1)}%</td>
                                  <td className="px-3 py-2">
                                    <span className={`px-1 rounded text-[9px] ${
                                      r.risk_tier === 'HIGH' ? 'bg-red-950 text-red-400' :
                                      r.risk_tier === 'MEDIUM' ? 'bg-amber-950 text-amber-400' :
                                      'bg-emerald-950 text-emerald-400'
                                    }`}>
                                      {r.risk_tier}
                                    </span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>
                  )}
                </div>

              </div>
            )}

            {/* 4. OBSERVABILITY TAB */}
            {activeTab === 'traces' && (
              <div className="space-y-6">
                {/* Metrics */}
                <div className="grid grid-cols-3 gap-4">
                  <div className="border border-border p-4 bg-zinc-900/20 rounded flex items-center justify-between">
                    <div>
                      <span className="text-[10px] text-zinc-500 font-semibold block mb-0.5">AGGREGATED TOKENS CHARGED</span>
                      <span className="text-xl font-bold text-white">
                        {sum(costLogs.map(c => c.prompt_tokens + c.completion_tokens))}
                      </span>
                    </div>
                    <Cpu className="w-5 h-5 text-zinc-500" />
                  </div>
                  <div className="border border-border p-4 bg-zinc-900/20 rounded flex items-center justify-between">
                    <div>
                      <span className="text-[10px] text-zinc-500 font-semibold block mb-0.5">AGGREGATED BILLING COST</span>
                      <span className="text-xl font-bold text-white">${usageStats.total_cost_usd}</span>
                    </div>
                    <DollarSign className="w-5 h-5 text-emerald-500" />
                  </div>
                  <div className="border border-border p-4 bg-zinc-900/20 rounded flex items-center justify-between">
                    <div>
                      <span className="text-[10px] text-zinc-500 font-semibold block mb-0.5">COGNITIVE CACHE HITS</span>
                      <span className="text-xl font-bold text-white">
                        {auditLogs.filter(a => a.details && a.details.includes("cache")).length}
                      </span>
                    </div>
                    <Layers className="w-5 h-5 text-zinc-500" />
                  </div>
                </div>

                {/* Traces split */}
                <div className="grid grid-cols-2 gap-6">
                  {/* Agent Exec Graph */}
                  <div>
                    <h3 className="text-xs font-semibold text-zinc-400 mb-3 uppercase tracking-wider">
                      Asynchronous Agent Execution Observability Chains
                    </h3>
                    <div className="border border-border rounded p-4 space-y-4 max-h-[350px] overflow-y-auto bg-zinc-900/10">
                      {agentRuns.length === 0 ? (
                        <div className="text-xs text-zinc-500 text-center py-4">Zero execution chains logged.</div>
                      ) : (
                        agentRuns.map((r, idx) => (
                          <div key={idx} className="flex space-x-3 items-start border-l border-zinc-700 pl-4 relative">
                            <span className="w-2 h-2 rounded-full bg-white absolute -left-1.5 mt-1 border border-black"></span>
                            <div className="space-y-1">
                              <div className="flex items-center space-x-2 text-[11px] font-semibold text-white">
                                <span>{r.agent_name}</span>
                                <ArrowRight className="w-3.5 h-3.5 text-zinc-500" />
                                <span className="text-[9px] bg-zinc-800 text-zinc-400 px-1 rounded">{r.step_name}</span>
                              </div>
                              <p className="text-[10px] font-mono text-zinc-500 leading-relaxed bg-zinc-900/40 p-1.5 border border-border/50 rounded">
                                Out: {r.output_snippet}...
                              </p>
                              <span className="text-[9px] font-mono text-zinc-600 block">
                                {new Date(r.timestamp).toLocaleTimeString()}
                              </span>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>

                  {/* Audit Logs */}
                  <div>
                    <h3 className="text-xs font-semibold text-zinc-400 mb-3 uppercase tracking-wider">
                      Cryptographically Linked Audits & Operations Ledger
                    </h3>
                    <div className="border border-border rounded overflow-hidden">
                      <div className="max-h-[350px] overflow-y-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead>
                            <tr className="bg-zinc-900 border-b border-border text-[9px] text-zinc-500 uppercase sticky top-0">
                              <th className="px-3 py-2">Action</th>
                              <th className="px-3 py-2">Operation Details</th>
                              <th className="px-3 py-2 text-right">Timestamp</th>
                            </tr>
                          </thead>
                          <tbody>
                            {auditLogs.map((a, idx) => (
                              <tr key={idx} className="border-b border-border/40 hover:bg-zinc-900/30">
                                <td className="px-3 py-2 font-bold text-white text-[10px]">{a.action}</td>
                                <td className="px-3 py-2 text-zinc-400 text-[10px] max-w-xs truncate" title={a.details}>
                                  {a.details}
                                </td>
                                <td className="px-3 py-2 text-zinc-600 text-[10px] text-right font-mono">
                                  {new Date(a.timestamp).toLocaleTimeString()}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                </div>

              </div>
            )}

          </div>
        </div>

        {/* RIGHT COLUMN: Conversational Copilot Chat Interface */}
        <div className="w-96 border-l border-border bg-[#09090b] flex flex-col justify-between">
          <div className="p-4 border-b border-border flex items-center justify-between">
            <div className="flex items-center space-x-2 text-xs font-bold text-white uppercase tracking-wider">
              <MessageSquare className="w-4 h-4" />
              <span>Conversational Copilot</span>
            </div>
            <span className="text-[10px] text-zinc-500 font-mono">PROVIDER: GEMINI FLASH</span>
          </div>

          {/* Chat Messages Log */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {chatHistory.length === 0 ? (
              <div className="text-xs text-zinc-500 text-center py-12 space-y-3">
                <Cpu className="w-8 h-8 text-zinc-700 mx-auto" />
                <p className="max-w-[200px] mx-auto leading-relaxed">
                  Ask conversational questions about correlations, segments, association rules, or churn rates!
                </p>
                <div className="pt-4 flex flex-col space-y-2 items-stretch max-w-[220px] mx-auto text-left">
                  <button 
                    onClick={() => setChatInput("Which products are commonly purchased together according to FP-Growth?")}
                    className="text-[10px] border border-border hover:bg-zinc-900 text-zinc-400 p-2 rounded truncate transition-colors text-left"
                  >
                    "What products are bought together?"
                  </button>
                  <button 
                    onClick={() => setChatInput("Which customer profiles are linked with high churn probabilities?")}
                    className="text-[10px] border border-border hover:bg-zinc-900 text-zinc-400 p-2 rounded truncate transition-colors text-left"
                  >
                    "What customer profiles show churn?"
                  </button>
                </div>
              </div>
            ) : (
              chatHistory.map((m, idx) => (
                <div key={idx} className={`space-y-1.5 ${m.role === 'user' ? 'text-right' : 'text-left'}`}>
                  <div className={`inline-block rounded p-3 text-xs leading-relaxed max-w-[90%] text-left border ${
                    m.role === 'user' 
                      ? 'bg-zinc-900 border-border text-white' 
                      : 'bg-zinc-950 border-border text-zinc-300'
                  }`}>
                    {/* Render Agent chains for the bot */}
                    {m.traces && m.traces.length > 0 && (
                      <div className="border-b border-border/80 pb-2 mb-2">
                        <span className="text-[9px] text-zinc-500 font-bold block uppercase mb-1">AGENT CREW EXECUTION STEPS:</span>
                        <div className="space-y-1">
                          {m.traces.map((t: any, i: number) => (
                            <div key={i} className="text-[9px] font-mono text-emerald-400 flex items-center space-x-1.5">
                              <CheckCircle className="w-3 h-3 text-emerald-500" />
                              <span>{t.agent_name} successfully resolved step.</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {/* Message content */}
                    <div className="whitespace-pre-wrap font-sans">{m.content}</div>
                  </div>
                </div>
              ))
            )}

            {chatLoading && (
              <div className="text-left space-y-2">
                <div className="inline-block bg-zinc-950 border border-border rounded p-3 text-xs text-zinc-400 space-y-2 max-w-[90%]">
                  <div className="flex items-center space-x-2">
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Crew Orchestrator resolving prompt...</span>
                  </div>
                  <div className="text-[9px] text-zinc-500 font-mono animate-pulse">
                    Routing variables to Analytics and Discovery Agent steps...
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Form Input */}
          <form onSubmit={handleChatSubmit} className="p-4 border-t border-border bg-[#09090b] flex space-x-2">
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder="Ask the Data Copilot..."
              className="flex-1 bg-zinc-900 border border-border rounded px-3 py-2 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-white"
              disabled={chatLoading}
            />
            <button
              type="submit"
              className="bg-white hover:bg-zinc-200 text-black px-4 py-2 rounded text-xs font-semibold transition-colors disabled:opacity-50"
              disabled={chatLoading}
            >
              SEND
            </button>
          </form>
        </div>

      </div>
    </div>
  );
}

// Helpers
function round(value: number, decimals: number) {
  return Number(Math.round(Number(value + 'e' + decimals)) + 'e-' + decimals);
}

function sum(arr: number[]) {
  return arr.reduce((a, b) => a + b, 0);
}
