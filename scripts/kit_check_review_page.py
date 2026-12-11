"""Write the owner's review page for the kit ingredient check: one self-contained HTML file, no network.

    python3 scripts/kit_check_review_page.py intelligence_store/data/label_kit_check_review_sheet_v1.json OUTPUT.html

The page shows each drawn kit's active ingredients and moieties as the platform read them (method spl-ingredients-v2)
and the pages it is placed and listed on, with a link to the same label version on DailyMed. For each, the owner
records match, error (with its kind) or not reviewable, and downloads the completed sheet as JSON. Answers are kept
in the browser between visits. The rule is applied afterwards by kit_check.evaluate, never by the page.
"""
import html
import json
import sys
from pathlib import Path

ERROR_KINDS = ('ingredient_missing', 'ingredient_not_active', 'moiety_wrong', 'not_on_a_page_it_belongs_to', 'other')

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Kit ingredient check</title>
<style>
body{font:15px/1.5 -apple-system,Segoe UI,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#222}
.item{border:1px solid #ccc;border-radius:6px;padding:1rem;margin:1.2rem 0}
.item.done{border-color:#2a7}
.meta{color:#555;font-size:13px}
table{border-collapse:collapse;margin:.5rem 0}td,th{border:1px solid #ddd;padding:.25rem .5rem;font-size:14px;text-align:left}
.bar{position:sticky;top:0;background:#fff;padding:.6rem 0;border-bottom:1px solid #ddd;z-index:1}
label{margin-right:1rem}
.rules{background:#fffbe6;border:1px solid #e6d57a;padding:.6rem 1rem;border-radius:4px}
</style></head><body>
<h1>Kit ingredient check</h1>
<div class="rules"><p><b>For each kit</b>, open the label on DailyMed (same set ID and version) and scroll to <b>Ingredients and Appearance</b>: a kit has one table per part. Check:</p>
<ol><li>every ingredient the label lists as <b>active</b> (in the kit or any part) is in the table below, and nothing below is missing from the label's active ingredients;</li>
<li>each ingredient's <b>moiety</b> is the label's "basis of strength" substance (for most ingredients it is the same substance, or the drug without its salt);</li>
<li>the kit is placed on the page named for all its moieties, and listed on the page of each single moiety shown under "also listed on" (a moiety with no single-drug page of its own has nothing to list).</li></ol>
<p>Mark <b>match</b> if all three hold, otherwise <b>error</b> with its kind. Mark <b>not reviewable</b> only if DailyMed cannot show that version.
<b>Not errors:</b> accessories the label itself lists as active (for example isopropyl alcohol in a prep pad) are included on purpose; names are shown in capitals as the label writes them.</p>
<p>"First found in" says where the reader first met the ingredient: a starter pack whose parts repeat the product's tablets shows "product". That is not an error.</p>
<p>The first 20 reviewable kits count; the last 10 are spares, needed only if some are not reviewable. Answers are saved in this browser; press <b>Download</b> when done and send the file.</p></div>
<div class="bar"><span id="progress"></span> <button onclick="download()">Download completed sheet</button></div>
__ITEMS__
<script>
const KEY='label-kit-check-review-v1';
const items=__DATA__;
let state={};try{state=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
function save(){try{localStorage.setItem(KEY,JSON.stringify(state))}catch(e){};render()}
function set(d,f,v){state[d]=state[d]||{};state[d][f]=v;save()}
function render(){let done=0;for(const it of items){const s=state[it.draw]||{};const el=document.getElementById('i'+it.draw);
 const ok=s.verdict&&(s.verdict!=='error'||s.error_kind);el.classList.toggle('done',!!ok);if(ok&&it.draw<=20)done++;
 for(const r of el.querySelectorAll('input[type=radio]'))r.checked=(s.verdict===r.value);
 const k=el.querySelector('select');k.value=s.error_kind||'';k.disabled=(s.verdict!=='error');
 el.querySelector('textarea').value=s.note||''}
 document.getElementById('progress').textContent=done+' of the first 20 answered'}
function download(){const out=items.map(it=>{const s=state[it.draw]||{};return Object.assign({},it.record,{verdict:s.verdict||null,
 error_kind:s.verdict==='error'?(s.error_kind||null):null,note:s.note||null})});
 const blob=new Blob([JSON.stringify({schema_version:'label-kit-check-review-record-v1',reviewed_by:'owner',items:out},null,1)],{type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='label_kit_check_review_record_v1.json';a.click()}
render();
</script></body></html>"""


def item_html(it):
    d = it['draw']
    e = html.escape
    kinds = ''.join(f'<option value="{k}">{k.replace("_", " ")}</option>' for k in ERROR_KINDS)
    spare = ' (spare)' if d > 20 else ''
    rows = ''.join(f'<tr><td>{e(i["name"])}</td><td>{e(i["moiety_name"])}</td><td>{"kit part" if i["in_kit_part"] else "product"}</td></tr>'
                   for i in it['active_ingredients'])
    listed = ', '.join(e(t) for t in it['also_listed_on']) or 'none'
    return (f'<div class="item" id="i{d}"><h3>Kit {d}{spare}</h3>'
            f'<div class="meta">{e(it["label_title"][:200])}<br>{e(it["labeller"])} · {e(", ".join(it["marketing_categories"]))} '
            f'{e(", ".join(it["application_numbers"]))}<br>Set ID {it["set_id"]}, version {it["version"]} · '
            f'<a href="{e(it["compare_with"])}" target="_blank" rel="noopener">open this version on DailyMed</a></div>'
            f'<table><tr><th>Active ingredient</th><th>Moiety</th><th>First found in</th></tr>{rows}</table>'
            f'<p>Placed on page: <b>{e(it["placed_on_page"])}</b><br>Also listed on: {listed}</p>'
            + ''.join(f'<label><input type="radio" name="v{d}" value="{v}" onchange="set({d},\'verdict\',this.value)"> {v.replace("_", " ")}</label>'
                      for v in ('match', 'error', 'not_reviewable'))
            + f' <select onchange="set({d},\'error_kind\',this.value)"><option value="">error kind…</option>{kinds}</select>'
            f'<br><textarea rows="2" cols="80" placeholder="note (optional)" onchange="set({d},\'note\',this.value)"></textarea></div>')


def main(sheet_path, out_path):
    sheet = json.loads(Path(sheet_path).read_text(encoding='utf-8'))['items']
    data = [{'draw': it['draw'], 'record': {k: it[k] for k in ('draw', 'set_id', 'version')}} for it in sheet]
    page = PAGE.replace('__ITEMS__', '\n'.join(item_html(it) for it in sheet)).replace(
        '__DATA__', json.dumps(data).replace('</', '<\\/'))
    Path(out_path).write_text(page, encoding='utf-8')
    print(f'wrote {out_path} ({len(sheet)} kits)')


if __name__ == '__main__':
    main(*sys.argv[1:3])
