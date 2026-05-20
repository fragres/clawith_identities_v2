/** Governance API — Layer 1/2/3: Federation, SPIFFE, REBAC */

import { fetchJson as request } from './api';

// ─── Types ───────────────────────────────────────────────────────────────────

export interface AgentIdentity {
  id: string;
  agent_id: string;
  spiffe_id: string;
  platform: string;
  status: 'pending' | 'active' | 'suspended' | 'revoked';
  registered_at: string;
  last_verified_at: string | null;
}

export interface IdentityFederation {
  id: string;
  external_platform: string;
  external_user_id: string;
  internal_user_id: string;
  internal_agent_id: string | null;
  mapped_at: string;
  mapped_by: string;
}

export interface REBACPolicy {
  id: string;
  name: string;
  description: string;
  priority: number;
  allowed_tools: string[];
  denied_tools: string[];
  is_global: boolean;
  created_at: string | null;
}

export interface AgentCapability {
  id: string;
  agent_id: string;
  tool_name: string;
  description: string;
  registered_at: string;
}

export interface GovernanceAuditLog {
  id: string;
  event_type: string;
  actor_type: string;
  actor_id: string | null;
  spiffe_id: string | null;
  target_type: string | null;
  target_id: string | null;
  decision: string;
  reason: string;
  details: string | null;
  trace_id: string | null;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogResponse {
  total: number;
  items: GovernanceAuditLog[];
}

// ─── API ──────────────────────────────────────────────────────────────────────

export const governanceApi = {
  // Layer 2: SPIFFE ─────────────────────────────────────────────────────────

  registerSpiffe: (agentId: string, platform: string) =>
    request<{ agent_identity_id: string; spiffe_id: string; client_secret: string; status: string; registered_at: string }>(
      '/spiffe/register',
      { method: 'POST', body: JSON.stringify({ agent_id: agentId, platform }) }
    ),

  approveSpiffe: (agentIdentityId: string) =>
    request<{ status: string; spiffe_id: string; auto_capabilities: { tool_name: string; display_name: string }[] }>(
      `/spiffe/approve/${agentIdentityId}`, { method: 'POST' }
    ),

  revokeSpiffe: (agentIdentityId: string) =>
    request<{ status: string }>(
      `/spiffe/revoke/${agentIdentityId}`, { method: 'POST' }
    ),

  listAgentIdentities: () =>
    request<AgentIdentity[]>('/spiffe/agents'),

  issueSvid: (agentIdentityId: string, svidType: string, clientSecret: string) =>
    request<{ svid_type: string; svid: string; spiffe_id: string; expires_in: number }>(
      '/spiffe/svid',
      { method: 'POST', body: JSON.stringify({ agent_identity_id: agentIdentityId, svid_type: svidType, client_secret: clientSecret }) }
    ),

  getTrustBundle: () =>
    request<{ trust_domain: string; bundle: string; message?: string }>('/spiffe/bundle'),

  // Layer 1: Federation ──────────────────────────────────────────────────────

  exchangeToken: (data: { platform: string; subject_token: string }) =>
    request<{ access_token: string; spiffe_id: string; expires_in: number }>(
      '/federation/token',
      { method: 'POST', body: JSON.stringify(data) }
    ),

  mapIdentity: (data: {
    external_platform: string;
    external_user_id: string;
    external_email?: string;
    internal_user_id: string;
    internal_agent_id?: string;
  }) =>
    request<{ status: string; message: string }>(
      '/federation/map',
      { method: 'POST', body: JSON.stringify(data) }
    ),

  listIdentities: () =>
    request<IdentityFederation[]>('/federation/identities'),

  deleteIdentity: (platform: string, externalUserId: string) =>
    request<{ status: string }>(
      `/federation/identities/${platform}/${externalUserId}`, { method: 'DELETE' }
    ),

  // Layer 3: Governance ─────────────────────────────────────────────────────

  listAuditLogs: (params?: {
    event_type?: string;
    actor_type?: string;
    decision?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.event_type) qs.set('event_type', params.event_type);
    if (params?.actor_type) qs.set('actor_type', params.actor_type);
    if (params?.decision) qs.set('decision', params.decision);
    if (params?.limit) qs.set('limit', String(params.limit));
    if (params?.offset) qs.set('offset', String(params.offset));
    const query = qs.toString();
    return request<AuditLogResponse>(
      `/governance/audit${query ? `?${query}` : ''}`
    );
  },

  getTrace: (traceId: string) =>
    request<{ trace_id: string; events: Omit<GovernanceAuditLog, 'id'>[] }>(
      `/governance/trace/${traceId}`
    ),

  listPolicies: () =>
    request<REBACPolicy[]>('/governance/policies'),

  createPolicy: (data: {
    name: string;
    description?: string;
    priority?: number;
    allowed_tools: string[];
    denied_tools: string[];
    is_global?: boolean;
  }) =>
    request<{ status: string; id: string }>(
      '/governance/policies',
      { method: 'POST', body: JSON.stringify(data) }
    ),

  registerCapability: (agentId: string, toolName: string, description: string) =>
    request<{ status: string; agent_id: string; tool_name: string }>(
      '/governance/capabilities',
      { method: 'POST', body: JSON.stringify({ agent_id: agentId, tool_name: toolName, description }) }
    ),

  listCapabilities: (agentId?: string) =>
    request<AgentCapability[]>(
      `/governance/capabilities${agentId ? `?agent_id=${agentId}` : ''}`
    ),
};
