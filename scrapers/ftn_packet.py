"""FTN "result sheets" packet PDFs (dompdf export, e.g. a tournament director's PDF of a whole event)
-> the same per-team structure the FTN web result sheets have, and an HTML copy that prints like them.

    python3 scrapers/ftn_packet.py <packet.pdf> <first page> <last page> <out.html> [<out.json>]

Why: in these exports an elimination round's Decision cell is merged with the two speaker-point cells, so
pdfplumber returns an empty decision for every elim round and every parser in this repo (FTN_Scraper.py,
tools/h2h/p_ftn.py, tools/speaks/x_ftn.py) would miss the elims. Here the decision is read from the words that sit
in the Decision column inside that row instead. The HTML uses the FTN web page's markup, so printing it with
scrapers/ftn_print.js gives a PDF every parser already reads; check the round trip before relying on it."""
import html, json, re, sys
import pdfplumber, logging

logging.getLogger('pdfminer').setLevel(logging.ERROR)


def _txt(t):
    t = re.sub(r'(?<=\S)-\n(?=\S)', '-', t or '')    # a word wrapped at its own hyphen stays one word
    return re.sub(r'\s+', ' ', t).strip()


ROUND = re.compile(r'^(Rd \d+|Octos|Double Octos|Triple Octos|Quarters|Semis|Finals|Bronze|Gold)$')


def parse(path, first, last):
    teams, order, title, dec_x, cur = {}, [], '', None, None
    with pdfplumber.open(path) as pdf:
        for pno in range(first - 1, last):
            page = pdf.pages[pno]
            words = page.extract_words()
            if not title:
                m = re.search(r'([A-Z]\. .+? Result Sheets)', page.extract_text() or '')
                title = m.group(1) if m else ''
            for tb in page.find_tables():          # `cur` carries over: a team's rows can continue on the next page
                for vals, row in zip(tb.extract(), tb.rows):
                    vals = [_txt(v) if v is not None else None for v in vals]
                    joined = ' '.join(v for v in vals if v)
                    if vals[0] and ' - ' in vals[0] and 'Total Points' in joined and 'Rd ' not in vals[0]:
                        cur = vals[0]                        # team header (repeated when a team runs onto the next page)
                        if cur not in teams:
                            teams[cur] = {'header': [cur, next(v for v in vals[1:] if v and 'Total Points' in v)], 'cols': None, 'rounds': {}}
                            order.append(cur)
                        continue
                    if cur is None or not vals[0]:
                        continue
                    if vals[0] == 'Rd':
                        teams[cur]['cols'] = [v or '' for v in vals]
                        if len(row.cells) > 4 and row.cells[4]:
                            dec_x = (row.cells[4][0], row.cells[4][2])
                        continue
                    if not ROUND.match(vals[0]):
                        continue
                    vals = (vals + [None] * 7)[:7]
                    if not vals[4] and dec_x:             # merged Decision cell (elims): read the words in that column
                        top, bottom = row.bbox[1], row.bbox[3]
                        ws = [w for w in words if dec_x[0] - 1 <= w['x0'] < dec_x[1] and top - 0.5 <= (w['top'] + w['bottom']) / 2 <= bottom + 0.5]
                        vals[4] = ' '.join(w['text'] for w in sorted(ws, key=lambda w: (round(w['top']), w['x0'])))
                    teams[cur]['rounds'].setdefault(vals[0], [v or '' for v in vals])
    return title, [teams[k] for k in order]


def to_html(title, teams, tournament):
    e = html.escape
    out = [f'<!doctype html><html><head><meta charset="utf-8"><title>{e(tournament)} {e(title)}</title>',
           '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css">',
           # an explicit font: with Bootstrap's system-ui stack some fonts print '-' as a private-use glyph and the text layer breaks
           '<style>body{font-family:Arial,"Liberation Sans",Helvetica,sans-serif} tr{break-inside:avoid;page-break-inside:avoid}</style></head><body class="p-3">',  # a row split over two pages would be read as two
           f'<p>Re-laid-out from the tournament\'s own result-sheet packet; same text, FTN web layout.</p><h1>{e(title)} ({len(teams)} entries)</h1>']
    for t in teams:
        cols = t['cols'] or ['Rd', 'Side', 'Opponent', 'Judge', 'Decision', '', '']
        out.append('<table class="table table-bordered table-sm" style="font-size:.8em;">')
        out.append(f'<tr><th colspan="4">{e(t["header"][0])}</th><th colspan="3">{e(t["header"][1])}</th></tr>')
        out.append('<tr>' + ''.join(f'<th>{e(x)}</th>' for x in (cols + ['', ''])[:7]) + '</tr>')
        for rd, rec in t['rounds'].items():
            out.append('<tr>' + ''.join(f'<td>{e(x)}</td>' for x in rec[:7]) + '</tr>')
        out.append('</table>')
    out.append('</body></html>')
    return '\n'.join(out)


if __name__ == '__main__':
    path, first, last, out_html = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    title, teams = parse(path, first, last)
    name = re.sub(r'\.html$', '', out_html.split('/')[-1])
    open(out_html, 'w', encoding='utf-8').write(to_html(title, teams, name))
    if len(sys.argv) > 5:
        json.dump({'title': title, 'teams': teams}, open(sys.argv[5], 'w'), indent=1)
    print(f'{title}: {len(teams)} teams, {sum(len(t["rounds"]) for t in teams)} rounds')
