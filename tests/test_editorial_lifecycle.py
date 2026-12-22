import json,tempfile,unittest
from pathlib import Path
from her_platform.editorial import EditorialLifecycle,EditorialError
class EditorialLifecycleTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.d=Path(self.tmp.name)
  for i in range(1,5): (self.d/f'slide-{i}.jpg').write_bytes(f'fake-jpeg-{i}'.encode())
  data={'schema_version':'1.0','content_id':'HER-TEST','revision':1,'pillar':'heritage','editorial':{'title':'Test','central_thesis':'A defensible thesis','summary':'Summary'},'sources':[{'source_id':'S1','title':'Primary source','url':'https://example.org'}],'claims':[{'claim_id':'C1','text':'Supported statement','source_ids':['S1'],'status':'supported'}],'slides':[{'slide_number':i,'headline':f'Slide {i}','body':'Body','claim_ids':['C1'],'asset':f'slide-{i}.jpg'} for i in range(1,5)]}
  (self.d/'content.json').write_text(json.dumps(data)); self.life=EditorialLifecycle(self.d)
 def tearDown(self): self.tmp.cleanup()
 def test_valid_content(self): self.assertEqual([],self.life.validate())
 def test_unmapped_claim_blocked(self):
  d=self.life.load_content(); d['claims'][0]['source_ids']=['BAD']; (self.d/'content.json').write_text(json.dumps(d)); self.assertTrue(any('unknown source' in e for e in self.life.validate()))
 def test_needs_review_blocked(self):
  d=self.life.load_content(); d['claims'][0]['status']='needs_review'; (self.d/'content.json').write_text(json.dumps(d)); self.assertTrue(any('needs review' in e for e in self.life.validate()))
 def test_approval_order_and_freeze(self):
  self.life.approve_content('editor')
  visuals=self.d/'rendered'; visuals.mkdir()
  for i in range(1,5): (visuals/f'slide-{i}.jpg').write_bytes(f'rendered-{i}'.encode())
  self.life.approve_visual('reviewer',visual_dir=visuals); self.assertTrue(self.life.verify_frozen(visuals)); (visuals/'slide-1.jpg').write_bytes(b'changed'); self.assertFalse(self.life.verify_frozen(visuals))
 def test_cannot_approve_invalid_content(self):
  d=self.life.load_content(); d['claims'][0]['source_ids']=[]; (self.d/'content.json').write_text(json.dumps(d))
  with self.assertRaises(EditorialError): self.life.approve_content('editor')
 def test_visual_requires_content_approval(self):
  with self.assertRaises(EditorialError): self.life.approve_visual('reviewer',visual_dir=self.d)
 def test_reject(self): self.assertEqual('rejected',self.life.reject('editor','Needs stronger source')['status'])
 def test_revision_mismatch_requires_new_lifecycle(self):
  self.life.approve_content('editor'); d=self.life.load_content(); d['revision']=2; (self.d/'content.json').write_text(json.dumps(d))
  with self.assertRaises(EditorialError): self.life.status()
 def test_incomplete_one_slide_package_blocked(self):
  d=self.life.load_content(); d['slides']=d['slides'][:1]; (self.d/'content.json').write_text(json.dumps(d))
  self.assertTrue(any('exactly 4 slides' in e for e in self.life.validate()))
  with self.assertRaises(EditorialError): self.life.approve_content('editor')
 def test_visual_approval_requires_all_four_ordered_slides(self):
  self.life.approve_content('editor'); visuals=self.d/'rendered'; visuals.mkdir(); (visuals/'slide-1.jpg').write_bytes(b'only-one')
  with self.assertRaises(EditorialError): self.life.approve_visual('reviewer',visual_dir=visuals)
 def test_slide_order_enforced(self):
  d=self.life.load_content(); d['slides'][0]['slide_number']=2; (self.d/'content.json').write_text(json.dumps(d)); self.assertTrue(any('contiguous' in e for e in self.life.validate()))
if __name__=='__main__': unittest.main()
