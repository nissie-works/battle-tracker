import datetime as dt
import unittest
from scripts.sync import apply_metrics,metrics_freshness
NOW=dt.datetime(2026,12,11,1,0,tzinfo=dt.timezone.utc)
def doc(posts,at="2026-12-11T00:30:00Z"):return {"fetched_at":at,"posts":posts}
def post(pid="p1",title="A vs B",due="2026-12-10T23:00:00Z",views=10,updated="2026-12-11T00:20:00Z"):
 return {"service":"youtube","post_id":pid,"title":title,"due_at":due,"metrics":{"views":views,"reactions":2,"comments":1,"shares":0},"metrics_updated_at":updated}
class SyncTests(unittest.TestCase):
 def setUp(self):self.v={"v1":{"id":"v1","title":"A vs B","views":"3"}}
 def test_freshness(self):
  self.assertEqual(metrics_freshness(doc([]),NOW)[0],"fresh")
  self.assertEqual(metrics_freshness(doc([],"2026-12-09T23:59:00Z"),NOW)[0],"stale")
  self.assertEqual(metrics_freshness(doc([],"2026-12-11T02:00:00Z"),NOW)[0],"invalid")
  self.assertEqual(metrics_freshness(doc([],"bad"),NOW)[0],"invalid")
 def test_stale_not_applied(self):
  self.assertEqual(apply_metrics(doc([post()],"2026-12-09T00:00:00Z"),self.v,NOW)[0],0);self.assertEqual(self.v["v1"]["views"],"3")
 def test_initial_title_then_saved_id(self):
  apply_metrics(doc([post()]),self.v,NOW);self.assertEqual(self.v["v1"]["buffer_post_ids"]["youtube"],"p1")
  self.v["v1"]["title"]="renamed";self.assertEqual(apply_metrics(doc([post(title="old",views=20,updated="2026-12-11T00:40:00Z")]),self.v,NOW)[0],1)
  self.assertEqual(self.v["v1"]["views"],"20")
 def test_ambiguous_and_partial_title_rejected(self):
  self.v["v2"]={"id":"v2","title":"A vs B"};self.assertEqual(apply_metrics(doc([post()]),self.v,NOW)[0],0)
  self.v={"v1":{"id":"v1","title":"A vs B (extended)"}};self.assertEqual(apply_metrics(doc([post()]),self.v,NOW)[0],0)
 def test_future_due_not_published(self):
  self.assertEqual(apply_metrics(doc([post(due="2026-12-11T02:00:00Z")]),self.v,NOW)[0],0)
  self.assertEqual(self.v["v1"]["metrics_status"]["youtube"],"not_published")
 def test_zero_views_skipped(self):
  self.assertEqual(apply_metrics(doc([post(views=0)]),self.v,NOW)[0],0);self.assertEqual(self.v["v1"]["views"],"3")
 def test_missing_updated_at_applies_without_changing_timestamp(self):
  self.v["v1"]["yt_metrics_at"]="2026-12-10T20:00:00Z"
  self.assertEqual(apply_metrics(doc([post(views=25,updated=None)]),self.v,NOW)[0],1)
  self.assertEqual(self.v["v1"]["views"],"25");self.assertEqual(self.v["v1"]["yt_metrics_at"],"2026-12-10T20:00:00Z")
 def test_old_timestamp_does_not_roll_back(self):
  self.v["v1"]["yt_metrics_at"]="2026-12-11T00:25:00Z"
  self.assertEqual(apply_metrics(doc([post(updated="2026-12-11T00:20:00Z")]),self.v,NOW)[0],0);self.assertEqual(self.v["v1"]["views"],"3")
 def test_zero_metric_does_not_overwrite_positive(self):
  self.v["v1"]["likes"]="9";p=post();p["metrics"]["reactions"]=0;apply_metrics(doc([p]),self.v,NOW);self.assertEqual(self.v["v1"]["likes"],"9")
if __name__=="__main__":unittest.main()
