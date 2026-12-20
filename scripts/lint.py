# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""進撃の巨人 Wiki の機械的整合性チェック。

`.claude/commands/lint.md` のチェック項目のうち、スクリプトで判定できるものを実装する。
内容判断が要る項目（7. 未作成ページ候補 / 8. 伏線の棚卸し）は対象外。
OKF v0.3（CLAUDE.md「OKF準拠」）への適合もここで検査する。

    uv run scripts/lint.py            # 人間向けレポート
    uv run scripts/lint.py --json     # 機械可読
    uv run scripts/lint.py --quiet    # 件数のみ

終了コード: 0 = 指摘なし / 1 = 指摘あり
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

import yaml

# --- CLAUDE.md 由来の定数 ------------------------------------------------

TOTAL_CHAPTERS = 139
TOTAL_VOLUMES = 34

ARCS = [
    "シガンシナ陥落編", "訓練兵団編", "トロスト区攻防戦編", "女型の巨人編",
    "ウォール・ローゼ侵攻編", "王政編", "ウォール・マリア奪還編",
    "マーレ編", "パラディ島決戦編",
]

ITEM_CATEGORIES = ["兵器", "巨人の力", "技術", "制度", "概念・文化", "民族"]

# Page Type ごとの必須フロントマターフィールド。
# item の holders は「巨人の力」のみなので必須にしない。
# 作中での生死・存続は `x-aot-status` に書く（`status` は OKF の予約キー）。
REQUIRED = {
    "character": ["type", "name", "description", "aliases", "affiliation", "x-aot-status",
                  "first_appearance", "last_appearance", "spoiler_scope", "related_characters",
                  "key_events", "themes"],
    "location":  ["type", "name", "description", "aliases", "region", "first_appearance",
                  "spoiler_scope", "related_locations", "key_events"],
    "faction":   ["type", "name", "description", "aliases", "leader", "members", "x-aot-status",
                  "first_appearance", "spoiler_scope", "goals"],
    "event":     ["type", "name", "description", "in_story_date", "chapters", "location",
                  "participants", "spoiler_scope", "outcome"],
    "theme":     ["type", "name", "description", "related_characters", "related_events",
                  "spoiler_scope"],
    "item":      ["type", "name", "description", "aliases", "category", "first_appearance",
                  "spoiler_scope"],
    "summary":   ["type", "chapter", "volume", "title", "description", "arc", "spoiler_scope",
                  "new_characters", "new_locations", "key_events"],
    "synthesis": ["type", "name", "description", "topic", "related_pages", "spoiler_scope"],
}

# --- OKF v0.3 由来の定数（CLAUDE.md「OKF準拠」） ---------------------------

OKF_VERSION = "0.3"
OKF_STATUSES = ("draft", "stable", "deprecated")   # 予約キー `status` に書ける値
OKF_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 相互に張られているべきフロントマターの対応（6. 関係性の片方向）
# (元ページの type, 元フィールド, 相手ページの type, 相手フィールド)
# 型を見ないと、たとえば location の key_events を event の participants
# （CLAUDE.md では characters/xxx 専用）と突き合わせて誤検出する。
RELATION_RULES = [
    ("character", "related_characters", "character", "related_characters"),
    ("character", "themes",             "theme",     "related_characters"),
    ("theme",     "related_characters", "character", "themes"),
    ("character", "key_events",         "event",     "participants"),
    ("event",     "participants",       "character", "key_events"),
    ("character", "affiliation",        "faction",   "members"),
    ("faction",   "members",            "character", "affiliation"),
    ("location",  "related_locations",  "location",  "related_locations"),
    # event.location は単一値なので、location.key_events からの逆参照は要求しない
    # （区の中で起きた事件を、それを含む壁のページが key_events に載せるのは正常）
    ("event",     "location",           "location",  "key_events"),
]

# ページとして扱わないディレクトリ（CLAUDE.md「図版規約」）
NON_PAGE_DIRS = ("wiki/assets",)

FM_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
INDEX_ENTRY_RE = re.compile(r"^- \[[^\]]*\]\(([^)]+)\) — (.*)$")
INDEX_RANGE_RE = re.compile(r"\s*\(ch[^()]*\)$")   # 行末の登場範囲 `(ch001-)` など
WIKILINK_RE = re.compile(r"\[\[[^\]\n]+\]\]")
CITE_RE = re.compile(r"\bch(\d[\d.]*)")
CH = r"ch[\d.]+"
PLANTED_CITE_RE = re.compile(rf"\({CH}\)\s*$")
RESOLVED_CITE_RE = re.compile(rf"\({CH}(?:-{CH})? → {CH}\)\s*$")


