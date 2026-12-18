"""Run python gallery/build.py after editing the character JSON files."""
import json
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parent
out = ['''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>星潮工作室 · 人物图鉴</title>
<style>
*{box-sizing:border-box}
body{background:#f7f6fc;color:#292943;margin:0 auto;width:90%;max-width:1060px;font:16px/1.8 system-ui}
nav{display:flex;gap:1.3em;position:sticky;top:0;background:#f7f6fcf5;padding:14px 0;border-bottom:1px solid #ddd9ee}
a{color:#52438f;text-underline-offset:4px}
h1{margin:32px 0 0}h2{scroll-margin-top:75px;margin-top:44px}
h3{margin:30px 0 12px}article{padding-bottom:36px;border-bottom:1px solid #ddd9ee}
section{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
section a{background:white;border-radius:16px;overflow:hidden;padding-bottom:12px;text-align:center;text-decoration:none}
img{width:100%;display:block;margin-bottom:10px}
details{padding:14px 20px;background:#eeebfa;border-radius:12px;margin:16px 0}
summary,button{cursor:pointer}button{font:inherit;color:inherit;background:white;border:1px solid #ddd9ee;border-radius:10px;padding:4px 12px}
dialog{border:0;border-radius:18px;padding:16px;width:min(94vw,70vh,720px);color:inherit}
dialog::backdrop{background:#17152abb}
footer{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
@media(max-width:660px){section{grid-template-columns:repeat(2,1fr);gap:10px;font-size:14px}nav{gap:1em}h2{font-size:21px}}
</style>
<h1>星潮工作室 · 人物图鉴</h1>
<nav><a href="#deepseek">小深</a><a href="#gemini">哈基米</a><a href="#gpt">小白</a><a href="../docs/characters/角色设定.md">角色手册</a></nav>
''']
for ident, scenes in [('deepseek','雨夜推理 海边下午茶'),('gemini','片场开机 掌心银河'),('gpt','月下执笔 晨光精灵')]:
    base = '../assets/characters/' + ident + '/'
    data = json.loads((root/base/'character.json').read_text(encoding='utf8'))
    def url(path):
        if not (root/base/path).is_file():
            raise FileNotFoundError(path)
        return escape(base + path)
    out.append(f'<article><h2 id="{ident}">{escape(data["name"])}</h2>')
    for field in ['personality','quote']:
        out.append(f'<p>{escape(data[field])}</p>')
    out.append('<details><summary>私人档案 · 心愿、习惯与室友故事</summary>')
    for key,label in zip('wish habit tell growth bondA bondB keepsake'.split(),'心愿 习惯 小动作 成长 室友 室友 信物'.split()):
        out.append(f'<p><b>{label}</b>　{escape(data["story"][key])}</p>')
    out.append('</details>')
    images = data['images']
    captions = ['正面','回眸',*scenes.split(),'Q 版欢笑','Q 版慌张']
    poses = [(images[k],v) for k,v in zip('front back work leisure joy flustered'.split(),captions)]
    macros = [(v['path'], v['label']) for v in data['details'].values()]
    for title, sheet, items in [('局部特写','detailSheet',macros),('立绘、场景与 Q 版','sheet',poses)]:
        out.append(f'<h3>{title}　<small><a href="{url(images[sheet])}">整张设定图 ↗</a></small></h3><section>')
        for path, label in items:
            src = url(path)
            out.append(f'<a href="{src}" download="{ident}-{Path(path).name}"><img src="{src}" alt="{escape(data["name"]+" · "+label)}">{escape(label)}</a>')
        out.append('</section>')
    out.append('</article>')
out.append('''<dialog aria-label="图片预览"><img alt=""><footer><span></span><a>保存 PNG</a><button>关闭</button></footer></dialog>
<script>
const modal = document.querySelector('dialog');
const save = modal.querySelector('a');
for (const link of document.querySelectorAll('section a')) {
  link.onclick = event => {
    event.preventDefault();
    modal.querySelector('img').src = save.href = link.href;
    modal.querySelector('span').textContent = link.querySelector('img').alt;
    if (location.protocol === 'file:') {
      save.textContent = '打开原图 · 右键另存';
      save.target = '_blank';
      save.rel = 'noopener';
    } else {
      save.download = link.download;
    }
    modal.showModal();
  };
}
modal.querySelector('button').onclick = () => modal.close();
</script></html>''')
(root/'index.html').write_text('\n'.join(out), encoding='utf8')
