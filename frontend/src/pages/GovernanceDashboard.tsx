/** Governance Dashboard — Three-Layer Architecture Overview.
 *
 * 补全完整治理闭环：
 *   ① Agent 身份注册 / 审核 / 吊销
 *   ② Agent 工具能力注册（REBAC 1/5）
 *   ③ 策略创建 / 编辑（REBAC 3/5）
 *   ④ 身份联邦映射
 *   ⑤ 审计日志 + trace 追溯
 */

import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { governanceApi } from '../services/governanceApi';
import { agentApi } from '../services/api';
import { useToast } from '../components/Toast/ToastProvider';
import { useDialog } from '../components/Dialog/DialogProvider';

// ─── Shared Types ────────────────────────────────────────────────────────────

type AgentStatus = 'pending' | 'active' | 'suspended' | 'revoked';

const STATUS_META: Record<string, { bg: string; text: string; label: string }> = {
  active:    { bg: 'rgba(34,197,94,0.12)',   text: '#22c55e', label: '已激活' },
  pending:   { bg: 'rgba(245,158,11,0.12)', text: '#f59e0b', label: '待审核' },
  suspended: { bg: 'rgba(168,85,247,0.12)', text: '#a855f7', label: '已暂停' },
  revoked:   { bg: 'rgba(239,68,68,0.12)',  text: '#ef4444', label: '已吊销' },
};

const COMMON_TOOLS = [
  'read_database', 'write_database', 'delete_database',
  'query_metrics', 'generate_report',
  'access_file_system', 'execute_code', 'send_message',
];

// ─── Shared UI Primitives ────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
  const m = STATUS_META[status] || { label: status };
  return (
    <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
      {m.label}
    </span>
  );
}

function SectionHeader({ title, subtitle, action }: {
  title: string; subtitle?: string; action?: React.ReactNode;
}) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
      <div>
        <div style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>{subtitle}</div>
      </div>
      {action && <div style={{ flexShrink: 0 }}>{action}</div>}
    </div>
  );
}

function EmptyState({ message }: { message: string }) {
  return (
    <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-tertiary)', fontSize: '13px' }}>
      {message}
    </div>
  );
}

function Modal({ open, onClose, title, children }: {
  open: boolean; onClose: () => void; title: string; children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 9000, background: 'rgba(0,0,0,0.6)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
      onClick={onClose}>
      <div style={{
        background: 'var(--bg-primary)', borderRadius: '10px', border: '1px solid var(--border-subtle)',
        width: '560px', maxWidth: 'calc(100vw - 40px)', maxHeight: '85vh', overflow: 'auto',
        boxShadow: '0 20px 60px rgba(0,0,0,0.4)',
      }} onClick={e => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '16px 20px', borderBottom: '1px solid var(--border-subtle)' }}>
          <span style={{ fontWeight: 600, fontSize: '14px' }}>{title}</span>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-tertiary)', cursor: 'pointer', fontSize: '18px', lineHeight: 1 }}>×</button>
        </div>
        <div style={{ padding: '20px' }}>{children}</div>
      </div>
    </div>
  );
}

function TagChip({ label, color }: { label: string; color: string }) {
  return (
    <span style={{
      marginRight: '6px', marginBottom: '4px', padding: '1px 6px', borderRadius: '4px',
      fontSize: '11px', background: color + '20', color,
    }}>{label}</span>
  );
}

function Input({ label, value, onChange, placeholder, style }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string; style?: React.CSSProperties;
}) {
  return (
    <div style={{ marginBottom: '12px' }}>
      <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--text-secondary)', marginBottom: '4px' }}>{label}</label>
      <input className="form-input" value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder} style={{ width: '100%', boxSizing: 'border-box', ...style }} />
    </div>
  );
}

function Select({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[];
}) {
  return (
    <div style={{ marginBottom: '12px' }}>
      <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--text-secondary)', marginBottom: '4px' }}>{label}</label>
      <select className="form-input" value={value} onChange={e => onChange(e.target.value)} style={{ width: '100%', boxSizing: 'border-box' }}>
        {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  );
}

