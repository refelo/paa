"""Behavior regressions from the 2026-10-13 public-code review. Synthetic data only."""
import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from paa.cards import fingerprint, keyword_scores, read, save, validate
from paa.installation import mcp_config
from paa.library import LOCAL, SourceError, load_image
from paa.notes import apply_draft
from paa.search import Search, build_index
from test_source_integrity import FixtureEncoder
from test_cards import fixture


class ReviewImages(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=LOCAL)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'fixture.library'
        self.state = self.base / 'runtime'
        self.settings = {'library': self.root, 'index_dir': self.state,
                         'allow_preview_to_agent': True, 'allow_paid_api': False}
        self.make('A', 'red', '黑猫在屋顶')
        self.engine = Search(self.settings, self.state, FixtureEncoder())

    def make(self, name, color, annotation=''):
        folder = self.root / 'images' / (name + '.info')
        folder.mkdir(parents=True)
        Image.new('RGB', (32, 48), color).save(folder / 'image.png')
        save(folder / 'metadata.json', {'id': name, 'name': 'image', 'ext': 'png',
                                       'annotation': annotation, 'tags': ['保留']})
        return folder

    def test_01_write_conflict_preserves_new_human_text(self):
        row = self.engine.get('A')
        draft = self.state / 'draft.json'
        save(draft, {'asset_id': row['asset_id'], 'body': 'AI 新稿',
                     'base_annotation_sha256': hashlib.sha256('黑猫在屋顶'.encode()).hexdigest()})
        metadata = self.root / 'images/A.info/metadata.json'
        writes = []
        def api(endpoint, data=None):
            if endpoint == 'library/info':
                save(metadata, {**read(metadata), 'annotation': '用户刚刚修改的文字'})
                return {'library': {'path': str(self.root)}}
            if endpoint == 'item/info':
                return read(metadata)
            writes.append(data)
        with self.assertRaisesRegex(SourceError, '冲突|改变'):
            apply_draft(SimpleNamespace(images=self.engine, settings=self.settings), draft, apply=True, api=api)
        self.assertEqual(writes, [])
        self.assertEqual(read(metadata)['annotation'], '用户刚刚修改的文字')

    def test_06_chinese_single_character_in_images_and_cards(self):
        self.assertIn('a', keyword_scores('猫', {'a': '黑猫在屋顶', 'b': '晴天'}))
        self.assertEqual(self.engine.search('猫', route='metadata')['results'][0]['eagle_id'], 'A')

    def test_07_follow_unindexed_stable_id(self):
        build_index(self.settings, local=self.state, encoder=FixtureEncoder())
        self.make('NEW', 'blue', '新来的蓝色图片')
        row = self.engine.search('新来', route='metadata')['results'][0]
        result = self.engine.search(reference_id=row['asset_id'])
        self.assertEqual([r['eagle_id'] for r in result['results']], ['A'])
        Image.new('RGB', (32, 48), 'green').save(Path(row['source_path']))
        with self.assertRaisesRegex(SourceError, '替换|改变'):
            self.engine.search(reference_id=row['asset_id'])

    def test_08_corrupt_derived_index_degrades_and_status_agrees(self):
        for fault in ('missing_table', 'dimension', 'nan'):
            with self.subTest(fault=fault):
                build_index(self.settings, local=self.state, encoder=FixtureEncoder(), rebuild=True)
                with closing(sqlite3.connect(self.state / 'index.sqlite3')) as db, db:
                    if fault == 'missing_table':
                        db.execute('DROP TABLE images')
                    elif fault == 'dimension':
                        db.execute("UPDATE meta SET value='999' WHERE key='dimension'")
                    else:
                        import numpy as np
                        db.execute('UPDATE images SET vector=?', (np.array([float('nan')]*3, dtype='float32').tobytes(),))
                self.assertEqual(self.engine.status()['vector_index']['state'], 'unavailable')
                result = self.engine.search('黑猫')
                self.assertEqual(result['effective_route'], 'metadata')
                self.assertEqual(len(result['results']), 1)
                self.assertTrue(result['warnings'])

    def test_09_keyword_ignores_online_default_without_provider(self):
        self.settings['query_online_default'] = True
        with patch('paa.voyage.VoyageEncoder', side_effect=AssertionError('no provider')):
            self.assertEqual(len(self.engine.search('黑猫', route='metadata', allow_online=None)['results']), 1)

    def test_10_frozen_hash_matches_bytes_given_to_encoder(self):
        path = self.root / 'images/A.info/image.png'
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        real_load = load_image
        def swapped(root, item):
            Image.new('RGB', (32, 48), 'blue').save(path)
            return real_load(root, item)
        encoder = Mock(wraps=FixtureEncoder())
        with patch('paa.incremental.load_image', side_effect=swapped):
            with self.assertRaisesRegex(SourceError, '冻结|改变'):
                from paa.incremental import build_index as build
                build(self.settings, local=self.state, encoder=encoder,
                      item_ids=['A'], expected_hashes={'A': expected})
        encoder.encode.assert_not_called()
        self.assertFalse((self.state / 'index.sqlite3').exists())

    def test_11_unreadable_metadata_keeps_old_index(self):
        build_index(self.settings, local=self.state, encoder=FixtureEncoder())
        before = (self.state / 'index.sqlite3').read_bytes()
        (self.root / 'images/A.info/metadata.json').write_text('{')
        with self.assertRaisesRegex(SourceError, '读取|确认'):
            build_index(self.settings, local=self.state, encoder=FixtureEncoder())
        self.assertEqual((self.state / 'index.sqlite3').read_bytes(), before)


