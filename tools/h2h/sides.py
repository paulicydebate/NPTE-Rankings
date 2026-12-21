#!/usr/bin/env python3
"""Per-team Aff/Neg records split into prelims and elims, for the rankings page (data/sides.json).

    python3 tools/h2h/sides.py        # run automatically at the end of build.py

The site's own 'Aff Wins'/'Neg Wins'... columns in tournamentLogs mix definitions (most tournaments count prelims
and elims, some prelims only, a few have none), so they cannot be split. This recomputes every row's side record
from matchups.csv, where each debate has its round type, which team was Aff and who won.

Counted: CONFIRMED and INFERRED debates with known sides. Not counted: byes, walkovers, forfeits, double wins,
unknown results, and debates whose source does not record sides.

Output: {"v": 1, "built": date, "fields": [...], "rows": {"<Year>|<Tournament>": {"<Team>": [8 ints]}},
        "seasons": {"<Year>": [prelim Aff W, prelim Neg W, elim Aff W, elim Neg W]}, "notes": {...}}
"seasons" counts each debate once (the circuit-wide split); "rows" counts it once per team.
The 8 ints are prelim Aff W, Aff L, Neg W, Neg L, then elim Aff W, Aff L, Neg W, Neg L.
A site row missing from "rows" has no matchup data (the page then falls back to its own columns for the overall split)."""
import csv, datetime, difflib, json, os, re, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import REPO, load_site, key

FIELDS = ['prelim_aff_w', 'prelim_aff_l', 'prelim_neg_w', 'prelim_neg_l', 'elim_aff_w', 'elim_aff_l', 'elim_neg_w', 'elim_neg_l']
COUNTED = {'CONFIRMED', 'INFERRED'}


def main():
    site = load_site()
    na = {k.lower(): v for k, v in site['name_aliases'].items()}
    person = {r['alias']: r['canonical_debater_id'] for r in csv.DictReader(open(os.path.join(HERE, 'debater_aliases.csv')))}

    def canon(n):
        n = re.sub(r'\s*\(.*?\)', '', n or '').strip()
        n = na.get(n.lower(), n)
        return key(person.get(n, n))

    def names_of(row):
        d1, d2 = row.get('Debater 1') or '', row.get('Debater 2') or ''
        if '/' in d1 and d1.rstrip().endswith('_'):     # group entry ("A/B/C _"): match on surnames; not "Aly they/them"
            return 'group', frozenset(s.strip().lower() for s in d1.rstrip(' _').split('/'))
        return 'names', frozenset(canon(n) for n in (d1, d2) if n and n.strip().upper() not in ('N/A', 'NA', 'TBA', 'TBD'))

    exact, surn, groups = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, r in enumerate(site['logs']):
        kind, s = names_of(r)
        if kind == 'group':
            groups[(r['Tournament'], s)].append(i)
            continue
        exact[(r['Tournament'], s)].append(i)
        surn[(r['Tournament'], frozenset(n.split()[-1] for n in s if n))].append(i)

    def find(t, team):
        ns = [n for n in team.split(' & ') if n.strip()]
        s = frozenset(canon(n) for n in ns)
        for table, k in ((exact, (t, s)), (surn, (t, frozenset(n.split()[-1] for n in s if n))),
                         (groups, (t, frozenset(key(n).split()[-1] for n in ns if key(n))))):
            hit = table.get(k)
            if hit and len(hit) == 1:
                return hit[0]
        # last resort: one debater matches exactly and the other shares a first name ("Aly" vs "Aly Greaver")
        if len(s) == 2:
            hits = [i for (tt, ss), ii in exact.items() if tt == t and len(ss) == 2 and len(ss & s) == 1
                    and {n.split()[0] for n in ss - s} == {n.split()[0] for n in s - ss} for i in ii]
            if len(hits) == 1:
                return hits[0]
        return None

    agg = defaultdict(lambda: [0] * 8)
    votes = defaultdict(Counter)                 # rankings-site name -> Counter(head-to-head name), for profile links
    seasons = defaultdict(lambda: [0] * 4)       # per season, each debate once: prelim Aff W, prelim Neg W, elim Aff W, elim Neg W
    notes = Counter()
    unmatched = Counter()
    for m in csv.DictReader(open(os.path.join(HERE, 'matchups.csv'))):
        if m['status'] not in COUNTED or not m['neg_debaters']:
            continue
        if m['sides_known'] != 'Y':
            notes['debates_without_sides_' + m['round_type']] += 1
            continue
        base = 0 if m['round_type'] == 'prelim' else 4
        seasons[m['season']][(0 if base == 0 else 2) + (0 if m['winner'] == m['aff_debaters'] else 1)] += 1
        for side, team in ((0, m['aff_debaters']), (2, m['neg_debaters'])):
            i = find(m['tournament'], team)
            if i is None:
                unmatched[m['tournament']] += 1
                continue
            agg[i][base + side + (0 if m['winner'] == team else 1)] += 1
            row = site['logs'][i]
            sn = [na.get((row.get(k) or '').strip().lower(), (row.get(k) or '').strip()) for k in ('Debater 1', 'Debater 2')]
            hn = [n.strip() for n in team.split(' & ') if n.strip()]
            if len(sn) == 2 and len(hn) == 2 and not sn[0].rstrip().endswith('_'):
                r = lambda a, b: difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
                pairs = zip(sn, hn) if r(sn[0], hn[0]) + r(sn[1], hn[1]) >= r(sn[0], hn[1]) + r(sn[1], hn[0]) else zip(sn, reversed(hn))
                for a, b in pairs:
                    votes[a][b] += 1
    rows = defaultdict(dict)
    for i, v in agg.items():
        r = site['logs'][i]
        rows[r['Year'] + '|' + r['Tournament']][r['Team']] = v
    # names the Head-to-Head page knows a rankings debater by, where they differ (merged name changes, pronoun or
    # nickname annotations); the rankings page uses this to build its links to h2h.html
    h2h_names = {a: c.most_common(1)[0][0] for a, c in votes.items() if a and c.most_common(1)[0][0] != a}
    notes['team_debates_not_matched_to_a_site_row'] = sum(unmatched.values())
    notes['site_rows_with_side_data'] = len(agg)
    notes['site_rows_total'] = len(site['logs'])
    out = {'v': 1, 'built': datetime.date.today().isoformat(), 'fields': FIELDS, 'rows': rows,
           'seasons': dict(sorted(seasons.items())), 'season_fields': ['prelim_aff_w', 'prelim_neg_w', 'elim_aff_w', 'elim_neg_w'],
           'h2h_names': dict(sorted(h2h_names.items())),
           # tournament -> end date from the calendar, for the rankings page's "Data through" line
           'dates': {r['tournament']: r['end_date'] for r in csv.DictReader(open(os.path.join(HERE, 'inputs', 'tournament_calendar.csv'))) if r.get('end_date')},
           'notes': dict(notes),
           'unmatched_by_tournament': dict(unmatched.most_common())}
    dst = os.path.join(REPO, 'data', 'sides.json')
    json.dump(out, open(dst, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f"sides.json: {len(agg)}/{len(site['logs'])} site rows with side data; "
          f"{notes['team_debates_not_matched_to_a_site_row']} team-debates not matched; "
          f"{notes['debates_without_sides_prelim']} prelim / {notes['debates_without_sides_elim']} elim debates without sides")


if __name__ == '__main__':
    main()
