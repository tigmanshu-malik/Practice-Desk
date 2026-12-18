import { useCallback, useEffect, useState } from 'react';
import { api, ApiError, Firm, logout, refresh, setSignedOutHandler, Workspace } from './api';
import { AuthScreen } from './screens/Auth';
import { FirmDashboard } from './screens/FirmDashboard';
import { WorkspaceView } from './screens/WorkspaceView';

type Me = { id: string; email: string };

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [booting, setBooting] = useState(true);
  const [firms, setFirms] = useState<Firm[]>([]);
  const [firmId, setFirmId] = useState('');
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [error, setError] = useState('');

  const resetAll = useCallback(() => {
    // Drop every piece of tenant data held in memory on sign-out or session loss.
    setMe(null); setFirms([]); setFirmId(''); setWorkspace(null);
  }, []);

  useEffect(() => {
    setSignedOutHandler(resetAll);
    refresh()
      .then(async ok => { if (ok) setMe(await api<Me>('/auth/me')); })
      .catch(() => {})
      .finally(() => setBooting(false));
  }, [resetAll]);

  const loadFirms = useCallback(async () => {
    const list = await api<Firm[]>('/firms');
    setFirms(list);
    setFirmId(current => (list.some(f => f.id === current) ? current : list[0]?.id || ''));
  }, []);

  useEffect(() => {
    if (me) loadFirms().catch(e => setError(e.message));
  }, [me, loadFirms]);

  if (booting) return <div className="center muted">Loading…</div>;
  if (!me) return <AuthScreen onSignedIn={async () => setMe(await api<Me>('/auth/me'))} />;

  const firm = firms.find(f => f.id === firmId) || null;
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand" onClick={() => setWorkspace(null)}>Practice Desk</div>
        <nav className="crumbs" aria-label="Breadcrumb">
          {firm && <button className="link" onClick={() => setWorkspace(null)}>{firm.name}</button>}
          {workspace && <><span>/</span><strong>{workspace.name}</strong></>}
        </nav>
        <div className="spacer" />
        {firms.length > 0 && (
          <select aria-label="Active firm" value={firmId}
            onChange={e => { setWorkspace(null); setFirmId(e.target.value); }}>
            {firms.map(f => <option key={f.id} value={f.id}>{f.name} ({f.role})</option>)}
          </select>
        )}
        <span className="muted small">{me.email}</span>
        <button className="ghost" onClick={async () => { await logout().catch(() => {}); resetAll(); }}>Sign out</button>
      </header>
      {error && <div className="alert" role="alert">{error} <button className="link" onClick={() => setError('')}>Dismiss</button></div>}
      <main className="content">
        {workspace ? (
          <WorkspaceView key={workspace.id} workspace={workspace} />
        ) : (
          <FirmDashboard key={firmId || 'none'} firm={firm} me={me}
            onFirmCreated={async (id: string) => { await loadFirms(); setFirmId(id); }}
            onOpen={setWorkspace}
            onError={(e: unknown) => setError(e instanceof ApiError || e instanceof Error ? e.message : String(e))} />
        )}
      </main>
    </div>
  );
}
