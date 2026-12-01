import ast, datetime, json, pathlib, tempfile, unittest
from unittest.mock import Mock
# Execute the actual production fetch function without importing Google credentials.
path = pathlib.Path(__file__).with_name('analytics.py')
nodes = [n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name in ('fetch', 'enrich_existing')]
class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = pathlib.Path(self.tmp.name); (self.p/'014').mkdir(); self.f=self.p/'014'/'metrics.json'
        self.query=Mock(); self.ctx=dict(P=self.p,WINDOW='api-d2',datetime=datetime,json=json,query=self.query,episode=lambda _:dict(published='2026-12-01',youtube_id='abcdefghijk'))
        exec(compile(ast.Module(body=nodes, type_ignores=[]),str(path),'exec'),self.ctx)
    def fetch(self):return self.ctx['fetch'](None,'014')
    def test_missing_rows_no_record_or_traffic_request(self):
        self.query.return_value={}; self.assertFalse(self.fetch()); self.assertFalse(self.f.exists()); self.assertEqual(self.query.call_count,1)
    def test_null_row_preserves_previous_record(self):
        self.f.write_text('[{"window":"48h","views":123}]'); before=self.f.read_bytes(); self.query.return_value={'rows':[[None,0,0,0,0]]}; self.assertFalse(self.fetch()); self.assertEqual(self.f.read_bytes(),before)
    def test_real_zero_not_lost(self):
        self.query.side_effect=[{'rows':[[0,0,0,0,0]]},{'rows':[['OTHER',0]]}]; self.assertTrue(self.fetch()); result=json.loads(self.f.read_text())[0]; self.assertEqual(result['views'],0); self.assertEqual(result['feed'],0)
    def test_delayed_data_retry_and_missing_traffic(self):
        self.query.side_effect=[{'rows':[]},{'rows':[[123,10,21,40.4,2]]},{'rows':[]}]; self.assertFalse(self.fetch()); self.assertTrue(self.fetch()); result=json.loads(self.f.read_text())[0]; self.assertEqual(result['views'],123); self.assertNotIn('feed',result)
    def test_same_views_different_engagement(self):
        def collect(engaged, shares):
            self.query.side_effect=[{'rows':[[1000,10,20,50,0]]},{'rows':[['SHORTS',900]]},{'rows':[[engaged,shares]]}]
            self.assertTrue(self.fetch())
            return json.loads(self.f.read_text())[0]
        a=collect(100,0); b=collect(600,12)
        self.assertEqual(a['views'],b['views'])
        self.assertEqual((a['engaged_views'],a['shares']),(100,0))
        self.assertEqual((b['engaged_views'],b['shares']),(600,12))
    def test_optional_error_does_not_destroy_base(self):
        self.query.side_effect=[{'rows':[[123,10,21,40.4,2]]},{'rows':[]},RuntimeError('403')]
        self.assertTrue(self.fetch())
        rec=json.loads(self.f.read_text())[0]
        self.assertEqual(rec['views'],123)
        self.assertNotIn('engaged_views',rec)
        self.assertNotIn('shares',rec)
    def test_optional_null_distinct_from_zero(self):
        self.query.side_effect=[{'rows':[[123,10,21,40.4,2]]},{'rows':[]},{'rows':[[None,0]]}]
        self.assertTrue(self.fetch())
        rec=json.loads(self.f.read_text())[0]
        self.assertNotIn('engaged_views',rec)
        self.assertEqual(rec['shares'],0)
    def test_backfill_preserves_base_and_existing_optional(self):
        prev={'window':'api-d2','views':123,'recorded':'2026-12-04','shares':0}
        self.f.write_text(json.dumps([prev]))
        self.query.return_value={'rows':[[60,9]]}
        self.assertTrue(self.ctx['enrich_existing'](None,'014'))
        rec=json.loads(self.f.read_text())[0]
        self.assertEqual(rec['views'],123)
        self.assertEqual(rec['recorded'],'2026-12-04')
        self.assertEqual(rec['shares'],0)
        self.assertEqual(rec['engaged_views'],60)
        self.assertFalse(self.ctx['enrich_existing'](None,'014'))
        self.assertEqual(self.query.call_count,1)
    def test_backfill_missing_keeps_record(self):
        self.f.write_text('[{"window":"api-d2","views":123}]')
        before=self.f.read_bytes()
        self.query.return_value={'rows':[]}
        self.assertFalse(self.ctx['enrich_existing'](None,'014'))
        self.assertEqual(self.f.read_bytes(),before)
    def test_refresh_preserves_previously_observed_metrics(self):
        self.f.write_text('[{"window":"api-d2","views":123,"engaged_views":60,"shares":2}]')
        self.query.side_effect=[{'rows':[[124,10,21,40.4,2]]},{'rows':[]},{'rows':[]}]
        self.assertTrue(self.fetch())
        rec=json.loads(self.f.read_text())[0]
        self.assertEqual((rec['views'],rec['engaged_views'],rec['shares']),(124,60,2))
if __name__=='__main__': unittest.main()
