from pathlib import Path
from test_phase3 import PhaseThree
from app.worker import run_once
from app.structured import structured
from app.db import transaction

class LocalFeatures(PhaseThree):
    def test_cache_history_citations(self):
        p=next(Path('../fixtures').rglob('01_steel_tax_invoice.pdf'))
        with transaction() as db: db.run("UPDATE processing_jobs SET status='parked' WHERE status IN ('queued','processing')")
        did=self.send((p.name,p.read_bytes())).json()['items'][0]['document_id']
        self.assertTrue(run_once())
        while run_once(): pass
        base='/api/v1/workspaces/'+self.w
        q={'question':'steel'}
        first=self.owner.post(base+'/chat',json=q).json(); second=self.owner.post(base+'/chat',json=q).json()
        self.assertFalse(first['retrieval_metadata']['cache_hit']); self.assertTrue(second['retrieval_metadata']['cache_hit'])
        self.assertEqual(len(self.owner.get(base+'/history').json()),2)
        url='/api/v1/documents/'+did+'/citations/1'
        self.assertEqual(self.owner.get(url).status_code,200)
        outsider,_=self.signup('outsider'); self.assertEqual(outsider.get(url).status_code,404)
        self.assertEqual(outsider.get(base+'/history').status_code,404)
        self.assertFalse(self.owner.post(base+'/chat',json={**q,'document_ids':[did]}).json()['retrieval_metadata']['cache_hit'])

def test_decimal_and_missing():
    p={'page_number':1,'transcription':'SUPPLIER\nLegal name: Example\nGSTIN: ABC\nBUYER\nGSTIN: XYZ','tables':[[['Description','Qty','Rate','Amount'],['A','2','3.10','6.00'],['B','1','','']]]}
    r=structured([p],'d'); assert r['fields']['vendor_gstin']['value']=='ABC'; assert r['line_items'][1]['amount'] is None; assert r['calculated_line_total'] is None; assert r['warnings']
