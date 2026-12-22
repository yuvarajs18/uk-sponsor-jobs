"""Write the database out as a spreadsheet (CSV) and a searchable HTML page."""
from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

COLUMNS = [
    "category", "job_type", "title", "company", "location", "salary", "url", "emails",
    "sponsorship_signal", "sponsor_name", "sponsor_routes", "sponsor_rating", "sponsor_town",
    "ai_seniority", "ai_skills", "ai_summary", "description", "source", "posted_at", "first_seen", "last_seen",
]


def _rows(con: sqlite3.Connection, include_closed: bool, keep=None) -> list[dict]:
    q = "SELECT * FROM jobs" + ("" if include_closed else " WHERE active=1") + " ORDER BY category, first_seen DESC"
    out = []
    for r in con.execute(q):
        if keep and not keep(r):
            continue
        d = {c: r[c] for c in COLUMNS}
        d["emails"] = ", ".join(json.loads(r["emails"] or "[]"))
        d["ai_skills"] = ", ".join(json.loads(r["ai_skills"] or "[]"))
        d["active"] = r["active"]
        out.append(d)
    return out


def to_csv(con: sqlite3.Connection, path: Path, include_closed: bool = False, keep=None) -> int:
    rows = _rows(con, include_closed, keep)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel reads £ correctly
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def to_html(con: sqlite3.Connection, path: Path, register_release: str = "", keep=None,
            filters_text: str = "none (all jobs)") -> int:
    rows = _rows(con, include_closed=False, keep=keep)
    for r in rows:
        r["description"] = (r["description"] or "")[:6000]
    data = json.dumps(rows).replace("</", "<\\/")
    path.parent.mkdir(parents=True, exist_ok=True)
    import html as _html
    page = (_TEMPLATE.replace("__RELEASE__", register_release)
            .replace("__FILTERS__", _html.escape(filters_text)).replace("__DATA__", data))
    path.write_text(page, encoding="utf-8")
    return len(rows)


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UK visa sponsor jobs</title>
<style>
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--mute:#6b6b66;--line:#e4e3de;--accent:#1f5eff;--warn:#b42318;--ok:#067647}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1e1e1c;--ink:#ecebe6;--mute:#9b9a94;--line:#33332f;--accent:#7aa2ff;--warn:#f97066;--ok:#47cd89}}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--ink)}
header{padding:20px 24px 8px}h1{margin:0;font-size:22px}header p{margin:4px 0 0;color:var(--mute)}
.bar{position:sticky;top:0;background:var(--bg);padding:10px 24px;display:flex;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--line);z-index:2}
input,select{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}
input[type=search]{flex:1;min-width:220px}
main{padding:16px 24px;display:grid;gap:10px}
.job{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.job h3{margin:0 0 2px;font-size:16px}.job a{color:var(--accent);text-decoration:none}
.meta{color:var(--mute);font-size:13px}.tags{margin-top:6px;display:flex;gap:6px;flex-wrap:wrap}
.tag{font-size:12px;padding:2px 8px;border-radius:99px;border:1px solid var(--line)}
.no{color:var(--warn);border-color:var(--warn)}.yes{color:var(--ok);border-color:var(--ok)}
details{margin-top:8px}summary{cursor:pointer;color:var(--mute);font-size:13px}
pre{white-space:pre-wrap;font:13px/1.5 inherit;margin:8px 0 0}
.count{color:var(--mute);padding:0 24px}
</style></head><body>
<header><h1>Jobs at UK licensed visa sponsors</h1>
<p>Employers matched against the Home Office register of licensed sponsors (release __RELEASE__). Always confirm sponsorship with the employer before applying.<br>Search filters: <b>__FILTERS__</b></p></header>
<div class="bar">
<input type="search" id="q" placeholder="Search title, company, skills, location…">
<select id="cat"><option value="">All categories</option></select>
<select id="type"><option value="">All job types</option></select>
<select id="spon"><option value="">Any sponsorship wording</option><option value="hide-no" selected>Hide "no sponsorship" ads</option><option>Mentions sponsorship</option></select>
<select id="email"><option value="">With or without email</option><option value="1">Has apply email</option></select>
</div>
<div class="count" id="count"></div>
<main id="list"></main>
<script>
const JOBS = __DATA__;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
for (const [id,key] of [["cat","category"],["type","job_type"]]) {
  const counts = {}; JOBS.forEach(j => counts[j[key]] = (counts[j[key]]||0)+1);
  Object.entries(counts).sort((a,b)=>b[1]-a[1]).forEach(([v,n]) => $(id).add(new Option(`${v} (${n})`, v)));
}
function render(){
  const q = $("q").value.toLowerCase().trim(), cat=$("cat").value, type=$("type").value, spon=$("spon").value, em=$("email").value;
  const list = JOBS.filter(j =>
    (!cat || j.category===cat) && (!type || j.job_type===type) &&
    (!spon || (spon==="hide-no" ? j.sponsorship_signal!=="Says NO sponsorship" : j.sponsorship_signal===spon)) &&
    (!em || j.emails) &&
    (!q || [j.title,j.company,j.location,j.ai_skills,j.ai_summary,j.description].join(" ").toLowerCase().includes(q)));
  $("count").textContent = `${list.length} of ${JOBS.length} open jobs`;
  $("list").innerHTML = list.slice(0,500).map(j => `
   <article class="job"><h3><a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a></h3>
   <div class="meta">${esc(j.company)} · ${esc(j.location)}${j.salary?" · "+esc(j.salary):""} · via ${esc(j.source)}</div>
   <div class="tags"><span class="tag">${esc(j.category)}</span><span class="tag">${esc(j.job_type)}</span>
   ${j.ai_seniority?`<span class="tag">${esc(j.ai_seniority)}</span>`:""}
   <span class="tag ${j.sponsorship_signal.startsWith("Says NO")?"no":j.sponsorship_signal.startsWith("Mentions")?"yes":""}">${esc(j.sponsorship_signal)}</span></div>
   <div class="meta" style="margin-top:6px">Licensed sponsor: ${esc(j.sponsor_name)} — ${esc(j.sponsor_routes)}</div>
   ${j.emails?`<div class="meta">Apply by email: ${j.emails.split(", ").map(e=>`<a href="mailto:${esc(e)}?subject=${encodeURIComponent("Application: "+j.title)}">${esc(e)}</a>`).join(", ")}</div>`:""}
   ${j.ai_summary?`<p style="margin:8px 0 0">${esc(j.ai_summary)}</p>`:""}
   <details><summary>Full description</summary><pre>${esc(j.description)}</pre></details></article>`).join("")
   + (list.length>500?`<p class="count">Showing first 500 — narrow the filters to see more.</p>`:"");
}
["q","cat","type","spon","email"].forEach(id => $(id).addEventListener("input", render));
render();
</script></body></html>
"""
