import { FormEvent, useEffect, useState } from 'react';
import { Answer, api, Citation, Doc, Workspace } from '../api';

type Turn = { question: string; response: Answer };

const STATUS_TEXT: Record<Answer['answer_status'], string> = {
  answered: 'Answered from documents',
  partial: 'Partial answer',
  conflict: 'Documents disagree',
  not_found: 'Not found in documents',
  evidence_only: 'Evidence only (no generated answer)',
};

export function Assistant({ workspace, docs, pending, onCitation }: {
  workspace: Workspace; docs: Doc[]; pending: number; onCitation: (c: Citation) => void;
}) {
  const [history, setHistory] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [scope, setScope] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const ctl = new AbortController();
    api<Turn[]>(`/workspaces/${workspace.id}/history`, { signal: ctl.signal })
      .then(h => setHistory(h.slice().reverse()))
      .catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    return () => ctl.abort();
  }, [workspace.id]);

  async function ask(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q) return;
    setBusy(true); setError('');
    try {
      const response = await api<Answer>(`/workspaces/${workspace.id}/chat`, { method: 'POST', body: { question: q, document_ids: scope } });
      setHistory(h => [...h, { question: q, response }]);
      setQuestion('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The question could not be answered');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card assistant">
      {pending > 0 && <p className="note">{pending} document(s) are still processing. Answers use the documents that are ready.</p>}
      <div className="conversation">
        {history.length === 0 && <p className="muted">Ask about invoices, totals, parties, dates or clauses. Every answer links to the page it came from.</p>}
        {history.map((t, i) => <TurnView key={i} turn={t} onCitation={onCitation} />)}
      </div>
      {error && <div className="alert" role="alert">{error}</div>}
      <form className="ask" onSubmit={ask}>
        {docs.length > 0 && (
          <details>
            <summary>{scope.length ? `Limited to ${scope.length} document(s)` : 'Search all ready documents'}</summary>
            <div className="scope">
              {docs.map(d => (
                <label key={d.id} className="check">
                  <input type="checkbox" checked={scope.includes(d.id)}
                    onChange={() => setScope(s => s.includes(d.id) ? s.filter(x => x !== d.id) : [...s, d.id])} /> {d.filename}
                </label>
              ))}
            </div>
          </details>
        )}
        <div className="row">
          <input className="grow" placeholder="e.g. What is the grand total on the steel invoice?" value={question}
            onChange={e => setQuestion(e.target.value)} maxLength={2000} aria-label="Question" />
          <button className="primary" disabled={busy || !question.trim()}>{busy ? 'Searching…' : 'Ask'}</button>
        </div>
      </form>
    </section>
  );
}

function TurnView({ turn, onCitation }: { turn: Turn; onCitation: (c: Citation) => void }) {
  const r = turn.response;
  return (
    <div className="turn">
      <p className="question">{turn.question}</p>
      <div className={`answer ${r.answer_status}`}>
        <div className="row between">
          <span className="badge">{STATUS_TEXT[r.answer_status]}</span>
          <span className="muted small">{r.retrieval_metadata?.cache_hit ? 'Reused cached result · ' : ''}{Math.round(r.retrieval_metadata?.duration_ms || 0)} ms</span>
        </div>
        <p>{r.answer}</p>
        {(r.claims?.length ?? 0) > 0 && (
          <ul className="claims">
            {r.claims.map((c, i) => (
              <li key={i}>{c.text} {c.citations.map((ct, j) => (
                <button key={j} className="cite" onClick={() => onCitation(ct)} title={ct.quote || ''}>{ct.filename} p.{ct.page_number}</button>
              ))}</li>
            ))}
          </ul>
        )}
        {r.conflicts?.map((c, i) => (
          <div key={i} className="conflict">⚠ {c.description} {c.citations.map((ct, j) => (
            <button key={j} className="cite" onClick={() => onCitation(ct)}>{ct.filename} p.{ct.page_number}</button>))}</div>
        ))}
        {(r.citations?.length ?? 0) > 0 && (
          <details open={r.answer_status === 'evidence_only'}>
            <summary>Sources ({r.citations.length})</summary>
            <div className="sources">
              {r.citations.map((c, i) => (
                <button key={i} className="source" onClick={() => onCitation(c)}>
                  <strong>{c.filename} · page {c.page_number}</strong>
                  <span>{(c.quote || c.supporting_text).slice(0, 220)}</span>
                </button>
              ))}
            </div>
          </details>
        )}
        {(r.limitations?.length ?? 0) > 0 && <ul className="limitations">{r.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>}
      </div>
    </div>
  );
}
