import React, { useState } from 'react';
import { CheckCircle2, KeyRound, Lock, X } from 'lucide-react';
import type { AgentConfigStatus } from '../types';

interface Props {
  open: boolean;
  config: AgentConfigStatus | null;
  onClose: () => void;
  onSave: (payload: Record<string, string>) => Promise<void>;
}

export const SettingsModal: React.FC<Props> = ({ open, config, onClose, onSave }) => {
  const [geminiKey, setGeminiKey] = useState('');
  const [openaiKey, setOpenaiKey] = useState('');
  const [tavilyKey, setTavilyKey] = useState('');
  const [serperKey, setSerperKey] = useState('');
  const [llmModel, setLlmModel] = useState(config?.llm_model || 'gemini-2.5-flash');
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  if (!open) return null;

  const editable = Boolean(config?.allow_runtime_key_edit);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editable) return;
    setSaving(true);
    setErr('');
    try {
      const payload: Record<string, string> = { llm_model: llmModel };
      if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
      if (openaiKey.trim()) payload.openai_api_key = openaiKey.trim();
      if (tavilyKey.trim()) payload.tavily_api_key = tavilyKey.trim();
      if (serperKey.trim()) payload.serper_api_key = serperKey.trim();
      await onSave(payload);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to update configuration.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title">
            <KeyRound size={18} className="accent-cyan" />
            <h2>Agent Reasoning &amp; Search Configuration</h2>
          </div>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <p className="muted-text" style={{ marginBottom: 14 }}>
          Active reasoning mode: <strong>{config?.mode || 'live_web + deterministic_nlp'}</strong> · Storage:{' '}
          <strong>{(config?.storage_backend || 'sqlite').toUpperCase()}</strong>. The agent works autonomously out of
          the box using live DuckDuckGo, Google News RSS, Wikipedia API &amp; corporate website crawling.
        </p>

        <div className="provider-status-grid">
          <div className="provider-chip">
            <CheckCircle2 size={13} className={config?.has_gemini_key ? 'accent-emerald' : 'muted-icon'} />
            <span>Gemini LLM: {config?.has_gemini_key ? 'Configured (Server)' : 'Deterministic Fallback'}</span>
          </div>
          <div className="provider-chip">
            <CheckCircle2 size={13} className={config?.has_openai_key ? 'accent-emerald' : 'muted-icon'} />
            <span>OpenAI LLM: {config?.has_openai_key ? 'Configured (Server)' : 'Not Set'}</span>
          </div>
          <div className="provider-chip">
            <CheckCircle2 size={13} className={config?.has_tavily_key ? 'accent-emerald' : 'muted-icon'} />
            <span>Tavily Search: {config?.has_tavily_key ? 'Configured (Server)' : 'Free Public Providers'}</span>
          </div>
          <div className="provider-chip">
            <CheckCircle2 size={13} className={config?.has_serper_key ? 'accent-emerald' : 'muted-icon'} />
            <span>Serper Search: {config?.has_serper_key ? 'Configured (Server)' : 'Free Public Providers'}</span>
          </div>
        </div>

        {!editable ? (
          <div className="alert-box" style={{ marginTop: 14 }}>
            <Lock size={15} />
            <div>
              <strong>Server-Managed Credentials</strong>
              <p>
                API keys are securely managed via server-side environment variables and cannot be viewed or modified from
                public browsers. No personal API keys are required to run live research.
              </p>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSave} className="modal-form" style={{ marginTop: 14 }}>
            <label>
              Gemini API Key {config?.has_gemini_key ? '(Configured)' : '(Optional)'}
              <input
                type="password"
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                placeholder="AIza..."
              />
            </label>
            <label>
              OpenAI API Key {config?.has_openai_key ? '(Configured)' : '(Optional)'}
              <input
                type="password"
                value={openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value)}
                placeholder="sk-..."
              />
            </label>
            <label>
              Tavily Search Key {config?.has_tavily_key ? '(Configured)' : '(Optional)'}
              <input
                type="password"
                value={tavilyKey}
                onChange={(e) => setTavilyKey(e.target.value)}
                placeholder="tvly-..."
              />
            </label>
            <label>
              Serper Google Key {config?.has_serper_key ? '(Configured)' : '(Optional)'}
              <input
                type="password"
                value={serperKey}
                onChange={(e) => setSerperKey(e.target.value)}
                placeholder="serper key..."
              />
            </label>
            <label>
              Gemini Model Name
              <input value={llmModel} onChange={(e) => setLlmModel(e.target.value)} />
            </label>
            {err && <div className="form-error">{err}</div>}
            <div className="modal-footer">
              <button type="button" className="btn-secondary" onClick={onClose}>
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={saving}>
                {saving ? 'Saving...' : 'Save Configuration'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
