"""Bounded synthetic retrieval measurements; no real gallery or provider access."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import tracemalloc
import uuid

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=1000)
    args = parser.parse_args()
    if not 20 <= args.count <= 2000:
        parser.error('synthetic count must be 20..2000')
    base = ROOT / '.local/qa/retrieval-benchmark' / (time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    os.environ['PAA_WORKSPACE'] = str(base)
    from paa.cards import save
    from paa.library import asset_id
    from paa.search import Search
    from paa.incremental import build_index
    library = base / 'synthetic.library'
    settings = {'library': library, 'index_dir': base / 'runtime',
                'allow_preview_to_agent': True, 'allow_paid_api': False}
    for i in range(args.count):
        name = f'S{i:05d}'
        folder = library / 'images' / (name + '.info')
        folder.mkdir(parents=True)
        Image.new('RGB', (48, 64), (i % 251, (i // 251) % 251, 100)).save(folder / 'image.png')
        save(folder / 'metadata.json', {'id': name, 'name': 'image', 'ext': 'png',
             'annotation': f'合成蓝色窗光参考 黑猫在屋顶 {i}', 'tags': ['synthetic']})
    class Encoder:
        def encode(self, *, images=None, text=None):
            return np.ones((len(images if images is not None else text), 1024), dtype='float32')
    build_index(settings, encoder=Encoder())
    search = Search(settings, encoder=Encoder())
    results = []
    for route in ('metadata', 'vector', 'hybrid'):
        tracemalloc.start()
        start = time.perf_counter()
        result = search.search('蓝色窗光', route=route, limit=20, allow_online=False)
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        payload = json.dumps(result, ensure_ascii=False).encode()
        encoded_bytes = sum(Path(f['preview_path']).stat().st_size * 4 // 3
                            for row in result['results'] for f in row['frame_previews'])
        assert len(result['results']) == 20
        assert all(row['asset_id'] == asset_id(library, row['eagle_id'], row['content_sha256']) for row in result['results'])
        results.append({'route': route, 'seconds': round(elapsed, 4), 'peak_python_bytes': peak,
                        'json_bytes': len(payload), 'base64_image_bytes': encoded_bytes, 'returned': 20})
    output = base / 'benchmark.json'
    save(output, {'count': args.count, 'results': results, 'provider': 'synthetic',
                  'boundary': 'not a full-library quality test; tracemalloc is not process RSS'})
    print(json.dumps({'report': str(output), 'results': results}))


if __name__ == '__main__':
    main()
