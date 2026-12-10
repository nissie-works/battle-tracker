"""shorts-factory の Release（動画の台帳）と Buffer の数字を data/videos.json に取り込む。

  GH_TOKEN=<shorts-factory を読めるトークン> python3 scripts/sync.py

- battle-* の Release の tracking.csv / upload_sheet.md から動画を追加・更新する
- Release battle-metrics の metrics.json（Buffer）から数字を入れる
- data/overrides.json（メモ・中止・手動の投稿日時など）を最後に上書きする
- 数字は「0 でない値」か「まだ空」のときだけ書く（Buffer は 0 を返すことがあるため）
"""
import csv, io, json, re, subprocess, sys, datetime as dt
from pathlib import Path

REPO = "nissie-works/shorts-factory"
ROOT = Path(__file__).resolve().parent.parent
VIDEOS = ROOT / "data" / "videos.json"
OVERRIDES = ROOT / "data" / "overrides.json"
METRICS = ["views", "avg_view_pct", "likes", "comments", "comments_with_pick", "shares", "tt_shares", "ig_shares",
           "tt_views", "tt_watch_s", "tt_likes", "tt_comments", "tt_picks",
           "ig_views", "ig_watch_s", "ig_likes", "ig_comments", "ig_picks"]
PFX = {"youtube": "yt", "tiktok": "tt", "instagram": "ig"}
FIELDS = {
    "yt": {"views": "views", "reactions": "likes", "comments": "comments", "shares": "shares"},
    "tt": {"views": "tt_views", "averageTimeWatched": "tt_watch_s", "reactions": "tt_likes",
           "comments": "tt_comments", "shares": "tt_shares"},
    "ig": {"views": "ig_views", "averageTimeWatched": "ig_watch_s", "reactions": "ig_likes",
           "comments": "ig_comments", "shares": "ig_shares"},
}


def gh(*args):
    return subprocess.check_output(["gh", "api", *args])


def id_of(t):
    h = 5381
    for c in t:
        h = ((h * 33) ^ ord(c)) & 0xFFFFFFFF
    d, s = "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while True:
        s = d[h % 36] + s
        h //= 36
        if not h:
            return "v" + s


def releases():
    out = json.loads(gh("--paginate", f"repos/{REPO}/releases?per_page=100"))
    return out


def asset(rel, name):
    a = next((a for a in rel["assets"] if a["name"] == name), None)
    if not a:
        return None
    return gh(f"repos/{REPO}/releases/assets/{a['id']}", "-H", "Accept: application/octet-stream").decode()


def from_release(rel, videos):
    tag = rel["tag_name"]
    csv_text, sheet = asset(rel, "tracking.csv"), asset(rel, "upload_sheet.md")
    if not csv_text:
        return
    texts = {}
    for sec in re.split(r"^## ", sheet or "", flags=re.M)[1:]:
        f = re.search(r"\S+\.mp4", sec.split("\n")[0])
        blk = dict(re.findall(r"\*\*(Title|Description|Tags)\*\*\s*```\n([\s\S]*?)\n```", sec))
        if f:
            texts[f.group(0)] = blk
    for i, r in enumerate(csv.DictReader(io.StringIO(csv_text))):
        m = re.search(r"battle_(\d{8})T\d+Z_(\d{2})_", r["file"])
        t = texts.get(r["file"], {})
        vid = id_of(r["title"])
        old = videos.get(vid, {})
        doc = dict(old)
        doc.update({"id": vid, "n": int(m.group(2)) if m else i + 1,
                    "batch": tag.split("-")[1] if tag.count("-") >= 2 else (m.group(1) if m else ""),
                    "hook": r.get("hook") or "classic", "release": tag, "file": r["file"]})
        for k in ["preset", "title", "A", "B", "favorite_win_rate", "winner", "upset", "comeback", "turns", "duration_s"]:
            doc[k] = str(r.get(k, "")).lower() if k in ("upset", "comeback") else r.get(k, "")
        doc["description"] = t.get("Description", old.get("description", ""))
        doc["tags"] = t.get("Tags", old.get("tags", ""))
        # 予約時刻は最新のReleaseが正（作り直しで変わるため）
        doc["posted_at"] = (r.get("posted_at") or old.get("posted_at") or "").replace(" ", "T")[:16]
        for k in METRICS:
            if not str(old.get(k, "") or "") and r.get(k):
                doc[k] = r[k]
            else:
                doc.setdefault(k, "")
        videos[vid] = doc


def apply_metrics(rel, videos):
    txt = asset(rel, "metrics.json")
    if not txt:
        return 0
    m = json.loads(txt)
    docs = list(videos.values())
    n = 0
    for p in m["posts"]:
        pf = PFX.get(p["service"])
        if not pf or not p["metrics"] or not (p["metrics"].get("views") or 0) > 0:
            continue
        d = next((x for x in docs if x.get("title") == p["title"]), None)
        if not d:
            hit = re.match(r"(.+?) \(HP \d", p["title"])
            if hit:
                cands = [x for x in docs if x.get("A") == hit.group(1)]
                live = [x for x in cands if not x.get("archived")]
                d = (live or cands or [None])[0]
        if not d:
            continue
        for t, field in FIELDS[pf].items():
            v = p["metrics"].get(t)
            if v is None:
                continue
            cur = str(d.get(field, "") or "")
            if (v or 0) > 0 or cur == "":
                d[field] = str(round(v, 2) if isinstance(v, float) else v)
        d[f"{pf}_metrics_at"] = p.get("metrics_updated_at") or m.get("fetched_at")
        n += 1
    return n


def main():
    state = json.loads(VIDEOS.read_text()) if VIDEOS.exists() else {"videos": {}}
    videos = state["videos"]
    rels = releases()
    for rel in sorted((r for r in rels if r["tag_name"].startswith("battle-2")), key=lambda r: r["tag_name"]):
        from_release(rel, videos)
    ov = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    for vid, fields in ov.items():
        if vid in videos or "title" in fields:
            videos.setdefault(vid, {"id": vid}).update(fields)
    mrel = next((r for r in rels if r["tag_name"] == "battle-metrics"), None)
    n = apply_metrics(mrel, videos) if mrel else 0
    ov = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    for vid, fields in ov.items():
        if vid in videos or "title" in fields:
            videos.setdefault(vid, {"id": vid}).update(fields)
    state = {"updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "videos": videos}
    VIDEOS.parent.mkdir(exist_ok=True)
    VIDEOS.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    print(f"videos={len(videos)} metric_posts_applied={n}")


if __name__ == "__main__":
    sys.exit(main())
