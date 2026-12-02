import React, { useState } from 'react';
import { GitBranch, ShieldCheck, X } from 'lucide-react';
import type { EntityNode, ShortestPathResult } from '../types';

interface Props {
  open: boolean;
  nodes: EntityNode[];
  defaultSourceId: string;
  onClose: () => void;
  onFindPath: (sourceId: string, targetId: string, confirmedOnly: boolean) => Promise<ShortestPathResult>;
  onSelectNode: (nodeId: string) => void;
}

export const PathFinderModal: React.FC<Props> = ({
  open,
  nodes,
  defaultSourceId,
  onClose,
  onFindPath,
  onSelectNode,
}) => {
  const [sourceId, setSourceId] = useState(defaultSourceId || nodes[0]?.id || '');
  const [targetId, setTargetId] = useState(nodes[1]?.id || '');
  const [confirmedOnly, setConfirmedOnly] = useState(false);
  const [result, setResult] = useState<ShortestPathResult | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const handleSearch = async () => {
    if (!sourceId || !targetId) return;
    setLoading(true);
    try {
      const res = await onFindPath(sourceId, targetId, confirmedOnly);
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title">
            <GitBranch size={18} className="accent-gold" />
            <h2>Shortest Professional Path Finder</h2>
          </div>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <div className="modal-form">
          <div className="form-grid">
            <label>
              From Person / Entity
              <select value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                {nodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name} ({n.current_title || n.node_type})
                  </option>
                ))}
              </select>
            </label>
            <label>
              To Person / Entity
              <select value={targetId} onChange={(e) => setTargetId(e.target.value)}>
                {nodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name} ({n.current_title || n.node_type})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={confirmedOnly}
              onChange={(e) => setConfirmedOnly(e.target.checked)}
            />
            <ShieldCheck size={14} /> Only traverse confirmed / high-confidence relationships
          </label>

          <button className="btn-primary" onClick={handleSearch} disabled={loading}>
            {loading ? 'Tracing Shortest Path...' : 'Trace & Highlight Path on Map'}
          </button>

          {result && (
            <div className="path-result-box">
              {!result.found ? (
                <p className="muted-text">{result.reason || 'No path found.'}</p>
              ) : (
                <>
                  <div className="path-summary">
                    Found path in <strong>{result.hop_count}</strong> hop
                    {result.hop_count === 1 ? '' : 's'} (highlighted in gold on the graph):
                  </div>
                  <div className="path-chain">
                    {result.hops.map((hop, idx) => (
                      <div key={idx} className="path-hop">
                        <div className="hop-nodes">
                          <button className="link-chip" onClick={() => onSelectNode(hop.from.id)}>
                            {hop.from.name}
                          </button>
                          <span className="hop-arrow">→</span>
                          <button className="link-chip" onClick={() => onSelectNode(hop.to.id)}>
                            {hop.to.name}
                          </button>
                        </div>
                        <div className="hop-desc">
                          {hop.edge.description} · <em>{hop.edge.confidence_level}</em>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
