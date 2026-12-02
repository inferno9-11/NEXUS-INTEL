import React from 'react';
import { Activity, ChevronDown, ChevronUp, Pause, Play } from 'lucide-react';
import type { AgentLog, Investigation } from '../types';

interface Props {
  investigation: Investigation | null;
  logs: AgentLog[];
  collapsed: boolean;
  onToggleCollapse: () => void;
  onPause: () => void;
  onResume: () => void;
}

export const AgentActivityFeed: React.FC<Props> = ({
  investigation,
  logs,
  collapsed,
  onToggleCollapse,
  onPause,
  onResume,
}) => {
  if (!investigation) return null;
  const isRunning = investigation.status === 'verifying' || investigation.status === 'researching';
  const isPaused = investigation.status === 'paused' || investigation.status === 'interrupted';
  const statusLabels: Record<string, string> = {
    queued: 'Queued',
    verifying: 'Verifying Target Identity',
    researching: 'Searching & Expanding Network',
    paused: 'Paused (State Saved)',
    interrupted: 'Interrupted (Partial Results Saved)',
    completed: 'Research Completed',
  };

  return (
    <div className={`activity-panel ${collapsed ? 'collapsed' : ''}`}>
      <div className="activity-header" onClick={onToggleCollapse}>
        <div className="activity-title">
          <Activity size={14} className={isRunning ? 'spin-pulse accent-emerald' : 'accent-cyan'} />
          <span>Autonomous Agent Trace</span>
          <span className={`status-pill status-${investigation.status}`}>
            {statusLabels[investigation.status] || investigation.status}
          </span>
          <span className="log-count">{logs.length} events</span>
        </div>

        <div className="activity-actions" onClick={(e) => e.stopPropagation()}>
          {isRunning && (
            <button className="chip-btn" onClick={onPause}>
              <Pause size={12} /> Pause
            </button>
          )}
          {isPaused && (
            <button className="chip-btn primary" onClick={onResume}>
              <Play size={12} /> Resume
            </button>
          )}
          <button className="icon-btn" onClick={onToggleCollapse}>
            {collapsed ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          </button>
        </div>
      </div>

      {!collapsed && (
        <div className="activity-log-list">
          {logs.slice(-40).map((log) => (
            <div key={log.id} className="log-row">
              <span className="log-time">{log.timestamp.slice(11, 19)}</span>
              <span className={`log-stage stage-${log.stage}`}>{log.stage}</span>
              <span className="log-msg">{log.message}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