# --- 読み込み ------------------------------------------------------------

class _UniqueKeyLoader(yaml.SafeLoader):
    """重複キーをエラーにする SafeLoader（OKF はフロントマターの重複キーを禁じる）。"""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.YAMLError(f"キー {key!r} が重複している")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def ch_label(num: float) -> str:
    """13.0 -> "ch013" / 9.5 -> "ch009.5" のように正規表記へ戻す。"""
    whole = int(num)
    frac = f"{num - whole:g}".lstrip("0") if num != whole else ""
    return f"ch{whole:03d}{frac}"


def chapter_num(value) -> float | None:
    """`ch009.5` や `9.5` を float にする。`complete` / None は None。"""
    if value is None or value == "complete":
        return None
    m = re.search(r"([\d.]+)", str(value))
    return float(m.group(1)) if m else None


class Wiki:
    def __init__(self, root: Path):
        self.root = root
        self.pages = self._collect("wiki")               # wiki/ 以下のページ
        self.summaries = self._collect("summaries")
        self.sources = sorted(
            self.pages + self.summaries
            + [p for p in ("index.md", "timeline.md", "log.md") if (root / p).exists()]
        )
        self.text: dict[str, str] = {}
        self.fm: dict[str, dict] = {}
        self.body: dict[str, str] = {}
        self.fm_error: list[tuple[str, str]] = []
        for rel in self.sources:
            raw = (root / rel).read_text(encoding="utf-8")
            self.text[rel] = raw
            m = FM_RE.match(raw)
            if not m:
                self.body[rel] = raw
                continue
            self.body[rel] = raw[m.end():]
            try:
                self.fm[rel] = yaml.load(m.group(1), Loader=_UniqueKeyLoader) or {}
            except yaml.YAMLError as exc:
                self.fm_error.append((rel, str(exc).splitlines()[0]))

        # リンクグラフ
        self.outbound: dict[str, set[str]] = defaultdict(set)
        self.inbound: dict[str, set[str]] = defaultdict(set)
        self.broken: list[tuple[str, str]] = []
        for rel in self.sources:
            for m in LINK_RE.finditer(self.text[rel]):
                target = m.group(2).strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                path = urllib.parse.unquote(target.split("#")[0])
                resolved = os.path.normpath(os.path.join(os.path.dirname(rel), path))
                if (root / resolved).exists():
                    self.outbound[rel].add(resolved)
                    self.inbound[resolved].add(rel)
                else:
                    self.broken.append((rel, target))

        # 「characters/エレン」「エレン」どちらの書き方でも引けるようにする
        self.by_key: dict[str, list[str]] = defaultdict(list)
        for rel in self.pages:
            stem = Path(rel).stem
            self.by_key[stem].append(rel)
            self.by_key[f"{Path(rel).parent.name}/{stem}"].append(rel)

    def _collect(self, sub: str) -> list[str]:
        base = self.root / sub
        if not base.is_dir():
            return []
        return sorted(
            rel
            for p in base.rglob("*.md")
            if not (rel := str(p.relative_to(self.root))).startswith(
                tuple(f"{d}/" for d in NON_PAGE_DIRS)
            )
        )

    def resolve(self, token) -> str | None:
        """フロントマターの値（素のパス・名前・dict）を wiki ページの相対パスに解決する。"""
        if isinstance(token, dict):
            token = token.get("name")
        if not isinstance(token, str) or not token.strip():
            return None
        token = token.strip()
        for key in (token, token.split("/")[-1]):
            hits = self.by_key.get(key)
            if hits:
                return hits[0]
        return None


# --- チェック本体 --------------------------------------------------------

