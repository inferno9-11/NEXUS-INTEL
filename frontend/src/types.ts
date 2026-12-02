export type NodeType = 'person' | 'company' | 'board' | 'institution' | 'investor';

export type RelationshipCategory =
  | 'current_company'
  | 'board'
  | 'investor_parent'
  | 'career_former'
  | 'education_institutional'
  | 'public_social';

export type ConfidenceLevel = 'confirmed' | 'high' | 'medium' | 'possible_inferred';

export interface CareerEntry {
  company: string;
  title: string;
  start_year?: number | null;
  end_year?: number | null;
  is_current?: boolean;
  verified?: boolean;
  source_url?: string;
}

export interface EducationEntry {
  institution: string;
  degree?: string;
  field_of_study?: string;
  graduation_year?: number | null;
  year_verified?: boolean;
  source_url?: string;
}

export interface BoardMembership {
  organization: string;
  role: string;
  time_period?: string;
  source_url?: string;
}

export interface ContactChannel {
  channel_type: string;
  value: string;
  label: string;
  verified: boolean;
  is_inferred: boolean;
  source_url?: string;
}

export interface EntityNode {
  id: string;
  investigation_id: string;
  name: string;
  node_type: NodeType;
  current_title: string;
  current_company: string;
  location: string;
  summary: string;
  responsibilities: string[];
  career_history: CareerEntry[];
  education: EducationEntry[];
  board_memberships: BoardMembership[];
  contact_channels: ContactChannel[];
  aliases: string[];
  sales_relevance_score: number;
  sales_relevance_reason: string;
  depth: number;
  is_target: boolean;
  expanded: boolean;
  verification_status: string;
  conflicts: string[];
  source_urls: string[];
  last_verified_date: string;
}

export interface RelationshipEdge {
  id: string;
  investigation_id: string;
  source_id: string;
  target_id: string;
  category: RelationshipCategory;
  description: string;
  time_period: string;
  evidence: string;
  source_url: string;
  source_type: string;
  confidence_level: ConfidenceLevel;
  is_confirmed: boolean;
  overlap_verified: boolean;
  last_verified_date: string;
  weight: number;
}

export interface Investigation {
  id: string;
  company_name: string;
  company_website: string;
  target_input_name: string;
  target_input_title: string;
  verified_target_name: string;
  verified_target_title: string;
  verification_status: string;
  verification_summary: string;
  sales_offering: string;
  depth_mode: 'level_1' | 'level_2' | 'level_3' | 'deep';
  status: 'queued' | 'verifying' | 'researching' | 'paused' | 'interrupted' | 'completed';
  target_node_id: string;
  is_demo?: boolean;
  session_id?: string;
  created_at: string;
  updated_at: string;
  stats: {
    node_count: number;
    person_count: number;
    edge_count: number;
    confirmed_edge_count: number;
  };
}

export interface AgentLog {
  id: number;
  investigation_id: string;
  timestamp: string;
  stage: string;
  message: string;
  detail: Record<string, unknown>;
}

export interface CategoryMeta {
  code: string;
  label: string;
  color: string;
}

export interface ShortestPathResult {
  found: boolean;
  reason?: string;
  hop_count?: number;
  node_ids: string[];
  edge_ids: string[];
  nodes: EntityNode[];
  hops: Array<{
    from: EntityNode;
    to: EntityNode;
    edge: RelationshipEdge;
  }>;
}

export interface PersonProfileResponse {
  node: EntityNode;
  relationships: Array<RelationshipEdge & { connected_node: EntityNode }>;
  path_from_target: ShortestPathResult | null;
  target_node_id: string;
}

export interface AgentConfigStatus {
  has_gemini_key: boolean;
  has_openai_key: boolean;
  has_tavily_key: boolean;
  has_serper_key: boolean;
  llm_model: string;
  mode: string;
  allow_runtime_key_edit?: boolean;
  storage_backend?: string;
}
