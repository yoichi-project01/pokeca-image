#!/usr/bin/env python3
"""型番とカード名からポケモンカード(日本語版)の画像を TCGdex から取得する。標準ライブラリのみ。

  poke_image.py --out DIR "SV2a 006/165|リザードンex" "201/165|リザードンex"
  poke_image.py --out DIR --list cards.csv        # 1行に「型番,カード名」
  poke_image.py --resolve-only "SV2a 006/165"     # 通信せず照合だけ
TCGdex にない画像は取得せず、公式カード検索のURLだけを返す。結果は JSON で標準出力と DIR/result.json に出る。"""
import argparse, csv, json, re, sys, threading, time, unicodedata
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WAIT = 0.2      # 送信間隔(秒)。相手に負担をかけないため縮めない
WORKERS = 4     # 応答待ちの間に次を送るための同時数。送信は WAIT ごとに1件に保たれる
NO_TCGDEX = {"PMCG", "neo", "e", "VS", "web", "ADV", "PCG"}   # 日本語版の画像がない世代。無駄な通信を省く
VINTAGE = {"第1弾": "PMCG1", "拡張パック": "PMCG1", "第2弾": "PMCG2", "ジャングル": "PMCG2", "第3弾": "PMCG3",
           "化石": "PMCG3", "第4弾": "PMCG4", "ロケット団": "PMCG4", "リーダーズスタジアム": "PMCG5", "闇からの挑戦": "PMCG6"}

SEARCH = "https://www.pokemon-card.com/card-search/"
nfkc = lambda s: unicodedata.normalize("NFKC", s or "").strip()
setkey = lambda s: re.sub(r"[^a-z0-9]", "", nfkc(s).lower())
namekey = lambda s: re.sub(r"[\s・･:()\[\]「」&＆'’.\-]", "", nfkc(s)).lower()
numkey = lambda s: nfkc(s).lstrip("0") or "0"


class Blocked(Exception):
    """作業環境のネットワーク設定が接続先を許可していない"""


_lock, _next = threading.Lock(), [0.0]


def fetch(url, tries=2):
    req = urllib.request.Request(url, headers={"User-Agent": "pokeca-image/1.0"})
    for i in range(tries):
        with _lock:
            at = max(time.monotonic(), _next[0]); _next[0] = at + WAIT
        time.sleep(max(0, at - time.monotonic()))
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError:
            raise                       # サイト自身の拒否・404は繰り返さない
        except (urllib.error.URLError, OSError) as e:
            if "Tunnel connection failed: 40" in str(e):
                raise Blocked(urllib.parse.urlsplit(url).hostname)
            if i == tries - 1:
                raise


def load_index(path):
    keys = ("serie", "set", "set_name", "total", "date", "num", "name", "rarity", "tcgp")
    return [dict(zip(keys, l.split("\t"))) for f in sorted(path.glob("cards-*.tsv"))
            for l in f.read_text(encoding="utf-8").splitlines()]


def parse(spec):
    """'型番|カード名' を set / num / total に分ける。順番違いや区切りなしも受ける。"""
    s = nfkc(spec).replace("／", "/")
    code, _, name = s.partition("|")
    code, name = code.strip(), name.strip()
    q = {"input": spec, "set": "", "num": "", "total": "", "name": name}
    for k, v in VINTAGE.items():
        if k in code and "旧裏" in code or code == k:
            q["set"], code = v, code.replace("旧裏", "").replace(k, "")
            break
    m = re.search(r"(\d{1,3})\s*/\s*([A-Za-z0-9]+-P|\d{1,3})", code, re.I)
    if m:
        q["num"], tail = m[1], m[2]
        if tail.isdigit(): q["total"] = tail
        else: q["set"] = tail
        rest = (code[:m.start()] + " " + code[m.end():]).strip()
    else:
        rest = code.strip()
        m = re.fullmatch(r"(.*?)[\s\-_#]+(\d{1,3})", rest)
        if m and re.search("[A-Za-z]", m[1]):
            rest, q["num"] = m[1], m[2]
        elif re.fullmatch(r"\d{1,3}", rest):
            q["num"], rest = rest, ""
    m = re.match(r"([A-Za-z][A-Za-z0-9.\-]*)?\s*(.*)$", rest.strip(" []【】"))
    if m[1] and not q["set"]: q["set"] = m[1]
    if m[2] and not q["name"]: q["name"] = m[2].strip(" []【】")
    return q