def check(wiki: Wiki) -> dict[str, list]:
    out: dict[str, list] = {}
    root = wiki.root

    # 2. リンク切れ / wikilink 残存
    out["リンク切れ"] = [
        {"file": f, "detail": t} for f, t in wiki.broken
    ]
    out["wikilink残存"] = [
        {"file": rel, "detail": m.group(0)}
        for rel in wiki.sources for m in WIKILINK_RE.finditer(wiki.text[rel])
    ]

    # 1. Orphan（index.md 以外からの被リンクが無い wiki ページ）
    out["Orphan"] = [
        {"file": rel, "detail": "index.md 以外から被リンクなし"}
        for rel in wiki.pages
        if not (wiki.inbound[rel] - {"index.md"})
    ]

    # 4. 空ページ
    out["空ページ"] = [
        {"file": rel, "detail": f"本文 {len(wiki.body[rel].strip())} 文字"}
        for rel in wiki.sources
        if rel not in ("log.md",) and len(wiki.body[rel].strip()) < 50
    ]

    # 3. spoiler_scope 不整合（本文の出典最大値 > 宣言値）
    scope = []
    for rel in wiki.pages + wiki.summaries:
        fm = wiki.fm.get(rel, {})
        declared = fm.get("spoiler_scope")
        if declared == "complete":
            continue
        cites = [float(c) for c in CITE_RE.findall(wiki.body[rel])]
        if not cites:
            continue
        cur, mx = chapter_num(declared), max(cites)
        if cur is None or mx > cur:
            scope.append({"file": rel, "detail": f"宣言 {declared} / 本文は {ch_label(mx)} まで",
                          "fix": ch_label(mx)})
    out["spoiler_scope不整合"] = scope

    # 5. Timeline 抜け
    tl_links = wiki.outbound.get("timeline.md", set())
    out["Timeline抜け"] = [
        {"file": rel, "detail": "timeline.md に未記載"}
        for rel in wiki.pages
        if rel.startswith("wiki/events/") and rel not in tl_links
    ]

    # 10. Index 同期
    idx_links = wiki.outbound.get("index.md", set())
    out["Index未記載"] = [
        {"file": rel, "detail": "index.md に未記載"}
        for rel in wiki.pages if rel not in idx_links
    ]

    # 10. Index 同期（説明文）: index.md の行の説明文 = ページの description
    desc_diff = []
    for line in wiki.body.get("index.md", "").splitlines():
        m = INDEX_ENTRY_RE.match(line)
        if not m:
            continue
        rel = os.path.normpath(urllib.parse.unquote(m.group(1).split("#")[0]))
        declared = wiki.fm.get(rel, {}).get("description")
        if declared is None:
            continue   # description の欠落は「フロントマター不備」で報告する
        shown = INDEX_RANGE_RE.sub("", m.group(2)).strip()
        if shown != declared:
            desc_diff.append({"file": rel, "detail": f"index.md は「{shown}」/ description は「{declared}」"})
    out["Index説明不一致"] = desc_diff

    # 6. 関係性の片方向（フロントマターのみ・型を見て突き合わせる）
    def as_list(v):
        if v is None or v == "":
            return []
        return v if isinstance(v, list) else [v]

    oneway = []
    for a in wiki.pages:
        fm_a = wiki.fm.get(a, {})
        for src_type, field, dst_type, back_field in RELATION_RULES:
            if fm_a.get("type") != src_type:
                continue
            for token in as_list(fm_a.get(field)):
                b = wiki.resolve(token)
                if not b or b == a:
                    continue
                fm_b = wiki.fm.get(b, {})
                if fm_b.get("type") != dst_type:
                    continue
                back = [wiki.resolve(x) for x in as_list(fm_b.get(back_field))]
                if a not in back:
                    oneway.append({"file": b, "detail": f"{a} の {field} にあるが、{back_field} に不足"})
    out["片方向リンク"] = oneway

    # 9. フロントマター不備
    fm_issues = [{"file": f, "detail": f"YAML パース失敗: {e}"} for f, e in wiki.fm_error]
    for rel in wiki.pages + wiki.summaries:
        fm = wiki.fm.get(rel)
        if fm is None:
            fm_issues.append({"file": rel, "detail": "フロントマターなし"})
            continue
        ptype = fm.get("type")
        if ptype not in REQUIRED:
            fm_issues.append({"file": rel, "detail": f"未知の type: {ptype!r}"})
            continue
        missing = [k for k in REQUIRED[ptype] if k not in fm]
        if missing:
            fm_issues.append({"file": rel, "detail": f"必須フィールド欠落: {', '.join(missing)}"})
        if ptype == "item" and fm.get("category") not in ITEM_CATEGORIES:
            fm_issues.append({"file": rel, "detail": f"category が正典外: {fm.get('category')!r}"})
        if ptype == "summary" and fm.get("arc") not in ARCS:
            fm_issues.append({"file": rel, "detail": f"arc が正典外: {fm.get('arc')!r}"})
        if ptype == "summary":
            vol = fm.get("volume")
            if not isinstance(vol, int) or not 1 <= vol <= TOTAL_VOLUMES:
                fm_issues.append({"file": rel, "detail": f"volume が不正: {vol!r}（1〜{TOTAL_VOLUMES} の整数）"})
    out["フロントマター不備"] = fm_issues

    # 11. OKF 適合（CLAUDE.md「OKF準拠」）
    okf = []
    version = wiki.fm.get("index.md", {}).get("okf_version")
    if version != OKF_VERSION:
        okf.append({"file": "index.md",
                    "detail": f'フロントマターの okf_version が "{OKF_VERSION}"（文字列）でない: {version!r}'})
    if "log.md" in wiki.text:
        if FM_RE.match(wiki.text["log.md"]):
            okf.append({"file": "log.md", "detail": "log.md にフロントマターを置かない"})
        dates = []
        for line in wiki.text["log.md"].splitlines():
            if not line.startswith("## "):
                continue
            heading = line[3:].strip()
            if OKF_DATE_RE.match(heading):
                dates.append(heading)
            else:
                okf.append({"file": "log.md", "detail": f"日付見出しが YYYY-MM-DD でない: {heading[:40]}"})
        for newer, older in zip(dates, dates[1:]):
            if older >= newer:
                okf.append({"file": "log.md", "detail": f"日付見出しが新しい順でない: {newer} の後に {older}"})
    for rel in wiki.sources:
        fm = wiki.fm.get(rel, {})
        if rel not in ("index.md", "log.md") and rel in wiki.fm:
            if not isinstance(fm.get("type"), str) or not fm["type"].strip():
                okf.append({"file": rel, "detail": "フロントマターに空でない type がない"})
        if "status" in fm and fm["status"] not in OKF_STATUSES:
            okf.append({"file": rel, "detail": f"status は OKF の予約キー（{' / '.join(OKF_STATUSES)}）: {fm['status']!r}"})
        for m in LINK_RE.finditer(wiki.text[rel]):
            if " " in m.group(2).strip().split(' "')[0]:
                okf.append({"file": rel, "detail": f"リンク先の空白を %20 にする: {m.group(2)[:40]}"})
    out["OKF不適合"] = okf

    # 伏線の書式（CLAUDE.md の Summary 定義）
    fore = []
    for rel in wiki.summaries:
        body = wiki.body[rel]
        for heading, pattern in (("張られた伏線", PLANTED_CITE_RE), ("回収された伏線", RESOLVED_CITE_RE)):
            m = re.search(rf"\*\*{heading}\*\*\n(.*?)(?=\n\*\*|\n## |\Z)", body, re.S)
            if not m:
                fore.append({"file": rel, "detail": f"「{heading}」の見出しがない"})
                continue
            for line in m.group(1).strip().splitlines():
                line = line.strip()
                if not line.startswith("- ") or line == "- なし":
                    continue
                if not pattern.search(line):
                    fore.append({"file": rel, "detail": f"{heading}: 出典の書式が不正 — {line[:48]}…"})
    out["伏線の書式"] = fore

    return out


