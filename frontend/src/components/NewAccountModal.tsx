import React, { useState } from 'react';
import { Bot, X } from 'lucide-react';

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: {
    company_name: string;
    company_website?: string;
    target_input_name: string;
    target_input_title: string;
    sales_offering?: string;
    depth_mode: string;
  }) => Promise<void>;
}

export const NewAccountModal: React.FC<Props> = ({ open, onClose, onSubmit }) => {
  const [companyName, setCompanyName] = useState('');
  const [companyWebsite, setCompanyWebsite] = useState('');
  const [targetName, setTargetName] = useState('');
  const [targetTitle, setTargetTitle] = useState('');
  const [salesOffering, setSalesOffering] = useState('');
  const [depthMode, setDepthMode] = useState('level_2');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!open) return null;

  const fillPreset = (preset: 'tatamotors' | 'hul' | 'wipro') => {
    if (preset === 'tatamotors') {
      setCompanyName('Tata Motors Limited');
      setCompanyWebsite('https://www.tatamotors.com');
      setTargetName('Current CEO');
      setTargetTitle('Managing Director and CEO');
      setSalesOffering('Enterprise AI & Connected Vehicle Analytics');
      setDepthMode('level_2');
    } else if (preset === 'hul') {
      setCompanyName('Hindustan Unilever Limited');
      setCompanyWebsite('https://www.hul.co.in');
      setTargetName('Current CEO');
      setTargetTitle('CEO and Managing Director');
      setSalesOffering('Enterprise AI & Digital Supply Chain Analytics');
      setDepthMode('level_2');
    } else {
      setCompanyName('Wipro Limited');
      setCompanyWebsite('https://www.wipro.com');
      setTargetName('Srini Pallia');
      setTargetTitle('Chief Executive Officer and Managing Director');
      setSalesOffering('GenAI Engineering & Cloud Security Platform');
      setDepthMode('level_2');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyName.trim() || !targetName.trim() || !targetTitle.trim()) {
      setError('Company name, target person name (or "Current CEO"), and job title are required.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      await onSubmit({
        company_name: companyName.trim(),
        company_website: companyWebsite.trim(),
        target_input_name: targetName.trim(),
        target_input_title: targetTitle.trim(),
        sales_offering: salesOffering.trim(),
        depth_mode: depthMode,
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to launch investigation.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title">
            <Bot size={18} className="accent-cyan" />
            <h2>Set Key Account & Launch Autonomous Agent</h2>
          </div>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <div className="preset-row">
          <span className="muted-label">Quick fill live test:</span>
          <button type="button" className="chip-btn" onClick={() => fillPreset('hul')}>
            HUL (Current CEO)
          </button>
          <button type="button" className="chip-btn" onClick={() => fillPreset('tatamotors')}>
            Tata Motors (Current CEO)
          </button>
          <button type="button" className="chip-btn" onClick={() => fillPreset('wipro')}>
            Wipro (Srini Pallia)
          </button>
        </div>

        <form onSubmit={handleSubmit} className="modal-form">
          <div className="form-grid">
            <label>
              Company Name *
              <input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="e.g. Hindustan Unilever Limited"
              />
            </label>
            <label>
              Company Website (optional)
              <input
                value={companyWebsite}
                onChange={(e) => setCompanyWebsite(e.target.value)}
                placeholder="e.g. https://www.hul.co.in"
              />
            </label>
            <label>
              Target Person's Full Name *
              <input
                value={targetName}
                onChange={(e) => setTargetName(e.target.value)}
                placeholder='e.g. Priya Nair or "Current CEO"'
              />
            </label>
            <label>
              Current Job Title *
              <input
                value={targetTitle}
                onChange={(e) => setTargetTitle(e.target.value)}
                placeholder="e.g. CEO and Managing Director"
              />
            </label>
          </div>

          <label>
            Technology or Service to Sell (optional — tailors relevance & stakeholder discovery)
            <input
              value={salesOffering}
              onChange={(e) => setSalesOffering(e.target.value)}
              placeholder="e.g. Enterprise AI, Cloud Security, Digital Supply Chain Analytics"
            />
          </label>

          <label>
            Autonomous Research Depth
            <select value={depthMode} onChange={(e) => setDepthMode(e.target.value)}>
              <option value="level_1">Level 1 — Direct Verified Connections (Fast)</option>
              <option value="level_2">Level 2 — Connections of Connections (Recommended)</option>
              <option value="level_3">Level 3 — Extended Multi-Hop Relationship Network</option>
              <option value="deep">Deep Research — Expand Until Budget / Relevance Threshold</option>
            </select>
          </label>

          {error && <div className="form-error">{error}</div>}

          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={submitting}>
              {submitting ? 'Verifying & Launching...' : 'Verify Target & Start Research'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
