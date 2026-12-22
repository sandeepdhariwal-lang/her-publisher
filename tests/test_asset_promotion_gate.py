import json, tempfile, unittest
from pathlib import Path
from her_platform.editorial import EditorialLifecycle, EditorialError

class PromotionGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.d=Path(self.tmp.name)
        (self.d/'source.jpg').write_bytes(b'source')
        data={'schema_version':'1.0','content_id':'HER-GATE','revision':3,'pillar':'heritage',
          'editorial':{'title':'Title','central_thesis':'Thesis','summary':'Summary'},
          'sources':[{'source_id':'S1','title':'Source','url':'https://example.org'}],
          'claims':[{'claim_id':'C1','text':'Claim','source_ids':['S1'],'status':'supported'}],
          'slides':[{'slide_number':i,'headline':f'H{i}','body':'B','claim_ids':['C1'],'asset':'source.jpg'} for i in range(1,5)]}
        (self.d/'content.json').write_text(json.dumps(data))
        self.visuals=self.d/'ready_slides'; self.visuals.mkdir()
        for i in range(1,5): (self.visuals/f'slide-{i}.jpg').write_bytes(f'final-render-{i}'.encode())
        self.life=EditorialLifecycle(self.d)
    def tearDown(self): self.tmp.cleanup()
    def test_not_promotable_before_approval(self):
        self.assertFalse(self.life.verify_frozen(self.visuals))
    def test_content_approval_not_enough(self):
        self.life.approve_content('editor')
        self.assertFalse(self.life.verify_frozen(self.visuals))
    def test_visual_approval_enables_exact_snapshot(self):
        self.life.approve_content('editor')
        self.life.approve_visual('reviewer',visual_dir=self.visuals)
        self.assertTrue(self.life.verify_frozen(self.visuals))
    def test_mutated_render_is_blocked(self):
        self.life.approve_content('editor')
        self.life.approve_visual('reviewer',visual_dir=self.visuals)
        (self.visuals/'slide-1.jpg').write_bytes(b'changed')
        self.assertFalse(self.life.verify_frozen(self.visuals))
    def test_mutated_content_is_blocked(self):
        self.life.approve_content('editor')
        self.life.approve_visual('reviewer',visual_dir=self.visuals)
        data=self.life.load_content(); data['editorial']['title']='Altered'
        (self.d/'content.json').write_text(json.dumps(data))
        self.assertFalse(self.life.verify_frozen(self.visuals))
if __name__=='__main__': unittest.main()
