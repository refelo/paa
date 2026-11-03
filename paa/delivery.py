"""Numbered contact sheets for screening; full context remains on demand."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

AUTO_SHEET_ABOVE = 12
SHEET_CELL, SHEET_COLUMNS, SHEET_MAX = 280, 5, 20


def model_image(path, size=768):
    with Image.open(path) as original:
        image = original.convert('RGB')
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format='JPEG', quality=87)
        image.close()
    return buffer.getvalue()


def screening(result):
    """Summaries are explicitly not complete contexts; IDs always survive."""
    out = {key: value for key, value in result.items() if key != 'results'}
    out['detail'] = 'screening_only; use get_image for full context before selecting'
    rows = []
    for row in result['results']:
        context = row.get('context') or {}
        human, mark, ai = (context.get('annotation') or '').partition('【ai生成】')
        brief = {key: context[key] for key in ('name', 'star', 'tags', 'folder_names') if key in context}
        brief['note'] = human[:100] + (' ' + mark + ai[:80] if mark else '')
        rows.append({**{key: row[key] for key in ('number', 'asset_id', 'matched_by', 'metadata_match', 'query_index')
                        if key in row}, 'context_summary': brief})
    out['results'] = rows
    return out


def contact_sheets(rows, directory):
    font = ImageFont.load_default(size=30)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for start in range(0, len(rows), SHEET_MAX):
        chunk = rows[start:start + SHEET_MAX]
        sheet = Image.new('RGB', (SHEET_COLUMNS * SHEET_CELL, -(-len(chunk) // SHEET_COLUMNS) * SHEET_CELL), 'white')
        draw = ImageDraw.Draw(sheet)
        for i, row in enumerate(chunk):
            x, y = i % SHEET_COLUMNS * SHEET_CELL, i // SHEET_COLUMNS * SHEET_CELL
            with Image.open(row['preview_path']) as image:
                thumb = ImageOps.contain(image.convert('RGB'), (SHEET_CELL - 8, SHEET_CELL - 8))
            sheet.paste(thumb, (x + (SHEET_CELL - thumb.width) // 2, y + (SHEET_CELL - thumb.height) // 2))
            thumb.close()
            label = str(row['number'])
            box = draw.textbbox((x + 6, y + 4), label, font=font)
            draw.rectangle((box[0] - 4, box[1] - 2, box[2] + 4, box[3] + 4), fill='black')
            draw.text((x + 6, y + 4), label, fill='white', font=font)
        key = hashlib.sha256('\n'.join(r['asset_id'] for r in chunk).encode()).hexdigest()[:24]
        target = directory / f'sheet-{key}.jpg'
        # Preview writes use an atomic replacement, as individual previews do.
        from .installation import atomic_bytes
        buffer = io.BytesIO()
        sheet.save(buffer, format='JPEG', quality=82)
        sheet.close()
        atomic_bytes(target, buffer.getvalue())
        paths.append(target.resolve())
    keep = set(paths)
    for old in sorted(directory.glob('sheet-*.jpg'), key=lambda p: p.stat().st_mtime, reverse=True)[200:]:
        if old.resolve() not in keep:
            old.unlink(missing_ok=True)
    return paths
