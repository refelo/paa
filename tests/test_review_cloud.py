"""Cloud transfer checks use a local synthetic receiver; no SSH, OAuth or API calls."""
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from paa.cards import CardStore, read, save
from paa.cloud_importer import import_snapshot
from paa.cloud_transfer import snapshot
from paa.library import LOCAL
from test_cards import fixture

ROOT = Path(__file__).resolve().parents[1]


class ReviewCloud(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=LOCAL)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / 'source'
        self.library = self.base / 'source.library'
        folder = self.library / 'images/A.info'
        folder.mkdir(parents=True)
        Image.new('RGB', (20, 30), 'blue').save(folder / 'a.png')
        save(folder / 'metadata.json', {'id': 'A', 'name': 'a', 'ext': 'png'})
        self.store = self.source / '.local/data/cards'
        save(self.store / 'cards/T1.json', fixture())
        CardStore(self.store)
        save(self.source / '.local/workspace.json', {'library': str(self.library),
             'card_store': str(self.store), 'index_dir': str(self.source / '.local/runtime')})
        self.config = {'source_workspace': str(self.source), 'library': str(self.library)}
        self.staging = self.base / 'staging'
        self.staging.mkdir()
        self.receiver = self.base / 'receiver'

    def transfer(self):
        files, payloads, summary = snapshot(self.config, self.staging)
        for name, source in files.items():
            target = self.receiver / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        for name, data in payloads.items():
            target = self.receiver / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return summary

    def test_14_15_16_offline_transfer_preserves_policy_and_removes_old_preference(self):
        local = self.receiver / 'workspace/.local'
        policy = {'allow_paid_api': False, 'budget_usd': 0.01, 'allow_preview_to_agent': False,
                  'query_online_default': False, 'aesthetics': 'disable', 'custom': 'keep'}
        save(local / 'workspace.json', policy)
        reference = local / 'data/user-reference.md'
        reference.parent.mkdir(parents=True)
        reference.write_text('old preference', encoding='utf-8')
        summary = self.transfer()
        self.assertEqual(summary['user_reference'], 'absent')
        self.assertEqual(summary['image_vectors'], 'absent')
        import_snapshot(self.receiver)
        current = read(local / 'workspace.json')
        self.assertTrue(all(current[k] == value for k, value in policy.items()))
        self.assertFalse(reference.exists())
        self.assertFalse((local / 'runtime/index.sqlite3').exists())
        self.assertEqual(len(CardStore(local / 'data/cards').snapshot()[0]), 1)
        self.assertEqual(import_snapshot(self.receiver)['image_vectors'], 'absent')

    def test_14_refresh_defaults_do_not_construct_a_provider(self):
        spec = importlib.util.spec_from_file_location('review_refresh', ROOT / 'scripts/cloud_refresh.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        settings = {'index_dir': str(self.base / 'runtime'), 'allow_paid_api': False,
                    'budget_usd': 0, 'maintenance_vectors': False}
        fake_workspace = Mock()
        fake_workspace.status.return_value = {'card_vector_index': {'state': 'missing'}}
        with patch.object(module, 'Workspace', return_value=fake_workspace), \
                patch.object(module, 'build_index', side_effect=AssertionError('not requested')):
            result = module.refresh(settings, {'sync_id': 'test', 'data_fingerprint': 'f'})
        self.assertEqual(result['vectors'], 'not_requested')
        fake_workspace.index_cards.assert_not_called()


if __name__ == '__main__':
    unittest.main()
