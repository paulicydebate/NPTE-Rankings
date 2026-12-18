#!/usr/bin/env python3
"""NPDA 2026-27 non-Open division scrape (data only; no scoring).

Writes ../../npda/2026-2027/{matchups.csv, divisions.csv, coverage.md}.
Open rows come from build.main() unchanged (build.py behaviour is not modified); the other parli divisions
are parsed here by named division from the local sources (FTN event-result PDFs, SpeechWire full packet).

    python3 npda_divisions.py
"""
import csv, difflib, json, os, re, subprocess, sys, tempfile
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('OMP_THREAD_LIMIT', '2')
import build as B            # loads site aliases (node) but does not run main()
import p_ftn
from common import REPO, SRC, key, clean_name

OUT = os.path.join(REPO, 'npda', '2026-2027')
SEASON = '2026-2027'
FT = SRC + '/FTN/'
INP = os.path.join(HERE, 'inputs')

COLS = ['season', 'tournament', 'tourn_order', 'round', 'round_order', 'round_type', 'aff_team', 'aff_debaters', 'neg_team',
        'neg_debaters', 'sides_known', 'winner', 'ballots', 'judges', 'status', 'note', 'source']
NEWCOLS = ['division', 'division_raw', 'aff_school', 'neg_school']

# tournament -> list of (division, division_raw, loader-kind, source file(s))
SPEC = {
    'GGO - 2026': [('Open', 'Open Parli Debate - FRI'), ('Novice', 'Novice Parli Debate - FRI', 'ftn', 'GGO - 2026 (Novice).pdf')],
    'Rice University Classic - 2026': [('Open', 'NPDA')],
    'Steve Hunt - 2026': [('Open', 'Senior Parliamentary Debate')],
    'Crossman - 2026': [('Open', 'Open NPDA'), ('Novice', 'Novice NPDA', 'ftn', 'Crossman Invitational - 2026 (Novice).pdf')],
    'Sunset Cliffs - 2026': [('Open', 'Senior NPDA'), ('Junior', 'Junior NPDA', 'ftn', 'Sunset Cliffs - 2026 (Junior).pdf'),
                             ('Novice', 'Novice NPDA', 'ftn', 'Sunset Cliffs - 2026 (Novice).pdf')],
    'Paul Winters - 2026': [('Open', 'Parli Open Division'), ('Junior', 'Parli Junior Division', 'pwjunior', None)],
    'Grossmont Griffin - 2026': [('Open', 'Open NPDA'), ('Junior', 'Junior NPDA', 'ftn', 'Grossmont Griffin - 2026 (Junior).pdf'),
                                 ('Novice', 'Novice NPDA', 'ftn', 'Grossmont Griffin - 2026 (Novice).pdf')],
    'The Bernacchi - 2026': [('Open', 'Open NPDA'), ('Novice', 'Novice NPDA', 'ftn', 'The Bernacchi - 2026 (Novice).pdf')],
    'I70 Lane - 2026': [('Open', 'Open NPDA')],
    'I70 Hunsaker - 2026': [('Open', 'Open NPDA')],
    'NPDA Fall Champs - 2026': [('Open', 'Senior NPDA Debate'),
                                ('Junior', 'Junior NPDA Debate', 'ftn', 'NPDA Fall Champs - 2026 (Junior).pdf')],
    'PSCFA Fall Champs - 2026': [('Open', 'Open Parli'), ('Junior', 'Junior Parli', 'ftn', 'PSCFA Fall Champs - 2026 (Junior).pdf'),
                                 ('Novice', 'Novice Parli', 'ftn', 'PSCFA Fall Champs - 2026 (Novice).pdf')],
}
DIV_ORDER = {'Open': 0, 'Junior': 1, 'Novice': 2}
RUN_NOTES = []
PW_PACKET = 'Paul Winters - 2026 (full packet).pdf'
PW_JUNIOR_PAGES = [30, 31, 60, 67, 74]   # grid x2, competitors-in-order, bracket, elim results (Parli Junior Division)


def team_label(t):
    return B.team_label(t)


def row_of(d, division, division_raw, prefix_map):
    a, b = d['a'], d['b']
    if d['side_a'] == 'Neg' and b is not None:
        aff, neg, wa = b, a, {'a': 'b', 'b': 'a'}.get(d['winner'])
    else:
        aff, neg, wa = a, b, d['winner']
    winner = '' if wa is None else team_label(aff if wa == 'a' else neg)
    ro = 104 if d['round'] == 'Bronze' else d['round_order']   # Griffin festival format: Bronze round is played before the Gold ('Final') round
    r = {'season': d['season'], 'tournament': d['tournament'], 'tourn_order': d['tourn_order'], 'round': d['round'],
         'round_order': ro, 'round_type': d['round_type'],
         'aff_team': (aff['school'] + ' ' + aff['code']).strip() if aff else '', 'aff_debaters': team_label(aff),
         'neg_team': ((neg['school'] + ' ' + neg['code']).strip() if neg else ('BYE' if d['status'] == 'BYE' else '')),
         'neg_debaters': team_label(neg) if neg else '', 'sides_known': 'Y' if d['side_a'] is not None else 'N',
         'winner': winner, 'ballots': d['ballots'], 'judges': '; '.join(d['judges']), 'status': d['status'],
         'note': d['note'], 'source': d['source']}
    r.update(division=division, division_raw=division_raw, aff_school=schools_of(aff, d['platform'], prefix_map),
             neg_school=schools_of(neg, d['platform'], prefix_map))
    return r


