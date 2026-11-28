"""Static card-wall page: every report in ``reports/`` becomes one HTML file.

Why re-parse the Markdown instead of keeping a second database: the ``reports/``
directory already *is* the archive (``output.keep_days`` prunes it, nothing else
does), and a full rebuild of a year of reports takes a few hundred milliseconds.
Deriving the page from them means the page can never drift out of sync with the
reports, and a failed fetch never leaves it half-written.

The emitted file is deliberately self-contained - no CDN, no webfont, no image
host, no external request of any kind. That keeps it working when opened
straight from disk via ``file://`` and makes it publishable by GitHub Pages
exactly as written.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from .score import TIER_TITLES, Scorer, tier_of

#: Report section headings (``## 必读（16）``) keyed by tier id.
TIER_SECTIONS = {title: tier for tier, title in TIER_TITLES.items()}
# Read old archives without retaining their recommendations in the new UI.
TIER_SECTIONS.update({'必读': 'other', '值得一读': 'other', '其他相关': 'other'})

#: Palette slots used by the stylesheet. Known labels keep their semantic
#: colour; anything else falls back to the neutral slot.
THEME_KEYS = ("ai4math", "air", "rs", "chem", "bgc", "ghg", "wx", "gis", "ethics")
THEME_BY_TOPIC = {
    "AI4MATH": "ai4math",
    "科学解释与因果": "air",
    "模型、模拟与表征": "rs",
    "证据、确证与实在论": "chem",
    "概率与决策": "bgc",
    "人工智能哲学": "ghg",
    "技术哲学": "gis",
    "科学技术史": "wx",
    "科技伦理": "ethics",
    "空气污染": "air",
    "遥感": "rs",
    "大气化学": "chem",
    "生物地球化学": "bgc",
    "温室气体": "ghg",
    "极端天气": "wx",
    "城市地理信息系统": "gis",
}

#: Journal -> short badge label. Long names would wrap and wreck the cover.
JOURNAL_ABBR = {
    "自然辩证法通讯": "自然辩证法通讯",
    "自然辩证法研究": "自然辩证法研究",
    "科学技术哲学研究": "科哲研究",
    "The British Journal for the Philosophy of Science": "BJPS",
    "Philosophy of Science": "PoS",
    "Synthese": "Synthese",
    "Studies in History and Philosophy of Science": "SHPS",
    "Philosophy & Technology": "P&T",
    "Atmospheric Chemistry and Physics": "ACP",
    "Atmospheric Environment": "Atmos Environ",
    "Remote Sensing of Environment": "RSE",
    "Environmental Science & Technology": "ES&T",
    "Environmental Research Letters": "ERL",
    "Geophysical Research Letters": "GRL",
    "Journal of Geophysical Research: Atmospheres": "JGR-A",
    "Science Advances": "Sci Adv",
    "Nature Communications": "Nat Commun",
    "Nature Climate Change": "Nat Clim Chang",
    "Nature Geoscience": "Nat Geosci",
    "Nature Sustainability": "Nat Sustain",
    "Nature Cities": "Nat Cities",
}

#: Feeds split subscripts into a separate token ("CO 2", "NO x"), which reads
#: badly in a card title. Repair the common ones.
CHEM_FIXES = (
    ("PM 2.5", "PM2.5"), ("PM 10", "PM10"), ("PM 1", "PM1"),
    ("H 2 O 2", "H₂O₂"), ("N 2 O", "N₂O"), ("CH 4", "CH₄"), ("NH 3", "NH₃"),
    ("CO 2", "CO₂"), ("SO 2", "SO₂"), ("SO 4", "SO₄"), ("NO x", "NOₓ"),
    ("NO 2", "NO₂"), ("NO 3", "NO₃"), ("O 3", "O₃"), ("O 2", "O₂"), ("H 2 O", "H₂O"),
)

_ENTRY_RE = re.compile(r"^\s*###\s+\d+\.\s*\[(.+?)\]\((.+?)\)", re.MULTILINE)
_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


def _clean(text: str) -> str:
    """Normalise feed text for display (subscripts, stray punctuation spaces)."""
    if not text:
        return ""
    for src, dst in CHEM_FIXES:
        text = text.replace(src, dst)
    text = re.sub(r"\s+([,;.)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s+:\s+", ": ", text)
    return text.strip()


def _field(block: str, name: str, *, stop: str = "｜") -> str:
    """Read one ``- **名称**：值`` bullet, stopping at the ``｜`` separator."""
    match = re.search(rf"\*\*{name}\*\*：[^\S\r\n]*([^\r\n]*?)(?:[^\S\r\n]*{stop}|[^\S\r\n]*$)", block, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _sort_date(value: str) -> str:
    """Strip the ``（在线预发表）`` suffix so dates compare as plain ISO strings."""
    return (value or "").split("（")[0].strip()


def parse_report(path: Path) -> tuple[dict, list[dict]]:
    """Parse one Markdown report into ``(meta, entries)``.

    A malformed report yields whatever could be read rather than raising: one
    bad file in a year of archives must not take the whole page down.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    day = path.stem

    meta: dict = {"date": day, "topics": [], "generated": ""}
    front = _FRONTMATTER_RE.match(text)
    body = text
    if front:
        body = text[front.end():]
        for line in front.group(1).splitlines():
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if key == "topics":
                meta["topics"] = [t.strip().strip('"') for t in value.strip("[]").split(",") if t.strip()]
            elif key in ("generated", "fetched", "matched", "new_count"):
                meta[key] = value

    entries: list[dict] = []
    # Split on "## <section>" headings; part 0 is the preamble.
    parts = re.split(r"^##\s+(.+?)\s*$", body, flags=re.MULTILINE)
    for index in range(1, len(parts) - 1, 2):
        heading, content = parts[index], parts[index + 1]
        tier = next(
            (t for title, t in TIER_SECTIONS.items() if heading.startswith(title)),
            None,
        )
        if tier is None:
            continue  # e.g. "## 数据源状态"
        for block in re.split(r"^(?=###\s+\d+\.\s)", content, flags=re.MULTILINE):
            match = _ENTRY_RE.match(block)
            if not match:
                continue
            entry = _parse_entry(block, match)
            entry["tier"] = tier
            entry["tierLabel"] = TIER_TITLES[tier]
            entry["reportDate"] = day
            entries.append(entry)
    return meta, entries


