import ast, datetime, json, pathlib, tempfile, unittest
from unittest.mock import Mock
# Execute the actual production fetch function without importing Google credentials.
path = pathlib.Path(__file__).with_name('analytics.py')
node = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'fetch')
class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = pathlib.Path(self.tmp.name); (self.p/'014').mkdir(); self.f=self.p/'014'/'metrics.json'
        self.query=Mock(); self.ctx=dict(P=self.p,WINDOW='api-d2',datetime=datetime,json=json,query=self.query,episode=lambda _:dict(published='2026-12-01',youtube_id='abcdefghijk'))
        exec(compile(ast.Module(body=[node], type_ignores=[]),str(path),'exec'),self.ctx)
    def fetch(self):return self.ctx['fetch'](None,'014')
    def test_missing_rows_no_record_or_traffic_request(self):
        self.query.return_value={}; self.assertFalse(self.fetch()); self.assertFalse(self.f.exists()); self.assertEqual(self.query.call_count,1)
    def test_null_row_preserves_previous_record(self):
        self.f.write_text('[{"window":"48h","views":123}]'); before=self.f.read_bytes(); self.query.return_value={'rows':[[None,0,0,0,0]]}; self.assertFalse(self.fetch()); self.assertEqual(self.f.read_bytes(),before)
    def test_real_zero_not_lost(self):
        self.query.side_effect=[{'rows':[[0,0,0,0,0]]},{'rows':[['OTHER',0]]}]; self.assertTrue(self.fetch()); result=json.loads(self.f.read_text())[0]; self.assertEqual(result['views'],0); self.assertEqual(result['feed'],0)
    def test_delayed_data_retry_and_missing_traffic(self):
        self.query.side_effect=[{'rows':[]},{'rows':[[123,10,21,40.4,2]]},{'rows':[]}]; self.assertFalse(self.fetch()); self.assertTrue(self.fetch()); result=json.loads(self.f.read_text())[0]; self.assertEqual(result['views'],123); self.assertNotIn('feed',result)
if __name__=='__main__': unittest.main()
