import { useCallback, useEffect, useRef, useState } from 'react';
import { api, Citation, Doc, Workspace } from '../api';
import { Assistant } from './Assistant';
import { Inspector } from './Inspector';

const STATUS_LABEL: Record<Doc['status'], string> = { queued: 'Queued', processing: 'Processing', ready: 'Ready', failed: 'Failed' };
const FAILURE_TEXT: Record<string, string> = {
  extraction_failed: 'The file could not be read. It may be damaged or password protected.',
  indexing_failed: 'The document was read but could not be indexed for search.',
  lease_expired: 'Processing stopped responding several times.',
  transient_retry: 'A temporary service error occurred; retrying automatically.',
};

export function WorkspaceView({ workspace }: { workspace: Workspace }) {
  const isClient = workspace.role === 'client';
  const [tab, setTab] = useState<'documents' | 'assistant'>(isClient ? 'assistant' : 'documents');
  const [docs, setDocs] = useState<Doc[]>([]);
  const [filter, setFilter] = useState({ text: '', status: '' });
  const [inspect, setInspect] = useState<{ id: string; page?: number; quote?: string } | null>(null);
  const [error, setError] = useState('');
  const [uploadNote, setUploadNote] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    if (isClient) return;
    setDocs(await api<Doc[]>(`/workspaces/${workspace.id}/documents?limit=100`, { signal }));
  }, [workspace.id, isClient]);

  useEffect(() => {
    // Poll while this workspace is open; abort in-flight requests when switching away.
    const ctl = new AbortController();
    const tick = () => load(ctl.signal).catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    tick();
    const id = setInterval(tick, 3000);
    return () => { ctl.abort(); clearInterval(id); };
  }, [load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    const list = Array.from(files);
    setError(''); setUploadNote(`Uploading ${list.length} file(s)…`);
    try {
      let duplicates = 0;
      for (let i = 0; i < list.length; i += 10) {
        const form = new FormData();
        list.slice(i, i + 10).forEach(f => form.append('files', f));
        const result = await api<{ items: { duplicate: boolean }[] }>(`/workspaces/${workspace.id}/documents`, { method: 'POST', body: form });
        duplicates += result.items.filter(x => x.duplicate).length;
      }
      setUploadNote(`${list.length} file(s) accepted${duplicates ? `, ${duplicates} already in this workspace (not reprocessed)` : ''}.`);
      await load();
    } catch (e) {
      setUploadNote(''); setError(e instanceof Error ? e.message : 'Upload failed');
    } finally {
      if (fileInput.current) fileInput.current.value = '';
    }
  }

  async function retry(d: Doc) {
    try { await api(`/documents/${d.id}/retry`, { method: 'POST' }); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Retry failed'); }
  }

  const openCitation = (c: Citation) => setInspect({ id: c.document_id, page: c.page_number, quote: c.quote || c.supporting_text });
  const shown = docs.filter(d => (!filter.status || d.status === filter.status) &&
    d.filename.toLowerCase().includes(filter.text.toLowerCase()));
  const counts = docs.reduce<Record<string, number>>((acc, d) => ({ ...acc, [d.status]: (acc[d.status] || 0) + 1 }), {});
  const pending = (counts.queued || 0) + (counts.processing || 0);

  return (
    <div className={inspect ? 'split' : ''}>
      <div className="stack">
        <div className="row between">
          <div>
            <h1>{workspace.name}</h1>
            {!isClient && <p className="muted small">{docs.length} documents · {counts.ready || 0} ready · {pending} processing · {counts.failed || 0} failed</p>}
          </div>
          <div className="tabs">
            {!isClient && <button className={tab === 'documents' ? 'tab active' : 'tab'} onClick={() => setTab('documents')}>Documents</button>}
            <button className={tab === 'assistant' ? 'tab active' : 'tab'} onClick={() => setTab('assistant')}>Ask the documents</button>
          </div>
        </div>
        {error && <div className="alert" role="alert">{error}</div>}

        {tab === 'documents' && !isClient && (
          <section className="card">
            <div className="row">
              <input ref={fileInput} type="file" multiple accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                aria-label="Upload documents" onChange={e => upload(e.target.files)} />
              <span className="muted small">PDF, PNG or JPEG. Select many files at once for batch upload.</span>
            </div>
            {uploadNote && <p className="note">{uploadNote}</p>}
            <div className="row">
              <input placeholder="Filter by file name" value={filter.text} onChange={e => setFilter({ ...filter, text: e.target.value })} />
              <select aria-label="Filter by status" value={filter.status} onChange={e => setFilter({ ...filter, status: e.target.value })}>
                <option value="">All statuses</option>
                {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
            {docs.length === 0 ? <p className="muted">No documents yet. Upload invoices, notices or agreements to begin.</p> : (
              <table>
                <thead><tr><th>Document</th><th>Pages</th><th>Status</th><th /></tr></thead>
                <tbody>
                  {shown.map(d => (
                    <tr key={d.id} className={inspect?.id === d.id ? 'selected' : ''}>
                      <td>{d.filename}<div className="muted small">{(d.size_bytes / 1024).toFixed(0)} KB</div></td>
                      <td>{d.page_count ?? '–'}</td>
                      <td>
                        <span className={`status ${d.status}`}>{STATUS_LABEL[d.status]}</span>
                        {d.status === 'processing' && d.job_stage && <div className="muted small">Stage: {d.job_stage}</div>}
                        {d.status === 'queued' && d.job_error_code === 'transient_retry' && <div className="muted small">{FAILURE_TEXT.transient_retry}</div>}
                        {d.status === 'failed' && <div className="small fail-reason">{FAILURE_TEXT[d.job_error_code || ''] || 'Processing failed.'}</div>}
                      </td>
                      <td className="actions">
                        {d.status === 'ready' && <button onClick={() => setInspect({ id: d.id })}>Inspect</button>}
                        {d.status === 'failed' && <button onClick={() => retry(d)}>Retry</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        )}

        {tab === 'assistant' && (
          <Assistant workspace={workspace} docs={docs.filter(d => d.status === 'ready')} pending={pending} onCitation={openCitation} />
        )}
      </div>
      {inspect && (
        <Inspector key={inspect.id} documentId={inspect.id} initialPage={inspect.page} highlight={inspect.quote}
          canViewDetails={!isClient} onClose={() => setInspect(null)} />
      )}
    </div>
  );
}