def _parse_entry(block: str, match: re.Match) -> dict:
    title, url = _clean(match.group(1)), match.group(2).strip()

    doi = ""
    doi_match = re.search(r"\*\*DOI\*\*：\s*\[(.+?)\]", block)
    if doi_match:
        doi = doi_match.group(1).strip()

    # "**匹配**：空气污染（标题：no2）、遥感（标题：tropomi） ｜ **得分**：27"
    # One article routinely hits several keyword groups at once, and the report
    # joins them with "、". It belongs to *every* one of them - reading only the
    # first label silently drops about a quarter of the classification.
    raw_match = _field(block, "匹配")
    pairs = re.findall(r"(?:^|、)(.+?)（(标题|摘要)：(.+?)）(?=、|$)", raw_match)
    topics = [label.strip() for label, _, _ in pairs if label.strip()]
    if not topics and raw_match:
        topics = [raw_match.strip()]
    where = "、".join(f"{field}：{term}" for _, field, term in pairs)

    score_text = _field(block, "得分")
    score = int(score_text) if score_text.isdigit() else None

    authors_raw = re.search(r"\*\*作者\*\*：\s*(.+?)\s*$", block, re.MULTILINE)
    authors_text = _clean(authors_raw.group(1)) if authors_raw else ""
    more = authors_text.endswith("等")
    authors = [a.strip() for a in re.sub(r"\s*等\s*$", "", authors_text).split(",") if a.strip()]

    abstract = " ".join(q.strip() for q in re.findall(r"^>\s?(.+)$", block, re.MULTILINE)).strip()

    journal = _field(block, "期刊")
    return {
        "title": title,
        "url": url,
        "doi": doi,
        "journal": journal,
        "jabbr": JOURNAL_ABBR.get(journal, journal or "—"),
        "pubdate": _field(block, "日期"),
        # ``topic`` is the primary label (the first group that hit, i.e. config
        # order) and drives the cover chip and the section grouping; ``topics``
        # carries every match and drives filtering.
        "topic": topics[0] if topics else "其他",
        "topics": topics or ["其他"],
        "matchTerm": pairs[0][2].strip() if pairs else "",
        "matchWhere": where,
        "score": score,
        "authors": authors,
        "authorMore": more,
        "abstract": _clean(abstract),
    }


def collect(reports_dir: Path, topic_labels: list[str] | None = None
            ) -> tuple[list[dict], list[dict], list[str]]:
    """Parse every report into ``(articles, reports, topics)``.

    Reports are walked newest first and an article is kept only on its first
    sighting, so a paper that shows up in several days' reports appears once,
    with the freshest metadata.

    ``topic_labels`` is ``config.json``'s keyword order and wins outright. That
    matters when a topic has just been added: no report on disk mentions it yet,
    but it still has to get a tab, otherwise the category is invisible until the
    next report happens to contain it. Labels seen only in the reports are
    appended afterwards, so a report from an older config still renders.
    """
    # rglob, not glob: a day is now one top-level file plus one file per
    # discipline subdirectory. Sorting by stem keeps days in order regardless
    # of which folder a file sits in.
    paths = sorted(reports_dir.rglob("*.md"), key=lambda p: p.stem, reverse=True)
    by_day: dict[str, dict] = {}
    articles: list[dict] = []
    topics: list[str] = [t for t in (topic_labels or []) if t]
    seen: dict[str, dict] = {}

    for path in paths:
        meta, entries = parse_report(path)
        # Several files share a date now, so the day's row accumulates instead
        # of being appended once per file.
        day = by_day.setdefault(meta["date"], {"date": meta["date"], "generated": "", "count": 0})
        day["count"] += len(entries)
        day["generated"] = max(day["generated"], meta.get("generated", "") or "")
        for label in meta.get("topics", []):
            if label and label not in topics:
                topics.append(label)
        for entry in entries:
            key = (entry["doi"] or entry["title"]).lower()
            if key in seen:
                seen[key]['reportDate'] = min(seen[key]['reportDate'], entry['reportDate'])
                continue
            seen[key] = entry
            for label in entry["topics"]:
                if label != "其他" and label not in topics:
                    topics.append(label)
            entry["tkey"] = THEME_BY_TOPIC.get(entry["topic"], "other")
            articles.append(entry)

    # Sort here as well as in the browser: the ids below are array positions,
    # so they must be handed out *after* the final order is fixed.
    articles.sort(key=lambda a: (a['reportDate'], _sort_date(a["pubdate"])), reverse=True)
    for index, entry in enumerate(articles):
        entry["id"] = index

    reports = sorted(by_day.values(), key=lambda r: r["date"], reverse=True)
    return articles, reports, topics


