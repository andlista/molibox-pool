import json, time, random, re, requests

s = requests.Session()
s.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/"
})
try:
    s.get("https://www.bilibili.com/", timeout=10)
except Exception:
    pass

AD = re.compile(r"广告|恰饭|商单|硬广|软广|商务合作|品牌合作|合作推广|推广合作|联合出品|联合呈现|特约赞助|特约播出")

def get(url):
    try:
        r = s.get(url, timeout=15)
        return r.json()
    except Exception:
        return None

items = []

# 热门
d = get("https://api.bilibili.com/x/web-interface/popular?ps=50&pn=1")
if d and d.get("code") == 0:
    items.extend(d.get("data", {}).get("list", []))
time.sleep(3)

# 综合排行
d = get("https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all")
if d and d.get("code") == 0:
    items.extend(d.get("data", {}).get("list", []))
time.sleep(3)

# 13个分区
cats = [
    (1, "动画"), (4, "游戏"), (188, "科技"), (160, "生活"),
    (211, "美食"), (217, "动物"), (119, "鬼畜"), (129, "舞蹈"),
    (181, "影视"), (5, "娱乐"), (95, "数码"), (155, "时尚"), (234, "运动")
]
for rid, cat in cats:
    d = get(f"https://api.bilibili.com/x/web-interface/ranking/v2?rid={rid}&type=all")
    if d and d.get("code") == 0:
        for v in d.get("data", {}).get("list", []):
            v["__cat"] = cat
            items.append(v)
    time.sleep(2)

def fmt_date(ts):
    if not ts:
        return ""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except Exception:
        return ""

seen, pool = set(), []
for v in items:
    b = v.get("bvid")
    t = v.get("title", "")
    if not b or b in seen or AD.search(t):
        continue
    seen.add(b)
    pool.append({
        "b": b,
        "t": t,
        "u": (v.get("owner") or {}).get("name", ""),
        "d": int(v.get("duration") or 0),
        "p": v.get("pic", ""),
        "v": int((v.get("stat") or {}).get("view") or 0),
        "c": v.get("__cat", v.get("tname", "")),
        "date": fmt_date(v.get("pubdate") or v.get("ctime"))
    })

random.shuffle(pool)
pool = pool[:160]

with open("pool.json", "w", encoding="utf-8") as f:
    json.dump({
        "ts": time.strftime("%Y-%m-%dT%H:%M"),
        "pool": pool
    }, f, ensure_ascii=False, indent=2)

print("done", len(pool))
