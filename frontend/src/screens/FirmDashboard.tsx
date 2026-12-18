import { FormEvent, useCallback, useEffect, useState } from 'react';
import { api, Firm, Workspace } from '../api';

type Member = { id: string; email: string; role: string };

export function FirmDashboard({ firm, me, onFirmCreated, onOpen, onError }: {
  firm: Firm | null; me: { id: string };
  onFirmCreated: (id: string) => Promise<void>; onOpen: (w: Workspace) => void; onError: (e: unknown) => void;
}) {
  const [spaces, setSpaces] = useState<Workspace[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [firmName, setFirmName] = useState('');
  const [wsName, setWsName] = useState('');
  const [invite, setInvite] = useState({ email: '', role: 'accountant' });
  const [assignFor, setAssignFor] = useState<Workspace | null>(null);
  const manager = firm && ['owner', 'admin'].includes(firm.role);

  const load = useCallback(async (signal?: AbortSignal) => {
    if (!firm) return;
    setSpaces(await api<Workspace[]>(`/firms/${firm.id}/workspaces`, { signal }));
    if (manager) setMembers(await api<Member[]>(`/firms/${firm.id}/members`, { signal }));
  }, [firm, manager]);

  useEffect(() => {
    const ctl = new AbortController();
    load(ctl.signal).catch(e => { if (e.name !== 'AbortError') onError(e); });
    return () => ctl.abort();
  }, [load, onError]);

  async function createFirm(e: FormEvent) {
    e.preventDefault();
    try {
      const created = await api<Firm>('/firms', { method: 'POST', body: { name: firmName } });
      setFirmName('');
      await onFirmCreated(created.id);
    } catch (err) { onError(err); }
  }

  async function createWorkspace(e: FormEvent) {
    e.preventDefault();
    if (!firm) return;
    try {
      await api(`/firms/${firm.id}/workspaces`, { method: 'POST', body: { name: wsName } });
      setWsName(''); await load();
    } catch (err) { onError(err); }
  }

  async function addMember(e: FormEvent) {
    e.preventDefault();
    if (!firm) return;
    try {
      await api(`/firms/${firm.id}/members`, { method: 'POST', body: invite });
      setInvite({ email: '', role: 'accountant' }); await load();
    } catch (err) { onError(err); }
  }

  async function changeRole(m: Member, role: string) {
    if (!firm) return;
    try {
      if (role === 'remove') await api(`/firms/${firm.id}/members/${m.id}`, { method: 'DELETE' });
      else await api(`/firms/${firm.id}/members/${m.id}`, { method: 'PUT', body: { role } });
      await load();
    } catch (err) { onError(err); }
  }

  return (
    <div className="stack">
      {!firm && (
        <section className="card">
          <h2>Create your practice</h2>
          <p className="muted">You are not a member of any firm yet. Create one to start adding clients.</p>
        </section>
      )}
      <form className="card row" onSubmit={createFirm}>
        <strong>New firm</strong>
        <input placeholder="Firm name" value={firmName} onChange={e => setFirmName(e.target.value)} required maxLength={140} />
        <button className="primary" disabled={!firmName.trim()}>Create firm</button>
      </form>

      {firm && (
        <>
          <section className="card">
            <div className="row between">
              <h2>Client workspaces</h2>
              <span className="badge">Your role: {firm.role}</span>
            </div>
            {spaces.length === 0 && <p className="muted">No client workspaces {manager ? 'yet.' : 'are assigned to you.'}</p>}
            <div className="grid">
              {spaces.map(w => (
                <div key={w.id} className="tile">
                  <h3>{w.name}</h3>
                  {w.description && <p className="muted small">{w.description}</p>}
                  <div className="row">
                    <button className="primary" onClick={() => onOpen(w)}>Open</button>
                    {manager && <button className="ghost" onClick={() => setAssignFor(w)}>Assignments</button>}
                  </div>
                </div>
              ))}
            </div>
            {manager && (
              <form className="row" onSubmit={createWorkspace}>
                <input placeholder="New client name" value={wsName} onChange={e => setWsName(e.target.value)} maxLength={140} />
                <button disabled={!wsName.trim()}>Add client workspace</button>
              </form>
            )}
          </section>

          {manager && (
            <section className="card">
              <h2>Firm members</h2>
              <table>
                <thead><tr><th>Email</th><th>Role</th><th /></tr></thead>
                <tbody>
                  {members.map(m => (
                    <tr key={m.id}>
                      <td>{m.email}</td>
                      <td>{m.role}</td>
                      <td>
                        {m.role !== 'owner' && m.id !== me.id && (
                          <select aria-label={`Change role for ${m.email}`} value="" onChange={e => changeRole(m, e.target.value)}>
                            <option value="">Change…</option>
                            {firm.role === 'owner' && <option value="admin">Make admin</option>}
                            <option value="accountant">Make accountant</option>
                            <option value="client">Make client user</option>
                            <option value="remove">Remove from firm</option>
                          </select>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <form className="row" onSubmit={addMember}>
                <input type="email" placeholder="Registered user's email" value={invite.email}
                  onChange={e => setInvite({ ...invite, email: e.target.value })} />
                <select value={invite.role} onChange={e => setInvite({ ...invite, role: e.target.value })}>
                  {firm.role === 'owner' && <option value="admin">Administrator</option>}
                  <option value="accountant">Accountant</option>
                  <option value="client">Client user</option>
                </select>
                <button disabled={!invite.email}>Add member</button>
              </form>
              <p className="muted small">Accountants and client users only see the client workspaces they are assigned to.</p>
            </section>
          )}
          {assignFor && firm && (
            <Assignments firm={firm} workspace={assignFor} members={members} onClose={() => setAssignFor(null)} onError={onError} />
          )}
        </>
      )}
    </div>
  );
}

function Assignments({ firm, workspace, members, onClose, onError }: {
  firm: Firm; workspace: Workspace; members: Member[]; onClose: () => void; onError: (e: unknown) => void;
}) {
  const [assigned, setAssigned] = useState<Member[]>([]);
  const load = useCallback(() => api<Member[]>(`/firms/${firm.id}/workspaces/${workspace.id}/members`).then(setAssigned),
    [firm.id, workspace.id]);
  useEffect(() => { load().catch(onError); }, [load, onError]);
  const ids = new Set(assigned.map(a => a.id));
  const eligible = members.filter(m => ['accountant', 'client'].includes(m.role));

  async function toggle(m: Member) {
    try {
      await api(`/firms/${firm.id}/workspaces/${workspace.id}/members/${m.id}`, { method: ids.has(m.id) ? 'DELETE' : 'PUT' });
      await load();
    } catch (err) { onError(err); }
  }

  return (
    <div className="modal" role="dialog" aria-label={`Assignments for ${workspace.name}`}>
      <div className="card modal-card">
        <div className="row between"><h2>Assign people to {workspace.name}</h2><button className="ghost" onClick={onClose}>Close</button></div>
        {eligible.length === 0 && <p className="muted">Add accountants or client users to the firm first.</p>}
        {eligible.map(m => (
          <label key={m.id} className="check">
            <input type="checkbox" checked={ids.has(m.id)} onChange={() => toggle(m)} /> {m.email} <span className="muted">({m.role})</span>
          </label>
        ))}
        <p className="muted small">Owners and administrators can access every workspace in the firm.</p>
      </div>
    </div>
  );
}
