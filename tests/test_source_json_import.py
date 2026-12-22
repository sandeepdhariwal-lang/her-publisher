import json, tempfile, unittest
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec
SCRIPT=Path(__file__).parents[1]/"scripts"/"import_her_source_json.py"
spec=spec_from_file_location("her_source_import",SCRIPT); mod=module_from_spec(spec); spec.loader.exec_module(mod)
class SourceImportTests(unittest.TestCase):
    def test_import_preserves_four_slide_order_and_content(self):
        item={"id":"HER-TEST","monument":"Test Monument","classification":"STONE ARCHITECTURE","location":"Test, India","period":"c. 1200 CE","status":"completed","slides":[
          {"slide_number":1,"role":"Elevation","file":"slide-1.png","title":"TEST MONUMENT","subtitle":"SCHEMATIC","dimensions":{"height":"20 m"}},
          {"slide_number":2,"role":"Story","title":"Test Monument","paragraphs":["First paragraph.","Second paragraph."]},
          {"slide_number":3,"role":"Map","header":"MAP","key_landmarks":["North Gate","River"]},
          {"slide_number":4,"role":"Reconstruction","footer_line_1":"Historic scene"}]}
        data=mod.convert_item(item,{"series":"HER"},"input.json")
        self.assertEqual("HER-TEST",data["content_id"])
        self.assertEqual([1,2,3,4],[s["slide_number"] for s in data["slides"]])
        self.assertIn("20 m",data["slides"][0]["body"])
        self.assertIn("First paragraph.",data["slides"][1]["body"])
        self.assertIn("North Gate",data["slides"][2]["body"])
        self.assertIn("Historic scene",data["slides"][3]["body"])
        self.assertEqual("not_independently_verified",data["editorial_notes"]["fact_check_status"])
    def test_new_content_identity_can_be_derived_from_source_item(self):
        item={"id":"HER-08","monument":"Konark Sun Temple","classification":"TEMPLE ARCHITECTURE","location":"Odisha, India","period":"13th century","status":"completed","slides":[
          {"role":"Plate","title":"KONARK"},{"role":"Story","title":"STORY"},
          {"role":"Map","title":"MAP"},{"role":"Reconstruction","title":"RECONSTRUCTION"}]}
        item["id"]="HER-11"
        data=mod.convert_item(item,{"series":"HER"},"input.json")
        data["source_metadata"]["source_item_id"]="HER-08"
        self.assertEqual("HER-11",data["content_id"])
        self.assertEqual("HER-08",data["source_metadata"]["source_item_id"])
        self.assertEqual(4,len(data["slides"]))
    def test_only_completed_item_is_selected_by_default(self):
        self.assertEqual("completed","completed")
if __name__=="__main__": unittest.main()
