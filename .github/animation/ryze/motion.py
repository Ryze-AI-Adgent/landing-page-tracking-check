"""Render one or more animated comparison storyboards from the approved Meta Ads layout."""
from pathlib import Path
import argparse
import html as markup
import json
import os
import re
import sys
import tempfile

import render

HERE = Path(__file__).resolve().parent
REQUIRED = {"left_action", "files", "left_origin", "left_target", "left_button",
            "right_actor", "right_state", "right_button", "right_progress", "right_done"}
SETUP = """
const data = JSON.parse(document.getElementById('payload').textContent);
const files = data.files;
const fileMode = data.left_action === 'files';
const twoFiles = fileMode && files.length > 1;
const fileType = (name) => (name.includes('.') ? name.split('.').pop() : 'FILE').slice(0,5).toUpperCase();
const fileName = (name) => {
  if (name.length <= 22) return document.createTextNode(name);
  const wrapped=document.createElement('span');
  wrapped.className='filename';
  wrapped.textContent=name;
  return wrapped;
};
document.title = data.title;
at('header-icon').src = 'assets/' + data.icon;
at('right-icon').src = 'assets/' + data.icon;
at('actor-icon').src = /Ryze/.test(data.right_actor) ? 'assets/logo-sq.png' : 'assets/' + data.icon;
for (const [id, text] of Object.entries({
  'page-title': data.title, 'quote': '“' + data.prompt + '”',
  'left-heading': data.left_title, 'right-heading': data.right_title,
  'left-note': data.left_note, 'right-note': data.right_note,
  'left-prompt': data.prompt, 'origin': data.left_origin, 'destination': data.left_target,
  'actor': data.right_actor, 'state': data.right_state, 'hint': 'Drag files here'
})) at(id).textContent = text;
if (!fileMode) {
  at('left-work').className = 'work manual-list';
  at('left-work').replaceChildren(...data.left_steps.map((step,i) => {
    const row = document.createElement('div');
    const badge = document.createElement('span');
    row.className = 'manual-step';
    badge.id = 'step-' + i;
    badge.textContent = i + 1;
    row.append(badge, step);
    return row;
  }));
} else {
  for (const [index, suffix] of ['a','b'].entries()) {
    for (const prefix of ['source-','target-']) {
      const file = at(prefix + suffix);
      file.firstElementChild.textContent = fileType(files[index] || '');
      file.replaceChild(fileName(files[index] || ''), file.lastChild);
    }
  }
  show('source-b',twoFiles);
}
"""
BEGIN = """
  const first = fileMode && t >= 1.20 && t < 2.76;
  const second = twoFiles && t >= 3.32 && t < 5.05;
  const firstAttached=t >= 2.76;
  const secondAttached=twoFiles && t >= 5.05;
  const ready = fileMode ? (twoFiles ? secondAttached : firstAttached) : t >= 4.9;
  const sent=t >= 5.83;
  const clicking=t >= 1.16 && t < 1.50;
  const running=t >= 1.36 && t < 2.84;
  const autoDone=t >= 2.84;
  const send = local('send','manual');
  const run = local('run','connected');
  const sendX = send.x+send.w/2, sendY = send.y+send.h/2;
  const runX = run.x+run.w/2, runY = run.y+run.h/2;
  at('send').setAttribute('aria-disabled', !ready || sent);
  at('send').textContent = sent ? 'Done' : data.left_button;
  show('drag',first || second);
  if(fileMode) {
    show('hint', !firstAttached);
    show('target-a', firstAttached);
    show('target-b', secondAttached);
    at('source-a').dataset.hide = first || firstAttached;
    at('source-b').dataset.hide = second || secondAttached;
    at('drop').classList.toggle('active', (first && t >= 2.23) || (second && t >= 4.52));
    const a=local('source-a','manual'), b=local('source-b','manual');
    const drop=local('drop','manual');
    if(first || second){
      const f=first ? (t-1.20)/1.56 : (t-3.32)/1.73;
      const origin=first ? a : b;
      const x=motion(origin.x,drop.x+11,f);
      const y=motion(origin.y,drop.y+(first ? 33 : 62),f)-Math.sin(f*Math.PI)*29;
      place('drag',x,y);
      const icon=document.createElement('span');
      icon.className='csv';
      icon.textContent=fileType(files[first ? 0 : 1]);
      at('drag').replaceChildren(icon,fileName(files[first ? 0 : 1]));
      place('left-pointer',x+92,y+11);
    } else if(t < 1.20) {
      place('left-pointer',motion(60,a.x+92,(t-.25)/.8),motion(127,a.y+11,(t-.25)/.8));
    } else if(t < 3.32 && twoFiles) {
      place('left-pointer',motion(drop.x+103,b.x+92,(t-2.85)/.46),motion(drop.y+44,b.y+11,(t-2.85)/.46));
    } else {
      place('left-pointer',motion(drop.x+103,sendX-3,(t-(twoFiles ? 5.06 : 3.15))/1.0),motion(drop.y+73,sendY-2,(t-(twoFiles ? 5.06 : 3.15))/1.0));
    }
  } else {
    data.left_steps.forEach((step,i) => {
      const dot=at('step-'+i), finished=t >= (i+1)*1.45;
      dot.className=finished ? 'complete' : t >= i*1.45 ? 'current' : '';
      dot.textContent=finished ? '✓' : i+1;
    });
    place('left-pointer',motion(315,sendX-3,(t-4.9)/.8),motion(166,sendY-2,(t-4.9)/.8));
  }
"""
STYLE = """
  .dock { font-size:15px; }
  .dock button { white-space:nowrap; padding-left:9px; padding-right:9px; font-size:13px; }
  .dock span { overflow-wrap:anywhere; }
  .widget b { font-size:16px; }
  .work .widget .connected { font-size:12px; }
  .widget.widgets { gap:8px; }
  .widgets button { white-space:nowrap; padding-left:9px; padding-right:9px; font-size:13px; }
  .work .file, .file.drag { overflow:hidden; }
  .filename { min-width:0; white-space:normal; overflow-wrap:anywhere; line-height:1.04; }
  .manual-list { background:#faf9f6; padding:8px 13px; }
  .manual-step { display:flex; align-items:center; gap:9px; min-height:36px; font-size:16px; }
  .manual-step span { width:21px; height:21px; flex:none; border-radius:50%; text-align:center;
    border:1px solid #d5d1c9; font-size:14px; }
  .manual-step .current { border-color:#984020; color:#984020; font-weight:650; }
  .manual-step .complete { border-color:#dae9e1; background:#e7f2eb; color:#24613f; }
  .reply td + td { text-align:right; padding-left:12px; }
  #header-icon { flex:none; }
  #page-title { max-width:790px; }
  #quote { max-width:390px; text-align:right; }
"""


