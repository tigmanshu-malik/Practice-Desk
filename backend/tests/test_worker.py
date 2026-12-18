from pathlib import Path
from test_phase3 import PhaseThree
from app.worker import run_once
from app.db import transaction

class WorkerChecks(PhaseThree):
    def test_real_fixture_search(self):
        p=next(Path('../fixtures').rglob('01_steel_tax_invoice.pdf'))
        with transaction() as db: db.run("UPDATE processing_jobs SET status='parked' WHERE status IN ('queued','processing')")
        item=self.send((p.name,p.read_bytes())).json()['items'][0]
        path='/api/v1/documents/'+item['document_id']
        while run_once(): pass
        self.assertEqual(self.owner.get(path+'/status').json()['status'],'ready')
        self.assertTrue(self.owner.get(path+'/extraction').json()['pages'])
        chat='/api/v1/workspaces/'+self.w+'/chat'
        self.assertTrue(self.owner.post(chat,json={'question':'steel'}).json()['citations'])
        self.assertEqual(self.owner.post(chat,json={'question':'zzzzunfindable'}).json()['answer_status'],'not_found')
        other,_=self.signup('outsider')
        self.assertEqual(other.post(chat,json={'question':'steel'}).status_code,404)