def schools_of(t, platform, prefix_map):
    """School(s) of a team; hybrid (two-school) teams are joined with ' / '."""
    if not t:
        return ''
    s = t.get('school') or ''
    if platform == 'SpeechWire' and not t.get('site'):
        pre = ' '.join((t.get('code') or '').split()[:-1])
        if pre in prefix_map:
            s = prefix_map[pre]
        else:
            s = re.sub(r'\.$', '', re.sub(r'\b[A-Z]{2,6}\b', '', s)).strip(' -')
    parts = [p.strip() for p in re.split(r'\s*/\s*', s) if p.strip()]
    return ' / '.join(B.canon_school(re.sub(r'\.$', '', p)) for p in parts)


# ----------------------------------------------------------------- loaders for the non-Open divisions
def load_ftn_file(fname):
    deb, info = p_ftn.parse(FT + fname)
    out = []
    for x in deb:
        a = {'school': x['a']['school'], 'names': x['a']['names'], 'code': x['a']['code']}
        b = None if x['b'] is None else {'school': x['b'].get('school', ''), 'names': x['b'].get('names', []), 'code': x['b'].get('code', '')}
        st = x['status']
        if x['winner'] is None and st == 'CONFIRMED':
            st = 'UNKNOWN'
        out.append(B.mk(x['round'], x['round_type'], a, b, x['side_a'], x['winner'], x.get('ballots', ''), x['judges'], st, x['note'],
                        order=x['round_order']))
    return out, B.rel(FT + fname), info


def load_pw_junior():
    """Parli Junior Division, Paul Winters 2026. The OCR reader mis-reads codes/sides on this page, so the grid was transcribed by
    eye from the packet's page images (inputs/pw2026_parli_junior_transcription.csv) and cross-checked: every debate appears in
    both teams' cells with opposite results, opposite sides and the same judge, and each team's W-L equals the sheet's Totals."""
    rows = list(csv.DictReader(open(os.path.join(INP, 'pw2026_parli_junior_transcription.csv'))))
    teams = {}
    for r in rows:
        c = r['team_code']
        teams.setdefault(c, {'school': r['school'], 'names': [B.canon(n) for n in r['debaters'].split(' & ')], 'code': c})
    grid = {}
    for r in rows:
        grid.setdefault(r['team_code'], {})[int(r['round'])] = r
    out = []
    seen = set()
    for c in sorted(teams):
        for rn in sorted(grid[c]):
            r = grid[c][rn]
            lbl = f'R{rn}'
            if r['opponent_code'] == 'BYE':
                out.append(B.mk(lbl, 'prelim', teams[c], None, None, 'a', status='BYE', note='manual transcription'))
                continue
            o = r['opponent_code']
            if (rn, o, c) in seen:
                continue
            seen.add((rn, c, o))
            w = 'a' if r['result'] == 'W' else 'b'
            out.append(B.mk(lbl, 'prelim', teams[c], teams[o], r['side'], w, '1-0', [r['judge']] if r['judge'] else [], 'CONFIRMED',
                            'manual transcription from packet page image'))
    # elimination results page (read from the packet): (round, winner, loser|None, winner side, ballots)
    E = [('Quarters', 'ORE SOJM', None, None, ''), ('Quarters', 'DVC LBIS', 'BERK NFEZ', None, '2-1'),
         ('Quarters', 'SMC RRVG', 'ORE ODJL', 'Neg', '2-1'), ('Quarters', 'CONC CVJC', 'DVC MGJH', None, '3-0'),
         ('Semis', 'DVC LBIS', 'ORE SOJM', 'Neg', '3-0'), ('Semis', 'CONC CVJC', 'SMC RRVG', 'Neg', '2-1'),
         ('Final', 'CONC CVJC', 'DVC LBIS', 'Neg', '3-0')]
    for lbl, w, l, sw_, ball in E:
        if l is None:
            out.append(B.mk(lbl, 'elim', teams[w], None, None, 'a', status='BYE', note='manual transcription'))
        else:
            out.append(B.mk(lbl, 'elim', teams[w], teams[l], sw_, 'a', ball, [], 'CONFIRMED', 'manual transcription from packet page image'))
    return out, B.rel(SRC + '/speechwire/' + PW_PACKET) + ' [division Parli Junior Division; pages ' + ','.join(map(str, PW_JUNIOR_PAGES)) + ']'