def make_page(data, path):
    template = (HERE / "motion-template.html").read_text(encoding="utf-8-sig")
    reference = (HERE / "google-ads-reference.html").read_text(encoding="utf-8-sig")
    css = re.search(r"<style>(.+?)</style>", reference, re.S)[1]
    result = {
        '<img alt="" src="assets/meta.svg"><h1>Meta Ads account audit</h1>':
            '<img alt="" id="header-icon" src="assets/meta.svg"><h1 id="page-title"></h1>',
        '<span>“Audit purchase CPA by attribution.”</span>': '<span id="quote"></span>',
        '<h2>Upload CSVs to Claude</h2><p class="sub">Export two files from Meta Ads Manager.</p>':
            '<h2 id="left-heading"></h2><p class="sub" id="left-note"></p>',
        'class="work manual-work"': 'class="work manual-work" id="left-work"',
        '<p class="zone-label">DOWNLOADED FILES</p>': '<p class="zone-label" id="origin"></p>',
        '<p class="zone-label">CLAUDE ATTACHMENTS</p>': '<p class="zone-label" id="destination"></p>',
        '<img alt="" src="assets/claude.png">Audit purchase CPA by attribution.':
            '<img alt="" src="assets/claude.png"><span id="left-prompt"></span>',
        '<h2>Run in Ryze AI</h2><p class="sub">One click after connecting Meta Ads.</p>':
            '<h2 id="right-heading"></h2><p class="sub">' + (
                'Illustrative workflow after setup.' if data["right_kind"] == "documented"
                else 'Follow the steps for this scenario.') + '</p>',
        '<img alt="" src="assets/logo-sq.png"><b>Ryze AI</b><span class="connected">Meta Ads connected</span>':
            '<img alt="" id="actor-icon" src="assets/logo-sq.png"><b id="actor"></b><span id="state" class="connected"></span>',
        '<img alt="" src="assets/meta.svg">Illustrative workflow · sample data':
            '<img alt="" id="right-icon" src="assets/meta.svg"><span id="right-note"></span>',
        '<script>\nconst at': '<script type="application/json" id="payload">' +
            json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + '</script>\n<script>\nconst at',
        'at(\'right-pointer\').innerHTML = pointer;': 'at(\'right-pointer\').innerHTML = pointer;' + SETUP,
        "  if (visible) at(id).append(at('result').content.cloneNode(true));":
            """  if (!visible) return;
  const copy=at('result').content.cloneNode(true);
  const isRight=id==='right-result';
  const heading=isRight && data.right_result_title || data.result_title;
  const rows=isRight && data.right_rows || data.rows;
  copy.querySelector('header').append(data.result_caption || 'Illustrative result');
  copy.querySelector('p').textContent=heading;
  const table=copy.querySelector('table');
  for(const [label,value] of rows){
    const row=table.insertRow(); row.insertCell().textContent=label; row.insertCell().textContent=value;
  }
  at(id).append(copy);""",
        '<header><img alt="" src="assets/claude.png">Sample report</header>':
            '<header><img alt="" src="assets/claude.png"></header>',
        '<p>Provisional cost per purchase</p>': '<p></p>',
        "autoDone ? 'Report ready' : running ? 'Reading connected reports…' : 'Read ad sets and weekly results'":
            "autoDone ? data.right_done : running ? data.right_progress : data.right_button",
        "autoDone ? '✓ Done' : running ? 'Running…' : 'Run audit'":
            "autoDone ? '✓ Done' : running ? 'Working…' : data.right_button",
    }
    template = template.replace("__ORIGINAL_STYLE__", css + STYLE)
    template = re.sub(r"<table aria-label=.*?</table>", "<table></table>", template, flags=re.S)
    template = re.sub(r"  const first = t >= 1\.20.*?(?=  show\('left-pointer')", BEGIN, template, flags=re.S)
    for old,new in result.items():
        if old not in template:
            raise ValueError(f"{data['id']}: missing template element {old[:75]}")
        template = template.replace(old,new,1)
    path.write_text(template,encoding="utf-8")


