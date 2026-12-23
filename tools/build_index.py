#!/usr/bin/env python3
"""TCGdex の公開DB(GitHub, MIT)から照合用の索引 data/cards-*.tsv を作り直す。
使い方: build_index.py [出力先フォルダ]   ※新弾が索引にないときに実行。GitHubに届けば動く。"""
import re, subprocess, sys, tempfile
from pathlib import Path

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "skills/pokeca-image/data"
STR = r"""("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`)"""
JA = re.compile(r"""\bname:\s*\{[^{}]*?['"]?\bja['"]?\s*:\s*""" + STR)
unq = lambda s: re.sub(r"\\(.)", r"\1", s[1:-1]).strip()

with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/tcgdex/cards-database.git", tmp + "/db"], check=True)
    root, rows = Path(tmp) / "db/data-asia", []
    for setfile in sorted(root.glob("*/*.ts")):
        carddir = setfile.with_suffix("")
        st = setfile.read_text(encoding="utf-8")
        m = JA.search(st)
        if not m or not carddir.is_dir():
            continue
        sid = re.search(r"\bid:\s*" + STR, st)
        off = re.search(r"official:\s*(\d+)", st)
        date = re.search(r"\d{4}-\d\d-\d\d", st)
        for f in sorted(carddir.glob("*.ts")):
            t = f.read_text(encoding="utf-8")
            n = JA.search(t.split("attacks:")[0].split("abilities:")[0])
            if not n:
                continue
            ids = {}
            # 商品番号の直前にある subtype / foil / stamp をその版の種類とみなす
            tail = t.split("variants:", 1)[1] if "variants:" in t else ""
            for part in re.split(r"(?=\btype:\s*['\"])", tail):
                p = re.search(r"tcgplayer:\s*(\d+)", part)
                if p:
                    q = re.findall(r"""(?:subtype|foil|stamp):\s*\[?\s*['"]([^'"]+)""", part)
                    ids.setdefault("+".join(q) or "normal", p[1])
            if not ids:
                p = re.search(r"tcgplayer:\s*(\d+)", t)
                if p: ids["normal"] = p[1]
            rar = re.search(r"\brarity:\s*" + STR, t)
            rows.append([setfile.parent.name, unq(sid[1]), unq(m[1]), off[1] if off else "", date[0] if date else "",
                         f.stem, unq(n[1]), unq(rar[1]) if rar else "", ",".join(f"{k}={v}" for k, v in ids.items())])
if len(rows) < 5000:
    sys.exit(f"索引が小さすぎます({len(rows)}件)。DBの構造が変わった可能性があるため上書きしません。")
# 中身を誰でも読めるよう、圧縮せず世代ごとのテキストに分ける(1ファイル256KiB未満)
out.mkdir(parents=True, exist_ok=True)
for old in out.glob("cards-*.tsv"): old.unlink()
part = {}
for r in rows:
    line = "\t".join(re.sub(r"\s+", " ", c) for c in r[:8]) + "\n"      # 商品番号の列は公開版では使わない
    name, size = part.get(r[0], (1, 0))
    if size + len(line.encode()) > 200_000: name, size = name + 1, 0
    part[r[0]] = (name, size + len(line.encode()))
    with open(out / f"cards-{r[0]}-{name}.tsv", "a", encoding="utf-8") as f: f.write(line)
print(f"{len(rows)}件 / {len({r[1] for r in rows})}弾 -> {out}")
