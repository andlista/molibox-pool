import json, time, random, re, hashlib, urllib.parse, os
import requests

BJ = 8 * 3600  # 北京时间偏移
CAP = 180      # 池子上限

s = requests.Session()
s.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
    "Accept": "application/json, text/plain, */*",
})
try:
    s.get("https://www.bilibili.com/", timeout=10)
except Exception:
    pass

AD = re.compile(r"广告|恰饭|商单|硬广|软广|商务合作|品牌合作|合作推广|推广合作|联合出品|联合呈现|特约赞助|特约播出")
BLACK = re.compile(r"绯闻|八卦|塌房|吃瓜|恋情|官宣|出轨|离婚|饭圈|直播回放|直播剪辑|切片|带货|明星争议|炒作|爆料", re.I)

# ---------------- wbi 签名（B站现在的接口校验） ----------------
MIX = [46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,14,39,12,38,41,13,
       37,48,7,16,24,55,40,61,26,17,0,1,60,51,30,4,22,25,54,21,56,59,6,63,57,62,11,36,20,34,44,52]
WBI = None

def init_wbi():
    global WBI
    try:
        j = s.get("https://api.bilibili.com/x/web-interface/nav", timeout=15).json()
        w = j["data"]["wbi_img"]
        img = w["img_url"].rsplit("/", 1)[1].split(".")[0]
        sub = w["sub_url"].rsplit("/", 1)[1].split(".")[0]
        raw = img + sub
        WBI = "".join(raw[i] for i in MIX)[:32]
        print("[wbi] 签名密钥已获取")
    except Exception as e:
        WBI = None
        print("[wbi] 获取失败，改用不签名请求：", e)

def sign(params):
    p = dict(params)
    p["wts"] = int(time.time())
    p = {k: "".join(ch for ch in str(v) if ch not in "!'()*") for k, v in sorted(p.items())}
    q = urllib.parse.urlencode(p)
    p["w_rid"] = hashlib.md5((q + WBI).encode()).hexdigest()
    return p

FAIL = []

def api(url, params=None, tag="", tries=2):
    """带重试，并把真实返回码打印出来，不再静默吞错"""
    for i in range(tries):
        try:
            p = dict(params or {})
            if WBI:
                p = sign(p)
            j = s.get(url, params=p, timeout=20).json()
            if j.get("code") == 0:
                return j
            print(f"  ! {tag} 返回 code={j.get('code')} ({j.get('message')})")
        except Exception as e:
            print(f"  ! {tag} 请求异常 {type(e).__name__}")
        if i < tries - 1:
            time.sleep(4 + i * 4)
    FAIL.append(tag)
    return None

def parse_dur(x):
    """秒数 / '12:34' / '1:02:03' 统一成秒"""
    if isinstance(x, (int, float)):
        return int(x)
    try:
        p = [int(i) for i in str(x).split(":")]
        if len(p) == 3:
            return p[0] * 3600 + p[1] * 60 + p[2]
        if len(p) == 2:
            return p[0] * 60 + p[1]
        return p[0]
    except Exception:
        return 0

def bj_date(ts):
    if not ts:
        return ""
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ts) + BJ))
    except Exception:
        return ""

now = time.time()
init_wbi()
raw = []

def push(v, src_group, old=False):
    """把不同接口的字段统一成一套（b/t/u/d/p/v/c/g/pub）"""
    o = v.get("owner") or {}
    st = v.get("stat") or {}
    raw.append({
        "b": v.get("bvid", ""),
        "t": (v.get("title") or "").strip(),
        "u": o.get("name") or v.get("author") or "",
        "d": parse_dur(v.get("duration")),
        "p": v.get("pic", ""),
        "v": int(st.get("view") or v.get("play") or 0),
        "c": v.get("tname") or src_group,
        "g": src_group,
        "pub": int(v.get("pubdate") or v.get("ctime") or 0),
        "old": old,
    })

# ============ 通道1：热门榜翻 5 页（250 条，最稳的基础盘） ============
for pn in range(1, 6):
    j = api("https://api.bilibili.com/x/web-interface/popular", {"ps": 50, "pn": pn}, tag=f"热门第{pn}页")
    n = 0
    if j:
        for v in (j.get("data") or {}).get("list", []):
            push(v, "热门")
            n += 1
    print(f"[通道1] 热门 第{pn}页 → {n} 条")
    time.sleep(3 + random.random() * 2)

base = len(raw)
print(f"[通道1] 小计 {base} 条\n")

# ============ 通道2：相关推荐滚雪球（从长片扩散，长片多、内容垂直） ============
# 种子：热门里按时长从长到短挑，每个分类只取一个，最多 10 个
# 种子优先挑 15-40 分钟的片（这种片扩散出来的相关推荐也偏长），不够再用 5-15 分钟补
gold = [x for x in raw if x["b"] and 900 <= x["d"] <= 2400]
silver = [x for x in raw if x["b"] and 300 <= x["d"] < 900]
seeds, cat_cnt = [], {}
for v in gold + silver:
    c = v["c"]
    if not c or cat_cnt.get(c, 0) >= 2:   # 每个分类最多出 2 个种子
        continue
    cat_cnt[c] = cat_cnt.get(c, 0) + 1
    seeds.append(v)
    if len(seeds) >= 24:
        break
print(f"[通道2] 15-40分钟种子 {len(gold)} 个可选，实际用 {len(seeds)} 个")

