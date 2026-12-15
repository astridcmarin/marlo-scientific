"""Write the owner's review page for the combination-name splitting check: one self-contained HTML file, no network.

    python3 scripts/name_splitting_review_page.py intelligence_store/data/trial_name_splitting_review_sheet_v1.json OUTPUT.html

The page shows each drawn part of a trial's drug name, the full name it came from, what the part is linked to, and an
example study on ClinicalTrials.gov. For each, the owner records match, error (with its kind) or not reviewable, and
downloads the completed sheet as JSON. Answers are kept in the browser between visits. The rule is applied afterwards
by name_splitting_check.evaluate, never by the page.
"""
import html
import json
import sys
from pathlib import Path

ERROR_KINDS = ('wrong_drug', 'split_broke_a_name', 'combination_page_wrong', 'other')

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Trial name splitting check</title>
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
<h1>Trial name splitting check</h1>
<div class="rules"><p><b>For each part</b>: the trial registered one drug name, shown in full; the platform split it at commas, semicolons, "+", "&amp;", "/", "and", "plus" or "with", and every part matched a drug name exactly. You see one part and what it is linked to.</p>
<p>Mark <b>match</b> if the part, as written, names that drug (a brand, generic, salt or abbreviation counts) and the split did not cut one drug's name in two. If a combination page is shown, it must be the product the name refers to. Otherwise mark <b>error</b> with its kind. Open the example study only when you need it; mark <b>not reviewable</b> only if it cannot be opened.</p>
<p><b>Not errors:</b> how the trial uses the drug (arm, schedule); label page titles in capitals or as a salt. Names you reviewed in October (shown as "owner-reviewed name") were matched as you approved them; judge whether this part names that drug.</p>
<p>The first 80 reviewable parts count; the last 10 are spares, needed only if some are not reviewable. Pass: at most 2 errors in 80. Answers are saved in this browser; press <b>Download</b> when done and put the file in this folder.</p></div>
<div class="bar"><span id="progress"></span> <button onclick="download()">Download completed sheet</button></div>
__ITEMS__
<script>
const KEY='trial-name-splitting-review-v1';
const items=__DATA__;
let state={};try{state=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
function save(){try{localStorage.setItem(KEY,JSON.stringify(state))}catch(e){};render()}
function set(d,f,v){state[d]=state[d]||{};state[d][f]=v;save()}
function render(){let done=0;for(const it of items){const s=state[it.draw]||{};const el=document.getElementById('i'+it.draw);
 const ok=s.verdict&&(s.verdict!=='error'||s.error_kind);el.classList.toggle('done',!!ok);if(ok&&it.draw<=80)done++;
 for(const r of el.querySelectorAll('input[type=radio]'))r.checked=(s.verdict===r.value);
 const k=el.querySelector('select');k.value=s.error_kind||'';k.disabled=(s.verdict!=='error');
 el.querySelector('textarea').value=s.note||''}
 document.getElementById('progress').textContent=done+' of the first 80 answered'}
function download(){const out=items.map(it=>{const s=state[it.draw]||{};return Object.assign({},it.record,{verdict:s.verdict||null,
 error_kind:s.verdict==='error'?(s.error_kind||null):null,note:s.note||null})});
 const blob=new Blob([JSON.stringify({schema_version:'trial-name-splitting-review-record-v1',reviewed_by:'owner',items:out},null,1)],{type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='trial_name_splitting_review_record_v1.json';a.click()}
render();
</script></body></html>"""


def item_html(it):
    d = it['draw']
    e = html.escape
    kinds = ''.join(f'<option value="{k}">{k.replace("_", " ")}</option>' for k in ERROR_KINDS)
    spare = ' (spare)' if d > 80 else ''
    t = it['linked_to']
    if t['kind'] == 'label':
        target = 'label drug page' + ('s' if len(t['pages']) > 1 else '') + ': <b>' + e(', '.join(t['pages'])) + '</b>'
    else:
        target = ('catalogue drug' if t['kind'] == 'catalog' else 'owner-reviewed name for') + ': <b>' + e(t['drug']) + '</b>'
    parts = ' | '.join(f'<b>{e(p)}</b>' if i == it['part_index'] else e(p) for i, p in enumerate(it['all_parts']))
    combo = f'<p>Also linked to the combination page: <b>{e(", ".join(it["combination_pages"]))}</b></p>' if it['combination_pages'] else ''
    return (f'<div class="item" id="i{d}"><h3>Part {d}{spare}</h3>'
            f'<p>Trial drug name: <b>{e(it["trial_name"])}</b><br><span class="meta">Split into: {parts} · '
            f'{it["studies"]} stud{"y" if it["studies"] == 1 else "ies"} · <a href="{e(it["example_study"])}" target="_blank" rel="noopener">example study</a></span></p>'
            f'<p>Part <b>{e(it["part"])}</b> is linked to {target}</p>{combo}'
            + ''.join(f'<label><input type="radio" name="v{d}" value="{v}" onchange="set({d},\'verdict\',this.value)"> {v.replace("_", " ")}</label>'
                      for v in ('match', 'error', 'not_reviewable'))
            + f' <select onchange="set({d},\'error_kind\',this.value)"><option value="">error kind…</option>{kinds}</select>'
            f'<br><textarea rows="2" cols="80" placeholder="note (optional)" onchange="set({d},\'note\',this.value)"></textarea></div>')


def main(sheet_path, out_path):
    sheet = json.loads(Path(sheet_path).read_text(encoding='utf-8'))['items']
    data = [{'draw': it['draw'], 'record': {k: it[k] for k in ('draw', 'name_key', 'part_index', 'part')}} for it in sheet]
    page = PAGE.replace('__ITEMS__', '\n'.join(item_html(it) for it in sheet)).replace(
        '__DATA__', json.dumps(data).replace('</', '<\\/'))
    Path(out_path).write_text(page, encoding='utf-8')
    print(f'wrote {out_path} ({len(sheet)} parts)')


if __name__ == '__main__':
    main(*sys.argv[1:3])