def timeline(data):
    common = [0,.28,.59,.9,1.22,1.44,1.7,2.4,2.85,3.05,4.93,5.25,5.58,5.87,6.12,6.75]
    drag1 = [1.32,1.48,1.64,1.84,2.01,2.18,2.35,2.56,2.71,2.78]
    drag2 = [3.34,3.51,3.69,3.85,4.03,4.19,4.37,4.54,4.72,4.88,5.07]
    times = list(common)
    if data["left_action"] == "files":
        times += drag1
        if len(data["files"]) == 2:
            times += drag2
    else:
        times += [1.52,2.98,4.39]
    times = sorted(times)
    return [(t, max(90,round((times[i+1]-t)*1000))) if i+1 < len(times) else (t,1800)
            for i,t in enumerate(times)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenes", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--temp", type=Path, required=True)
    parser.add_argument("--chrome", default=os.environ.get(
        "CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe"))
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    args.temp.mkdir(parents=True,exist_ok=True)
    faults=[]
    with render.browser(args.chrome,args.temp) as chrome:
        for path in args.scenes:
            page=HERE/f"_motion-{path.stem}.html"
            try:
                data=json.loads(path.read_text(encoding="utf-8-sig"))
                assert REQUIRED <= data.keys(), (path, REQUIRED-data.keys())
                assert data["left_action"] in ("files","manual"), path
                assert len(data["files"]) in ((1,2) if data["left_action"]=="files" else (0,)), path
                render.FRAMES=timeline(data)
                make_page(data,page)
                frames=render.capture(page,chrome)
                name=path.stem
                length=render.save_gif(frames,args.out/f"{name}.gif")
                print(f"{name}: {len(frames)} states, {length} bytes",flush=True)
            except (OSError,ValueError,RuntimeError,AssertionError,KeyError) as error:
                faults.append((path.name,str(error)))
                print(f"FAILED {path.name}: {error}",flush=True)
            finally:
                page.unlink(missing_ok=True)
    if faults:
        raise SystemExit(1)


if __name__=="__main__":
    main()