print(f"[通道2] 种子分类：{', '.join(x['c'] for x in seeds)}\n")
n_related = 0
for i, sd in enumerate(seeds, 1):
    j = api("https://api.bilibili.com/x/web-interface/archive/related", {"bvid": sd["b"]},
            tag=f"相关推荐{i}({sd['c']})", tries=1)
    n = 0
    if j:
        for v in (j.get("data") or []):
            push(v, sd["c"])
            n += 1
            n_related += 1
    print(f"[通道2] 相关推荐 {i}/{len(seeds)} [{sd['c']}] → {n} 条")
    time.sleep(3 + random.random() * 2)

# ============ 通道3：每周必看往期（官方精选，专补 15-40 分钟的老片库存） ============
n_series = 0
j = api("https://api.bilibili.com/x/web-interface/popular/series/list", tag="每周必看期数")
if j:
    numbers = [x.get("number") for x in (j.get("data") or {}).get("list", [])][:20]
    print(f"\n[通道3] 最近 20 期：{numbers}")
    for num in numbers:
        jj = api("https://api.bilibili.com/x/web-interface/popular/series/one", {"number": num}, tag=f"每周必看第{num}期")
        n = 0
        if jj:
            for v in (jj.get("data") or {}).get("list", []):
                push(v, "每周必看", old=True)
                n += 1
                n_series += 1
        print(f"[通道3] 第{num}期 → {n} 条")
        time.sleep(2 + random.random() * 2)

print(f"\n[抓取] 合计原始 {len(raw)} 条（热门 {base} + 相关 {n_related}）| 失败项 {FAIL if FAIL else '无'}\n")

# ============ 清洗 ============
seen, cands = set(), []
for x in raw:
    if not x["b"] or not x["t"] or x["b"] in seen:
        continue
    if AD.search(x["t"]) or BLACK.search(x["t"]):
        continue
    if x["d"] < 45:                        # 45 秒以下的碎片直接不要
        continue
    if x.get("old") and not (900 <= x["d"] <= 2400):
        continue
    days = 5 if x["g"] in ("娱乐", "影视") else 25
    if x["pub"] and (now - x["pub"]) > days * 86400:
        continue
    seen.add(x["b"])
    x["date"] = bj_date(x["pub"])
    cands.append(x)

print(f"[清洗] 去重 + 去广告八卦 + 时效 + 时长后剩 {len(cands)} 条")

# ============ 旧池续命：这次抓少了就用上次还在保质期的补 ============
old = []
if os.path.exists("pool.json"):
    try:
        d = json.load(open("pool.json", encoding="utf-8"))
        for x in d.get("pool", []):
            try:
                pub = time.mktime(time.strptime(x.get("date", ""), "%Y-%m-%d")) - BJ
            except Exception:
                pub = 0
            if not x.get("b") or x.get("b") in seen or int(x.get("d") or 0) < 45:
                continue
            if pub and (now - pub) > 40 * 86400:
                continue
            old.append({
                "b": x["b"], "t": x.get("t", ""), "u": x.get("u", ""),
                "d": int(x.get("d") or 0), "p": x.get("p", ""),
                "v": int(x.get("v") or 0), "c": x.get("c", ""),
                "g": x.get("g") or x.get("c", ""), "date": x.get("date", ""), "pub": 0,
            })
        print(f"[续命] 旧池可用 {len(old)} 条")
    except Exception as e:
        print("[续命] 旧池读取失败：", e)

# ============ 分层组包：长片保底，短片限量 ============
# 五段配额：5-15分 / 15-25分 / 25-40分 / 5分以下 / 40分以上
QUOTA = [45, 62, 40, 20, 13]

def band(d):
    if 300 <= d < 900:
        return 0
    if 900 <= d < 1500:
        return 1
    if 1500 <= d <= 2400:
        return 2
    if d < 300:
        return 3
    return 4

def build(src, cap=CAP):
    ent = [x for x in src if x["g"] in ("娱乐", "影视")]
    main = [x for x in src if x["g"] not in ("娱乐", "影视")]
    random.shuffle(ent)
    buckets = [[], [], [], [], []]
    for x in main:
        bd = band(x["d"])
        if x.get("old") and bd not in (1, 2):
            continue
        buckets[bd].append(x)
    for b in buckets:
        random.shuffle(b)
    pick = []
    for i, q in enumerate(QUOTA):
        pick += buckets[i][:q]
    if len(pick) < cap:
        rest = [x for x in main if x not in pick]
        random.shuffle(rest)
        pick += rest[:cap - len(pick)]
    pick += ent[:10]
    random.shuffle(pick)
    return pick[:cap]

pool = build(cands)
if len(pool) < CAP and old:
    have = {x["b"] for x in pool}
    extra = [x for x in old if x["b"] not in have]
    extra.sort(key=lambda x: -x["d"])
    pool = build(cands + extra)

pool = pool[:CAP]
random.shuffle(pool)

seg_cnt = [0, 0, 0, 0, 0]
for x in pool:
    seg_cnt[band(x["d"])] += 1
from collections import Counter
dist = Counter(x["g"] for x in pool)
for x in pool:
    x.pop("pub", None)

with open("pool.json", "w", encoding="utf-8") as f:
    json.dump({"ts": time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() + BJ)), "pool": pool},
              f, ensure_ascii=False, indent=2)

print(f"\n[结果] 写盘 {len(pool)} 条")
print(f"[时长] 5-15分 {seg_cnt[0]} | 15-25分 {seg_cnt[1]} | 25-40分 {seg_cnt[2]} | <5分 {seg_cnt[3]} | >40分 {seg_cnt[4]}")
print(f"[分组] {dict(dist)}")
if len(pool) < 120:
    print("\n!! 警告：只拿到 %d 条，正常应该 180，请翻上去看 [!] 日志" % len(pool))
print("\ndone", len(pool))
