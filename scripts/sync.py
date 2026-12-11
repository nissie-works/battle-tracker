"""Reliable Buffer metrics import for battle-tracker."""
import csv,datetime as dt,io,json,re,subprocess,sys
from pathlib import Path
REPO="nissie-works/shorts-factory"; ROOT=Path(__file__).resolve().parent.parent
VIDEOS=ROOT/"data/videos.json"; OVERRIDES=ROOT/"data/overrides.json"
MAX_AGE=dt.timedelta(hours=24)
METRICS=["views","avg_view_pct","likes","comments","comments_with_pick","shares","tt_shares","ig_shares","tt_views","tt_watch_s","tt_likes","tt_comments","tt_picks","ig_views","ig_watch_s","ig_likes","ig_comments","ig_picks"]
PFX={"youtube":"yt","tiktok":"tt","instagram":"ig"}
FIELDS={"yt":{"views":"views","reactions":"likes","comments":"comments","shares":"shares"},"tt":{"views":"tt_views","averageTimeWatched":"tt_watch_s","reactions":"tt_likes","comments":"tt_comments","shares":"tt_shares"},"ig":{"views":"ig_views","averageTimeWatched":"ig_watch_s","reactions":"ig_likes","comments":"ig_comments","shares":"ig_shares"}}
def gh(*args): return subprocess.check_output(["gh","api",*args])
def parse_time(v):
 if not v:return None
 try:
  x=dt.datetime.fromisoformat(str(v).strip().replace("Z","+00:00"))
  return x.astimezone(dt.timezone.utc) if x.tzinfo else None
 except (TypeError,ValueError):return None
def iso_now():return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def metrics_freshness(data,now=None):
 if not isinstance(data,dict):return "invalid",None
 fetched=parse_time(data.get("fetched_at"))
 if fetched is None:return "invalid",None
 age=(now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)-fetched
 if age<dt.timedelta(0):return "invalid",fetched
 if age>MAX_AGE:return "stale",fetched
 return "fresh",fetched
def id_of(title):
 h=5381
 for c in title:h=((h*33)^ord(c))&0xFFFFFFFF
 chars,out="0123456789abcdefghijklmnopqrstuvwxyz",""
 while True:
  out=chars[h%36]+out;h//=36
  if not h:return "v"+out
def releases():return json.loads(gh("--paginate",f"repos/{REPO}/releases?per_page=100"))
def asset(rel,name):
 a=next((x for x in rel.get("assets",[]) if x.get("name")==name),None)
 return gh(f"repos/{REPO}/releases/assets/{a['id']}","-H","Accept: application/octet-stream").decode() if a else None
def from_release(rel,videos):
 tag=rel["tag_name"];raw,sheet=asset(rel,"tracking.csv"),asset(rel,"upload_sheet.md")
 if not raw:return
 fence=chr(96)*3;rx=re.compile(r"\*\*(Title|Description|Tags)\*\*\s*"+re.escape(fence)+r"\n([\s\S]*?)\n"+re.escape(fence));texts={}
 for sec in re.split(r"^## ",sheet or "",flags=re.M)[1:]:
  f=re.search(r"\S+\.mp4",sec.split("\n")[0])
  if f:texts[f.group(0)]=dict(rx.findall(sec))
 for i,row in enumerate(csv.DictReader(io.StringIO(raw))):
  m=re.search(r"battle_(\d{8})T\d+Z_(\d{2})_",row["file"]);t=texts.get(row["file"],{});vid=id_of(row["title"]);old=videos.get(vid,{});d=dict(old)
  d.update({"id":vid,"n":int(m.group(2)) if m else i+1,"batch":tag.split("-")[1] if tag.count("-")>=2 else (m.group(1) if m else ""),"hook":row.get("hook") or "classic","release":tag,"file":row["file"]})
  for k in ["preset","title","A","B","favorite_win_rate","winner","upset","comeback","turns","duration_s"]:d[k]=str(row.get(k,"")).lower() if k in ("upset","comeback") else row.get(k,"")
  d["description"]=t.get("Description",old.get("description",""));d["tags"]=t.get("Tags",old.get("tags",""));d["posted_at"]=(row.get("posted_at") or old.get("posted_at") or "").replace(" ","T")[:16]
  for k in METRICS:
   if not str(old.get(k,"") or "") and row.get(k):d[k]=row[k]
   else:d.setdefault(k,"")
  videos[vid]=d
def _id_matches(pid,service,videos):
 return [v for v in videos.values() if isinstance(v.get("buffer_post_ids"),dict) and str(v["buffer_post_ids"].get(service,""))==pid]
