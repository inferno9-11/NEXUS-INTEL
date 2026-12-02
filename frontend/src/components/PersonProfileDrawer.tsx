import React from 'react';
import {
  AlertTriangle,
  Briefcase,
  Building2,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  GraduationCap,
  Mail,
  Network,
  Phone,
  ShieldCheck,
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react';
import type { CategoryMeta, EntityNode, PersonProfileResponse } from '../types';

interface Props {
  profile: PersonProfileResponse | null;
  loading: boolean;
  categories: Record<string, CategoryMeta>;
  isExpanding: boolean;
  onClose: () => void;
  onSelectNodeById: (nodeId: string) => void;
  onExpandNode: (nodeId: string) => void;
  onHighlightPath: () => void;
}

export const PersonProfileDrawer: React.FC<Props> = ({
  profile,
  loading,
  categories,
  isExpanding,
  onClose,
  onSelectNodeById,
  onExpandNode,
  onHighlightPath,
}) => {
  if (!profile && !loading) return null;

  const node: EntityNode | undefined = profile?.node;

  return (
    <aside className="profile-drawer">
      <div className="drawer-header">
        <div className="drawer-title-group">
          <span className={`node-type-pill type-${node?.node_type || 'person'}`}>
            {node?.is_target ? 'PRIMARY TARGET' : (node?.node_type || 'ENTITY').toUpperCase()}
          </span>
          {node?.verification_status === 'verified' || node?.verification_status === 'resolved_from_role' ? (
            <span className="verified-badge">
              <ShieldCheck size={13} /> Verified
            </span>
          ) : (
            <span className="warn-badge">
              <AlertTriangle size={13} /> Needs Review
            </span>
          )}
        </div>
        <button className="icon-btn" onClick={onClose} title="Close Profile">
          <X size={18} />
        </button>
      </div>

      {loading || !node ? (
        <div className="drawer-loading">Loading intelligence profile...</div>
      ) : (
        <div className="drawer-body">
          <h2 className="profile-name">{node.name}</h2>
          <p className="profile-role">
            {node.current_title || 'Executive / Organization'}
            {node.current_company ? ` · ${node.current_company}` : ''}
          </p>
          {node.location && <p className="profile-location">{node.location}</p>}

          {/* Action Bar */}
          <div className="drawer-actions">
            {node.node_type === 'person' && (
              <button
                className="btn-primary"
                disabled={isExpanding}
                onClick={() => onExpandNode(node.id)}
              >
                <Network size={15} />
                {isExpanding
                  ? 'Agent Researching...'
                  : node.expanded
                    ? 'Continue / Deepen Research'
                    : 'Expand Relationship Network'}
              </button>
            )}
            {profile?.path_from_target?.found && (
              <button className="btn-secondary" onClick={onHighlightPath}>
                <GitBranch size={15} />
                Highlight Path ({profile.path_from_target.hop_count} hop
                {profile.path_from_target.hop_count === 1 ? '' : 's'})
              </button>
            )}
          </div>

          {/* Conflict Alerts */}
          {node.conflicts.length > 0 && (
            <div className="alert-box">
              <AlertTriangle size={15} />
              <div>
                <strong>Conflicting Source Info Detected</strong>
                {node.conflicts.map((c, idx) => (
                  <p key={idx}>{c}</p>
                ))}
              </div>
            </div>
          )}

          {/* Sales Relevance */}
          <section className="profile-section highlight-card">
            <div className="section-head">
              <Sparkles size={15} className="accent-cyan" />
              <span>Enterprise Sales Relevance</span>
              <span className="score-pill">{Math.round((node.sales_relevance_score || 0) * 100)}%</span>
            </div>
            <p className="muted-text">{node.sales_relevance_reason || 'Strategic network stakeholder.'}</p>
          </section>

          {/* Summary */}
          {node.summary && (
            <section className="profile-section">
              <h3>Executive Intelligence Summary</h3>
              <p className="body-text">{node.summary}</p>
            </section>
          )}

          {/* Relationship Path from Target */}
          {profile?.path_from_target?.found && (
            <section className="profile-section">
              <div className="section-head">
                <GitBranch size={15} className="accent-gold" />
                <span>Path from Primary Target ({profile.path_from_target.hop_count} hops)</span>
              </div>
              <div className="path-chain">
                {profile.path_from_target.hops.map((hop, idx) => (
                  <div key={idx} className="path-hop">
                    <div className="hop-nodes">
                      <button className="link-chip" onClick={() => onSelectNodeById(hop.from.id)}>
                        {hop.from.name}
                      </button>
                      <span className="hop-arrow">→</span>
                      <button className="link-chip" onClick={() => onSelectNodeById(hop.to.id)}>
                        {hop.to.name}
                      </button>
                    </div>
                    <div className="hop-desc">
                      {hop.edge.description}
                      <span className={`conf-tag ${hop.edge.is_confirmed ? 'conf' : 'inf'}`}>
                        {hop.edge.is_confirmed ? 'Confirmed' : 'Inferred'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Business Responsibilities */}
          {node.responsibilities.length > 0 && (
            <section className="profile-section">
              <h3>Key Business Responsibilities</h3>
              <ul className="bullet-list">
                {node.responsibilities.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </section>
          )}

          {/* Career History */}
          {node.career_history.length > 0 && (
            <section className="profile-section">
              <div className="section-head">
                <Briefcase size={15} />
                <span>Career History (Current vs Historical)</span>
              </div>
              <div className="timeline-list">
                {node.career_history.map((c, i) => (
                  <div key={i} className="timeline-item">
                    <div className="timeline-title">
                      {c.title}
                      {c.is_current && <span className="current-pill">Current</span>}
                    </div>
                    <div className="timeline-sub">
                      {c.company}
                      {(c.start_year || c.end_year) && (
                        <span>
                          {' '}
                          · {c.start_year || '?'} – {c.is_current ? 'Present' : c.end_year || '?'}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Board Memberships */}
          {node.board_memberships.length > 0 && (
            <section className="profile-section">
              <div className="section-head">
                <Building2 size={15} />
                <span>Board Memberships & Governance</span>
              </div>
              <div className="timeline-list">
                {node.board_memberships.map((b, i) => (
                  <div key={i} className="timeline-item">
                    <div className="timeline-title">{b.organization}</div>
                    <div className="timeline-sub">
                      {b.role}
                      {b.time_period ? ` · ${b.time_period}` : ''}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Education */}
          {node.education.length > 0 && (
            <section className="profile-section">
              <div className="section-head">
                <GraduationCap size={15} />
                <span>Education & Qualifications</span>
              </div>
              <div className="timeline-list">
                {node.education.map((ed, i) => (
                  <div key={i} className="timeline-item">
                    <div className="timeline-title">{ed.institution}</div>
                    <div className="timeline-sub">
                      {[ed.degree, ed.field_of_study].filter(Boolean).join(' · ')}
                      {ed.year_verified && ed.graduation_year
                        ? ` · Class of ${ed.graduation_year} (Verified)`
                        : ' · Graduation year not publicly disclosed'}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Professional Contact Discovery */}
          <section className="profile-section">
            <div className="section-head">
              <Mail size={15} />
              <span>Professional Contact Discovery</span>
            </div>
            {node.contact_channels.length === 0 ? (
              <p className="muted-text">No verified public business contact channels indexed yet.</p>
            ) : (
              <div className="contact-list">
                {node.contact_channels.map((ch, i) => (
                  <div key={i} className={`contact-item ${ch.is_inferred ? 'inferred' : 'verified'}`}>
                    <div className="contact-top">
                      <span className="contact-label">
                        {ch.channel_type === 'office_phone' ? <Phone size={12} /> : <UserCheck size={12} />}
                        {ch.label}
                      </span>
                      <span className={`conf-tag ${ch.verified ? 'conf' : 'inf'}`}>
                        {ch.verified ? 'Verified Public' : 'Unverified Format'}
                      </span>
                    </div>
                    {ch.value.startsWith('http') ? (
                      <a href={ch.value} target="_blank" rel="noreferrer" className="contact-val link">
                        {ch.value} <ExternalLink size={12} />
                      </a>
                    ) : (
                      <code className="contact-val">{ch.value}</code>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Known Professional Relationships */}
          <section className="profile-section">
            <div className="section-head">
              <CheckCircle2 size={15} />
              <span>Known Relationships ({profile?.relationships.length || 0})</span>
            </div>
            <div className="rel-list">
              {profile?.relationships.map((rel) => {
                const cat = categories[rel.category];
                return (
                  <div key={rel.id} className="rel-card">
                    <div className="rel-top">
                      <button className="rel-target-btn" onClick={() => onSelectNodeById(rel.connected_node.id)}>
                        {rel.connected_node.name}
                      </button>
                      <span
                        className="cat-pill"
                        style={{ borderColor: cat?.color || '#64748b', color: cat?.color || '#cbd5e1' }}
                      >
                        {cat?.code}: {cat?.label.split(' ')[0]}
                      </span>
                    </div>
                    <p className="rel-desc">{rel.description}</p>
                    {rel.evidence && <p className="rel-evidence">"{rel.evidence}"</p>}
                    <div className="rel-meta">
                      <span>{rel.time_period || 'Current'}</span>
                      <span className={`conf-tag ${rel.is_confirmed ? 'conf' : 'inf'}`}>
                        {rel.confidence_level.replace('_', ' ')}
                      </span>
                      <span>Verified {rel.last_verified_date}</span>
                      {rel.source_url && (
                        <a href={rel.source_url} target="_blank" rel="noreferrer" className="src-link">
                          Source <ExternalLink size={11} />
                        </a>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}
    </aside>
  );
};
