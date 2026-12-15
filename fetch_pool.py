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
BLACK = re.compile(r"绯闻|八卦|塌房|吃瓜|恋情|官宣|出轨|离婚|饭圈|直播回放|直播剪辑|切片|带货|明星争议|炒作|爆料", re.I)

def get(url):
    try:
        r = s.get(url, timeout=15)
        return r.json()
    except Exception:
        return None

def fmt_date(ts):
    if not ts:
        return ""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except Exception:
        return ""

now = time.time()

items = []

# 通道1：热门（强时效）
d = get("https://api.bilibili.com/x/web-interface/popular?ps=50&pn=1")
if d and d.get("code") == 0:
    for v in d.get("data", {}).get("list", []):
        v["__cat"] = v.get("tname", "")
        items.append(v)
time.sleep(3)

# 通道2：分区探索（减少娱乐，增加科普/生活/旅游/鬼畜等）
cats = [
    (36, "知识"), (188, "科技"), (160, "生活"), (250, "旅游"),
    (211, "美食"), (217, "动物"), (119, "鬼畜"), (129, "舞蹈"),
    (155, "时尚"), (234, "运动"), (1, "动画"), (4, "游戏"),
    (181, "影视"), (5, "娱乐")
]
for rid, cat in cats:
    d = get(f"https://api.bilibili.com/x/web-interface/ranking/v2?rid={rid}&type=all")
    if d and d.get("code") == 0:
        for v in d.get("data", {}).get("list", []):
            v["__cat"] = cat
            items.append(v)
    time.sleep(2)

seen, pool = set(), []
for v in items:
    b = v.get("bvid")
    t = v.get("title", "")
    if not b or b in seen:
        continue
    if AD.search(t) or BLACK.search(t):
        continue

    pub = int(v.get("pubdate") or v.get("ctime") or 0)
    # 强时效：优先3天内；分区探索放宽到10天
    cat = v.get("__cat") or v.get("tname", "")
    if cat in ("娱乐", "影视"):
        # 娱乐影视严格限制时效和数量
        if pub and (now - pub) > 5 * 86400:
            continue
    else:
        if pub and (now - pub) > 10 * 86400:
            continue

    seen.add(b)
    pool.append({
        "b": b,
        "t": t,
        "u": (v.get("owner") or {}).get("name", ""),
        "d": int(v.get("duration") or 0),
        "p": v.get("pic", ""),
        "v": int((v.get("stat") or {}).get("view") or 0),
        "c": cat,
        "date": fmt_date(pub)
    })

# 配额倾斜：娱乐/影视最多保留少量
normal = [x for x in pool if x["c"] not in ("娱乐", "影视")]
ent = [x for x in pool if x["c"] in ("娱乐", "影视")]
random.shuffle(normal)
random.shuffle(ent)
pool = normal + ent[:10]
random.shuffle(pool)
pool = pool[:180]

with open("pool.json", "w", encoding="utf-8") as f:
    json.dump({
        "ts": time.strftime("%Y-%m-%dT%H:%M"),
        "pool": pool
    }, f, ensure_ascii=False, indent=2)

print("done", len(pool))
