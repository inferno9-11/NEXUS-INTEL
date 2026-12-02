import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Compass,
  ExternalLink,
  Filter,
  GitBranch,
  HelpCircle,
  Menu,
  Plus,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from './api';
import { AgentActivityFeed } from './components/AgentActivityFeed';
import { HowToUseModal } from './components/HowToUseModal';
import { NewAccountModal } from './components/NewAccountModal';
import { PathFinderModal } from './components/PathFinderModal';
import { PersonProfileDrawer } from './components/PersonProfileDrawer';
import { RelationshipGraph } from './components/RelationshipGraph';
import { SettingsModal } from './components/SettingsModal';
import type {
  AgentConfigStatus,
  AgentLog,
  CategoryMeta,
  EntityNode,
  Investigation,
  PersonProfileResponse,
  RelationshipEdge,
  ShortestPathResult,
} from './types';

export const App: React.FC = () => {
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [activeInvId, setActiveInvId] = useState<string>('');
  const [activeInv, setActiveInv] = useState<Investigation | null>(null);
  const [nodes, setNodes] = useState<EntityNode[]>([]);
  const [edges, setEdges] = useState<RelationshipEdge[]>([]);
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [categories, setCategories] = useState<Record<string, CategoryMeta>>({});
  const [config, setConfig] = useState<AgentConfigStatus | null>(null);

  // Loading & Error handling
  const [initialLoading, setInitialLoading] = useState(true);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Filters & search
  const [searchQuery, setSearchQuery] = useState('');
  const [enabledCategories, setEnabledCategories] = useState<Set<string>>(new Set());
  const [confirmedOnly, setConfirmedOnly] = useState(false);

  // Selection, Mobile Drawer & Modals
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedProfile, setSelectedProfile] = useState<PersonProfileResponse | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [selectedEdge, setSelectedEdge] = useState<RelationshipEdge | null>(null);
  const [highlightedPath, setHighlightedPath] = useState<ShortestPathResult | null>(null);
  const [expandingNodeId, setExpandingNodeId] = useState<string | null>(null);

  const [showNewModal, setShowNewModal] = useState(false);
  const [showPathModal, setShowPathModal] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [showGuideModal, setShowGuideModal] = useState(false);
  const [activityCollapsed, setActivityCollapsed] = useState(false);

  const loadInvestigationList = useCallback(
    async (selectId?: string) => {
      try {
        const res = await api.listInvestigations();
        setInvestigations(res.investigations);
        setCategories(res.categories);
        setEnabledCategories((prev) => (prev.size ? prev : new Set(Object.keys(res.categories))));
        setErrorBanner(null);
        if (selectId) {
          setActiveInvId(selectId);
        } else if (!activeInvId && res.investigations.length > 0) {
          setActiveInvId(res.investigations[0].id);
        }
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : 'Unable to load key accounts.');
      } finally {
        setInitialLoading(false);
      }
    },
    [activeInvId]
  );

  const loadActiveInvestigation = useCallback(async (invId: string) => {
    if (!invId) return;
    try {
      const data = await api.getInvestigation(invId);
      setActiveInv(data.investigation);
      setNodes(data.nodes);
      setEdges(data.edges);
      setLogs(data.logs);
      setCategories(data.categories);
      setEnabledCategories((prev) => (prev.size ? prev : new Set(Object.keys(data.categories))));
      setErrorBanner(null);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Failed to load investigation graph.');
    }
  }, []);

  useEffect(() => {
    loadInvestigationList();
    api.getConfig().then(setConfig).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!activeInvId) return;
    setSelectedNodeId(null);
    setSelectedProfile(null);
    setSelectedEdge(null);
    setHighlightedPath(null);
    loadActiveInvestigation(activeInvId);
  }, [activeInvId, loadActiveInvestigation]);

  // Live SSE streaming + automatic reconnect + polling fallback while active
  useEffect(() => {
    if (!activeInvId) return;
    let es: EventSource | null = null;
    let closed = false;

    const connectSSE = () => {
      if (closed) return;
      es = new EventSource(`/api/investigations/${activeInvId}/stream`);

      es.addEventListener('log', (ev) => {
        try {
          const entry: AgentLog = JSON.parse((ev as MessageEvent).data);
          setLogs((prev) => (prev.some((l) => l.id === entry.id) ? prev : [...prev, entry]));
        } catch {
          // ignore
        }
      });

      es.addEventListener('graph_update', () => {
        loadActiveInvestigation(activeInvId);
      });

      es.addEventListener('status', (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data);
          setActiveInv((prev) => (prev ? { ...prev, status: payload.status } : prev));
          if (payload.status === 'completed' || payload.status === 'paused' || payload.status === 'interrupted') {
            setExpandingNodeId(null);
            loadActiveInvestigation(activeInvId);
            loadInvestigationList(activeInvId);
          }
        } catch {
          // ignore
        }
      });

      es.onerror = () => {
        // EventSource automatically retries; refresh snapshot in case proxy dropped connection
        loadActiveInvestigation(activeInvId);
      };
    };

    connectSSE();

    return () => {
      closed = true;
      es?.close();
    };
  }, [activeInvId, loadActiveInvestigation, loadInvestigationList]);

  // Polling fallback whenever an investigation is actively running
  useEffect(() => {
    if (!activeInvId || !activeInv) return;
    const isRunning = activeInv.status === 'verifying' || activeInv.status === 'researching';
    if (!isRunning) return;

    const timer = window.setInterval(() => {
      loadActiveInvestigation(activeInvId);
    }, 3500);
    return () => window.clearInterval(timer);
  }, [activeInvId, activeInv, loadActiveInvestigation]);

  const handleSelectNode = useCallback(
    async (nodeId: string) => {
      if (!activeInvId) return;
      setSelectedNodeId(nodeId);
      setSelectedEdge(null);
      setMobileSidebarOpen(false);
      setProfileLoading(true);
      try {
        const prof = await api.getPersonProfile(activeInvId, nodeId);
        setSelectedProfile(prof);
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : 'Unable to load person profile.');
      } finally {
        setProfileLoading(false);
      }
    },
    [activeInvId]
  );

  const handleExpandNode = async (nodeId: string) => {
    if (!activeInvId) return;
    setExpandingNodeId(nodeId);
    try {
      await api.expandNode(activeInvId, nodeId);
    } catch (err) {
      setExpandingNodeId(null);
      setErrorBanner(err instanceof Error ? err.message : 'Unable to expand node.');
    }
  };

  const handleCreateInvestigation = async (payload: {
    company_name: string;
    company_website?: string;
    target_input_name: string;
    target_input_title: string;
    sales_offering?: string;
    depth_mode: string;
  }) => {
    const created = await api.createInvestigation(payload);
    await loadInvestigationList(created.id);
    setActiveInvId(created.id);
    setActivityCollapsed(false);
    setMobileSidebarOpen(false);
  };

  const handleDeleteInvestigation = async (id: string, ev: React.MouseEvent) => {
    ev.stopPropagation();
    try {
      await api.deleteInvestigation(id);
      const remaining = investigations.filter((i) => i.id !== id);
      setInvestigations(remaining);
      if (activeInvId === id) {
        setActiveInvId(remaining[0]?.id || '');
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Could not delete investigation.');
    }
  };

  const toggleCategory = (cat: string) => {
    setEnabledCategories((prev) => {
      const next = new Set(prev);
      if (next.has(cat)) next.delete(cat);
      else next.add(cat);
      return next;
    });
  };

  const filteredEdges = useMemo(
    () =>
      edges.filter(
        (e) =>
          (enabledCategories.size === 0 || enabledCategories.has(e.category)) &&
          (!confirmedOnly || e.is_confirmed)
      ),
    [edges, enabledCategories, confirmedOnly]
  );

  const filteredNodes = useMemo(() => {
    if (enabledCategories.size === Object.keys(categories).length && !confirmedOnly) {
      return nodes;
    }
    const connectedIds = new Set<string>();
    if (activeInv?.target_node_id) connectedIds.add(activeInv.target_node_id);
    for (const e of filteredEdges) {
      connectedIds.add(e.source_id);
      connectedIds.add(e.target_id);
    }
    return nodes.filter((n) => n.is_target || connectedIds.has(n.id));
  }, [nodes, filteredEdges, categories, enabledCategories.size, confirmedOnly, activeInv]);

  const peopleDirectory = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return nodes
      .filter((n) => n.node_type === 'person')
      .filter(
        (n) =>
          !q ||
          n.name.toLowerCase().includes(q) ||
          n.current_title.toLowerCase().includes(q) ||
          n.current_company.toLowerCase().includes(q)
      )
      .sort((a, b) => Number(b.is_target) - Number(a.is_target) || b.sales_relevance_score - a.sales_relevance_score);
  }, [nodes, searchQuery]);

  const nodeNameMap = useMemo(() => new Map(nodes.map((n) => [n.id, n.name])), [nodes]);

  return (
    <div className="app-shell">
      {mobileSidebarOpen && <div className="mobile-backdrop" onClick={() => setMobileSidebarOpen(false)} />}

      {/* Left Intelligence Sidebar */}
      <aside className={`sidebar ${mobileSidebarOpen ? 'mobile-open' : ''}`}>
        <div className="brand-header">
          <div className="brand-logo">
            <Sparkles size={18} />
          </div>
          <div style={{ flex: 1 }}>
            <h1>NEXUS INTEL</h1>
            <span>Autonomous AI Relationship Agent</span>
          </div>
          <button className="icon-btn mobile-only" onClick={() => setMobileSidebarOpen(false)}>
            <X size={18} />
          </button>
        </div>

        <button className="btn-primary full-width" onClick={() => setShowNewModal(true)}>
          <Plus size={16} /> Start Live Research
        </button>

        {/* Accounts List */}
        <div className="sidebar-section">
          <div className="sidebar-label">KEY ACCOUNTS ({investigations.length})</div>
          <div className="account-list">
            {investigations.map((inv) => (
              <div
                key={inv.id}
                className={`account-card ${inv.id === activeInvId ? 'active' : ''}`}
                onClick={() => {
                  setActiveInvId(inv.id);
                  setMobileSidebarOpen(false);
                }}
              >
                <div className="account-card-top">
                  <strong>{inv.company_name}</strong>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <span className={`origin-badge ${inv.is_demo ? 'demo' : 'live'}`}>
                      {inv.is_demo ? 'DEMO' : 'LIVE'}
                    </span>
                    {!inv.is_demo && (
                      <button
                        className="delete-btn"
                        title="Delete Account"
                        onClick={(e) => handleDeleteInvestigation(inv.id, e)}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                </div>
                <div className="account-target">
                  {inv.verified_target_name || inv.target_input_name} ·{' '}
                  <span>{inv.verified_target_title || inv.target_input_title}</span>
                </div>
                <div className="account-stats">
                  <span>{inv.stats?.node_count || 0} entities</span>
                  <span>{inv.stats?.edge_count || 0} links</span>
                  <span className={`mini-status status-${inv.status}`}>{inv.status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Category Filters */}
        <div className="sidebar-section">
          <div className="sidebar-label">
            <Filter size={12} /> RELATIONSHIP CATEGORIES
          </div>
          <div className="category-filters">
            {Object.entries(categories).map(([key, meta]) => {
              const count = edges.filter((e) => e.category === key).length;
              return (
                <label key={key} className="cat-checkbox">
                  <input
                    type="checkbox"
                    checked={enabledCategories.has(key)}
                    onChange={() => toggleCategory(key)}
                  />
                  <span className="cat-swatch" style={{ background: meta.color }} />
                  <span className="cat-name">
                    {meta.code}. {meta.label}
                  </span>
                  <span className="cat-count">{count}</span>
                </label>
              );
            })}
          </div>
          <label className="cat-checkbox confirmed-toggle">
            <input
              type="checkbox"
              checked={confirmedOnly}
              onChange={(e) => setConfirmedOnly(e.target.checked)}
            />
            <ShieldCheck size={13} className="accent-emerald" />
            <span className="cat-name">Confirmed Relationships Only</span>
          </label>
        </div>

        {/* People Directory */}
        <div className="sidebar-section flex-grow">
          <div className="sidebar-label">DISCOVERED PEOPLE ({peopleDirectory.length})</div>
          <div className="people-list">
            {peopleDirectory.map((p) => (
              <button
                key={p.id}
                className={`person-row ${selectedNodeId === p.id ? 'active' : ''}`}
                onClick={() => handleSelectNode(p.id)}
              >
                <div className="person-row-main">
                  <span className="person-row-name">
                    {p.name}
                    {p.is_target && <span className="target-tag">TARGET</span>}
                  </span>
                  <span className="person-row-title">
                    {p.current_title || 'Executive'}
                    {p.current_company ? ` · ${p.current_company}` : ''}
                  </span>
                </div>
                <span className="rel-score-badge">{Math.round(p.sales_relevance_score * 100)}</span>
              </button>
            ))}
          </div>
        </div>
      </aside>

      {/* Main Graph & Intelligence Area */}
      <main className="workspace">
        {/* Top Bar */}
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-btn bordered mobile-only"
              onClick={() => setMobileSidebarOpen(true)}
              title="Open Accounts & Filters"
            >
              <Menu size={17} />
            </button>
            <div className="target-banner">
              {activeInv ? (
                <>
                  <div className="target-badge-row">
                    <span className="company-pill">{activeInv.company_name}</span>
                    <span className={`origin-badge ${activeInv.is_demo ? 'demo' : 'live'}`}>
                      {activeInv.is_demo ? 'VERIFIED DEMO' : 'LIVE RESEARCH'}
                    </span>
                    <span className="verified-pill">
                      <CheckCircle2 size={13} />
                      {activeInv.verified_target_name || activeInv.target_input_name} —{' '}
                      {activeInv.verified_target_title || activeInv.target_input_title}
                    </span>
                  </div>
                  <div className="target-sub">
                    <span>
                      {activeInv.verification_summary ||
                        'NEXUS INTEL — Autonomous AI Relationship Intelligence Agent for Enterprise Sales.'}
                    </span>
                    {activeInv.sales_offering && (
                      <span className="offering-chip">Offering: {activeInv.sales_offering}</span>
                    )}
                  </div>
                </>
              ) : (
                <span>
                  {initialLoading
                    ? 'Connecting to NEXUS INTEL autonomous engine...'
                    : 'Select a Verified Demo or start Live Research on any target executive.'}
                </span>
              )}
            </div>
          </div>

          <div className="topbar-tools">
            <div className="search-box">
              <Search size={14} />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search person, title..."
              />
              {searchQuery && (
                <button className="icon-btn" onClick={() => setSearchQuery('')}>
                  <X size={13} />
                </button>
              )}
            </div>

            <button
              className="btn-secondary"
              disabled={nodes.length < 2}
              onClick={() => setShowPathModal(true)}
            >
              <GitBranch size={14} /> <span className="hide-xs">Shortest Path</span>
            </button>

            <button
              className="btn-secondary"
              onClick={() => setShowGuideModal(true)}
              title="How to Use & Recruiter Guide"
            >
              <HelpCircle size={14} /> <span className="hide-sm">Guide</span>
            </button>

            {highlightedPath?.found && (
              <button className="chip-btn warn" onClick={() => setHighlightedPath(null)}>
                Clear Path ({highlightedPath.hop_count}) <X size={12} />
              </button>
            )}

            <button
              className="icon-btn bordered"
              title="Agent & Provider Status"
              onClick={() => setShowSettingsModal(true)}
            >
              <Settings size={16} />
            </button>
          </div>
        </header>

        {/* Non-blocking Error Banner */}
        {errorBanner && (
          <div className="error-banner">
            <AlertCircle size={15} />
            <span>{errorBanner}</span>
            <button
              className="chip-btn"
              onClick={() => {
                setErrorBanner(null);
                loadInvestigationList(activeInvId);
                if (activeInvId) loadActiveInvestigation(activeInvId);
              }}
            >
              <RefreshCw size={12} /> Retry
            </button>
            <button className="icon-btn" onClick={() => setErrorBanner(null)}>
              <X size={14} />
            </button>
          </div>
        )}

        {/* Graph Canvas + Edge Inspector + Live Activity */}
        <div className="canvas-stage">
          <RelationshipGraph
            nodes={filteredNodes}
            edges={filteredEdges}
            categories={categories}
            selectedNodeId={selectedNodeId}
            selectedEdgeId={selectedEdge?.id || null}
            searchQuery={searchQuery}
            highlightedPath={highlightedPath}
            onSelectNode={(n) => handleSelectNode(n.id)}
            onSelectEdge={(e) => setSelectedEdge(e)}
            onExpandNode={handleExpandNode}
          />

          {/* Recruiter Quick Entry Bar when viewing Verified Demo */}
          {activeInv?.is_demo && !selectedEdge && (
            <div className="demo-cta-pill">
              <Compass size={13} className="accent-cyan" />
              <span>Exploring pre-researched demo.</span>
              <button className="link-chip" onClick={() => setShowNewModal(true)}>
                Run Live Research →
              </button>
            </div>
          )}

          {/* Edge Evidence Popover */}
          {selectedEdge && (
            <div className="edge-inspector">
              <div className="edge-inspector-head">
                <span
                  className="cat-pill"
                  style={{
                    borderColor: categories[selectedEdge.category]?.color || '#64748b',
                    color: categories[selectedEdge.category]?.color || '#cbd5e1',
                  }}
                >
                  {categories[selectedEdge.category]?.label || selectedEdge.category}
                </span>
                <button className="icon-btn" onClick={() => setSelectedEdge(null)}>
                  <X size={15} />
                </button>
              </div>
              <h4>
                {nodeNameMap.get(selectedEdge.source_id) || selectedEdge.source_id} ↔{' '}
                {nodeNameMap.get(selectedEdge.target_id) || selectedEdge.target_id}
              </h4>
              <p className="edge-desc">{selectedEdge.description}</p>
              {selectedEdge.evidence && (
                <blockquote className="edge-evidence">&quot;{selectedEdge.evidence}&quot;</blockquote>
              )}
              <div className="edge-meta-grid">
                <div>
                  <span>Time Period</span>
                  <strong>{selectedEdge.time_period || 'Current'}</strong>
                </div>
                <div>
                  <span>Confidence</span>
                  <strong className={selectedEdge.is_confirmed ? 'accent-emerald' : 'accent-gold'}>
                    {selectedEdge.confidence_level.replace('_', ' ')}
                  </strong>
                </div>
                <div>
                  <span>Last Verified</span>
                  <strong>{selectedEdge.last_verified_date}</strong>
                </div>
                <div>
                  <span>Tenure Overlap</span>
                  <strong>{selectedEdge.overlap_verified ? 'Verified' : 'N/A'}</strong>
                </div>
              </div>
              {selectedEdge.source_url && (
                <a
                  href={selectedEdge.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="source-btn"
                >
                  Open Source Evidence <ExternalLink size={13} />
                </a>
              )}
            </div>
          )}

          <AgentActivityFeed
            investigation={activeInv}
            logs={logs}
            collapsed={activityCollapsed}
            onToggleCollapse={() => setActivityCollapsed((v) => !v)}
            onPause={() => activeInvId && api.pauseInvestigation(activeInvId)}
            onResume={() => activeInvId && api.resumeInvestigation(activeInvId)}
          />
        </div>
      </main>

      {/* Person Profile Slide-over */}
      {(selectedProfile || profileLoading) && (
        <PersonProfileDrawer
          profile={selectedProfile}
          loading={profileLoading}
          categories={categories}
          isExpanding={Boolean(expandingNodeId && expandingNodeId === selectedNodeId)}
          onClose={() => {
            setSelectedNodeId(null);
            setSelectedProfile(null);
          }}
          onSelectNodeById={handleSelectNode}
          onExpandNode={handleExpandNode}
          onHighlightPath={() => {
            if (selectedProfile?.path_from_target?.found) {
              setHighlightedPath(selectedProfile.path_from_target);
            }
          }}
        />
      )}

      {/* Modals */}
      <NewAccountModal
        open={showNewModal}
        onClose={() => setShowNewModal(false)}
        onSubmit={handleCreateInvestigation}
      />

      <PathFinderModal
        open={showPathModal}
        nodes={nodes}
        defaultSourceId={activeInv?.target_node_id || nodes[0]?.id || ''}
        onClose={() => setShowPathModal(false)}
        onSelectNode={(nid) => {
          setShowPathModal(false);
          handleSelectNode(nid);
        }}
        onFindPath={async (src, tgt, confOnly) => {
          const res = await api.findShortestPath(activeInvId, src, tgt, confOnly);
          if (res.found) setHighlightedPath(res);
          return res;
        }}
      />

      <SettingsModal
        open={showSettingsModal}
        config={config}
        onClose={() => setShowSettingsModal(false)}
        onSave={async (payload) => {
          const updated = await api.updateConfig(payload);
          setConfig(updated);
        }}
      />

      <HowToUseModal
        open={showGuideModal}
        onClose={() => setShowGuideModal(false)}
        onStartLive={() => setShowNewModal(true)}
        onExploreDemo={() => {
          const demo = investigations.find((i) => i.is_demo);
          if (demo) setActiveInvId(demo.id);
        }}
      />
    </div>
  );
};