def build_html(articles: list[dict], reports: list[dict], topics: list[str],
               *, project: str, generated_at: str, journal_names=None) -> str:
    """Render the self-contained page."""
    payload = json.dumps(
        {
            "articles": [{k: v for k, v in a.items() if k not in ('score', 'tier', 'tierLabel')} for a in articles],
            "journals": journal_names or list(dict.fromkeys(a.get('journal', '') for a in articles)),
            "reports": reports,
            "topics": topics,
            "themeKeys": list(THEME_KEYS),
            "topicTheme": THEME_BY_TOPIC,
            "generated": generated_at,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    # Keep the payload safe to sit inside a <script> element.
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    return (
        _TEMPLATE
        .replace("/*__DATA__*/", payload)
        .replace("__APP_JS__", Path(__file__).with_name('client.js').read_text(encoding='utf-8'))
        .replace("__PROJECT__", html.escape(project))
        .replace("__GEN__", generated_at)
        .replace("__TOTAL__", str(len(articles)))
    )


def write_cards(reports_dir: Path, out_path: Path, *, project: str = "文献日报",
                topic_labels: list[str] | None = None, keywords=None, tiers=None, journal_names=None, log=None) -> Path | None:
    """Build the page from ``reports_dir`` into ``out_path``.

    Returns the written path, or ``None`` when there is nothing to publish.
    """
    articles, reports, topics = collect(Path(reports_dir), topic_labels)
    if keywords is not None:
        # Reclassify existing cards too, without refetching or touching the ledger.
        scorer = Scorer(keywords, [], [])
        topics = list(topic_labels or [])
        for article in articles:
            scored = scorer.score(SimpleNamespace(title=article['title'], abstract=article['abstract'], doi=article['doi']))
            labels = scored.labels or ['其他']
            article.update(topics=labels, topic=labels[0],
                           matchTerm=scored.matches[0].term if scored.matches else '',
                           matchWhere='、'.join(f"{'标题' if m.field_name == 'title' else '摘要'}：{m.term}" for m in scored.matches),
                           tkey=THEME_BY_TOPIC.get(labels[0], 'other'))
            for label in labels:
                if label not in topics:
                    topics.append(label)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    out_path.write_text(
        build_html(articles, reports, topics, project=project, generated_at=generated_at, journal_names=journal_names),
        encoding="utf-8",
        newline="\n",
    )
    if out_path.name != 'favorites.html':
        target = html.escape(out_path.name + '#favorites', quote=True)
        out_path.with_name('favorites.html').write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>我的收藏</title>'
            f'<meta http-equiv="refresh" content="0;url={target}"><a href="{target}">打开我的收藏</a></html>',
            encoding='utf-8')
    if log:
        log.info("cards page written: %s (%d articles from %d reports)",
                 out_path, len(articles), len(reports))
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the static card-wall page from reports/")
    parser.add_argument("--reports", default="reports", help="directory holding the Markdown reports")
    parser.add_argument("--out", default="docs/index.html", help="output HTML path")
    parser.add_argument("--project", default="文献日报", help="project name shown in the header")
    parser.add_argument("--config", default="config.json",
                        help="config.json, read only to get the keyword label order")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    topic_labels: list[str] = []
    cfg = {}
    cfg_path = Path(args.config)
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            topic_labels = [k.get("label", "") for k in cfg.get("keywords", [])]
        except (OSError, json.JSONDecodeError) as exc:
            print(f"警告：{cfg_path} 读取失败（{exc}），改用日报里的标签顺序。")

    written = write_cards(Path(args.reports), Path(args.out),
                          project=args.project, topic_labels=topic_labels,
                          keywords=cfg.get('keywords'), tiers=cfg.get('tiers'))
    if written is None:
        print(f"没有在 {args.reports} 找到任何日报，未生成页面。")
        return 1
    print(f"已生成 {written}")
    return 0


_TEMPLATE = Path(__file__).with_name('ui.html').read_text(encoding='utf-8')


if __name__ == "__main__":
    raise SystemExit(main())
