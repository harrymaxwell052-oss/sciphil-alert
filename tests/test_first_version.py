"""Offline integration checks. Fictional fixtures never enter docs/ or reports/."""
import copy
import json
import logging
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run
from jalert.cards import collect, build_html, write_cards, THEME_BY_TOPIC
from jalert.config import load_config
from jalert.fetch import Item, make_uid, collect_items, parse_feed, FetchError
from jalert.score import Scorer


class FirstVersion(unittest.TestCase):
    def test_pipeline_preserves_zero_score_full_abstract_and_deduplicates(self):
        cfg = load_config()
        self.assertEqual(len(cfg['journals']), 8)
        self.assertEqual(cfg['tiers'], {})
        self.assertEqual(cfg['output']['max_entries'], 0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cfg = copy.deepcopy(cfg)
            cfg.update(_root=directory, reports_dir=str(root/'reports'),
                       log_dir=str(root/'logs'), state_db=str(root/'state/seen.sqlite'))
            cfg['output']['cards_html'] = 'docs/index.html'
            items = []
            for i, journal in enumerate(cfg['journals']):
                doi = f'10.0000/test-fixture-{i}'
                items.append(Item(uid=make_uid(doi, '', ''), title=f'Unclassified fixture {i}',
                                  doi=doi, url=f'https://doi.org/{doi}', journal=journal['name'],
                                  date='2026-11-28', abstract='Long abstract fixture. '*60,
                                  authors=['Test Author'], source='crossref'))
            statuses = [dict(journal=j['name'], source='crossref', ok=True,
                             items=1, seconds=0, note='offline fixture') for j in cfg['journals']]
            with patch.object(run, 'load_config', return_value=cfg), patch.object(run, 'collect_items', return_value=(items, statuses)):
                self.assertEqual(run.main(['--once', '--no-push', '--date', '2026-11-28']), 0)
                self.assertEqual(run.main(['--once', '--no-push', '--date', '2026-11-28']), 0)
            articles, reports, _ = collect(root/'reports')
            self.assertEqual(len(articles), 8)
            self.assertTrue(all(a['score'] is None for a in articles))
            report_text = next((root/'reports').glob('*.md')).read_text()
            self.assertNotIn('**得分**', report_text)
            self.assertNotIn('必读', report_text)
            self.assertTrue(all(a['abstract'] == items[0].abstract.strip() for a in articles))
            self.assertEqual({a['jabbr'] for a in articles}, {'BJPS', 'PoS', 'Synthese', 'SHPS', 'P&T', '自然辩证法通讯', '自然辩证法研究', '科哲研究'})
            self.assertTrue(all(a['url'] == 'https://doi.org/'+a['doi'] for a in articles))
            with sqlite3.connect(cfg['state_db']) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM articles').fetchone()[0], 8)
            page = (root/'docs/index.html').read_text()
            self.assertIn('科哲文献雷达', page)
            self.assertNotIn('大气环境文献日报', page)
            prior = (root/'docs/index.html').read_bytes()
            failed = [dict(journal=j['name'], source='crossref', ok=False, items=0, seconds=0, note='offline failure') for j in cfg['journals']]
            with patch.object(run, 'load_config', return_value=cfg), patch.object(run, 'collect_items', return_value=([], failed)):
                self.assertEqual(run.main(['--once', '--no-push']), 1)
            self.assertEqual((root/'docs/index.html').read_bytes(), prior)

    def test_empty_page_and_embedded_script_escaping(self):
        page = build_html([], [], [], project='科哲文献雷达', generated_at='not a data refresh')
        self.assertIn('尚未载入论文', page)
        page = build_html([{'title': '</script><script>alert(1)</script>'}], [], [], project='<test>', generated_at='test')
        self.assertNotIn('</script><script>alert', page)
        self.assertIn('&lt;test&gt;', page)

    def test_sources_merge_abstract_and_doi(self):
        cfg = load_config()
        cfg['journals'] = [cfg['journals'][0]]
        doi = '10.0000/test-merge'
        one = Item(uid=make_uid(doi, '', ''), title='Fixture', doi=doi, date='2999-01-01')
        two = Item(uid=one.uid, title='Fixture', doi=doi, abstract='Source abstract', date=one.date)
        with patch('jalert.fetch._fetch_journal', return_value=([one, two], [])):
            items, _ = collect_items(cfg, logging.getLogger('test'))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].abstract, 'Source abstract')

    def test_chinese_rss_and_missing_date_not_invented(self):
        cfg = load_config()
        cfg['journals'] = cfg['journals'][5:]
        raw = '''<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item>
        <title>人工智能伦理与技术哲学</title><link>https://example.test/paper/1</link>
        <description><![CDATA[<p>科技伦理研究摘要。</p>]]></description><dc:creator>测试作者</dc:creator>
        </item></channel></rss>'''.encode()
        def response(journal, *args, **kwargs):
            return parse_feed(raw, journal), []
        with patch('jalert.fetch._fetch_journal', side_effect=response):
            items, _ = collect_items(cfg, logging.getLogger('test'))
        self.assertEqual(len(items), 1)  # same URL is deduplicated across sources
        self.assertEqual(items[0].date, '')
        self.assertEqual(items[0].authors, ['测试作者'])
        self.assertEqual(items[0].abstract, '科技伦理研究摘要。')
        with self.assertRaises(FetchError):
            parse_feed(b'<html><body>Verification required</body></html>', cfg['journals'][0])

    def test_classification_only_and_nine_distinct_colors(self):
        cfg = load_config()
        labels = [g['label'] for g in cfg['keywords']]
        self.assertEqual(len(labels), 9)
        self.assertEqual(labels[0], 'AI4MATH')
        self.assertEqual(len({THEME_BY_TOPIC[label] for label in labels}), 9)
        scorer = Scorer(cfg['keywords'], [], [])
        paper = Item(uid='fixture', title='Causal models and simulations', abstract='Ethics and model model model')
        self.assertEqual(scorer.score(paper).score, 0)  # legacy neutral field only
        paper = Item(uid='fixture', title='技术哲学与科技伦理', abstract='科学技术史研究')
        result = scorer.score(paper)
        self.assertEqual(result.score, 0)
        self.assertEqual(result.labels, ['技术哲学', '科学技术史', '科技伦理'])

    def test_existing_cards_are_reclassified_without_refetch(self):
        cfg = load_config()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root/'2026-11-28.md'
            report.write_text('''# Fixture\n## 其他相关（1）\n### 1. [科技伦理与隐私](https://example.test/paper)\n- **期刊**：自然辩证法通讯 ｜ **日期**：未知\n- **匹配**： ｜ **得分**：0\n> 技术哲学研究摘要。\n''')
            write_cards(root, root/'index.html', project='Test', topic_labels=[k['label'] for k in cfg['keywords']], keywords=cfg['keywords'], tiers=cfg['tiers'])
            text = (root/'index.html').read_text()
            payload = json.loads(text.split('id="DATA">', 1)[1].split('</script>', 1)[0])
            article = payload['articles'][0]
            self.assertNotIn('score', article)
            self.assertNotIn('tier', article)
            self.assertEqual(article['topics'], ['技术哲学', '科技伦理'])
            self.assertNotIn('技术哲学与科学史', payload['topics'])

    def test_ai4math_recall_and_legacy_archive_compatibility(self):
        cfg = load_config()
        scorer = Scorer(cfg['keywords'], [], [])
        for term in ['mathematics', 'autoformalization', 'Lean 4', 'AI4S', '知识生成方式', 'AI辅助科研', '科学研究范式', '数学']:
            self.assertIn('AI4MATH', scorer.score(Item(uid='fixture',title=term)).labels)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for day in ['2026-10-01', '2026-11-02']:
                (root/(day+'.md')).write_text('''# Fixture\n## 必读（1）\n### 1. [AI4Math and Lean](https://example.test/old)\n- **期刊**：Synthese ｜ **日期**：2026-10-01\n- **匹配**： ｜ **得分**：99\n> Formal mathematics.\n''')
            write_cards(root,root/'index.html',project='Test',topic_labels=[k['label'] for k in cfg['keywords']],keywords=cfg['keywords'])
            text=(root/'index.html').read_text()
            article=json.loads(text.split('id="DATA">')[1].split('</script>')[0])['articles'][0]
            self.assertEqual(article['reportDate'], '2026-10-01')
            self.assertEqual(article['topics'][0], 'AI4MATH')
            self.assertNotIn('score',article)
            self.assertTrue((root/'favorites.html').exists())
            self.assertIn('#favorites',(root/'favorites.html').read_text())


if __name__ == '__main__':
    unittest.main()