def stats(wiki: Wiki) -> dict:
    chapters = [chapter_num(wiki.fm.get(s, {}).get("chapter")) for s in wiki.summaries]
    done = [c for c in chapters if c is not None]
    return {
        "総ページ数": len(wiki.pages),
        "Summary数": len(wiki.summaries),
        "Ingest済み": f"{ch_label(max(done))} / {TOTAL_CHAPTERS}" if done else f"0 / {TOTAL_CHAPTERS}",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="進撃の巨人 Wiki の機械的整合性チェック")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--json", action="store_true", help="JSON で出力する")
    ap.add_argument("--quiet", action="store_true", help="件数のみ出力する")
    ap.add_argument("--limit", type=int, default=0, help="項目ごとの表示件数上限（0 = 全件）")
    args = ap.parse_args()

    wiki = Wiki(args.root)
    results = check(wiki)
    total = sum(len(v) for v in results.values())

    if args.json:
        print(json.dumps({"stats": stats(wiki), "total": total, "findings": results},
                         ensure_ascii=False, indent=2))
        return 1 if total else 0

    for label, items in results.items():
        mark = "  " if not items else "! "
        print(f"{mark}{label}: {len(items)}件")
        if args.quiet:
            continue
        shown = items[: args.limit] if args.limit else items
        for it in shown:
            print(f"      {it['file']} — {it['detail']}")
        if len(shown) < len(items):
            print(f"      … 他 {len(items) - len(shown)}件")

    print()
    for k, v in stats(wiki).items():
        print(f"  {k}: {v}")
    print(f"\n  指摘 合計 {total}件")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