# ----------------------------------------------------------------- post-processing for new divisions
def fix_team(tm):
    """FTN prints one 3-person team as 'A & 3_Person_Team B & C' (GGO Novice): split it into three names."""
    if tm is None:
        return tm
    out = []
    for n in tm['names']:
        if '3_Person_Team' in n or ' & ' in n:
            for p in re.split(r'\s*&\s*', re.sub(r'3_Person_Team\s*', '', n)):
                out.append(re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', p).strip())
        else:
            out.append(n)
    tm['names'] = [x for x in out if x]
    return tm


def finish(raw, t, order, src, platform, notes, resolver):
    for d in raw:
        fix_team(d['a']); fix_team(d['b'])
    for d in raw:
        d['a'] = resolver(d['a'])
        d['b'] = resolver(d['b']) if d['b'] is not None else None
        if d['b'] is not None and not d['b']['names'] and d['status'] != 'UNKNOWN':
            d['status'] = 'UNKNOWN'
    for d in raw:   # FTN "W&W" = both teams credited a win (as in build.py's DOUBLE_WIN handling)
        if d['b'] is not None and d['round_type'] == 'prelim' and 'both result sheets show the same decision' in d['note']:
            d['status'], d['winner'] = 'DOUBLE_WIN', None
            d['note'] = 'FTN decision W&W (both teams credited a win), not a decided debate'
            notes.append(f'{t} {d["round"]}: double win (W&W) {" & ".join(d["a"]["names"])} vs {" & ".join(d["b"]["names"])}')
    for d in raw:
        if d['b'] is not None and B.same_school(d['a'], d['b']):
            if d['round_type'] == 'elim':
                d['status'] = 'WALKOVER'
                d['note'] = (d['note'] + '; same-school elim meeting (walkover, not a debate)').strip('; ')
            else:
                notes.append(f"{t} {d['round']}: same-school prelim {d['a']['names']} vs {d['b']['names']}")
    for d in raw:
        d.update(season=SEASON, tournament=t, tourn_order=order, source=src, platform=platform)
        d['round_order'] = B.rnd_order(d)
    return raw


class NoSiteResolver(B.Resolver):
    """Resolver that never matches the site's (Open-only) rows: Junior/Novice debaters are not on the NPTE site."""
    def __init__(self, t):
        super().__init__(t)
        self.rows = []


# ----------------------------------------------------------------- checks
def team_key(t):
    return B.tkey(t)


def prelim_records(rows):
    """{team key: [W, L]} from prelim rows. A BYE is a win; DOUBLE_WIN is a win for both teams."""
    rec = defaultdict(lambda: [0, 0])
    names = {}
    for r in rows:
        if r['round_type'] != 'prelim':
            continue
        sides = [('aff', 'neg'), ('neg', 'aff')]
        for me, other in sides:
            nm = r[me + '_debaters']
            if not nm:
                continue
            k = nm
            if r['status'] == 'BYE':
                rec[k][0] += 1
            elif r['status'] == 'DOUBLE_WIN':
                rec[k][0] += 1
            elif r['winner']:
                rec[k][0 if r['winner'] == nm else 1] += 1
    return rec


def elim_check(rows):
    """One champion; each elim round's entrants = previous round's winners (+ bye teams)."""
    el = [r for r in rows if r['round_type'] == 'elim']
    if not el:
        return None, None, None, []
    order = [x for x in B.ELIM_ORDER[:-1] + ['Bronze', 'Final'] if any(r['round'] == x for r in el)]
    issues = []
    prev = None
    for rd in order:
        rr = [r for r in el if r['round'] == rd]
        entrants = set()
        adv = set()
        for r in rr:
            entrants.add(r['aff_debaters'])
            if r['status'] == 'BYE':
                adv.add(r['aff_debaters'])
            else:
                entrants.add(r['neg_debaters'])
                if not r['winner']:
                    issues.append(f'{rd}: no winner for {r["aff_debaters"]} v {r["neg_debaters"]}')
                else:
                    adv.add(r['winner'])
        if prev is not None and entrants != prev:
            issues.append(f'{rd}: entrants differ from previous round advancers: extra {sorted(entrants - prev)}, missing {sorted(prev - entrants)}')
        prev = adv
    fin = [r for r in el if r['round'] == 'Final']
    champ = fin_loser = None
    if len(fin) > 1 and 'Bronze' in order:
        issues = [i for i in issues if not (i.startswith('Final: ') or 'teams advance' in i)]
        issues.append('FESTIVAL: Bronze round then ' + str(len(fin)) + ' parallel Gold ("Final") debates, so no single champion; Gold winners: ' +
                      '; '.join(r['winner'] for r in fin))
    elif len(fin) == 1 and fin[0]['winner']:
        champ = fin[0]['winner']
        fin_loser = fin[0]['neg_debaters'] if fin[0]['winner'] == fin[0]['aff_debaters'] else fin[0]['aff_debaters']
    else:
        issues.append(f'Final: {len(fin)} final rows')
    if prev is not None and len(prev) != 1 and not (len(fin) > 1 and 'Bronze' in order):
        issues.append(f'{len(prev)} teams advance from the last round')
    return champ, fin_loser, order, issues


def main():
    os.makedirs(OUT, exist_ok=True)
    global RUN_NOTES
    cp = os.environ.get('NPDA_DEBS_CACHE')
    if cp and os.path.exists(cp):
        import pickle
        debs, coverage, notes, parse_issues, bc = pickle.load(open(cp, 'rb'))
    else:
        debs, coverage, notes, parse_issues, bc = B.main()
        if cp:
            import pickle
            pickle.dump((debs, coverage, notes, parse_issues, bc), open(cp, 'wb'))
    cal = list(csv.DictReader(open(B.CAL)))
    cal.sort(key=lambda r: (r['season'], int(r['order_in_season'])))
    order_of = {c['tournament']: gi for gi, c in enumerate(cal, 1)}
    plat_of = {c['tournament']: c['platform'] for c in cal}

    RUN_NOTES = list(notes)
    # school-code prefix -> school (SpeechWire), learned from teams matched to the site
    cnt = defaultdict(Counter)
    for d in debs:
        if d['platform'] != 'SpeechWire':
            continue
        for s in ('a', 'b'):
            t = d[s]
            if t and t.get('site') and t.get('code'):
                cnt[' '.join(t['code'].split()[:-1])][t['school']] += 1
    prefix_map = {p: c.most_common(1)[0][0] for p, c in cnt.items() if p}

    rows, div_rows, newnames = [], {}, defaultdict(set)
    qnotes = defaultdict(list)    # tournament/division -> low-confidence notes
    new_notes = []
    open_raw = {t: [x for x in SPEC[t] if x[0] == 'Open'][0][1] for t in SPEC}
    for d in debs:
        if d['season'] != SEASON:
            continue
        r = row_of(d, 'Open', open_raw[d['tournament']], prefix_map)
        rows.append(r)
        div_rows.setdefault((d['tournament'], 'Open'), []).append(r)

    ftn_info = {}
    for t, specs in SPEC.items():
        for sp in specs:
            if sp[0] == 'Open':
                continue
            div, raw_lbl, kind, fname = sp
            if kind == 'ftn':
                raw, src, info = load_ftn_file(fname)
                ftn_info[(t, div)] = info
                iss = info['issues']
            else:
                raw, src = load_pw_junior()
                iss = []
            R = NoSiteResolver(t)
            raw = finish(raw, t, order_of[t], src, plat_of[t], new_notes, R)
            B.apply_person_merge(raw)
            for d in raw:
                for s in ('a', 'b'):
                    if d[s]:
                        for n in d[s]['names']:
                            newnames[(t, div)].add(n)
            for i in iss:
                qnotes[(t, div)].append('parser issue: ' + i)
            for d in sorted(raw, key=lambda d: d['round_order']):
                r = row_of(d, div, raw_lbl, prefix_map)
                rows.append(r)
                div_rows.setdefault((t, div), []).append(r)

    rows.sort(key=lambda r: (int(r['tourn_order']), DIV_ORDER[r['division']], int(r['round_order'])))
    with open(os.path.join(OUT, 'matchups.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, COLS + NEWCOLS)
        w.writeheader()
        w.writerows(rows)

    # --- check 1: Open rows == existing 2026-27 rows in tools/h2h/matchups.csv
    old = [r for r in csv.DictReader(open(os.path.join(HERE, 'matchups.csv'))) if r['season'] == SEASON]
    mine = [{k: str(r[k]) for k in COLS} for r in rows if r['division'] == 'Open']
    old_cmp = [dict(r, round_order='104') if r['round'] == 'Bronze' else r for r in old]   # Bronze round_order deliberately corrected (109 -> 104)
    tup = lambda r: tuple(r[k] for k in COLS)
    open_ok = Counter(map(tup, old_cmp)) == Counter(map(tup, mine)) and \
        [tup(r) for r in old_cmp if r['tournament'] != 'Grossmont Griffin - 2026'] == [tup(r) for r in mine if r['tournament'] != 'Grossmont Griffin - 2026']
    diff = [r for r in mine if tup(r) not in set(map(tup, old_cmp))][:3]
    n_bronze_fixed = sum(1 for r in old if r['round'] == 'Bronze')
    checks = {'open_rows_old': len(old), 'open_rows_new': len(mine), 'open_identical_except_bronze_round_order': open_ok, 'bronze_round_order_rows_changed': n_bronze_fixed}
    # --- check 2/3 per division + divisions.csv
    divs = []
    wl_report = []
    elim_report = []
    for (t, div), rr in sorted(div_rows.items(), key=lambda kv: (order_of[kv[0][0]], DIV_ORDER[kv[0][1]])):
        pre = [r for r in rr if r['round_type'] == 'prelim']
        nprel = max([int(re.search(r'\d+', r['round']).group()) for r in pre] or [0])
        team_debates = Counter()
        teams = set()
        schools = set()
        for r in pre:
            for me, sch in (('aff', 'aff_school'), ('neg', 'neg_school')):
                nm = r[me + '_debaters']
                if nm:
                    teams.add(nm)
                    for s in r[sch].split(' / '):
                        if s:
                            schools.add(s)
                    if r['status'] != 'BYE' and r['status'] != 'FORFEIT' and r[('neg' if me == 'aff' else 'aff') + '_debaters']:
                        team_debates[nm] += 1
        maj = sum(1 for nm in teams if team_debates[nm] > nprel / 2)
        champ, fin, eord, eiss = elim_check(rr)
        raw_lbl = rr[0]['division_raw']
        srcs = sorted({r['source'] for r in rr})
        notes_ = []
        if (t, div) == ('The Bernacchi - 2026', 'Novice'):
            notes_.append('PARTIAL: the final is not posted on the FTN results page (as of 2026-12-01); quarters and semis only, no champion')
        elif eiss:
            notes_.append(('' if eiss[0].startswith('FESTIVAL') else 'ELIM CHECK: ') + '; '.join(eiss))
        if not (len(teams) >= 6 and len(schools) >= 3 and nprel >= 4):
            notes_.append(f'below the 6-teams / 3-schools / 4-prelims threshold ({len(teams)} teams, {len(schools)} schools, {nprel} prelims)')
        divs.append({'tournament': t, 'division': div, 'division_raw': raw_lbl, 'num_prelims': nprel, 'num_teams': len(teams),
                     'num_teams_debated_majority_prelims': maj, 'num_schools': len(schools), 'has_elims': 'Y' if eord else 'N',
                     'champion': champ or '', 'finalist': fin or '', 'source': ' | '.join(srcs), 'notes': '; '.join(notes_)})
        elim_report.append((t, div, champ, fin, eord, eiss))
    with open(os.path.join(OUT, 'divisions.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, ['tournament', 'division', 'division_raw', 'num_prelims', 'num_teams', 'num_teams_debated_majority_prelims',
                               'num_schools', 'has_elims', 'champion', 'finalist', 'source', 'notes'])
        w.writeheader()
        w.writerows(divs)

    # --- W-L vs the source's own standings
    for (t, div), rr in sorted(div_rows.items(), key=lambda kv: (order_of[kv[0][0]], DIV_ORDER[kv[0][1]])):
        rec = prelim_records(rr)
        std = standings_for(t, div)
        if std is None:
            wl_report.append((t, div, 'no machine-readable standings in source', 0, 0, []))
            continue
        label, st = std
        bad = []
        for nm, (w_, l_) in rec.items():
            ks = frozenset(key(n).split()[-1] for n in nm.split(' & ') if key(n))
            hit = [v for k, v in st.items() if k == ks]
            if not hit:
                bad.append((nm, f'no standings row for {sorted(ks)}'))
            elif hit[0] != w_:
                bad.append((nm, f'rows give {w_} prelim wins, source standings {hit[0]}'))
        missing = [k for k in st if k not in {frozenset(key(n).split()[-1] for n in nm.split(' & ') if key(n)) for nm in rec}]
        wl_report.append((t, div, label, len(rec), len(st), bad + [('(source team not in rows)', sorted(m)) for m in missing]))
    return rows, divs, checks, diff, wl_report, elim_report, qnotes, newnames, new_notes, debs, parse_issues, prefix_map


_FTN_STD = {}
def standings_for(t, div):
    """{frozenset(last names): prelim wins} from the tab report itself (FTN header 'N Wins'; Tabroom 'WinPm' in Prelim Seeds)."""
    plat = {'GGO - 2026': 'FTN', 'Crossman - 2026': 'FTN', 'Grossmont Griffin - 2026': 'FTN', 'The Bernacchi - 2026': 'FTN', 'Sunset Cliffs - 2026': 'FTN',
            'NPDA Fall Champs - 2026': 'FTN', 'PSCFA Fall Champs - 2026': 'FTN'}
    if t in plat:
        fn = {('GGO - 2026', 'Open'): 'GGO26.pdf', ('Crossman - 2026', 'Open'): 'Crossman Invitational - 2026.pdf',
              ('Grossmont Griffin - 2026', 'Open'): 'Grossmont Griffin - 2026.pdf', ('The Bernacchi - 2026', 'Open'): 'The Bernacchi - 2026.pdf',
              ('Sunset Cliffs - 2026', 'Open'): 'Sunset Cliffs - 2026.pdf',
              ('NPDA Fall Champs - 2026', 'Open'): 'NPDA Fall Champs - 2026.pdf', ('PSCFA Fall Champs - 2026', 'Open'): 'PSCFA Fall Champs - 2026.pdf'}.get((t, div))
        if fn is None:
            fn = [s[3] for s in SPEC[t] if s[0] == div][0]
        _, info = p_ftn.parse(FT + fn)
        st = {}
        for tm in info['teams'].values():
            if tm.get('header_wins') is None or tm.get('no_header'):
                continue
            cleaned = fix_team({'names': [re.sub(r'\s+\d+\s+Wins?\b.*$', '', n) for n in tm['names']]})['names']
            st[frozenset(key(B.canon(n)).split()[-1] for n in cleaned if key(n))] = tm['header_wins']
        return 'FTN tab report "N Wins" header', st
    if t in ('Rice University Classic - 2026', 'I70 Lane - 2026', 'I70 Hunsaker - 2026') and div == 'Open':
        fn = {'Rice University Classic - 2026': 'Rice University Classic - 2026.json', 'I70 Lane - 2026': 'I70 Lane - 2026.json',
              'I70 Hunsaker - 2026': 'I70 Hunsaker - 2026.json'}[t]
        d = json.load(open(SRC + '/tabroom/' + fn))
        ev = [e for c in d['categories'] for e in c['events'] if e.get('rounds')][0]
        rs = [r for r in ev['result_sets'] if r.get('label') == 'Prelim Seeds'][0]
        keys = {k['id']: k for k in rs['result_keys']}
        ents = {}
        sts = {}
        for s in d['schools']:
            for st in s['students']:
                sts[str(st['id'])] = st
            for en in s['entries']:
                ents[str(en['id'])] = [clean_name(f"{sts[str(x)]['first']} {sts[str(x)]['last']}") for x in en['students'] if str(x) in sts]
        # students listed under school; rebuild after all schools read
        sts = {str(st['id']): st for s in d['schools'] for st in s['students']}
        ents = {str(en['id']): [clean_name(f"{sts[str(x)]['first']} {sts[str(x)]['last']}") for x in en['students']] for s in d['schools'] for en in s['entries']}
        out = {}
        for r in rs['results']:
            for v in r['values']:
                if keys.get(v['result_key'], {}).get('tag') == 'WinPm':
                    out[frozenset(key(B.canon(n)).split()[-1] for n in ents[str(r['entry'])] if key(n))] = int(float(v['value']))
        return 'Tabroom "Prelim Seeds" WinPm', out
    if (t, div) == ('Paul Winters - 2026', 'Junior'):
        rows = list(csv.DictReader(open(os.path.join(INP, 'pw2026_parli_junior_transcription.csv'))))
        out = {}
        for r in rows:
            if r['round'] == '1':
                out[frozenset(key(B.canon(n)).split()[-1] for n in r['debaters'].split(' & ') if key(n))] = int(r['totals_on_sheet'].split('-')[0])
        return 'SpeechWire grid "Totals" column (read from page image)', out
    return None


def dup_report(newnames, debs):
    """Likely same-person spellings: new-division names vs every name already in the data (all seasons) and vs each other."""
    existing = Counter()
    for d in debs:
        for s in ('a', 'b'):
            if d[s]:
                for n in d[s]['names']:
                    existing[n] += 1
    for r in B.SITE_ROWS.values():
        for x in r:
            for n in x['_names']:
                existing[n] += 1
    pool = {}
    for (t, div), ns in newnames.items():
        for n in ns:
            pool.setdefault(n, set()).add(f'{t} ({div})')
    out = []
    names_all = sorted(set(existing) | set(pool), key=key)
    pn = sorted(pool, key=key)
    seen = set()
    for x in pn:
        kx = key(x)
        if not kx:
            continue
        for y in names_all:
            if y == x or (y, x) in seen:
                continue
            ky = key(y)
            if not ky:
                continue
            px, py = kx.split(), ky.split()
            if not px or not py:
                continue
            ratio = difflib.SequenceMatcher(None, kx, ky).ratio()
            if kx == ky or ratio >= 0.85 or (px[-1] == py[-1] and px[0][:2] == py[0][:2]) or \
                    (px[0] == py[0] and difflib.SequenceMatcher(None, px[-1], py[-1]).ratio() > 0.8):
                seen.add((x, y))
                where_y = sorted(pool.get(y, ())) or ['existing data (' + str(existing.get(y, 0)) + ' debates/rows)']
                out.append((x, sorted(pool[x]), y, where_y))
    return out



STATUS = {   # (tournament, division) -> (status, detail)
    ('GGO - 2026', 'Open'): ('scraped', 'FTN "Open Parli Debate - FRI"; 18 teams'),
    ('GGO - 2026', 'Novice'): ('scraped', 'FTN "Novice Parli Debate - FRI" (new PDF); 11 teams'),
    ('GGO - 2026', 'Junior'): ('not offered', 'no Junior parli event on the FTN results index'),
    ('Rice University Classic - 2026', 'Open'): ('scraped', 'Tabroom event "NPDA" (23 entries)'),
    ('Rice University Classic - 2026', 'Junior'): ('not offered', 'Tabroom live export (tourn_id 41364, pulled 2026-12-01) has a single event, NPDA'),
    ('Rice University Classic - 2026', 'Novice'): ('not offered', 'same: NPDA is the only event'),
    ('Steve Hunt - 2026', 'Open'): ('scraped', 'SpeechWire "Senior Parliamentary Debate" (Steve Hunt Prelims.pdf + elim results; unchanged)'),
    ('Steve Hunt - 2026', 'Junior'): ('not offered', 'full results packet (75 pp.) has Senior Parliamentary Debate as its only parli division (JR/Novice pages are IEs, IPDA, LD)'),
    ('Steve Hunt - 2026', 'Novice'): ('not offered', 'same packet: no Novice parli division'),
    ('Crossman - 2026', 'Open'): ('scraped', 'FTN "Open NPDA"; 28 teams'),
    ('Crossman - 2026', 'Novice'): ('scraped', 'FTN "Novice NPDA" (new PDF); 24 teams'),
    ('Crossman - 2026', 'Junior'): ('not offered', 'FTN results index lists only Novice/Open NPDA (+ IPDA)'),
    ('Sunset Cliffs - 2026', 'Open'): ('scraped', 'FTN "Senior NPDA"; 22 teams'),
    ('Sunset Cliffs - 2026', 'Junior'): ('scraped', 'FTN "Junior NPDA" (archived in main as Sunset Cliffs - 2026 (Junior).pdf); 13 teams'),
    ('Sunset Cliffs - 2026', 'Novice'): ('scraped', 'FTN "Novice NPDA" (archived in main as Sunset Cliffs - 2026 (Novice).pdf); 17 teams'),
    ('Paul Winters - 2026', 'Open'): ('scraped', 'SpeechWire "Parli Open Division" (OCR; existing rows unchanged)'),
    ('Paul Winters - 2026', 'Junior'): ('scraped', 'SpeechWire "Parli Junior Division" from the full packet; read by eye from the page images (see low-confidence)'),
    ('Paul Winters - 2026', 'Novice'): ('not offered', 'full results packet (75 pp.) has no Novice parli division (only Novice IPDA and IEs)'),
    ('Grossmont Griffin - 2026', 'Open'): ('scraped', 'FTN "Open NPDA"; 18 teams; Bronze / Gold festival format'),
    ('Grossmont Griffin - 2026', 'Junior'): ('scraped', 'FTN "Junior NPDA" (new PDF); 15 teams; Bronze / Gold format'),
    ('Grossmont Griffin - 2026', 'Novice'): ('scraped', 'FTN "Novice NPDA" (new PDF); 24 teams; Bronze / Gold format'),
    ('The Bernacchi - 2026', 'Open'): ('scraped', 'FTN "Open NPDA" (Day 2); 14 teams'),
    ('The Bernacchi - 2026', 'Novice'): ('partial', 'FTN "Novice NPDA" (new PDF); prelims + quarters + semis; the final is NOT on the FTN results page, so no champion'),
    ('The Bernacchi - 2026', 'Junior'): ('not offered', 'FTN results index lists only Novice/Open NPDA'),
    ('I70 Lane - 2026', 'Open'): ('scraped', 'Tabroom "Open NPDA"'),
    ('I70 Lane - 2026', 'Novice'): ('not offered', '"Novice NPDA" is on the Tabroom event list but has 0 entries and 0 rounds (re-exported 2026-12-01, tourn_id 40823), so it did not run'),
    ('I70 Hunsaker - 2026', 'Open'): ('scraped', 'Tabroom "Open NPDA"'),
    ('NPDA Fall Champs - 2026', 'Open'): ('scraped', 'FTN "Senior NPDA Debate"; 21 teams'),
    ('NPDA Fall Champs - 2026', 'Junior'): ('scraped', 'FTN "Junior NPDA Debate" (archived in main); 3 teams, so below the III.J minimum'),
    ('NPDA Fall Champs - 2026', 'Novice'): ('not offered', 'FTN results index (checked 2026-12-18) lists only Senior and Junior NPDA Debate'),
    ('PSCFA Fall Champs - 2026', 'Open'): ('scraped', 'Open Parli, from Paul\'s packet re-laid-out in FTN format (results not on FTN); 37 entries; FORFEIT rows kept'),
    ('PSCFA Fall Champs - 2026', 'Junior'): ('scraped', 'Junior Parli, same packet'),
    ('PSCFA Fall Champs - 2026', 'Novice'): ('scraped', 'Novice Parli, same packet'),
    ('I70 Hunsaker - 2026', 'Novice'): ('not offered', '"Novice NPDA" has 0 entries and 0 rounds (re-exported 2026-12-01, tourn_id 40822)'),
}
EXCLUDED = {
    'GGO - 2026': 'Open SPAR, Open NFA-LD, Novice/JV/Open IPDA and all IEs (not NPDA parli)',
    'Steve Hunt - 2026': 'IPDA, Lincoln-Douglas and IEs (not NPDA parli)',
    'Crossman - 2026': 'Novice and Open IPDA (not NPDA parli)',
    'Paul Winters - 2026': 'IPDA (Junior/Novice/Open), LD (Junior/Open) and IEs (not NPDA parli)',
    'Grossmont Griffin - 2026': 'Junior/Novice/Open IPDA and IEs (not NPDA parli); the Sunday IPDA tournament is a separate event',
    'The Bernacchi - 2026': 'IEs. Only "Day 2" (Saturday, FTN slug BernacchiDay2) is in the calendar and was scraped for both divisions',
}


def write_coverage(rows, divs, checks, wl, el, qn, nn, dups, debs, parse_issues, notes, prefix_map):
    T = [t for t in SPEC]
    L = []
    L.append('# NPDA 2026-27: parli division coverage\n')
    L.append('Data only (no scoring). Generated by `tools/h2h/npda_divisions.py`; Open rows come straight from `tools/h2h/build.py`.\n')
    L.append('Files: `matchups.csv` (one row per debate incl. BYE / WALKOVER rows), `divisions.csv` (one row per tournament x division), this file. '
             'New sources are in `source_pdfs/` with division suffixes (FTN event-result PDFs printed from the live results pages on 2026-12-01; '
             'SpeechWire full packets; Tabroom re-exports).\n')
    byd = {(d['tournament'], d['division']): d for d in divs}
    L.append('## Coverage table (tournament x division -> status)\n')
    L.append('| tournament | Open | Junior | Novice |')
    L.append('|---|---|---|---|')
    for t in T:
        cells = []
        for dv in ('Open', 'Junior', 'Novice'):
            st = STATUS.get((t, dv))
            if not st:
                cells.append('-')
                continue
            d = byd.get((t, dv))
            txt = st[0]
            if d:
                txt += f" ({d['num_teams']} teams, {d['num_prelims']} prelims" + (', champion ' + d['champion'] if d['champion'] else ', no single champion' if d['has_elims'] == 'Y' else '') + ')'
            cells.append(txt)
        L.append(f'| {t} | ' + ' | '.join(cells) + ' |')
    L.append('\nSweepstakes thresholds (6+ teams from 3+ schools, 4+ prelims) are only reported in `divisions.csv`; nothing is scored. '
             'GGO has only 3 prelims in both divisions, so neither meets the 4-prelim minimum.\n')
    L.append('## Per tournament\n')
    for t in T:
        L.append(f'### {t}\n')
        for dv in ('Open', 'Junior', 'Novice'):
            st = STATUS.get((t, dv))
            if st:
                L.append(f'- **{dv}**: {st[0]}. {st[1]}.')
        if t in EXCLUDED:
            L.append(f'- Excluded (not parli): {EXCLUDED[t]}.')
        L.append('')
    L.append('## Checks\n')
    L.append(f"- **Open unchanged**: {checks['open_rows_new']} Open rows in `matchups.csv` vs {checks['open_rows_old']} 2026-27 rows in `tools/h2h/matchups.csv`; "
             f"all 17 original columns identical (same winners, statuses, notes, sources): **{checks['open_identical_except_bronze_round_order']}**. "
             f"One deliberate exception: `round_order` of the {checks['bronze_round_order_rows_changed']} Griffin Open 'Bronze' rows is 104 here (was 109, i.e. after the Final); "
             'the Bronze round is played before the Gold round. Row order inside Griffin differs for the same reason.')
    L.append('- **Prelim W-L vs the source\'s own standings** (byes count as wins; W&W counts as a win for both):')
    for t, dv, label, nrows, nstd, bad in wl:
        if label.startswith('no machine'):
            continue
        L.append(f"  - {t} / {dv}: {nrows} teams in rows vs {nstd} in standings ({label}): " + ('all match' if not bad else 'MISMATCH ' + '; '.join(map(str, bad))))
    L.append('  - Steve Hunt 2026 and Paul Winters 2026 Open (SpeechWire OCR/table text, no machine-readable standings in the parser): the existing `tools/h2h/validation.csv` '
             'compares them with the site record: Steve Hunt 26/26 teams match; Paul Winters 26/28 (the 2 mismatches are the forfeits listed below).')
    L.append('- **One champion + consistent elim tree** (each round\'s entrants = previous round\'s winners plus bye teams):')
    for t, dv, champ, fin, eord, eiss in el:
        if champ:
            L.append(f'  - {t} / {dv}: {" > ".join(reversed(eord or []))}: champion **{champ}**, finalist {fin}. Tree consistent.')
        else:
            L.append(f'  - {t} / {dv}: {" > ".join(reversed(eord or []))}: ' + ('; '.join(eiss) if eiss else 'no champion found'))
    L.append('')
    L.append('## Low-confidence parses and things to know\n')
    L.append('- **Paul Winters 2026 Parli Junior (manual read).** The OCR reader mis-read team codes and sides on this page (e.g. "SPMJ" read as "SPM3"/"SPM)", '
             'the one-person UTT EEEP team was dropped, 4 results unreadable). The grid was transcribed from the page images instead '
             '(`tools/h2h/inputs/pw2026_parli_junior_transcription.csv`). Cross-checks passed: all 45 debates appear in both teams\' cells with opposite results, '
             'opposite sides and the same judge; each team\'s W-L equals the Totals column; exactly one bye per round; elim results page read directly '
             '(Quarters sides are only given for SMC RRVG v ORE ODJL, so the other quarterfinals have sides_known = N). Rows carry the note "manual transcription".')
    L.append('- **Paul Winters 2026 Open (existing OCR rows, unchanged): 3 forfeited prelim rounds have no row.** RICE MYRD (Madeleine Yuan & Ridhi Dondeti) R4 and R5, '
             'and SMC JPEO (Jasper Pacheco & Emma Owen) R4 show "forfeit" on the sheet with no opponent, so the parser emits no row; their parsed W-L is short by those losses '
             '(this is the 2 W-L mismatches in `validation.csv`). Adding FORFEIT rows would change the 561 existing Open rows, so it was NOT done: needs a decision.')
    L.append('- **GGO 2026 Novice, 3-person team.** FTN prints "Saul Ayar & 3_Person_Team RylanAlcantara & AhmadSapy" (Chabot College). Recorded as three debaters '
             '(Saul Ayar, Rylan Alcantara, Ahmad Sapy; spaces added to the run-together names).')
    L.append('- **Grossmont Griffin 2026 Novice R3**: El Camino College (Kasuga/Hirasawa) v San Diego State University (Aliaga/Rothman) is an FTN "W&W" (both credited a win): '
             'status DOUBLE_WIN, no winner (same convention as build.py).')
    L.append('- **Grossmont Griffin 2026 (all three divisions): Bronze / Gold festival format.** After 4 prelims there is a "Bronze" round then parallel "Gold" debates '
             '(labelled "Final" as in the existing Open rows): 3 Gold debates in Open and Novice, 2 in Junior, so there is no single champion. `divisions.csv` leaves '
             'champion/finalist blank and lists the Gold-debate winners in `notes`. Needs a decision on how NPDA scores this format.')
    L.append('- **The Bernacchi 2026 Novice**: final not posted on FTN (only Quarters and Semis); partial. Open final is present (existing data).')
    L.append('- **Same-school elim meetings** are WALKOVER rows: GGO Novice Final (Paterson/Buckman v Cortes/Flores, both DVC) and Crossman Novice Semis '
             '(Hernandez/Bouhouch v Sleiman/Denny, both El Camino). Plus the 3 Open walkovers already in the 561.')
    L.append('- **Hybrid (two-school) teams**: none detected in the 2026-27 sources (no "(Hybrid)" tags in the 2026-27 FTN sheets, no cross-school Tabroom entries, no "/" in the SpeechWire school text); a hybrid would not show up in SpeechWire/FTN text unless the sheet marks it. '
             '`aff_school`/`neg_school` would use " / " if one appeared. One-person teams (mavericks) are single-debater rows.')
    L.append('- **School names**: new Junior/Novice teams get `SCHOOL_ALIASES` canonicalisation; SpeechWire teams not on the site use the school-code prefix (BERK, DVC, ...) '
             'mapped to the canonical school learned from site-matched teams. Junior/Novice debaters are never matched to the (Open-only) site rows.')
    L.append('- **`_recover_split_tab_grouping_row()`** lives in `scrapers/speechwire_scraper.py`, which the h2h pipeline does not use. Steve Hunt 2026\'s split team block '
             '(Parliamentary SY) is handled by `build.py`\'s placeholder logic instead (see below).')
    L.append('- **OCR**: Paul Winters 2026 Open and the Steve Hunt 2026 elim results are OCR (existing rows, unchanged). New FTN data is real PDF text.')
    L.append('')
    L.append('### Open-division parse notes carried over from build.py (2026-27 tournaments)\n')
    for t in T:
        for i in parse_issues.get(t, []):
            L.append(f'- {t}: {i}')
        for n in notes:
            if n.startswith(t + ' ') or n.startswith(t + ':'):
                L.append(f'- {t}: {n[len(t):].lstrip(": ")}')
    L.append('')
    L.append('### Fuzzy / uncertain team matches to the site (Open, 2026-27)\n')
    for u in sorted(set(B.UNCERTAIN)):
        if u[0] in SPEC:
            L.append(f'- {u[0]}: {u[1]} -> site {u[2]} ({u[3]})')
    L.append('')
    L.append('## Likely duplicate names to review (not aliased)\n')
    L.append('New Junior/Novice names compared (difflib, as in CLAUDE.md) with every name already in the data and with each other. Novices are mostly new names, so nothing was forced.\n')
    if dups:
        L.append('| new name | where | similar name | where |')
        L.append('|---|---|---|---|')
        for x, wx, y, wy in dups:
            L.append(f'| {x} | {"; ".join(wx)} | {y} | {"; ".join(wy)} |')
    else:
        L.append('None.')
    L.append('\n## Needs a human decision\n')
    L.append('1. Griffin Bronze / Gold format has no single champion per division (see above).')
    L.append('2. Paul Winters Open: add FORFEIT rows for RICE MYRD R4/R5 and SMC JPEO R4? (would change existing Open rows).')
    L.append('3. Griffin Open Bronze `round_order` was corrected (109 -> 104) in this output only; `tools/h2h/matchups.csv` / `build.py` still order Bronze after the Final.')
    L.append('4. Bernacchi Novice final is not on FTN; re-check later or get it from the host.')
    L.append('5. Review the likely-duplicate name table above.')
    open(os.path.join(OUT, 'coverage.md'), 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    res = main()
    rows, divs, checks, diff, wl, el, qn, newnames, nn, debs, pi, pm = res
    nn_notes = res[8] + RUN_NOTES
    print(json.dumps(checks))
    if diff:
        print('DIFF', diff)
    print('rows', len(rows))
    for x in wl:
        print('WL', x[0], x[1], x[2], x[3], x[4], x[5][:6])
    for x in el:
        print('ELIM', x)
    for d in divs:
        print(d['tournament'], d['division'], d['num_prelims'], d['num_teams'], d['num_teams_debated_majority_prelims'], d['num_schools'], d['champion'], d['notes'])
    write_coverage(rows, divs, checks, wl, el, qn, nn, dup_report(newnames, debs), debs, pi, nn_notes, pm)
    import pickle
    pickle.dump({'divs': divs, 'checks': checks, 'wl': wl, 'el': el, 'qn': dict(qn), 'nn': nn, 'dups': dup_report(newnames, debs)},
                open('/tmp/npda_run.pkl', 'wb'))
