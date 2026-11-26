"""The results page: one self-contained HTML file showing every record, nothing summarised away.

Disagreements come first, because they are where the researcher's judgement is needed. The page
also states how the review was run (criteria, known papers, query, sources searched and not
searched, models), its caveats, and the full run record, so a reader can check it without asking.
"""

from __future__ import annotations

from html import escape

LABELS = {
    "en": {
        "title": "Literature review results",
        "question": "Question",
        "purpose": "Purpose",
        "purpose_scope": "Scoping a topic",
        "purpose_claim": "Testing a claim",
        "result": "Check result",
        "how": "How this review was run",
        "criteria": "Criteria (agreed before the search)",
        "known": "Known papers (registered before the search)",
        "must_find": "must be found",
        "must_exclude": "must be left out",
        "found_as": "retrieved as",
        "not_found": "not retrieved",
        "query": "Search query (exactly as run)",
        "query_versions": "query versions tried",
        "sources": "Sources searched",
        "not_searched": "Not searched",
        "counts": "Counts",
        "retrieved": "retrieved",
        "after_merge": "after merging duplicates",
        "dropped": "dropped as not papers (proceedings tables of contents)",
        "retracted": "flagged as retracted",
        "screeners": "Screeners",
        "chosen_by": "chosen by",
        "agreement": "Agreement between the two screeners",
        "raw": "same answer",
        "kappa": "kappa (agreement beyond chance; 1 = perfect, 0 = chance)",
        "caveats": "Caveats",
        "failures": "Why the check failed",
        "records": "Every record",
        "f_all": "All",
        "f_dis": "Disagreements",
        "f_both": "Included by both",
        "f_one": "Included by one",
        "f_none": "Excluded by both",
        "f_dec": "Decided",
        "f_flag": "Quote not found",
        "compared": "records compared (a record with a set-aside answer is left out)",
        "paper": "Paper",
        "quote_check": "Quote check",
        "decision": "Your decision",
        "include": "include",
        "exclude": "exclude",
        "q_ok": "in the abstract",
        "q_bad": "NOT in the abstract, so this answer is set aside",
        "q_none": "no quote, so this answer is set aside",
        "run": "Run record",
        "undecided": "not decided yet",
        "nothing": "No record was included by either screener. The known-paper check passed, so this is a checked result for the sources listed above, not a failure to search.",
    },
    "pt": {
        "title": "Resultados da revisão de literatura",
        "question": "Pergunta",
        "purpose": "Objetivo",
        "purpose_scope": "Mapear um tema",
        "purpose_claim": "Testar uma afirmação",
        "result": "Resultado da verificação",
        "how": "Como esta revisão foi feita",
        "criteria": "Critérios (acordados antes da busca)",
        "known": "Artigos conhecidos (registrados antes da busca)",
        "must_find": "deve ser encontrado",
        "must_exclude": "deve ficar de fora",
        "found_as": "recuperado como",
        "not_found": "não recuperado",
        "query": "Busca (exatamente como foi executada)",
        "query_versions": "versões da busca testadas",
        "sources": "Fontes pesquisadas",
        "not_searched": "Não pesquisadas",
        "counts": "Contagens",
        "retrieved": "recuperados",
        "after_merge": "após juntar duplicatas",
        "dropped": "descartados por não serem artigos (sumários de anais)",
        "retracted": "marcados como retratados",
        "screeners": "Triadores",
        "chosen_by": "escolhido por",
        "agreement": "Concordância entre os dois triadores",
        "raw": "mesma resposta",
        "kappa": "kappa (concordância além do acaso; 1 = perfeita, 0 = acaso)",
        "caveats": "Ressalvas",
        "failures": "Por que a verificação falhou",
        "records": "Todos os registros",
        "f_all": "Todos",
        "f_dis": "Discordâncias",
        "f_both": "Incluídos pelos dois",
        "f_one": "Incluídos por um",
        "f_none": "Excluídos pelos dois",
        "f_dec": "Decididos",
        "f_flag": "Citação não encontrada",
        "compared": "registros comparados (um registro com resposta descartada fica de fora)",
        "paper": "Artigo",
        "quote_check": "Verificação da citação",
        "decision": "Sua decisão",
        "include": "incluir",
        "exclude": "excluir",
        "q_ok": "está no resumo",
        "q_bad": "NÃO está no resumo, então esta resposta foi descartada",
        "q_none": "sem citação, então esta resposta foi descartada",
        "run": "Registro da execução",
        "undecided": "ainda não decidido",
        "nothing": "Nenhum registro foi incluído por nenhum dos triadores. A verificação dos artigos conhecidos passou, então este é um resultado verificado para as fontes listadas acima, e não uma falha de busca.",
    },
}

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#1d1d1f;line-height:1.45}
h1{font-size:1.5rem} h2{font-size:1.15rem;margin-top:2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}
.banner{padding:.6rem 1rem;border-radius:6px;font-weight:600;display:inline-block}
.PASS{background:#e6f4ea;color:#1e6b34}.FAIL{background:#fdecea;color:#a12622}
table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{border-bottom:1px solid #eee;padding:.45rem;vertical-align:top;text-align:left}
th{background:#fafafa;position:sticky;top:0}
.inc{color:#1e6b34;font-weight:600}.exc{color:#8a8a8a}.bad{color:#a12622;font-weight:600}
.quote{font-style:italic;color:#333}.small{font-size:.8rem;color:#666}
.filters button{margin:.2rem;padding:.3rem .7rem;border:1px solid #ccc;background:#fff;border-radius:14px;cursor:pointer}
.filters button.on{background:#1d1d1f;color:#fff}
pre{white-space:pre-wrap;background:#fafafa;padding:.6rem;border-radius:4px}
@media (prefers-color-scheme:dark){body{background:#121212;color:#e8e8e8}th{background:#1e1e1e}td,th{border-color:#333}
pre{background:#1e1e1e}.quote{color:#ccc}.filters button{background:#1e1e1e;color:#e8e8e8;border-color:#444}.filters button.on{background:#e8e8e8;color:#121212}}
"""

JS = """
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 const f=b.dataset.f;document.querySelectorAll('tbody tr').forEach(tr=>{
 tr.style.display=(f==='all'||tr.dataset.group===f||(f==='dec'&&tr.dataset.decided==='1')||(f==='dis'&&tr.dataset.dis==='1')||(f==='flag'&&tr.dataset.flag==='1'))?'':'none';});}));
"""


def group_of(rid: str, inc_a: set, inc_b: set) -> str:
    """'both', 'one' or 'none': how many screeners included the record."""
    n = (rid in inc_a) + (rid in inc_b)
    return {2: "both", 1: "one", 0: "none"}[n]


def render(ctx: dict) -> str:
    """Build the page from the review's files, gathered by the caller into `ctx`."""
    t = LABELS[ctx["language"]]
    e = lambda x: escape(str(x if x is not None else ""))  # noqa: E731 - local shorthand
    verdicts, check = ctx["verdicts"], ctx["check"]
    inc = {s: {r for r, v in verdicts[s].items() if v["include"]} for s in ("A", "B")}
    quote_status = {(q["side"], q["rid"]): q["quote_ok"] for q in check["quotes"]}
    decisions = ctx["decisions"]
    flagged = {f["rid"] for f in check.get("flagged", [])}

    def side_cell(side: str, rid: str) -> str:
        v = verdicts[side][rid]
        if not v["include"]:
            return f'<span class="exc">{t["exclude"]}</span><div class="small">{e(v["reason"])}</div>'
        q = quote_status.get((side, rid))
        mark = {True: t["q_ok"], False: t["q_bad"], None: t["q_none"]}[q]
        cls = "small" if q is True else "bad"
        return (
            f'<span class="inc">{t["include"]}</span><div class="quote">"{e(v["quote"])}"</div>'
            f'<div class="{cls}">{t["quote_check"]}: {mark}</div><div class="small">{e(v["reason"])}</div>'
        )

    order = {"one": 0, "both": 1, "none": 2}
    rows = sorted(
        ctx["records"], key=lambda r: (r["rid"] not in flagged, order[group_of(r["rid"], inc["A"], inc["B"])], r["rid"])
    )
    body = []
    for r in rows:
        rid, g = r["rid"], group_of(r["rid"], inc["A"], inc["B"])
        d = decisions.get(rid)
        link = f'<a href="https://doi.org/{e(r["doi"])}">{e(r["title"])}</a>' if r.get("doi") else e(r["title"])
        meta = ", ".join(e(x) for x in (r.get("first_author"), r.get("year"), r.get("journal")) if x)
        dec = (
            f'<b>{e(d["decision"])}</b><div class="small">{e(d["reason"])}<br>{e(d["decided_at"])}, {e(d["via"])}</div>'
            if d
            else f'<span class="small">{t["undecided"]}</span>'
        )
        body.append(
            f'<tr data-group="{g}" data-dis="{int(g == "one")}" data-decided="{int(bool(d))}" data-flag="{int(rid in flagged)}">'
            f'<td>{rid}</td><td>{link}<div class="small">{meta}<br>{e(", ".join(r.get("sources", [])))}</div></td>'
            f"<td>{side_cell('A', rid)}</td><td>{side_cell('B', rid)}</td><td>{dec}</td></tr>"
        )

    known_items = []
    for role in ("must_find", "must_exclude"):
        for p in ctx["known"].get(role, []):
            hit = ctx["hits"][role].get(p["doi"])
            where = f"{t['found_as']} {hit}" if hit else t["not_found"]
            known_items.append(f"<li>{e(p.get('title') or p['doi'])} ({e(p['doi'])}): <b>{t[role]}</b>, {where}</li>")
    c = ctx["counts"]
    screeners = "".join(
        f"<li>{s}: {e(ctx['settings']['screeners'][s]['model'])} ({e(ctx['settings']['screeners'][s]['base_url'].split('/')[2])}), "
        f"{t['chosen_by']} {e(ctx['chosen_by'].get('screeners.' + s, 'tool default'))}</li>"
        for s in ("A", "B")
    )
    caveats = "".join(f"<li>{e(x)}</li>" for x in ctx["caveats"])
    failures = "".join(f"<li>{e(x)}</li>" for x in check["failures"])
    nothing = f"<p><b>{t['nothing']}</b></p>" if check["nothing_found"] and check["result"] == "PASS" else ""
    purpose = t["purpose_" + ctx["question"]["purpose"]]
    filters = "".join(
        f'<button data-f="{f}"{" class=on" if f == "all" else ""}>{t["f_" + k]}</button>'
        for f, k in (
            ("all", "all"),
            ("dis", "dis"),
            ("flag", "flag"),
            ("both", "both"),
            ("one", "one"),
            ("none", "none"),
            ("dec", "dec"),
        )
    )
    return f"""<!doctype html><html lang="{ctx["language"]}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{t["title"]}: {e(ctx["review_id"])}</title>
<style>{CSS}</style></head><body>
<h1>{t["title"]}</h1>
<p><b>{t["question"]}:</b> {e(ctx["question"]["text"])}<br><b>{t["purpose"]}:</b> {purpose}</p>
<p><span class="banner {check["result"]}">{t["result"]}: {check["result"]}</span></p>
{f"<h2>{t['failures']}</h2><ul>{failures}</ul>" if failures else ""}
{nothing}
<h2>{t["caveats"]}</h2><ul>{caveats}</ul>
<h2>{t["how"]}</h2>
<h3>{t["criteria"]}</h3><pre>{e(ctx["criteria"])}</pre>
<h3>{t["known"]}</h3><ul>{"".join(known_items)}</ul>
<h3>{t["query"]}</h3><pre>{e(ctx["query"])}</pre><p class="small">{ctx["query_versions"]} {t["query_versions"]}</p>
<p><b>{t["sources"]}:</b> {e(", ".join(ctx["sources_searched"]))}<br><b>{t["not_searched"]}:</b> {e(ctx["sources_not_searched"])}</p>
<h3>{t["counts"]}</h3><ul><li>{c["retrieved"]} {t["retrieved"]}</li><li>{c["merged"]} {t["after_merge"]}</li>
<li>{c["dropped_toc"]} {t["dropped"]}</li><li>{c["retracted"]} {t["retracted"]}</li></ul>
<h3>{t["screeners"]}</h3><ul>{screeners}</ul>
<h3>{t["agreement"]}</h3><ul><li>{t["raw"]}: {e(check["raw_agreement"])}</li><li>{t["kappa"]}: {e(check["kappa"])}</li>
<li>{e(check.get("n_compared", check["n_records"]))} {t["compared"]}</li>
<li>A: {check["included_A"]} · B: {check["included_B"]} · {t["f_both"]}: {check["included_both"]}</li></ul>
<h2>{t["records"]} ({len(rows)})</h2><div class="filters">{filters}</div>
<table><thead><tr><th>ID</th><th>{t["paper"]}</th><th>A</th><th>B</th><th>{t["decision"]}</th></tr></thead>
<tbody>{"".join(body)}</tbody></table>
<h2>{t["run"]}</h2><pre>{e(ctx["run_record"])}</pre>
<script>{JS}</script></body></html>"""
