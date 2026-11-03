"""Explicit note drafts and guarded annotation-only writes via Eagle's API."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
import time
import urllib.request
import urllib.parse
import uuid

from .cards import read, save
from .voyage import NoRedirect
from .library import LOCAL, SourceError

MARKER = '【ai生成】'


def annotation_digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def compose(original, body):
    if not isinstance(original, str) or not isinstance(body, str) or not body.strip():
        raise SourceError('备注草稿为空或原文格式不支持。')
    if MARKER in body:
        raise SourceError('草稿正文不能含区块分隔符。')
    prefix = original.split(MARKER, 1)[0]
    separator = '' if not prefix or prefix.endswith('\n\n') else '\n' if prefix.endswith('\n') else '\n\n'
    return prefix + separator + MARKER + '\n' + body.strip()


class EagleAPI:
    def __call__(self, endpoint, data=None):
        if endpoint not in ('library/info', 'item/info', 'item/update'):
            raise SourceError('不允许此Eagle操作。')
        fields = {'id'} if endpoint == 'item/info' else {'id', 'annotation'}
        if data is not None and set(data) != fields:
            raise SourceError('只允许写annotation。')
        url = 'http://127.0.0.1:41595/api/' + endpoint
        if endpoint == 'item/info':
            url += '?' + urllib.parse.urlencode(data)
            data = None
        request = urllib.request.Request(url,
                                        data=json.dumps(data).encode() if data is not None else None,
                                        headers={'Content-Type': 'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(request, timeout=15) as response:
            value = json.load(response)
        if value.get('status') != 'success':
            raise SourceError('Eagle API操作未成功。')
        return value.get('data')


def apply_draft(workspace, draft_path, *, apply=False, api=None):
    path = Path(draft_path).resolve(strict=True)
    if not path.is_relative_to(LOCAL.resolve()):
        raise SourceError('草稿必须位于本项目.local。')
    draft = read(path)
    if (not isinstance(draft, dict) or not {'asset_id', 'body'}.issubset(draft)
            or set(draft) - {'asset_id', 'body', 'base_annotation_sha256'}):
        raise SourceError('草稿须包含asset_id、body，可附base_annotation_sha256。')
    image = workspace.images.get(draft['asset_id'])
    context = image['context']
    original = context.get('annotation')
    if original is None and 'annotation' in context['missing_fields']:
        original = ''
    annotation = compose(original, draft['body'])
    result = {'asset_id': image['asset_id'], 'eagle_id': image['eagle_id'],
              'annotation': annotation, 'applied': False,
              'bound_draft': {'asset_id': image['asset_id'], 'body': draft['body'],
                              'base_annotation_sha256': annotation_digest(original)}}
    if not apply:
        return result
    if 'base_annotation_sha256' not in draft or draft['asset_id'] != image['asset_id']:
        raise SourceError('写回需要完整图片ID和原文摘要；先预览并保存 bound_draft，再明确 apply。')
    if original != annotation and draft['base_annotation_sha256'] != annotation_digest(original):
        raise SourceError('人工备注已改变，草稿冲突；请重读后重新生成。')
    api = api or EagleAPI()
    root = workspace.settings['library']
    def guard():
        info = api('library/info')
        if Path(info['library']['path']).resolve() != root.resolve():
            raise SourceError('Eagle当前库不是本次授权库；未写入，不自动切库。')
    guard()
    def current_annotation():
        current = api('item/info', {'id': image['eagle_id']})
        if not isinstance(current, dict) or current.get('id') != image['eagle_id']:
            raise SourceError('Eagle回读素材身份不符。')
        value = current.get('annotation', '')
        if not isinstance(value, str):
            raise SourceError('Eagle备注格式不支持。')
        return value
    latest = current_annotation()
    if latest == annotation:
        return {**result, 'applied': True, 'already_applied': True}
    if annotation_digest(latest) != draft['base_annotation_sha256'] or latest != original:
        raise SourceError('写入前人工备注发生改变，草稿冲突；未写回。')
    # Verify content identity again immediately before the guarded write.
    checked = workspace.images.get(image['asset_id'])
    if (checked['context'].get('annotation') or '') != latest:
        raise SourceError('写前复核发现人工备注改变；未写回。')
    recovery = workspace.images.local / 'notes-recovery' / (uuid.uuid4().hex + '.json')
    save(recovery, {'asset_id': image['asset_id'], 'annotation_before': latest,
                    'annotation_after': annotation, 'created_at': time.time(),
                    'notice': '恢复副本；本实现未获得Eagle端原子条件更新保证，仍存在写前检查后的竞争窗口。'})
    guard()
    api('item/update', {'id': image['eagle_id'], 'annotation': annotation})
    guard()
    latest = None
    for _ in range(20):
        latest = current_annotation()
        if latest == annotation:
            break
        time.sleep(0.1)
    if latest != annotation:
        raise SourceError('备注回读不一致；本次不计成功，不自动重复写入。')
    from .maintenance import note_completed
    note_completed(workspace, image)
    return {**result, 'applied': True, 'recovery_record': str(recovery)}
