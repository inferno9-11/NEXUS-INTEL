import React from 'react';
import { BookOpen, Compass, Play, X } from 'lucide-react';

interface Props {
  open: boolean;
  onClose: () => void;
  onStartLive: () => void;
  onExploreDemo: () => void;
}

export const HowToUseModal: React.FC<Props> = ({ open, onClose, onStartLive, onExploreDemo }) => {
  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title">
            <BookOpen size={18} className="accent-cyan" />
            <h2>NEXUS INTEL — Recruiter &amp; Evaluation Guide</h2>
          </div>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <p className="muted-text" style={{ marginBottom: 12 }}>
          <strong>NEXUS INTEL</strong> is an Autonomous AI Relationship Intelligence Agent for Enterprise Sales and
          Strategic Account Development. No login, local setup, or personal API keys are required.
        </p>

        <ol className="guide-steps">
          <li>
            <strong>Select a company &amp; target executive:</strong> Enter any company name, optional website, target
            executive (or <code>&quot;Current CEO&quot;</code>), job title, and optional offering.
          </li>
          <li>
            <strong>Choose research depth:</strong> Level 1 (direct), Level 2 (connections of connections), Level 3
            (extended network), or Deep Research.
          </li>
          <li>
            <strong>Start autonomous research:</strong> The agent verifies the target executive, searches public web,
            news, Wikipedia &amp; corporate pages, resolves entities, and scores evidence confidence.
          </li>
          <li>
            <strong>Explore the interactive graph:</strong> Pan, zoom, drag nodes, filter by categories A–F, or toggle{' '}
            <em>Confirmed Relationships Only</em>.
          </li>
          <li>
            <strong>Inspect relationship evidence:</strong> Click any connecting line to view the evidence quote, time
            period, confidence tier, and source URL.
          </li>
          <li>
            <strong>Expand any person&apos;s network:</strong> Click any person node to open their intelligence profile,
            contact discovery channels, and trigger recursive expansion.
          </li>
          <li>
            <strong>Discover shortest professional paths:</strong> Use <em>Shortest Path</em> in the top bar to trace
            warm introduction routes between any two entities.
          </li>
        </ol>

        <div className="modal-footer" style={{ marginTop: 14 }}>
          <button
            className="btn-secondary"
            onClick={() => {
              onExploreDemo();
              onClose();
            }}
          >
            <Compass size={14} /> Explore Verified Demo
          </button>
          <button
            className="btn-primary"
            onClick={() => {
              onClose();
              onStartLive();
            }}
          >
            <Play size={14} /> Start Live Research
          </button>
        </div>
      </div>
    </div>
  );
};
