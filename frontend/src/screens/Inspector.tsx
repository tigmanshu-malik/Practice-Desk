import { useEffect, useMemo, useState } from 'react';
import { api, fetchBlobUrl } from '../api';

type Page = { page_number: number; transcription: string; method: string; tables: string[][][]; warnings: string[]; ocr_confidence?: number | null };
type Extraction = {
  pages: Page[];
  structured: {
    fields: Record<string, { value: string; evidence: { page_number: number; text: string } }>;
    line_items: { description: string; quantity: string | null; unit_price: string | null; amount: string | null; evidence: { page_number: number }[] }[];
    calculated_line_total: string | null;
    warnings: { message: string; page_number?: number; text?: string }[];
  };
  warnings: { page_number: number | null; message: string }[];
  index?: { chunks: number; embedding_model: string | null };
};

function Highlighted({ text, quote }: { text: string; quote?: string }) {
  const parts = useMemo(() => {
    const needle = (quote || '').trim();
    if (needle.length < 3) return [text];
    // Whitespace-insensitive match so a quote still lines up with the transcription's layout.
    const pattern = needle.split(/\s+/).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+');
    const m = new RegExp(pattern, 'i').exec(text);
    return m ? [text.slice(0, m.index), <mark key="m">{m[0]}</mark>, text.slice(m.index + m[0].length)] : [text];
  }, [text, quote]);
  return <pre className="transcription">{parts}</pre>;
}

export function Inspector({ documentId, initialPage, highlight, canViewDetails, onClose }: {
  documentId: string; initialPage?: number; highlight?: string; canViewDetails: boolean; onClose: () => void;
}) {
  const [data, setData] = useState<Extraction | null>(null);
  const [clientPage, setClientPage] = useState<string>('');
  const [page, setPage] = useState(initialPage || 1);
  const [image, setImage] = useState('');
  const [tab, setTab] = useState<'text' | 'fields' | 'tables' | 'warnings'>('text');
  const [error, setError] = useState('');

  useEffect(() => { setPage(initialPage || 1); }, [initialPage]);

  useEffect(() => {
    if (!canViewDetails) return;
    const ctl = new AbortController();
    api<Extraction>(`/documents/${documentId}/extraction`, { signal: ctl.signal }).then(setData)
      .catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    return () => ctl.abort();
  }, [documentId, canViewDetails]);

  useEffect(() => {
    const ctl = new AbortController();
    let url = '';
    setImage('');
    fetchBlobUrl(`/documents/${documentId}/pages/${page}/image`, ctl.signal).then(u => { url = u; setImage(u); })
      .catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    if (!canViewDetails) {
      api<{ text: string }>(`/documents/${documentId}/citations/${page}`, { signal: ctl.signal }).then(r => setClientPage(r.text))
        .catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    }
    return () => { ctl.abort(); if (url) URL.revokeObjectURL(url); };
  }, [documentId, page, canViewDetails]);

  async function exportJson() {
    const res = await api<Response>(`/documents/${documentId}/export`, { raw: true });
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement('a'), { href: url, download: `${documentId}.json` });
    a.click(); URL.revokeObjectURL(url);
  }

  const total = data?.pages.length || initialPage || 1;
  const current = data?.pages.find(p => p.page_number === page);
  const pageWarnings = [...(data?.warnings || []).filter(w => w.page_number === page || w.page_number === null).map(w => w.message),
    ...(data?.structured.warnings || []).filter(w => !w.page_number || w.page_number === page).map(w => w.message + (w.text ? ` — “${w.text}”` : ''))];

  return (
    <aside className="inspector card" aria-label="Document inspector">
      <div className="row between">
        <div className="row">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} aria-label="Previous page">‹</button>
          <span>Page {page}{data ? ` of ${total}` : ''}</span>
          <button disabled={!!data && page >= total} onClick={() => setPage(p => p + 1)} aria-label="Next page">›</button>
          {current && <span className="badge">{current.method === 'native' ? 'Digital text' : current.method === 'vision' ? 'Vision model transcription' : `OCR ${current.ocr_confidence ?? ''}%`}</span>}
        </div>
        <div className="row">
          {canViewDetails && <button onClick={() => exportJson().catch(e => setError(e.message))}>Export JSON</button>}
          <button className="ghost" onClick={onClose}>Close</button>
        </div>
      </div>
      {error && <div className="alert">{error}</div>}
      <div className="inspector-body">
        <div className="viewer">{image ? <img src={image} alt={`Page ${page} of the original document`} /> : <p className="muted">Loading page…</p>}</div>
        <div className="extracted">
          {canViewDetails ? (
            <>
              <div className="tabs">
                {(['text', 'fields', 'tables', 'warnings'] as const).map(t => (
                  <button key={t} className={tab === t ? 'tab active' : 'tab'} onClick={() => setTab(t)}>
                    {t === 'text' ? 'Text' : t === 'fields' ? 'Fields' : t === 'tables' ? 'Tables' : `Warnings (${pageWarnings.length})`}
                  </button>
                ))}
              </div>
              {!data && <p className="muted">Loading extraction…</p>}
              {data && tab === 'text' && <Highlighted text={current?.transcription || ''} quote={highlight} />}
              {data && tab === 'fields' && <Fields data={data} onGo={setPage} />}
              {data && tab === 'tables' && (current?.tables.length ? current.tables.map((t, i) => (
                <table key={i} className="data">
                  <tbody>{t.map((row, r) => <tr key={r}>{row.map((c, j) => r === 0 ? <th key={j}>{c}</th> : <td key={j}>{c}</td>)}</tr>)}</tbody>
                </table>
              )) : <p className="muted">No tables detected on this page.</p>)}
              {data && tab === 'warnings' && (pageWarnings.length ? <ul className="warnings">{pageWarnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
                : <p className="muted">No warnings on this page.</p>)}
            </>
          ) : <Highlighted text={clientPage} quote={highlight} />}
        </div>
      </div>
    </aside>
  );
}

function Fields({ data, onGo }: { data: Extraction; onGo: (p: number) => void }) {
  const s = data.structured;
  const entries = Object.entries(s.fields);
  return (
    <div>
      {entries.length === 0 && s.line_items.length === 0 && <p className="muted">No invoice fields were recognised in this document.</p>}
      {entries.length > 0 && (
        <table className="data"><tbody>
          {entries.map(([k, f]) => (
            <tr key={k}><th>{k.replace(/_/g, ' ')}</th><td>{f.value}</td>
              <td><button className="link" onClick={() => onGo(f.evidence.page_number)}>p.{f.evidence.page_number}</button></td></tr>
          ))}
        </tbody></table>
      )}
      {s.line_items.length > 0 && (
        <>
          <h3>Line items</h3>
          <table className="data">
            <thead><tr><th>Description</th><th>Qty</th><th>Unit price</th><th>Amount</th><th /></tr></thead>
            <tbody>{s.line_items.map((l, i) => (
              <tr key={i}><td>{l.description}</td><td>{l.quantity ?? '—'}</td><td>{l.unit_price ?? '—'}</td><td>{l.amount ?? '—'}</td>
                <td><button className="link" onClick={() => onGo(l.evidence[0].page_number)}>p.{l.evidence[0].page_number}</button></td></tr>
            ))}</tbody>
          </table>
          <p className="small">Sum of extracted line amounts: <strong>{s.calculated_line_total ?? 'not computed (some amounts missing)'}</strong></p>
        </>
      )}
    </div>
  );
}