def same_name(a, b):
    a, b = namekey(a), namekey(b)
    return a == b or (len(min(a, b, key=len)) >= 2 and (a in b or b in a))


def resolve(q, index):
    c = index
    if q["set"]: c = [r for r in c if setkey(r["set"]) == setkey(q["set"])]
    if q["num"]: c = [r for r in c if numkey(r["num"]) == numkey(q["num"])]
    if q["total"] and not q["set"]: c = [r for r in c if r["total"] and int(r["total"]) == int(q["total"])]
    if not (q["num"] or q["name"]): return [], False
    if not q["name"]: return c, False
    exact = [r for r in c if namekey(r["name"]) == namekey(q["name"])]
    hit = exact or [r for r in c if same_name(r["name"], q["name"])]
    # 型番は一致するのに名前が違う = 入力ミスかDBの誤り。呼び出し側に知らせる
    return (hit, False) if hit else (c if q["num"] else [], bool(c and q["num"]))


def ext(b):
    if b[:8] == b"\x89PNG\r\n\x1a\n": return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP": return "webp"


def run(q, index, a, blocked):
    cands, mismatch = resolve(q, index)
    brief = lambda r: f"{r['set']} {r['num']}/{r['total'] or '-'} {r['name']} ({r['set_name']})"
    res = {"input": q["input"], "status": ""}
    if mismatch: return res | {"status": "name_mismatch", "candidates": [brief(r) for r in cands[:10]]}
    if len(cands) > 1: return res | {"status": "ambiguous", "count": len(cands), "candidates": [brief(r) for r in cands[:30]]}
    if not cands: return res | {"status": "not_in_index", "search": SEARCH}
    c = cands[0]
    res["card"] = {k: c[k] for k in ("set", "set_name", "num", "total", "name", "rarity")}
    if c["serie"] in NO_TCGDEX: return res | {"status": "no_image", "search": SEARCH}
    url = f"https://assets.tcgdex.net/ja/{c['serie']}/{c['set']}/{c['num']}/high.{a.format}"
    if a.resolve_only: return res | {"status": "resolved", "url": url}
    f = Path(a.out) / (re.sub(r"[^\w.\-]+", "-", f"{c['set']}_{c['num']}_{c['name']}") + "." + a.format)
    if f.exists() and not a.refresh: return res | {"status": "ok", "file": str(f), "cached": True}
    try:
        b = fetch(url)
        if ext(b) != a.format: return res | {"status": "no_image", "search": SEARCH}
        f.write_bytes(b)
        return res | {"status": "ok", "file": str(f), "url": url}
    except Blocked as x:
        blocked.add(str(x)); return res | {"status": "network_blocked"}
    except urllib.error.HTTPError as x:
        return res | ({"status": "no_image", "search": SEARCH} if x.code == 404 else {"status": "error", "detail": f"HTTP {x.code}"})
    except Exception as x:
        return res | {"status": "error", "detail": f"{type(x).__name__} {x}"}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cards", nargs="*", help="'型番|カード名'")
    p.add_argument("--list"); p.add_argument("--out", default="card_images")
    p.add_argument("--format", choices=("webp", "png"), default="webp")
    p.add_argument("--refresh", action="store_true", help="保存済みの画像も取り直す")
    p.add_argument("--resolve-only", action="store_true")
    a = p.parse_args()
    specs = list(a.cards)
    if a.list:
        with open(a.list, encoding="utf-8-sig", newline="") as f:
            specs += ["|".join(x.strip() for x in r[:2]) for r in csv.reader(f) if r and any(r) and r[0].strip() not in ("型番", "number")]
    if not specs: p.error("カードを指定してください")
    index, blocked = load_index(Path(__file__).resolve().parent.parent / "data"), set()
    if not a.resolve_only: Path(a.out).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        out = list(ex.map(lambda s: run(parse(s), index, a, blocked), dict.fromkeys(specs)))
    doc = {"summary": {k: sum(r["status"] == k for r in out) for k in dict.fromkeys(r["status"] for r in out)}, "blocked_hosts": sorted(blocked), "results": out}
    txt = json.dumps(doc, ensure_ascii=False, indent=1)
    if not a.resolve_only: (Path(a.out) / "result.json").write_text(txt, encoding="utf-8")
    print(txt)
    sys.exit(0 if all(r["status"] in ("ok", "resolved") for r in out) else 1)


if __name__ == "__main__":
    main()
