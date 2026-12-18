import json
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from app import cache
from app.ai import ProviderError, get_provider
from app.answering import answer
from app.core.config import get_settings
from app.db import transaction
from app.identity import Actor, Bearer, DB, actor, new_id, now
from app.policies import workspace, document
from app.retrieval import search, tokens
router=APIRouter(tags=['search'])
PIPELINE='hybrid-rrf-v3'
RATE_WINDOW, RATE_LIMIT = 60, 30
_recent: dict[str, list[float]] = {}


def throttle(user_id):
    """Per-user question limit (protects the paid model API from runaway clients)."""
    stamp = time.monotonic()
    hits = [t for t in _recent.get(user_id, []) if stamp - t < RATE_WINDOW]
    if len(hits) >= RATE_LIMIT:
        raise HTTPException(429, 'Too many questions; wait a minute and try again', headers={'Retry-After': str(RATE_WINDOW)})
    hits.append(stamp); _recent[user_id] = hits


class Question(BaseModel):
    question: str=Field(min_length=1,max_length=2000)
    document_ids: list[str]=Field(default_factory=list,max_length=100)


def authorize(credentials, wid, body):
    with transaction() as db:
        user=actor(db,credentials); throttle(user['id']); space=workspace(db,user['id'],wid)
        for did in body.document_ids:
            if document(db,user['id'],did,'chat')['workspace_id']!=wid: raise HTTPException(404,'Document unavailable')
        sql=("SELECT c.id,c.document_id,c.page_number,c.chunk_text,c.embedding_json,d.filename FROM document_chunks c "
             "JOIN documents d ON d.id=c.document_id AND d.published_generation=c.generation "
             "WHERE c.firm_id=? AND c.workspace_id=? AND d.firm_id=? AND d.workspace_id=? AND d.status='ready'")
        args=[space['firm_id'],wid,space['firm_id'],wid]
        if body.document_ids:
            sql+=' AND c.document_id IN ('+','.join('?' for _ in body.document_ids)+')'; args.extend(body.document_ids)
        rows=db.all(sql,args)
        pending=db.one("SELECT COUNT(*) AS n FROM documents WHERE workspace_id=? AND status IN ('queued','processing')",(wid,))['n']
    return user,space,rows,pending


def respond(user, space, wid, body, rows, pending):
    start=time.monotonic(); settings=get_settings(); provider=get_provider()
    key=cache.make_key(space['firm_id'],wid,user['id'],space['role'],space['index_version'],sorted(set(body.document_ids)),
                       ' '.join(body.question.lower().split()),PIPELINE,provider.name,getattr(provider,'model',None),provider.embedding_model)
    result=cache.get(key); hit=result is not None
    limitations=[]
    if not hit:
        query_vector=None
        if any(r['embedding_json'] for r in rows):
            try: query_vector=provider.embed([body.question],task='query')[0]
            except ProviderError: limitations.append('Semantic search unavailable; keyword search only.')
        ranked=search(body.question,rows,query_vector,provider.embedding_model,settings.retrieval_top_k,
                      min_vector_score=0.55 if provider.name=='gemini' else 0.3)
        result=answer(provider,body.question,ranked)
        result['limitations']=limitations+result['limitations']
        result['retrieval']=[{'chunk_id':r['id'],'document_id':r['document_id'],'page_number':r['page_number'],
                              'score':r['score'],'lexical':r['lexical'],'semantic':r['semantic']} for r in ranked]
        if not limitations: cache.put(key,result)
    result=dict(result)
    if pending: result['limitations']=result['limitations']+[f'{pending} document(s) are still processing and are not searchable yet.']
    result.update(index_version=space['index_version'],
                  retrieval_metadata={'cache_hit':hit,'duration_ms':round((time.monotonic()-start)*1000,2),
                                      'provider':provider.name,'candidate_chunks':len(rows),'pipeline':PIPELINE})
    return result


@router.post('/workspaces/{wid}/chat')
async def chat(wid:str, body:Question, credentials:Bearer):
    user,space,rows,pending=await run_in_threadpool(authorize,credentials,wid,body)
    result=await run_in_threadpool(respond,user,space,wid,body,rows,pending)
    def save():
        with transaction() as db:
            db.run('INSERT INTO search_history VALUES (?,?,?,?,?,?)',(new_id(),user['id'],wid,body.question,json.dumps(result),now()))
    await run_in_threadpool(save)
    return result

@router.get('/workspaces/{wid}/history')
def history(wid:str,user:Actor,db:DB):
    workspace(db,user['id'],wid)
    return [{'question':r['question'],'response':json.loads(r['response'])} for r in db.all('SELECT question,response FROM search_history WHERE user_id=? AND workspace_id=? ORDER BY created_at DESC,id DESC LIMIT 50',(user['id'],wid))]

@router.get('/documents/{did}/citations/{page}')
def citation(did:str,page:int,user:Actor,db:DB):
    doc=document(db,user['id'],did,'citation')
    row=db.one('SELECT transcription FROM document_pages WHERE document_id=? AND generation=? AND page_number=?',(did,doc['published_generation'],page)) if doc['status']=='ready' else None
    if not row: raise HTTPException(404,'Page unavailable')
    return {'document_id':did,'page_number':page,'text':row['transcription']}