function CheckboxGroup({ label, options, selected, onChange }: {
  label: string;
  options: string[];
  selected: string[];
  onChange: (v: string[]) => void;
}) {
  const toggle = (tool: string) => {
    if (selected.includes(tool)) onChange(selected.filter(t => t !== tool));
    else onChange([...selected, tool]);
  };
  return (
    <div style={{ marginBottom: '12px' }}>
      <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--text-secondary)', marginBottom: '6px' }}>{label}</label>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
        {options.map(tool => {
          const active = selected.includes(tool);
          return (
            <button key={tool} type="button" onClick={() => toggle(tool)} style={{
              padding: '3px 10px', borderRadius: '6px', border: '1px solid',
              borderColor: active ? 'var(--accent-primary)' : 'var(--border-default)',
              background: active ? 'var(--accent-subtle)' : 'transparent',
              color: active ? 'var(--text-primary)' : 'var(--text-tertiary)',
              cursor: 'pointer', fontSize: '12px', transition: 'all 0.12s',
            }}>
              {tool}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ─── Tab: Agent Identity ─────────────────────────────────────────────────────

type AgentIdentityTabProps = {
  onAfterApprove?: (agentId: string, autoCapabilities: { tool_name: string; display_name: string }[]) => void;
};

function AgentIdentityTab({ onAfterApprove }: AgentIdentityTabProps) {
  const { t } = useTranslation();
  const toast = useToast();
  const dialog = useDialog();
  const qc = useQueryClient();

  const { data: identities = [], isLoading, refetch } = useQuery({
    queryKey: ['governance', 'agent-identities'],
    queryFn: () => governanceApi.listAgentIdentities(),
  });

  const { data: agents = [] } = useQuery({
    queryKey: ['governance', 'agents-for-mapping'],
    queryFn: () => agentApi.list(),
    staleTime: 30_000,
  });

  // Register SPIFFE modal
  const [regOpen, setRegOpen] = useState(false);
  const [regAgentId, setRegAgentId] = useState('');
  const [regPlatform, setRegPlatform] = useState('native');
  const [regLoading, setRegLoading] = useState(false);

  const openRegister = (ident?: any) => {
    if (ident) {
      toast.info(`Agent ${ident.agent_id} 已注册 SPIFFE`);
      return;
    }
    setRegAgentId('');
    setRegPlatform('native');
    setRegOpen(true);
  };

  const handleRegister = async () => {
    if (!regAgentId.trim()) { toast.error('请选择或输入 Agent ID'); return; }
    setRegLoading(true);
    try {
      const result = await governanceApi.registerSpiffe(regAgentId.trim(), regPlatform);
      toast.success(`SPIFFE 注册成功，client_secret 一次性展示：sk_xxx`);
      setRegOpen(false);
      refetch();
      dialog.alert(`SPIFFE ID: ${result.spiffe_id}\n\n客户端密钥（仅展示一次）:\n${result.client_secret}\n\n状态: ${result.status}，等待管理员审核。`, { title: 'Agent 注册成功' });
    } catch (e: any) {
      toast.error(e.message || '注册失败');
    }
    setRegLoading(false);
  };

  const handleApprove = async (ident: any) => {
    const ok = await dialog.confirm(`审核通过 Agent ${ident.agent_id} 的 SPIFFE 身份？`, { title: '确认激活', confirmLabel: '激活' });
    if (!ok) return;
    try {
      const result = await governanceApi.approveSpiffe(ident.id);
      const caps = result.auto_capabilities || [];
      if (caps.length > 0) {
        toast.success(`Agent 身份已激活，已自动注册 ${caps.length} 个工具能力`);
        dialog.alert(
          `已自动注册以下工具能力（可在"工具能力"Tab 调整）：\n\n${caps.map((c: any) => `• ${c.display_name || c.tool_name}`).join('\n')}\n\n如需调整，请切换到"工具能力"Tab 进行修改。`,
          { title: '审核通过 + 工具能力自动注册' }
        );
      } else {
        toast.success('Agent 身份已激活');
        dialog.alert(
          `Agent 身份已激活，但该 Agent 未绑定任何工具（AgentTool 表为空）。\n\n请切换到"工具能力"Tab 为其手动注册工具能力，否则 REBAC Factor 1 将拒绝所有工具调用。`,
          { title: '审核通过 — 请补充工具能力' }
        );
      }
      refetch();
      onAfterApprove?.(ident.agent_id, caps);
    } catch (e: any) {
      toast.error(e.message || '操作失败');
    }
  };

  const handleRevoke = async (ident: any) => {
    const ok = await dialog.confirm(`吊销 Agent ${ident.agent_id} 的 SPIFFE 身份？此操作不可逆。`, { title: '确认吊销', danger: true, confirmLabel: '确认吊销' });
    if (!ok) return;
    try {
      await governanceApi.revokeSpiffe(ident.id);
      toast.success('Agent 身份已吊销');
      refetch();
    } catch (e: any) {
      toast.error(e.message || '操作失败');
    }
  };

  const unregisteredAgents = (agents as any[]).filter(
    (a: any) => !identities.find((i: any) => i.agent_id === a.id)
  );

  return (
    <div>
      <SectionHeader
        title="Agent SPIFFE 身份管理"
        subtitle="为 Agent 注册 SPIFFE ID，审核通过后可申请 SVID 令牌"
        action={
          <button className="btn btn-primary" onClick={() => openRegister()} style={{ padding: '5px 14px', fontSize: '12px' }}>
            注册新身份
          </button>
        }
      />

      {isLoading ? (
        <div style={{ color: 'var(--text-tertiary)', padding: '20px', textAlign: 'center', fontSize: '13px' }}>加载中...</div>
      ) : identities.length === 0 ? (
        <EmptyState message="暂无注册的 Agent SPIFFE 身份" />
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', minWidth: '700px' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                {['Agent ID', 'SPIFFE ID', '平台', '状态', '注册时间', '操作'].map(h => (
                  <th key={h} style={{ textAlign: 'left', padding: '8px 12px', color: 'var(--text-tertiary)', fontWeight: 500, fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {identities.map(ident => (
                <tr key={ident.id} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                  <td style={{ padding: '10px 12px', fontFamily: 'var(--font-mono)', fontSize: '12px' }}>{ident.agent_id}</td>
                  <td style={{ padding: '10px 12px', fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--accent-primary)' }}>{ident.spiffe_id}</td>
                  <td style={{ padding: '10px 12px', fontSize: '12px', color: 'var(--text-secondary)' }}>{ident.platform}</td>
                  <td style={{ padding: '10px 12px' }}><StatusBadge status={ident.status} /></td>
                  <td style={{ padding: '10px 12px', fontSize: '12px', color: 'var(--text-tertiary)' }}>
                    {ident.registered_at ? new Date(ident.registered_at).toLocaleString('zh-CN') : '-'}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    {ident.status === 'pending' && (
                      <button className="btn btn-primary" style={{ height: '26px', fontSize: '11px', padding: '0 10px' }} onClick={() => handleApprove(ident)}>
                        审核通过
                      </button>
                    )}
                    {ident.status === 'active' && (
                      <button className="btn btn-danger" style={{ height: '26px', fontSize: '11px', padding: '0 10px' }} onClick={() => handleRevoke(ident)}>
                        吊销
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Register SPIFFE Modal */}
      <Modal open={regOpen} onClose={() => setRegOpen(false)} title="注册 Agent SPIFFE 身份">
        <p style={{ fontSize: '12px', color: 'var(--text-tertiary)', marginBottom: '16px' }}>
          选择已有 Agent 并为其分配 SPIFFE ID。注册后需要管理员审核激活，Agent 才能申请 SVID 令牌。
        </p>
        <Select
          label="选择 Agent"
          value={regAgentId}
          onChange={setRegAgentId}
          options={[
            { value: '', label: '-- 选择 Agent --' },
            ...unregisteredAgents.map((a: any) => ({ value: a.id, label: `${a.name} (${a.id})` })),
          ]}
        />
        <Select
          label="平台来源"
          value={regPlatform}
          onChange={setRegPlatform}
          options={[
            { value: 'native', label: 'Native（ASSA Pro 内置）' },
            { value: 'openclaw', label: 'OpenClaw（远程平台）' },
            { value: 'workbuddy', label: 'WorkBuddy（远程平台）' },
          ]}
        />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '16px' }}>
          <button className="btn btn-ghost" onClick={() => setRegOpen(false)} style={{ fontSize: '12px' }}>取消</button>
          <button className="btn btn-primary" onClick={handleRegister} disabled={regLoading} style={{ fontSize: '12px' }}>
            {regLoading ? '注册中...' : '注册'}
          </button>
        </div>
      </Modal>
    </div>
  );
}

// ─── Tab: Agent Capabilities ─────────────────────────────────────────────────

function AgentCapabilitiesTab() {
  const toast = useToast();
  const qc = useQueryClient();

  const { data: identities = [] } = useQuery({
    queryKey: ['governance', 'agent-identities'],
    queryFn: () => governanceApi.listAgentIdentities(),
  });

  const { data: capabilities = [], isLoading, refetch } = useQuery({
    queryKey: ['governance', 'capabilities'],
    queryFn: () => governanceApi.listCapabilities(),
  });

  const { data: agents = [] } = useQuery({
    queryKey: ['governance', 'agents-all'],
    queryFn: async () => {
      const token = localStorage.getItem('token');
      const res = await fetch('/api/agents/', { headers: token ? { Authorization: `Bearer ${token}` } : {} });
      return res.ok ? res.json() : [];
    },
  });

  const [formOpen, setFormOpen] = useState(false);
  const [formAgentId, setFormAgentId] = useState('');
  const [formTool, setFormTool] = useState('');
  { /* tool 输入状态在 formTool 中 */ }
  const [formDesc, setFormDesc] = useState('');
  const [saving, setSaving] = useState(false);

  const openForm = () => { setFormAgentId(''); setFormTool(''); setFormDesc(''); setFormOpen(true); };

  const handleSave = async () => {
    if (!formAgentId) { toast.error('请选择 Agent'); return; }
    if (!formTool.trim()) { toast.error('请输入工具名称'); return; }
    setSaving(true);
    try {
      await governanceApi.registerCapability(formAgentId, formTool.trim(), formDesc);
      toast.success(`能力注册成功: ${formTool}`);
      setFormOpen(false);
      refetch();
    } catch (e: any) {
      toast.error(e.message || '注册失败');
    }
    setSaving(false);
  };

  const activeIdentities = (identities as any[]).filter(i => i.status === 'active');

  return (
    <div>
      <SectionHeader
        title="Agent 工具能力注册"
        subtitle="REBAC 1/5：声明 Agent 有权调用的 MCP 工具（has_capability 关系）"
        action={
          <button className="btn btn-primary" onClick={openForm} style={{ padding: '5px 14px', fontSize: '12px' }}>
            注册能力
          </button>
        }
      />

      {isLoading ? (
        <div style={{ color: 'var(--text-tertiary)', padding: '20px', textAlign: 'center', fontSize: '13px' }}>加载中...</div>
      ) : capabilities.length === 0 ? (
        <EmptyState message="暂无注册的工具能力。请先注册 Agent 身份，然后为其分配工具能力。" />
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', minWidth: '600px' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                {['Agent', '工具名称', '描述', '注册时间'].map(h => (
                  <th key={h} style={{ textAlign: 'left', padding: '8px 12px', color: 'var(--text-tertiary)', fontWeight: 500, fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(capabilities as any[]).map(cap => {
                const agent = (agents as any[]).find((a: any) => a.id === cap.agent_id);
                return (
                  <tr key={cap.id} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                    <td style={{ padding: '10px 12px', fontSize: '12px' }}>{agent?.name || cap.agent_id}</td>
                    <td style={{ padding: '10px 12px' }}>
                      <TagChip label={cap.tool_name} color="#3b82f6" />
                    </td>
                    <td style={{ padding: '10px 12px', fontSize: '12px', color: 'var(--text-tertiary)' }}>{cap.description || '-'}</td>
                    <td style={{ padding: '10px 12px', fontSize: '12px', color: 'var(--text-tertiary)' }}>
                      {cap.registered_at ? new Date(cap.registered_at).toLocaleString('zh-CN') : '-'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={formOpen} onClose={() => setFormOpen(false)} title="注册 Agent 工具能力">
        <p style={{ fontSize: '12px', color: 'var(--text-tertiary)', marginBottom: '16px' }}>
          为已激活的 Agent 声明其有权调用的 MCP 工具。能力是 REBAC 决策的第一层验证。
        </p>
        <Select
          label="选择 Agent"
          value={formAgentId}
          onChange={setFormAgentId}
          options={[
            { value: '', label: '-- 选择已激活 Agent --' },
            ...activeIdentities.map((i: any) => ({ value: i.agent_id, label: `${i.agent_id} (${i.spiffe_id})` })),
          ]}
        />
        <Select
          label="工具名称（常用工具）"
          value={formTool}
          onChange={setFormTool}
          options={[
            { value: '', label: '-- 选择或输入 --' },
            ...COMMON_TOOLS.map(t => ({ value: t, label: t })),
          ]}
        />
        <Input label="或输入自定义工具名" value={formTool} onChange={setFormTool} placeholder="read_custom_api" />
        <Input label="描述（可选）" value={formDesc} onChange={setFormDesc} placeholder="描述此工具的用途" />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '16px' }}>
          <button className="btn btn-ghost" onClick={() => setFormOpen(false)} style={{ fontSize: '12px' }}>取消</button>
          <button className="btn btn-primary" onClick={handleSave} disabled={saving} style={{ fontSize: '12px' }}>
            {saving ? '保存中...' : '保存'}
          </button>
        </div>
      </Modal>
    </div>
  );
}

// ─── Tab: Identity Federation ────────────────────────────────────────────────

function IdentityFederationTab() {
  const toast = useToast();
  const dialog = useDialog();
  const qc = useQueryClient();

  const { data: federations = [], isLoading, refetch } = useQuery({
    queryKey: ['governance', 'federations'],
    queryFn: () => governanceApi.listIdentities(),
  });

  const [formOpen, setFormOpen] = useState(false);
  const [extPlatform, setExtPlatform] = useState('openclaw');
  const [extUserId, setExtUserId] = useState('');
  const [extEmail, setExtEmail] = useState('');
  const [intUserId, setIntUserId] = useState('');
  const [intAgentId, setIntAgentId] = useState('');
  const [saving, setSaving] = useState(false);

  const openForm = () => { setExtUserId(''); setExtEmail(''); setIntUserId(''); setIntAgentId(''); setFormOpen(true); };

  const handleSave = async () => {
    if (!extUserId.trim() || !intUserId.trim()) { toast.error('请填写外部用户 ID 和内部用户 ID'); return; }
    setSaving(true);
    try {
      await governanceApi.mapIdentity({
        external_platform: extPlatform,
        external_user_id: extUserId.trim(),
        external_email: extEmail.trim() || undefined,
        internal_user_id: intUserId.trim(),
        internal_agent_id: intAgentId.trim() || undefined,
      });
      toast.success('身份映射已建立');
      setFormOpen(false);
      refetch();
    } catch (e: any) {
      toast.error(e.message || '映射失败');
    }
    setSaving(false);
  };

  const handleDelete = async (fed: any) => {
    const ok = await dialog.confirm(`删除映射 ${fed.external_platform}:${fed.external_user_id}？`, { title: '确认删除', danger: true, confirmLabel: '删除' });
    if (!ok) return;
    try {
      await governanceApi.deleteIdentity(fed.external_platform, fed.external_user_id);
      toast.success('映射已删除');
      refetch();
    } catch (e: any) {
      toast.error(e.message || '删除失败');
    }
  };

  return (
    <div>
      <SectionHeader
        title="身份联邦映射"
        subtitle="外部平台 ↔ ASSA Pro 内部身份映射关系（REBAC 第一层）"
        action={
          <button className="btn btn-primary" onClick={openForm} style={{ padding: '5px 14px', fontSize: '12px' }}>
            新建映射
          </button>
        }
      />

      {isLoading ? (
        <div style={{ color: 'var(--text-tertiary)', padding: '20px', textAlign: 'center', fontSize: '13px' }}>加载中...</div>
      ) : federations.length === 0 ? (
        <EmptyState message="暂无身份映射。使用下方表单建立外部平台到 ASSA 内部的身份映射。" />
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', minWidth: '700px' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                {['外部平台', '外部用户', '内部用户', '内部 Agent', '映射时间', '操作'].map(h => (
                  <th key={h} style={{ textAlign: 'left', padding: '8px 12px', color: 'var(--text-tertiary)', fontWeight: 500, fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(federations as any[]).map(fed => (
                <tr key={fed.id} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                  <td style={{ padding: '10px 12px', fontSize: '12px', fontWeight: 500 }}>{fed.external_platform}</td>
                  <td style={{ padding: '10px 12px', fontFamily: 'var(--font-mono)', fontSize: '12px' }}>{fed.external_user_id}</td>
                  <td style={{ padding: '10px 12px', fontFamily: 'var(--font-mono)', fontSize: '12px' }}>{fed.internal_user_id}</td>
                  <td style={{ padding: '10px 12px', fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--text-tertiary)' }}>{fed.internal_agent_id || '-'}</td>
                  <td style={{ padding: '10px 12px', fontSize: '12px', color: 'var(--text-tertiary)' }}>
                    {fed.mapped_at ? new Date(fed.mapped_at).toLocaleString('zh-CN') : '-'}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    <button onClick={() => handleDelete(fed)} style={{ padding: '3px 10px', borderRadius: '5px', border: '1px solid #ef4444', background: 'transparent', color: '#ef4444', cursor: 'pointer', fontSize: '11px' }}>
                      删除
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={formOpen} onClose={() => setFormOpen(false)} title="新建身份映射">
        <p style={{ fontSize: '12px', color: 'var(--text-tertiary)', marginBottom: '16px' }}>
          建立外部平台用户到 ASSA Pro 内部用户的身份映射关系。外部 Agent 的操作将自动绑定到内部合规身份。
        </p>
        <Select
          label="外部平台"
          value={extPlatform}
          onChange={setExtPlatform}
          options={[
            { value: 'openclaw', label: 'OpenClaw' },
            { value: 'workbuddy', label: 'WorkBuddy' },
          ]}
        />
        <Input label="外部用户 ID" value={extUserId} onChange={setExtUserId} placeholder="openclaw_user_001" />
        <Input label="外部用户邮箱（可选）" value={extEmail} onChange={setExtEmail} placeholder="user@example.com" />
        <Input label="ASSA 内部用户 ID" value={intUserId} onChange={setIntUserId} placeholder="USR-xxx 或 UUID" />
        <Input label="关联的 Agent ID（可选）" value={intAgentId} onChange={setIntAgentId} placeholder="AGT-xxx" />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '16px' }}>
          <button className="btn btn-ghost" onClick={() => setFormOpen(false)} style={{ fontSize: '12px' }}>取消</button>
          <button className="btn btn-primary" onClick={handleSave} disabled={saving} style={{ fontSize: '12px' }}>
            {saving ? '保存中...' : '保存映射'}
          </button>
        </div>
      </Modal>
    </div>
  );
}

// ─── Tab: Policy Management ───────────────────────────────────────────────────

function PolicyManagementTab() {
  const toast = useToast();
  const qc = useQueryClient();

  const { data: policies = [], isLoading, refetch } = useQuery({
    queryKey: ['governance', 'policies'],
    queryFn: () => governanceApi.listPolicies(),
  });

  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');
  const [priority, setPriority] = useState(0);
  const [allowed, setAllowed] = useState<string[]>([]);
  const [denied, setDenied] = useState<string[]>([]);
  const [isGlobal, setIsGlobal] = useState(false);
  const [saving, setSaving] = useState(false);

  const openCreate = () => { setEditing(null); setName(''); setDesc(''); setPriority(0); setAllowed([]); setDenied([]); setIsGlobal(false); setFormOpen(true); };

  const openEdit = (pol: any) => {
    setEditing(pol);
    setName(pol.name);
    setDesc(pol.description || '');
    setPriority(pol.priority);
    setAllowed(pol.allowed_tools || []);
    setDenied(pol.denied_tools || []);
    setIsGlobal(pol.is_global);
    setFormOpen(true);
  };

  const handleSave = async () => {
    if (!name.trim()) { toast.error('请输入策略名称'); return; }
    setSaving(true);
    try {
      await governanceApi.createPolicy({
        name: name.trim(),
        description: desc.trim(),
        priority,
        allowed_tools: allowed,
        denied_tools: denied,
        is_global: isGlobal,
      });
      toast.success(editing ? '策略已更新' : '策略已创建');
      setFormOpen(false);
      refetch();
    } catch (e: any) {
      toast.error(e.message || '保存失败');
    }
    setSaving(false);
  };

  return (
    <div>
      <SectionHeader
        title="REBAC 策略管理"
        subtitle="REBAC 3/5：定义工具允许/拒绝规则（deny > allow，优先级数字越大优先级越高）"
        action={
          <button className="btn btn-primary" onClick={openCreate} style={{ padding: '5px 14px', fontSize: '12px' }}>
            新建策略
          </button>
        }
      />

      {isLoading ? (
        <div style={{ color: 'var(--text-tertiary)', padding: '20px', textAlign: 'center', fontSize: '13px' }}>加载中...</div>
      ) : policies.length === 0 ? (
        <EmptyState message="暂无策略。使用下方表单创建 REBAC 策略。" />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {(policies as any[]).map(pol => (
            <div key={pol.id} style={{
              padding: '16px', borderRadius: '8px', border: '1px solid var(--border-subtle)',
              background: 'var(--bg-secondary)',
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
                <span style={{ fontWeight: 600, fontSize: '14px' }}>{pol.name}</span>
                {pol.is_global && (
                  <span style={{ padding: '2px 6px', borderRadius: '4px', fontSize: '10px', background: 'rgba(59,130,246,0.12)', color: '#3b82f6' }}>全局</span>
                )}
                <span style={{ marginLeft: 'auto', fontSize: '11px', color: 'var(--text-tertiary)' }}>
                  优先级: {pol.priority}
                </span>
                <button onClick={() => openEdit(pol)} style={{ padding: '2px 8px', borderRadius: '4px', border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '11px' }}>
                  编辑
                </button>
              </div>
              <div style={{ fontSize: '12px', color: 'var(--text-tertiary)', marginBottom: '8px' }}>
                {pol.description || '无描述'}
              </div>
              <div style={{ display: 'flex', gap: '20px', fontSize: '12px', flexWrap: 'wrap' }}>
                <div>
                  <span style={{ color: 'var(--text-tertiary)', marginRight: '6px' }}>允许:</span>
                  {pol.allowed_tools?.length > 0
                    ? pol.allowed_tools.map((t: string) => <TagChip key={t} label={t} color="#22c55e" />)
                    : <span style={{ color: 'var(--text-tertiary)' }}>-</span>
                  }
                </div>
                <div>
                  <span style={{ color: 'var(--text-tertiary)', marginRight: '6px' }}>拒绝:</span>
                  {pol.denied_tools?.length > 0
                    ? pol.denied_tools.map((t: string) => <TagChip key={t} label={t} color="#ef4444" />)
                    : <span style={{ color: 'var(--text-tertiary)' }}>-</span>
                  }
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={formOpen} onClose={() => setFormOpen(false)} title={editing ? '编辑策略' : '新建 REBAC 策略'}>
        <Input label="策略名称" value={name} onChange={setName} placeholder="研发环境策略" />
        <Input label="描述（可选）" value={desc} onChange={setDesc} placeholder="描述此策略的用途" />
        <div style={{ marginBottom: '12px' }}>
          <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--text-secondary)', marginBottom: '4px' }}>优先级（数字越大优先级越高）</label>
          <input className="form-input" type="number" value={priority} onChange={e => setPriority(parseInt(e.target.value) || 0)} style={{ width: '100px', boxSizing: 'border-box' }} />
        </div>
        <CheckboxGroup label="允许的工具（allow）" options={COMMON_TOOLS} selected={allowed} onChange={setAllowed} />
        <CheckboxGroup label="拒绝的工具（deny > allow）" options={COMMON_TOOLS} selected={denied} onChange={setDenied} />
        <div style={{ marginBottom: '12px' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <input type="checkbox" checked={isGlobal} onChange={e => setIsGlobal(e.target.checked)} />
            全局策略（所有租户生效）
          </label>
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '16px' }}>
          <button className="btn btn-ghost" onClick={() => setFormOpen(false)} style={{ fontSize: '12px' }}>取消</button>
          <button className="btn btn-primary" onClick={handleSave} disabled={saving} style={{ fontSize: '12px' }}>
            {saving ? '保存中...' : '保存'}
          </button>
        </div>
      </Modal>
    </div>
  );
}

// ─── Tab: Audit Log ──────────────────────────────────────────────────────────

function AuditLogTab() {
  const toast = useToast();
  const qc = useQueryClient();
  const [filter, setFilter] = useState<'all' | 'allowed' | 'denied'>('all');
  const [expandedTrace, setExpandedTrace] = useState<string | null>(null);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['governance', 'audit', filter],
    queryFn: () => governanceApi.listAuditLogs({ decision: filter === 'all' ? undefined : filter, limit: 50 }),
  });

  const logs = data?.items || [];

  const handleTraceClick = async (traceId: string) => {
    if (expandedTrace === traceId) { setExpandedTrace(null); return; }
    setExpandedTrace(traceId);
  };

  const renderDecision = (decision: string) => {
    const ok = decision === 'allowed';
    return (
      <span style={{
        padding: '1px 8px', borderRadius: '4px', fontSize: '10px', fontWeight: 600,
        background: ok ? 'rgba(34,197,94,0.12)' : 'rgba(239,68,68,0.12)',
        color: ok ? '#22c55e' : '#ef4444',
      }}>
        {ok ? 'ALLOWED' : 'DENIED'}
      </span>
    );
  };

  const renderEventType = (type: string) => (
    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--text-secondary)' }}>
      {type}
    </span>
  );

  return (
    <div>
      <div style={{ display: 'flex', gap: '8px', marginBottom: '16px', alignItems: 'center' }}>
        {(['all', 'allowed', 'denied'] as const).map(f => (
          <button key={f} onClick={() => setFilter(f)} style={{
            padding: '4px 12px', borderRadius: '6px', border: '1px solid',
            borderColor: filter === f ? 'var(--accent-primary)' : 'var(--border-default)',
            background: filter === f ? 'var(--accent-subtle)' : 'transparent',
            color: filter === f ? 'var(--text-primary)' : 'var(--text-tertiary)',
            cursor: 'pointer', fontSize: '12px', transition: 'all 0.12s',
          }}>
            {f === 'all' ? '全部' : f === 'allowed' ? '通过' : '拒绝'}
          </button>
        ))}
        <span style={{ marginLeft: 'auto', fontSize: '12px', color: 'var(--text-tertiary)' }}>
          共 {data?.total || 0} 条记录
        </span>
        <button onClick={() => refetch()} style={{ padding: '3px 10px', borderRadius: '5px', border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-tertiary)', cursor: 'pointer', fontSize: '11px' }}>
          刷新
        </button>
      </div>

      {isLoading ? (
        <div style={{ color: 'var(--text-tertiary)', padding: '20px', textAlign: 'center', fontSize: '13px' }}>加载中...</div>
      ) : logs.length === 0 ? (
        <EmptyState message="暂无审计记录。执行 REBAC 操作后将在此显示。" />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          {(logs as any[]).map(log => (
            <div key={log.id}>
              <div style={{
                padding: '10px 14px', borderRadius: '6px', border: '1px solid var(--border-subtle)',
                background: 'var(--bg-secondary)', fontSize: '12px', cursor: log.trace_id ? 'pointer' : 'default',
                transition: 'border-color 0.12s',
              }}
                onClick={() => log.trace_id && handleTraceClick(log.trace_id)}
                onMouseEnter={e => { if (log.trace_id) (e.currentTarget as HTMLElement).style.borderColor = 'var(--accent-primary)'; }}
                onMouseLeave={e => { if (log.trace_id) (e.currentTarget as HTMLElement).style.borderColor = 'var(--border-subtle)'; }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px', flexWrap: 'wrap' }}>
                  {renderDecision(log.decision)}
                  {renderEventType(log.event_type)}
                  {log.spiffe_id && (
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--accent-primary)' }}>
                      {log.spiffe_id}
                    </span>
                  )}
                  {log.actor_id && (
                    <span style={{ fontSize: '11px', color: 'var(--text-tertiary)' }}>
                      {log.actor_type}:{log.actor_id}
                    </span>
                  )}
                  {log.trace_id && (
                    <span style={{ marginLeft: 'auto', fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-tertiary)' }}>
                      trace:{log.trace_id}
                      {expandedTrace === log.trace_id ? ' ▲' : ' ▼'}
                    </span>
                  )}
                </div>
                <div style={{ color: 'var(--text-tertiary)', fontSize: '11px' }}>
                  {log.reason || `${log.actor_type}: ${log.actor_id || '-'}`}
                  {log.target_type && ` → ${log.target_type}: ${log.target_id || '-'}`}
                </div>
              </div>

              {/* Trace detail expansion */}
              {expandedTrace === log.trace_id && (
                <div style={{ marginTop: '4px', padding: '12px', borderRadius: '6px', border: '1px solid var(--border-subtle)', background: 'var(--bg-tertiary)', fontSize: '11px' }}>
                  <TracePanel traceId={log.trace_id} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Trace Panel (async loaded) ─────────────────────────────────────────────

function TracePanel({ traceId }: { traceId: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ['governance', 'trace', traceId],
    queryFn: () => governanceApi.getTrace(traceId),
    enabled: !!traceId,
  });

  if (isLoading) return <div style={{ color: 'var(--text-tertiary)' }}>加载链路...</div>;
  if (!data?.events?.length) return <div style={{ color: 'var(--text-tertiary)' }}>链路为空</div>;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px' }}>
        完整链路 · {data.events.length} 个事件
      </div>
      {data.events.map((evt: any, idx: number) => (
        <div key={idx} style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-quaternary)', flexShrink: 0, minWidth: '16px' }}>
            {idx + 1}
          </span>
          <span style={{ padding: '1px 6px', borderRadius: '3px', fontSize: '10px', background: evt.decision === 'allowed' ? 'rgba(34,197,94,0.1)' : 'rgba(239,68,68,0.1)', color: evt.decision === 'allowed' ? '#22c55e' : '#ef4444', flexShrink: 0 }}>
            {evt.decision}
          </span>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-tertiary)', flexShrink: 0 }}>{evt.event_type}</span>
          {evt.spiffe_id && <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--accent-primary)' }}>{evt.spiffe_id}</span>}
          <span style={{ color: 'var(--text-tertiary)', fontSize: '10px' }}>{evt.reason}</span>
          {evt.created_at && (
            <span style={{ marginLeft: 'auto', color: 'var(--text-quaternary)', fontSize: '10px', flexShrink: 0 }}>
              {new Date(evt.created_at).toLocaleTimeString('zh-CN')}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}

// ─── Main Dashboard ─────────────────────────────────────────────────────────

const SUBTABS = ['Agent 身份', '工具能力', '身份联邦', '策略管理', '审计日志'] as const;
type SubTab = typeof SUBTABS[number];

export default function GovernanceDashboard() {
  const [activeTab, setActiveTab] = useState<SubTab>('Agent 身份');
  const { i18n } = useTranslation();
  const isChinese = i18n.language?.startsWith('zh');

  const handleTabChange = (tab: SubTab) => { setActiveTab(tab); };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      {/* Page Header */}
      <div style={{
        padding: '20px 24px 0', borderBottom: '1px solid var(--border-subtle)',
        background: 'var(--bg-primary)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '16px' }}>
          <div style={{
            width: '32px', height: '32px', borderRadius: '8px',
            background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
          }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
            </svg>
          </div>
          <div>
            <div style={{ fontWeight: 600, fontSize: '16px' }}>Agent 治理</div>
            <div style={{ fontSize: '12px', color: 'var(--text-tertiary)' }}>三层架构：OIDC 联邦 · SPIFFE/SVID · REBAC 五重决策</div>
          </div>
        </div>
        {/* Sub-tab bar */}
        <div style={{ display: 'flex', gap: '2px' }}>
          {SUBTABS.map(tab => (
            <button key={tab} onClick={() => handleTabChange(tab)} style={{
              padding: '8px 16px', border: 'none',
              borderBottom: activeTab === tab ? '2px solid var(--accent-primary)' : '2px solid transparent',
              background: 'transparent',
              color: activeTab === tab ? 'var(--text-primary)' : 'var(--text-tertiary)',
              cursor: 'pointer', fontSize: '13px', fontWeight: activeTab === tab ? 500 : 400,
              transition: 'all 0.15s',
            }}>
              {tab}
            </button>
          ))}
        </div>
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflow: 'auto', padding: '20px 24px' }}>
        {activeTab === 'Agent 身份' && <AgentIdentityTab onAfterApprove={() => setActiveTab('工具能力')} />}
        {activeTab === '工具能力' && <AgentCapabilitiesTab />}
        {activeTab === '身份联邦' && <IdentityFederationTab />}
        {activeTab === '策略管理' && <PolicyManagementTab />}
        {activeTab === '审计日志' && <AuditLogTab />}
      </div>
    </div>
  );
}