class ReviewConfiguration(unittest.TestCase):
    def test_network_guard_still_rejects_eagle_and_external_connections(self):
        import os
        import socket
        if os.environ.get('PAA_ISOLATED_TESTS') != '1':
            self.skipTest('Safety probe only runs under the network-blocking test runner')
        for address in (('127.0.0.1', 41595), ('192.0.2.1', 443)):
            with socket.socket() as connection:
                with self.assertRaisesRegex(RuntimeError, 'network'):
                    connection.connect(address)

    def test_02_all_toml_spellings_remove_only_owned_server(self):
        for source in ('[mcp_servers."paa_public"]\nenabled=true\n',
                       "[mcp_servers.'paa_public']\nenabled=true\n",
                       'mcp_servers.paa_public = {enabled=true}\n',
                       'mcp_servers = {paa_public={enabled=true}, other={enabled=false}}\n'):
            with self.subTest(source=source):
                original = '# retained comment\nmodel="keep"\n' + source
                output = mcp_config(original, None)
                parsed = tomllib.loads(output)
                self.assertNotIn('paa_public', parsed.get('mcp_servers', {}))
                self.assertEqual(parsed['model'], 'keep')
                self.assertIn('# retained comment', output)

    def test_14_import_cannot_expand_receiver_authority(self):
        from paa.policy import imported_settings
        old = {'allow_paid_api': False, 'budget_usd': 0.01, 'query_online_default': False,
               'allow_preview_to_agent': False, 'aesthetics': 'disable', 'custom': 'keep'}
        value = imported_settings(old, library='lib', runtime='run', cards='cards')
        self.assertTrue(all(value[k] == v for k, v in old.items()))
        fresh = imported_settings({}, library='lib', runtime='run', cards='cards')
        self.assertFalse(fresh['allow_paid_api'])
        self.assertEqual(fresh['budget_usd'], 0)


class ReviewSources(unittest.TestCase):
    def setUp(self):
        from paa.distillation import Distillation
        self.temp = tempfile.TemporaryDirectory(dir=LOCAL)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.store = self.base / 'cards'
        save(self.store / 'cards/T1.json', fixture())
        self.task = Distillation(self.store)

    def test_04_fresh_init_is_idempotent_and_does_not_adopt_sources(self):
        self.task.initialize()
        self.assertEqual(self.task.inventory()['sources'], {})
        before = {str(p): p.read_bytes() for p in self.store.rglob('*') if p.is_file()}
        self.task.initialize()
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.store.rglob('*') if p.is_file()})

    def test_12_registration_returns_actual_existing_source_id(self):
        from paa.source_registry import register, INVENTORY
        self.task.initialize()
        text = self.base / 'lesson.txt'
        text.write_text('完整的示例材料。', encoding='utf-8')
        first = register(self.task, [text], apply=True)
        sid = first['source_ids'][str(text.resolve())]
        inventory = read(self.store / INVENTORY)
        inventory['sources']['LEGACY'] = inventory['sources'].pop(sid)
        inventory['sources']['LEGACY']['source_id'] = 'LEGACY'
        save(self.store / INVENTORY, inventory)
        self.assertEqual(register(self.task, [text], apply=True)['source_ids'][str(text.resolve())], 'LEGACY')

    def test_13_mixed_provenance_preserved_in_preview_and_apply(self):
        from paa.source_registry import register
        self.task.initialize()
        text = self.base / 'lesson.txt'
        text.write_text('完整语境与限制。', encoding='utf-8')
        sid = register(self.task, [text], apply=True)['new_sources'][0]
        self.task.show(sid)
        self.task.stage({'batch_id': 'B', 'full_text_read': True,
                         'sources': [{'id': sid, 'decision': 'read_pending_synthesis'}],
                         'drafts': [{'id': 'D', 'kind': 'technique', 'domain': '摄影',
                                     'title': '条件', 'content': '已读条件和边界', 'source_ids': [sid]}]})
        original = self.task.store.snapshot()[0]['T1']
        plan = {'queue_etag': self.task.status()['queue_etag'], 'operations': [{
            'target_id': 'T1', 'expected_etag': fingerprint(original), 'draft_ids': ['D'],
            'patch': {'agent_notes': ['领域：摄影']}}]}
        self.task.merge(plan)
        self.assertEqual(self.task.store.snapshot()[0]['T1'], original)
        self.task.merge(plan, apply=True)
        result = self.task.store.snapshot()[0]['T1']
        validate(result)
        self.assertEqual(result['source_refs'], original['source_refs'])
        self.assertEqual(len(result['video_ids']), 1)
        self.assertEqual(result['schema_version'], 3)

    def test_09_cards_keyword_is_offline_even_with_online_default(self):
        from paa.workspace import Workspace
        workspace = Workspace({'card_store': self.store, 'allow_paid_api': False, 'query_online_default': True})
        with patch('paa.workspace.VoyageEncoder', side_effect=AssertionError('no provider')):
            self.assertTrue(workspace.search_cards('窗光')['candidates'])


if __name__ == '__main__':
    unittest.main()
