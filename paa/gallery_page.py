"""Escaped, self-contained gallery, based on the local PAA delivery workflow."""
import html
import json
import re


def render(data):
    e = html.escape
    known = {str(row['number']) for row in data['items']} | {row['label'] for row in data['attachments']}

    def prose(value):
        value = e(value).replace('\n', '<br>')
        return re.sub(r'#(A\d+|\d+)(?!\d)', lambda m: (
            f'<a href="#p{m[1]}" data-ref="p{m[1]}">#{m[1]}</a>' if m[1] in known else m[0]), value)

    def card(row, label):
        credit = ''
        if row.get('source') == 'web':
            credit = f'<p>网络来源：{e(row["credit"])} <a href="{e(row["url"], quote=True)}" rel="noopener noreferrer" target="_blank">原帖</a></p>'
        elif row.get('source') == 'user':
            credit = '<p>用户提供</p>'
        key = row.get('asset_id', label)
        return (f'<figure id="p{label}" data-key="{e(key, quote=True)}" data-text="{e((label + " " + row["caption"]).casefold(), quote=True)}">'
                f'<button class="open" aria-label="放大{label}"><img src="{data["thumbs"][row["file"]]}" alt="{label}" loading="lazy"></button>'
                f'<figcaption><strong>#{label}</strong><p>{prose(row["caption"])}</p>{credit}'
                f'<code>{e(row.get("asset_id", ""))}</code><button class="fav" aria-pressed="false">☆ 收藏</button></figcaption></figure>')

    groups = []
    for index, group in enumerate(data['sections']):
        cards = ''.join(card(data['items'][n - 1], str(n)) for n in group['items'])
        groups.append(f'<section><h2>{e(group["title"])} <label><input type="checkbox" data-done="{index}">已拍</label></h2>'
                      f'<details open><summary>拍摄说明</summary><p>{prose(group["note"])}</p></details><div class="grid">{cards}</div></section>')
    if data['attachments']:
        groups.append('<section><h2>附图（按实际来源标注）</h2><div class="grid">' +
                      ''.join(card(row, row['label']) for row in data['attachments']) + '</div></section>')
    facts = ''.join(f'<dt>{e(f["label"])}</dt><dd>{prose(f["value"])}</dd>' for f in data['facts'])
    meta = json.dumps(data['gallery_id']).replace('<', '\\u003c')
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(data['title'])}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f7f4ed;color:#252525;font:16px/1.65 system-ui,sans-serif}}
header,main,footer,.toolbar{{max-width:1280px;margin:auto;padding:20px}}h1{{font-size:clamp(1.8rem,5vw,3rem)}}
.toolbar{{position:sticky;top:0;background:#f7f4edf2;z-index:2;display:flex;gap:10px;flex-wrap:wrap}}
input[type=search]{{flex:1;min-width:150px;padding:10px}}button{{cursor:pointer;padding:8px;border:1px solid #ccc;border-radius:6px;background:#fff;color:inherit}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));gap:18px}}figure{{margin:0;background:#fff;border:1px solid #ddd;border-radius:10px;overflow:hidden}}
.open{{width:100%;padding:0;border:0;background:#e8e4dc}}.open img{{display:block;width:100%;height:280px;object-fit:contain}}
figcaption{{padding:14px;overflow-wrap:anywhere}}code{{display:block;font-size:11px}}[hidden]{{display:none!important}}section{{margin:30px 0}}
details{{margin:10px 0 20px}}summary{{cursor:pointer}}h2 label{{float:right;font-size:14px}}dl{{display:grid;grid-template-columns:auto 1fr;gap:6px 20px}}dd{{margin:0}}
.fav[aria-pressed=true]{{color:#995c00;border-color:#995c00}}dialog{{width:min(96vw,1200px);height:94vh;padding:16px;background:#151515;color:white;border:0}}
dialog::backdrop{{background:#000c}}dialog img{{display:block;width:100%;height:calc(100% - 100px);object-fit:contain}}dialog nav{{display:flex;gap:8px;flex-wrap:wrap}}
a{{color:#32658a}}p{{white-space:normal;overflow-wrap:anywhere}}@media print{{.toolbar,.fav,dialog{{display:none!important}}figure{{break-inside:avoid}}}}
</style></head><body><header><h1>{e(data['title'])}</h1><p>{prose(data['intro'])}</p><dl>{facts}</dl></header>
<div class="toolbar"><input type="search" id="search" placeholder="编号或说明文字" aria-label="搜索图片"><button id="only" aria-pressed="false">只看收藏</button><span id="count"></span></div>
<main>{''.join(groups)}<section><h2>要点</h2><p>{prose(data['notes'])}</p></section></main>
<footer>收藏与已拍只保存在本浏览器；不构成长期审美偏好。编号对照见 paa-gallery.json。单独发送本 HTML 即可看图。</footer>
<dialog id="viewer"><img id="large" alt="放大参考"><p id="caption"></p><nav><button id="prev">上一张</button><button id="next">下一张</button><button id="close">关闭</button></nav></dialog>
<script>const storageKey='paa-gallery:'+{meta};{JS}</script></body></html>'''


JS = r'''
const cards=[...document.querySelectorAll('figure')],search=document.querySelector('#search'),only=document.querySelector('#only');
let saved={};try{saved=JSON.parse(localStorage.getItem(storageKey)||'{}')||{}}catch(e){}
const fav=new Set(Array.isArray(saved.fav)?saved.fav:[]),done=new Set(Array.isArray(saved.done)?saved.done:[]);
function save(){try{localStorage.setItem(storageKey,JSON.stringify({fav:[...fav],done:[...done]}))}catch(e){}}
function apply(){let n=0;cards.forEach(c=>{c.hidden=(only.getAttribute('aria-pressed')==='true'&&!fav.has(c.dataset.key))||!c.dataset.text.includes(search.value.toLowerCase().replace(/^#/,''));if(!c.hidden)n++});document.querySelector('#count').textContent=n+' / '+cards.length}
const viewer=document.querySelector('#viewer'),large=document.querySelector('#large');let at=0;
function show(c){at=cards.indexOf(c);large.src=c.querySelector('img').src;document.querySelector('#caption').textContent=c.querySelector('strong').textContent+' '+c.querySelector('p').textContent;if(!viewer.open)viewer.showModal()}
cards.forEach(c=>{c.querySelector('.open').onclick=()=>show(c);const b=c.querySelector('.fav');function paint(){b.setAttribute('aria-pressed',fav.has(c.dataset.key));b.textContent=fav.has(c.dataset.key)?'★ 已收藏':'☆ 收藏'}paint();b.onclick=()=>{fav.has(c.dataset.key)?fav.delete(c.dataset.key):fav.add(c.dataset.key);save();cards.filter(x=>x.dataset.key===c.dataset.key).forEach(x=>{const v=x.querySelector('.fav');v.setAttribute('aria-pressed',fav.has(c.dataset.key));v.textContent=fav.has(c.dataset.key)?'★ 已收藏':'☆ 收藏'});apply()}});
document.querySelectorAll('[data-done]').forEach(b=>{b.checked=done.has(b.dataset.done);b.onchange=()=>{b.checked?done.add(b.dataset.done):done.delete(b.dataset.done);save()}});
search.oninput=apply;only.onclick=()=>{only.setAttribute('aria-pressed',only.getAttribute('aria-pressed')!=='true');apply()};
function step(d){for(let n=1;n<=cards.length;n++){const i=(at+d*n+cards.length*n)%cards.length;if(!cards[i].hidden){show(cards[i]);break}}}
document.querySelector('#prev').onclick=()=>step(-1);document.querySelector('#next').onclick=()=>step(1);document.querySelector('#close').onclick=()=>viewer.close();
document.querySelectorAll('[data-ref]').forEach(a=>a.onclick=e=>{e.preventDefault();const c=document.getElementById(a.dataset.ref);if(c)show(c)});
document.addEventListener('keydown',e=>{if(!viewer.open)return;if(e.key==='ArrowLeft'){e.preventDefault();step(-1)}if(e.key==='ArrowRight'){e.preventDefault();step(1)}});apply();
'''