def _title_matches(title,videos):return [v for v in videos.values() if str(v.get("title",""))==title]
def _write_values(video,prefix,values):
 for src,dst in FIELDS[prefix].items():
  v=values.get(src)
  if v is None:continue
  cur=str(video.get(dst,"") or "")
  if (v or 0)>0 or cur=="":video[dst]=str(round(v,2) if isinstance(v,float) else v)
def apply_metrics(data,videos,now=None):
 status,_=metrics_freshness(data,now)
 if status!="fresh":
  print(f"metrics_status={status}; metrics not applied");return 0,status,data.get("fetched_at") if isinstance(data,dict) else None
 posts=data.get("posts")
 if not isinstance(posts,list):return 0,"invalid",data.get("fetched_at")
 now=(now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc);count=0
 for p in posts:
  if not isinstance(p,dict):print("WARN invalid post entry");continue
  service=p.get("service");prefix=PFX.get(service)
  if not prefix:print(f"WARN unsupported service {service!r}");continue
  pid=str(p.get("post_id") or "").strip();title=str(p.get("title") or "");hits=_id_matches(pid,service,videos) if pid else []
  if len(hits)>1:print(f"WARN duplicate post_id={pid!r}; skipped");continue
  if hits:d=hits[0]
  else:
   hits=_title_matches(title,videos)
   if len(hits)!=1:print(f"WARN {'no exact title' if not hits else 'ambiguous title'} match for {service}: {title!r}");continue
   d=hits[0]
   if pid:
    ids=d.setdefault("buffer_post_ids",{})
    if not isinstance(ids,dict) or (ids.get(service) and str(ids[service])!=pid):print(f"WARN conflicting post_id for {d.get('id')}");continue
    ids[service]=pid
   else:print(f"WARN post_id missing; title-only match: {title!r}")
  due=parse_time(p.get("due_at"))
  if due is None:d.setdefault("metrics_status",{})[service]="unknown";print(f"WARN invalid due_at for {pid!r}");continue
  if due>now:d.setdefault("metrics_status",{})[service]="not_published";print(f"skip not_published {service} {pid!r}");continue
  values=p.get("metrics") or {}
  if not isinstance(values,dict):d.setdefault("metrics_status",{})[service]="unknown";continue
  try:views_ok=values.get("views") is not None and float(values["views"])>0
  except (TypeError,ValueError):views_ok=False
  if not views_ok:d.setdefault("metrics_status",{})[service]="pending";print(f"skip views=0 {service} {pid!r}");continue
  raw_at=p.get("metrics_updated_at");updated=parse_time(raw_at);key=f"{prefix}_metrics_at";old_at=parse_time(d.get(key))
  if updated and old_at and updated<=old_at:d.setdefault("metrics_status",{})[service]="available";print(f"skip old timestamp {service} {pid!r}");continue
  if not updated:print(f"WARN metrics_updated_at unknown; applying values without timestamp {pid!r}")
  _write_values(d,prefix,values)
  if updated:d[key]=updated.isoformat().replace("+00:00","Z")
  d.setdefault("metrics_status",{})[service]="available";count+=1
 return count,status,data.get("fetched_at")
def load_overrides():return json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
def apply_overrides(videos,overrides):
 for vid,fields in overrides.items():
  if vid in videos or "title" in fields:videos.setdefault(vid,{"id":vid}).update(fields)
def main():
 state=json.loads(VIDEOS.read_text()) if VIDEOS.exists() else {"videos":{}};videos=state.get("videos",{});rels=releases()
 for rel in sorted((r for r in rels if r.get("tag_name","").startswith("battle-2")),key=lambda r:r["tag_name"]):from_release(rel,videos)
 overrides=load_overrides();apply_overrides(videos,overrides);mrel=next((r for r in rels if r.get("tag_name")=="battle-metrics"),None);data=None
 metrics_invalid=False
 if mrel:
  try:
   raw=asset(mrel,"metrics.json");data=json.loads(raw) if raw else None
  except (json.JSONDecodeError,UnicodeDecodeError) as e:
   metrics_invalid=True;print(f"WARN invalid metrics.json: {e}")
 if not mrel or (data is None and not metrics_invalid):count,status,fetched=0,"missing",None
 elif metrics_invalid:count,status,fetched=0,"invalid",None
 else:count,status,fetched=apply_metrics(data,videos)
 apply_overrides(videos,overrides)
 state={"updated_at":iso_now(),"metrics_fetched_at":fetched,"metrics_status":status,"metrics_release":mrel.get("tag_name") if mrel else None,"videos":videos}
 VIDEOS.parent.mkdir(exist_ok=True);VIDEOS.write_text(json.dumps(state,ensure_ascii=False,indent=1,sort_keys=True)+"\n")
 print(f"videos={len(videos)} metric_posts_applied={count} metrics_status={status} metrics_fetched_at={fetched}")
if __name__=="__main__":sys.exit(main())
