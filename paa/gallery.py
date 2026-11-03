"""Explicit, portable gallery delivery, separate from the read-only library.

Only a new/empty folder or unchanged files owned by a prior export can be
written. Images are frozen before output and re-encoded without metadata.
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import re
import uuid

from PIL import Image, ImageOps

from .installation import atomic_bytes, digest, safe_path
from .library import PROJECT
from .gallery_page import render

MANIFEST = 'paa-gallery.json'


def text(value, limit=20000):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError('图册文字类型或长度无效。')
    return value.strip()


def encode(image, size):
    view = image.convert('RGB')
    view.thumbnail((size, size), Image.Resampling.LANCZOS)
    # A fresh image also drops image.info inherited from the original.
    clean = Image.new('RGB', view.size)
    clean.paste(view)
    buffer = io.BytesIO()
    clean.save(buffer, 'JPEG', quality=87)
    clean.close()
    view.close()
    return buffer.getvalue()


def target_folder(output_dir, library):
    target = Path(output_dir)
    if not target.is_absolute():
        raise ValueError('output_dir须为任务交付目录的绝对路径。')
    safe_path(target, '.')
    target = target.resolve()
    if target.is_relative_to(PROJECT.resolve()) or (library and target.is_relative_to(library.resolve())):
        raise ValueError('图册不能写入PAA项目目录或图库；请选择独立任务交付目录。')
    previous = None
    if target.exists():
        if not target.is_dir():
            raise ValueError('output_dir不是文件夹。')
        if any(p.name != '_work' or not p.is_dir() for p in target.iterdir()):
            path = safe_path(target, MANIFEST)
            try:
                previous = json.loads(path.read_text(encoding='utf-8'))
                if previous.get('kind') != 'paa-gallery' or previous.get('version') != 1:
                    raise ValueError('unsupported manifest')
                for name, sha in previous['files'].items():
                    owned = safe_path(target, name)
                    if owned.exists() and (not owned.is_file() or digest(owned.read_bytes()) != sha):
                        raise ValueError('exported file was edited')
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                raise ValueError('目录含其他内容或图册文件已改动；保留原目录并使用新目录。') from error
    return target, previous


def export(images, output_dir, title, sections, intro='', notes='', facts=None, attachments=None, client=''):
    images.require_sharing()
    target, previous = target_folder(output_dir, images.settings.get('library'))
    title, intro, notes = text(title, 200) or '参考图册', text(intro), text(notes)
    if not isinstance(sections, list) or not sections:
        raise ValueError('sections须为非空列表。')
    payloads, rows, groups, extras, thumbs = {}, [], [], [], {}

    def add_image(name, image):
        payloads[name] = encode(image, 1600)
        thumbs[name] = 'data:image/jpeg;base64,' + base64.b64encode(encode(image, 1000)).decode('ascii')

    # Resolve every source before creating any output directory.
    for section in sections:
        if not isinstance(section, dict) or not isinstance(section.get('items'), list) or not section['items']:
            raise ValueError('每组须含非空items。')
        group = {'title': text(section.get('title', ''), 200), 'note': text(section.get('note', ''), 8000), 'items': []}
        for item in section['items']:
            if not isinstance(item, dict) or not isinstance(item.get('asset_id'), str) or not item['asset_id']:
                raise ValueError('每张图须有本次检索选定的asset_id。')
            record, image = images.locate(item['asset_id'])
            try:
                number = len(rows) + 1
                name = f'images/{number:04d}.jpg'
                add_image(name, image)
                row = {'number': number, 'asset_id': record['asset_id'], 'file': name,
                       'caption': text(item.get('caption', ''), 4000)}
                rows.append(row)
                group['items'].append(number)
            finally:
                image.close()
        groups.append(group)
    if attachments is not None and (not isinstance(attachments, list) or len(attachments) > 100):
        raise ValueError('attachments须为至多100项的列表。')
    for i, item in enumerate(attachments or [], 1):
        source = Path(item['path'])
        if not source.is_absolute() or not source.is_file():
            raise ValueError('附图须为当次明确提供的本机图片绝对路径。')
        origin, url = item.get('source', 'user'), text(item.get('url', ''), 1000)
        if origin not in ('user', 'web') or (url and not re.match(r'^https?://', url, re.I)):
            raise ValueError('附图source须为user/web，来源链接仅支持HTTP(S)。')
        if origin == 'web' and not url:
            raise ValueError('网络附图须注明原帖url；不自动下载图片。')
        # Read exactly this file once; no search of its parent folder.
        with Image.open(io.BytesIO(source.read_bytes())) as original:
            upright = ImageOps.exif_transpose(original)
            try:
                name = f'attachments/A{i}.jpg'
                add_image(name, upright)
            finally:
                if upright is not original:
                    upright.close()
        extras.append({'label': f'A{i}', 'file': name, 'source': origin, 'url': url,
                       'credit': text(item.get('credit', ''), 200), 'caption': text(item.get('caption', ''), 4000)})
    if facts is not None and (not isinstance(facts, list) or len(facts) > 40):
        raise ValueError('facts须为至多40项的列表。')
    facts = [{'label': text(f['label'], 40), 'value': text(f['value'], 400)} for f in facts or []]
    gallery_id = (previous or {}).get('gallery_id') or uuid.uuid4().hex
    data = {'kind': 'paa-gallery', 'version': 1, 'gallery_id': gallery_id, 'client': text(client, 200),
            'title': title, 'intro': intro, 'notes': notes, 'facts': facts, 'sections': groups,
            'items': rows, 'attachments': extras}
    payloads['index.html'] = render({**data, 'thumbs': thumbs}).encode('utf-8')
    lines = [f'# {title}', '', intro, '']
    for group in groups:
        lines += [f'## {group["title"]}', '', group['note'], '']
        for number in group['items']:
            row = rows[number - 1]
            lines += [f'![{number}]({row["file"]})', row['caption'], f'`{row["asset_id"]}`', '']
    lines += [notes, '']
    payloads['gallery.md'] = '\n'.join(lines).encode('utf-8')
    previous_files = (previous or {}).get('files', {})
    for name in payloads:
        path = safe_path(target, name)
        if path.exists() and name not in previous_files:
            raise ValueError('目标包含手工添加的同名文件，拒绝覆盖：' + name)
    manifest = {**data, 'files': {name: digest(value) for name, value in payloads.items()}}
    # No deletion of stale files: leave prior pictures in place rather than risk
    # deleting a user addition. New files always come from the current manifest.
    for name, value in payloads.items():
        atomic_bytes(safe_path(target, name), value)
    atomic_bytes(safe_path(target, MANIFEST), (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    warnings = []
    if previous and previous.get('client') and client and previous['client'] != client:
        warnings.append('图册原由其他客户端生成；请核对这是否为用户指定的交付。')
    if any((parent / '.git').exists() for parent in (target, *target.parents)):
        warnings.append('图册位于Git仓库内，含私人图片；请勿提交，建议单独加入.gitignore。')
    return {'html': (target / 'index.html').as_posix(), 'output_dir': target.as_posix(),
            'count': len(rows), 'items': rows, 'attachments': extras, 'warnings': warnings}


def load_plan(output_dir, plan_path):
    target = Path(output_dir)
    path = Path(plan_path)
    if not target.is_absolute() or not path.is_absolute() or path.suffix.lower() != '.json':
        raise ValueError('plan_path须为output_dir内JSON绝对路径。')
    relative = path.relative_to(target)
    plan = json.loads(safe_path(target, relative).read_text(encoding='utf-8'))
    if not isinstance(plan, dict) or not isinstance(plan.get('sections'), list):
        raise ValueError('图册计划须为含sections的对象。')
    return {key: value for key, value in plan.items() if key in ('title', 'intro', 'notes', 'sections', 'facts', 'attachments')}
