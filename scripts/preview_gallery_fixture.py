"""Serve only a synthetic gallery fixture on loopback for manual browser acceptance."""
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import time
import uuid

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def main():
    directory = ROOT / '.local/qa/gallery-preview' / (time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    directory.mkdir(parents=True)
    frames = []
    for index, color in enumerate(('#245599', '#994455', '#35754d')):
        image = Image.new('RGB', (640, 400), color)
        draw = ImageDraw.Draw(image)
        draw.rectangle((70 + index * 110, 120, 170 + index * 110, 250), fill='white')
        draw.text((24, 25), f'SYNTHETIC FRAME {index}', fill='white')
        buffer = io.BytesIO()
        image.save(buffer, 'JPEG')
        image.close()
        data = 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode()
        frames.append({'frame_index': index, 'image_url': data, 'large_image_url': data})
    output = {'pictures': [{'number': 1, 'image_id': 'synthetic-A', 'caption': '合成动图：切换代表帧，检查编号与大图一致。',
                           'image_url': frames[0]['image_url'], 'large_image_url': frames[0]['large_image_url'], 'frames': frames},
                          {'number': 2, 'image_id': 'synthetic-B', 'caption': '合成静态图：返回列表后编号保持不变。',
                           'image_url': frames[1]['image_url'], 'large_image_url': frames[1]['large_image_url']}]}
    gallery = (ROOT / 'paa/gallery.html').read_text(encoding='utf-8')
    (directory / 'gallery.html').write_text(gallery, encoding='utf-8')
    fixture = '<!doctype html><meta charset="utf-8"><title>PAA 合成画廊验收</title><style>body{margin:0}iframe{border:0;width:100%;height:900px}</style><iframe title="PAA 合成画廊" src="gallery.html"></iframe><script>'
    fixture += 'const output=' + json.dumps(output, ensure_ascii=False) + ';'
    fixture += '''window.addEventListener('message',event=>{
const frame=document.querySelector('iframe');if(event.source!==frame.contentWindow)return;
const m=event.data;if(m.method==='ui/initialize'){
frame.contentWindow.postMessage({jsonrpc:'2.0',id:m.id,result:{hostContext:{availableDisplayModes:['inline','fullscreen'],displayMode:'inline'}}},'*');
frame.contentWindow.postMessage({jsonrpc:'2.0',method:'ui/notifications/tool-result',params:{structuredContent:output}},'*');
}else if(m.method==='ui/request-display-mode')frame.contentWindow.postMessage({jsonrpc:'2.0',id:m.id,result:{mode:m.params.mode}},'*');
});</script>'''
    (directory / 'index.html').write_text(fixture, encoding='utf-8')
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(directory)))
    print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}/index.html', 'directory': str(directory)}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
