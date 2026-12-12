"""Public extraction regressions: generated images only, no online providers."""
import asyncio
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from paa import gallery, lexical
from paa.cards import save
from paa.library import LOCAL, PROJECT, SourceError
from paa.search import Search, build_index
from paa.server import create_server
from test_source_integrity import FixtureEncoder


class PublicDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=LOCAL)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.library = self.root / 'sample.library'
        self.state = self.root / 'state'
        for i in range(14):
            item = self.library / 'images' / f'I{i:02d}.info'
            item.mkdir(parents=True)
            exif = Image.Exif()
            exif[0x010F] = 'Synthetic Camera'
            Image.new('RGB', (900, 600), (i * 15, 80, 120)).save(item / 'image.jpg', exif=exif)
            annotation = '海边 逆光 人物' if i == 0 else ('海边 ' * 20 if i == 1 else '海边 插画')
            save(item / 'metadata.json', {'id': f'I{i:02d}', 'name': 'image', 'ext': 'jpg',
                 'annotation': annotation, 'folders': ['F1'], 'tags': [], 'comments': []})
        save(self.library / 'metadata.json', {'folders': [{'id': 'F1', 'name': '测试文件夹', 'children': []}]})
        self.settings = {'library': self.library, 'index_dir': self.state,
                         'allow_preview_to_agent': True, 'allow_paid_api': False}
        self.images = Search(self.settings, self.state, FixtureEncoder())
        config = self.root / 'settings.json'
        save(config, {**self.settings, 'library': str(self.library), 'index_dir': str(self.state)})
        self.server = create_server(config)
        # The test runner redirects tempfile outside the instance but inside the
        # public project's isolated temporary root. No private task directory.
        self.output = tempfile.TemporaryDirectory()
        self.addCleanup(self.output.cleanup)
        self.target = Path(self.output.name) / 'gallery'

    def call(self, tool, **arguments):
        result = asyncio.run(self.server.call_tool(tool, arguments))
        if isinstance(result, tuple):
            content, data = result
        elif isinstance(result, list):
            content, data = result, None
        else:
            content, data = result.content, result.structuredContent
        return content, data or json.loads(content[0].text)

    def export(self, **extra):
        return gallery.export(self.images, str(self.target), '合成策划',
                              [{'title': '逆光', 'note': '看 #1', 'items': [{'asset_id': 'I00', 'caption': '<script>bad</script>'}]}],
                              **extra)

    def test_documented_queries_follow_second_image_into_gallery(self):
        import re

        guide = (Path(__file__).resolve().parents[1] / 'docs/extensions.md').read_text(encoding='utf-8')
        examples = [json.loads(body) for body in re.findall(r'```json\n(.*?)\n```', guide, re.S)]
        search = next(item for item in examples if 'queries' in item)
        follow = next(item for item in examples if 'asset_id' in item)
        self.assertIs(search['allow_online'], False)
        for i, note in enumerate(['窗边 人物', '窗前 人物', '隔着门缝', '窗边 人物 插画']):
            path = self.library / 'images' / f'I{i:02d}.info' / 'metadata.json'
            save(path, {**json.loads(path.read_text(encoding='utf-8')), 'annotation': note})

        content, data = self.call('search_images', **search)
        self.assertTrue(any(item.type == 'image' for item in content))
        self.assertCountEqual([r['context_summary']['note'] for r in data['results']],
                              ['窗边 人物', '窗前 人物', '隔着门缝'])
        second = next(r for r in data['results'] if r['number'] == 2)
        follow['asset_id'] = second['asset_id']
        content, full = self.call('get_image', **follow)
        self.assertTrue(any(item.type == 'image' for item in content))
        self.assertEqual(full['asset_id'], second['asset_id'])
        self.assertIn(full['context']['annotation'], ('窗边 人物', '窗前 人物'))
        _, exported = self.call('export_gallery', output_dir=str(self.target), title='接续第 2 张',
                                sections=[{'title': '现场', 'items': [follow]}])
        self.assertEqual(exported['items'][0]['asset_id'], second['asset_id'])
        self.assertIn('data:image/jpeg;base64,', Path(exported['html']).read_text(encoding='utf-8'))

    def test_coverage_precedes_repeated_single_condition_and_reports_missing(self):
        result = self.images.search('海边 逆光', route='metadata')
        self.assertEqual(result['results'][0]['eagle_id'], 'I00')
        self.assertEqual(result['results'][0]['metadata_match']['missing'], [])
        self.assertEqual(result['results'][1]['metadata_match']['missing'], ['逆光'])
        self.assertEqual(result['concepts'], ['海边', '逆光'])

    def test_alternatives_exclusions_folder_names_and_single_chinese_character(self):
        result = self.images.search('海边 人像|人物 -插画', route='metadata')
        self.assertEqual({row['eagle_id'] for row in result['results']}, {'I00', 'I01'})
        self.assertEqual(result['results'][0]['metadata_match']['missing'], [])
        self.assertEqual(result['excluded_count'], 12)
        self.assertEqual(len(self.images.search('测试文件夹', route='metadata')['results']), 14)
        self.assertEqual(len(self.images.search('物', route='metadata')['results']), 1)
        self.assertEqual(lexical.split_query('k-pop －插画'), ('k-pop', ['插画']))
        with self.assertRaises(ValueError):
            self.images.search('-插画', route='metadata')

    def test_vector_exclusions_are_applied_before_limit(self):
        build_index(self.settings, local=self.state, encoder=FixtureEncoder())
        result = self.images.search('海边 -插画', route='vector', limit=2)
        self.assertEqual({row['eagle_id'] for row in result['results']}, {'I00', 'I01'})

    def test_default_sheet_is_explicitly_a_summary_then_batch_fetches_full_context(self):
        content, data = self.call('search_images', query='海边', route='metadata', limit=14)
        self.assertIn('screening_only', data['detail'])
        self.assertEqual(len([c for c in content if c.type == 'image']), 1)
        self.assertEqual([r['number'] for r in data['results']], list(range(1, 15)))
        self.assertIn('context_summary', data['results'][0])
        self.assertNotIn('context', data['results'][0])
        ids = [r['asset_id'] for r in data['results'][:2]]
        content, full = self.call('get_image', asset_ids=[*ids, ids[0], 'MISSING'])
        self.assertEqual(len(full['results']), 2)
        self.assertTrue(all('annotation' in r['context'] for r in full['results']))
        self.assertEqual([e['asset_id'] for e in full['errors']], ['MISSING'])
        self.assertEqual(len([c for c in content if c.type == 'image']), 2)

    def test_explicit_images_and_full_sheet_preserve_context(self):
        content, data = self.call('search_images', query='海边', route='metadata', limit=14, view='images')
        self.assertEqual(len([c for c in content if c.type == 'image']), 14)
        self.assertIn('annotation', data['results'][0]['context'])
        _, sheet = self.call('search_images', query='海边', route='metadata', view='sheet', detail='full')
        self.assertIn('annotation', sheet['results'][0]['context'])

    def test_multiple_queries_keep_unique_ids_continuous_numbers_and_full_context(self):
        _, data = self.call('search_images', route='metadata', limit=2,
                            queries=[{'query': '海边'}, {'query': '海边'}])
        rows = data['results']
        self.assertEqual([r['number'] for r in rows], [1, 2, 3, 4])
        self.assertEqual(len({r['asset_id'] for r in rows}), 4)
        self.assertEqual([r['query_index'] for r in rows], [0, 0, 1, 1])
        with self.assertRaises(Exception):
            self.call('search_images', queries=[{'query': '海边'}, {'query': '海边', 'limit': 0}])

    def test_gallery_is_self_contained_escaped_and_metadata_free(self):
        data = self.export(facts=[{'label': '天气', 'value': '待定'}])
        page = (self.target / 'index.html').read_text(encoding='utf-8')
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;', page)
        self.assertNotIn('<script>bad', page)
        self.assertIn('data-ref="p1"', page)
        self.assertNotIn(str(self.library), page)
        self.assertIn("img-src data:", page)
        for name in (data['items'][0]['file'],):
            with Image.open(self.target / name) as image:
                self.assertEqual(dict(image.getexif()), {})
        import re
        embedded = re.findall(r'src="data:image/jpeg;base64,([^"]+)"', page)
        self.assertEqual(len(embedded), 1)
        with Image.open(io.BytesIO(base64.b64decode(embedded[0]))) as image:
            self.assertEqual(dict(image.getexif()), {})
        self.assertEqual(json.loads((self.target / gallery.MANIFEST).read_text(encoding='utf-8'))['items'][0]['asset_id'],
                         self.images.get('I00')['asset_id'])

    def test_gallery_refuses_library_project_foreign_directory_and_edited_files(self):
        for target in (self.library / 'output', PROJECT / 'output', Path('relative')):
            with self.assertRaises(ValueError):
                gallery.export(self.images, str(target), 'x', [])
        self.target.mkdir()
        (self.target / 'mine.txt').write_text('keep')
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual((self.target / 'mine.txt').read_text(), 'keep')
        (self.target / 'mine.txt').unlink()
        self.export()
        page = self.target / 'index.html'
        page.write_text('user changed it')
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual(page.read_text(), 'user changed it')

    def test_gallery_preserves_id_and_unowned_files_on_regeneration(self):
        self.export()
        first = json.loads((self.target / gallery.MANIFEST).read_text(encoding='utf-8'))
        (self.target / 'notes.md').write_text('keep')
        self.export(notes='新说明')
        second = json.loads((self.target / gallery.MANIFEST).read_text(encoding='utf-8'))
        self.assertEqual(first['gallery_id'], second['gallery_id'])
        self.assertEqual((self.target / 'notes.md').read_text(), 'keep')

    def test_gallery_stale_id_and_invalid_attachment_write_nothing(self):
        row = self.images.get('I00')
        Image.new('RGB', (20, 20), 'black').save(row['source_path'])
        with self.assertRaises(SourceError):
            gallery.export(self.images, str(self.target), 'x', [{'items': [{'asset_id': row['asset_id']}]}])
        self.assertFalse(self.target.exists())
        with self.assertRaises(ValueError):
            self.export(attachments=[{'path': str(self.root / 'missing.png')}])
        self.assertFalse(self.target.exists())

    def test_attachments_have_explicit_source_and_no_original_path_or_exif(self):
        photo = self.library / 'images/I01.info/image.jpg'
        result = self.export(attachments=[{'path': str(photo), 'source': 'web', 'url': 'https://example.test/post', 'credit': 'Synthetic'}])
        with Image.open(self.target / result['attachments'][0]['file']) as image:
            self.assertEqual(dict(image.getexif()), {})
        manifest = (self.target / gallery.MANIFEST).read_text(encoding='utf-8')
        self.assertNotIn(str(photo), manifest)
        self.assertIn('网络来源：Synthetic', (self.target / 'index.html').read_text(encoding='utf-8'))

    def test_manifest_cannot_escape_target_and_unowned_collision_is_preserved(self):
        self.export()
        path = self.target / gallery.MANIFEST
        value = json.loads(path.read_text(encoding='utf-8'))
        value['files']['../outside.txt'] = '0' * 64
        save(path, value)
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.target.parent / 'outside.txt').exists())

    def test_export_mcp_and_plan_file_stay_local_and_explicit(self):
        plan = self.target / '_work/plan.json'
        save(plan, {'title': '计划文件', 'sections': [{'title': '组', 'items': [{'asset_id': 'I00'}]}]})
        _, data = self.call('export_gallery', output_dir=str(self.target), plan_path=str(plan))
        self.assertEqual(data['count'], 1)
        with self.assertRaises(ValueError):
            gallery.load_plan(str(self.target), str(self.target.parent / 'outside.json'))
    def test_cloud_never_exposes_gallery(self):
        try:
            from fastmcp import FastMCP
        except ImportError:
            self.skipTest('optional cloud adapter not installed')
        cloud = create_server(self.root / 'settings.json', mcp=FastMCP('synthetic'),
                              image_result=lambda *args: None, allow_reference_paths=False)
        self.assertNotIn('export_gallery', {t.name for t in asyncio.run(cloud.list_tools())})

    def test_packaged_verifier_contract_matches_local_server(self):
        from paa.runtime_check import LOCAL_TOOL_NAMES
        names = sorted(t.name for t in asyncio.run(self.server.list_tools()))
        self.assertEqual(names, sorted(LOCAL_TOOL_NAMES))


if __name__ == '__main__':
    unittest.main()
