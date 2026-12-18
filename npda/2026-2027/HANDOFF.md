# HANDOFF: 2026-27 NPDA parli division data (for the season-sweepstakes calculator)

You are an LLM that will build an NPDA season-sweepstakes calculator from this data. You have no prior context, so this file is self-contained.
Everything below was checked against the actual files on branch `npda-2026-27-divisions` of `paulicydebate/NPTE-Rankings`
(files live in `npda/2026-2027/`; the generator is `tools/h2h/npda_divisions.py`). Data pulled/printed on 2026-12-01.
`coverage.md` in this folder has the longer per-tournament write-up and the full check log; this file is the guide to using the data.

> **Update 2026-12-18:** NPDA Fall Champs - 2026 (Open "Senior NPDA Debate" 21 teams; Junior 3 teams, below the III.J minimum; no Novice division per the FTN results index) and PSCFA Fall Champs - 2026 (Open 37, Junior 24, Novice 30 entries; from Paul's packet re-laid-out in FTN format) were added. PSCFA rows include `FORFEIT` status (19 Open, 4 Junior, 11 Novice): no debate took place, and the team that showed up keeps the win. `matchups.csv` now has 1,264 rows. One PSCFA Open UCSB team (Sam Rothstein & Alex Sur) has an R1 BYE before forfeiting R2-R4; the tournament's standings show it at 0 wins.

> **Update 2026-12-02:** Sunset Cliffs - 2026 (Oct 23-25, FTN) was added in all three divisions: Open ("Senior NPDA", 22 teams), Junior (13 teams) and Novice (17 teams), 4 prelims each. Prelim W-L matches the FTN "N Wins" headers for every team; the Open check's single mismatch is Samantha Bush = Samantha Baldus, an alias Paul confirmed. `matchups.csv` now has 968 rows and `divisions.csv` 18. Counts quoted below describe the original 9-tournament run; `coverage.md` is current. Sunset Cliffs Open's finalist is a three-person team (Lewis Le, Jaden Yoon, Eliz Karabulut).

## 1. Goal and scope

- **Purpose:** round-by-round results for **every NPDA parli division** (Open, Junior, Novice) at the 9 tournaments of the 2026-27 season so far, so a sweepstakes calculator can score Novice, Junior and Open separately and roll them into an overall award.
- **This task was data only.** No scoring logic exists in this repo and none was written. Do not infer scoring rules from this data or from the NPTE site's points formula (that is a different system).
- **Untouched:** the NPTE site (`index.html`, `tournamentLogs`, `data/h2h.json`) and the Open-only NPTE rankings. `build.py` is unchanged, and `tools/h2h/matchups.csv` is unchanged.
- **Season covered:** `2026-2027`, tournaments 1-9 on `tools/h2h/inputs/tournament_calendar.csv` (Sept 25 - Nov 22, 2026). Later tournaments are not in the data yet.
- Non-parli events (IPDA, LD, SPAR, NFA-LD, individual events) are excluded everywhere.

## 2. Files

| path | what |
|---|---|
| `npda/2026-2027/matchups.csv` | 839 rows, one per debate / bye / walkover, all parli divisions, Open included |
| `npda/2026-2027/divisions.csv` | 15 rows, one per tournament x division, with the counts the NPDA field-size rules need |
| `npda/2026-2027/coverage.md` | coverage, check results, low-confidence parses, duplicate-name table, open decisions |
| `npda/2026-2027/HANDOFF.md` | this file |
| `tools/h2h/npda_divisions.py` | generator (see section 6) |
| `tools/h2h/inputs/pw2026_parli_junior_transcription.csv` | hand transcription of the Paul Winters Junior prelim grid (the OCR reader could not read it) |
| `source_pdfs/...` | sources. New ones carry division suffixes, e.g. `source_pdfs/FTN/GGO - 2026 (Novice).pdf`, `source_pdfs/speechwire/Paul Winters - 2026 (full packet).pdf`, `source_pdfs/speechwire/Steve Hunt - 2026 (full packet).pdf` |

### 2.1 `matchups.csv` columns (21)

The first 17 are identical in meaning to `tools/h2h/matchups.csv`; the last 4 are new.

| column | meaning |
|---|---|
| `season` | always `2026-2027` |
| `tournament` | exact tournament name: `GGO - 2026`, `Rice University Classic - 2026`, `Steve Hunt - 2026`, `Crossman - 2026`, `Paul Winters - 2026`, `Grossmont Griffin - 2026`, `The Bernacchi - 2026`, `I70 Lane - 2026`, `I70 Hunsaker - 2026` |
| `tourn_order` | global tournament index in the repo calendar: GGO 86, Rice 87, Steve Hunt 88, Crossman 89, Paul Winters 90, Griffin 91, Bernacchi 92, I70 Lane 93, I70 Hunsaker 94. Gives chronological order (calendar order, not strictly by date: I70 Lane starts 11-20 but is listed after Bernacchi 11-21). |
| `round` | prelims `R1`..`R5`; elims `Octos`, `Quarters`, `Semis`, `Bronze` (Griffin only), `Final`. No `Double Octos` occurs this season. |
| `round_order` | sort key within a tournament+division. Prelims 1-5. Elims: `Octos` 102, `Quarters` 103, `Semis` 104, `Bronze` 104, `Final` 105. So **elim rounds sort in bracket order**. `Bronze` and `Semis` share 104 but never occur in the same tournament (Griffin has Bronze then Final and no Semis). Only meaningful within one tournament, not across tournaments. |
| `round_type` | `prelim` or `elim` |
| `aff_team`, `neg_team` | display label `<school> <code> - <names>` (format varies by platform). Do not parse this; use `*_debaters` and `*_school`. `neg_team` is the literal `BYE` on bye rows. |
| `aff_debaters`, `neg_debaters` | team identity: debater names joined by ` & ` (2 names normally; 3 one-person teams, see 5.7; 1 team has 3 names). **Name order inside a team is not stable across rows** (23 teams appear in both orders, e.g. `Joy Yomogida & Giana Ferrero` and `Giana Ferrero & Joy Yomogida`), so key a team on the **sorted set of names**. `neg_debaters` is empty on bye rows. |
| `sides_known` | `Y` or `N`. `N` when the source gives no sides (byes, some elim rounds, the Paul Winters Junior quarterfinals except one). When `N` the first team is listed under `aff_*` only for layout; do not treat it as the Aff team. |
| `winner` | the winning team's label, exactly equal to that row's `aff_debaters` or `neg_debaters` string. On a `BYE` row it is the bye team. Empty only on the `DOUBLE_WIN` row. |
| `ballots` | winner's ballots, e.g. `1-0`, `2-1`, `3-0`, as given by the source (single-judge rounds are `1-0`). Empty on byes. |
| `judges` | `; `-separated judge names when known, else empty (elim rows from SpeechWire have none) |
| `status` | see 2.3 |
| `note` | free text. Values seen: empty; `OCR` / `OCR; only one team's grid cell parsed` (SpeechWire Open rows read by OCR); `manual transcription` / `manual transcription from packet page image` (Paul Winters Junior); `same-school elim meeting (walkover, not a debate)`; `FTN decision W&W (both teams credited a win), not a decided debate` |
| `source` | file the row came from, plus event/division in brackets where useful |
| `division` | normalised: `Open`, `Junior` or `Novice` |
| `division_raw` | the tournament's own label (2.4) |
| `aff_school`, `neg_school` | canonical school name(s) of the team; empty on the neg side of a bye. A hybrid (two-school) team would be `School A / School B`, but **no hybrid team exists in this data**. |

### 2.2 `divisions.csv` columns (12)

| column | meaning |
|---|---|
| `tournament`, `division`, `division_raw` | as above |
| `num_prelims` | highest prelim round number (R1..Rn) in that division |
| `num_teams` | distinct teams appearing in any prelim row (byes count as appearing) |
| `num_teams_debated_majority_prelims` | teams with **more than half** of `num_prelims` as real debates. A round counts if the team had an opponent row (CONFIRMED, WALKOVER, DOUBLE_WIN...); BYE rows and forfeits do **not** count. In this data it equals `num_teams` in every division. |
| `num_schools` | distinct schools among those teams (each school of a hybrid would count) |
| `has_elims` | `Y`/`N` (always `Y` here) |
| `champion`, `finalist` | winner and loser of the single `Final` row; blank when there is no single final (Griffin, Bernacchi Novice) |
| `source` | source file(s) |
| `notes` | flags: below-threshold warnings, `FESTIVAL: ...` (Griffin), `PARTIAL: ...` (Bernacchi Novice) |

Note `num_teams` counts teams that appear in prelim rows. A team that registered but never debated would not appear (none such were found: every source standings table matched, see section 6).

**Field-size summary (all 15 rows of `divisions.csv`):**

| tournament | division | division_raw | prelims | teams | teams debating >half | schools | elims | champion | finalist |
|---|---|---|---|---|---|---|---|---|---|
| GGO - 2026 | Open | Open Parli Debate - FRI | 3 | 18 | 18 | 9 | Y | Benjamin Brogger & Carson Paul | Ian Kusmiantoro & Christina Sun |
| GGO - 2026 | Novice | Novice Parli Debate - FRI | 3 | 11 | 11 | 6 | Y | Suren Paterson & Luna Buckman | Brendon Cortes & Ian Flores |
| Rice University Classic - 2026 | Open | NPDA | 5 | 23 | 23 | 8 | Y | Travis Johnson & Lawrence Jin | Elisandra Moulitsas-Batista & Hannah Schroers |
| Steve Hunt - 2026 | Open | Senior Parliamentary Debate | 5 | 26 | 26 | 6 | Y | Rohan Gupta & Molly Wladis | Cedar Tatarek & Anissa Cherif |
| Crossman - 2026 | Open | Open NPDA | 5 | 28 | 28 | 10 | Y | Gio Galli & Jocelyn Avila | Benjamin Brogger & Carson Paul |
| Crossman - 2026 | Novice | Novice NPDA | 5 | 24 | 24 | 9 | Y | Clarke Harris & Kevin Huang | Sarah Hernandez & Sofia Bouhouch |
| Paul Winters - 2026 | Open | Parli Open Division | 5 | 28 | 28 | 10 | Y | Elisandra Moulitsas-Batista & Hannah Schroers | Benjamin Brogger & Carson Paul |
| Paul Winters - 2026 | Junior | Parli Junior Division | 5 | 19 | 19 | 9 | Y | Jonathan Cook & Carson Voss | Luna Buckman & Isobel Starkey |
| Grossmont Griffin - 2026 | Open | Open NPDA | 4 | 18 | 18 | 8 | Y | (blank) | (blank) |
| Grossmont Griffin - 2026 | Junior | Junior NPDA | 4 | 15 | 15 | 7 | Y | (blank) | (blank) |
| Grossmont Griffin - 2026 | Novice | Novice NPDA | 4 | 24 | 24 | 8 | Y | (blank) | (blank) |
| The Bernacchi - 2026 | Open | Open NPDA | 4 | 14 | 14 | 6 | Y | Elisandra Moulitsas-Batista & Hannah Schroers | Benjamin Brogger & Carson Paul |
| The Bernacchi - 2026 | Novice | Novice NPDA | 4 | 10 | 10 | 6 | Y | (blank) | (blank) |
| I70 Lane - 2026 | Open | Open NPDA | 5 | 23 | 23 | 8 | Y | Lawrence Jin & Travis Johnson | Elisandra Moulitsas-Batista & Hannah Schroers |
| I70 Hunsaker - 2026 | Open | Open NPDA | 5 | 16 | 16 | 6 | Y | Lawrence Jin & Travis Johnson | Rohan Gupta & Molly Wladis |

Using the rule "6+ teams from 3+ schools and 4+ prelims" as stated by Paul: only the two GGO divisions fail (3 prelims each). Every other division in the table passes. The threshold is reported in `notes` for GGO but nothing is scored.

### 2.3 `status` values in `matchups.csv`

Counts over all 839 rows: CONFIRMED 778, BYE 55, WALKOVER 5, DOUBLE_WIN 1.

| status | meaning | how to treat it |
|---|---|---|
| `CONFIRMED` | a real debate with a result read from the source | normal win/loss |
| `BYE` | the team had no opponent; `neg_*` empty, `winner` = the team. Appears for **prelim byes and elim byes**. | **Not a debate.** The source standings count a prelim bye as a win (every FTN/Tabroom "wins" figure includes byes). Whether a bye earns points is a scoring decision for Paul. An elim bye means the team advances without debating. |
| `WALKOVER` | a **same-school elim meeting**; `winner` is the team that advanced. 5 rows: GGO Novice Final, Crossman Novice Semis, Crossman Open Final, I70 Lane Open Octos, I70 Hunsaker Open Final. | **Not a real debate** (the note says so). NPDA scoring treats same-school walkovers specially; do not count as an ordinary win. |
| `DOUBLE_WIN` | FTN "W&W": both teams were credited a win; `winner` is empty. 1 row: Griffin Novice R3, El Camino College (Troy Kasuga & Karsten Hirasawa) v San Diego State University (Leo Aliaga & Evan Rothman). | Both teams' prelim records include a win (the sources do). Not a decided debate. |

The wider h2h pipeline can also emit `INFERRED`, `UNKNOWN` and `FORFEIT`; **none of these occur in this file**. Prelim same-school meetings, if they existed, would stay CONFIRMED (none occurred this season).

### 2.4 `division` / `division_raw`

| division | division_raw values seen |
|---|---|
| Open | `Open Parli Debate - FRI` (GGO), `NPDA` (Rice, the only event), `Senior Parliamentary Debate` (Steve Hunt; "Senior" = Open), `Open NPDA` (Crossman, Griffin, Bernacchi, I70 Lane, I70 Hunsaker), `Parli Open Division` (Paul Winters) |
| Junior | `Junior NPDA` (Griffin), `Parli Junior Division` (Paul Winters) |
| Novice | `Novice Parli Debate - FRI` (GGO), `Novice NPDA` (Crossman, Griffin, Bernacchi) |

Row counts: Open 561, Junior 95, Novice 183. (No "JV" label appeared.)

### 2.5 Names and schools

- **Open rows** were matched to the NPTE site's team lists, so names use the site's spelling and schools use the site's canonical school names (`NAME_ALIASES`/`SCHOOL_ALIASES` from `index.html`). Same-person merges Paul confirmed earlier (`PERSON_MERGE` in `build.py`) are applied.
- **Junior and Novice rows were not matched to the site** (those divisions are not on it). Names get only the alias table; schools get `SCHOOL_ALIASES`. Novices are mostly new names. **Spelling variants of the same person may therefore exist across tournaments or divisions** (see the duplicate list in section 5).
- SpeechWire teams not on the site get a school from their school-code prefix (BERK, DVC, ORE...), mapped to the canonical school learned from site-matched teams.

## 3. NPDA rules the data was prepared for

These are the rules **as given to the data-collection task by Paul**. The scoring formula itself (points per round, per win, per placement, weights) was **not** provided and is **not** in the repo. Do not invent it (see section 7).

1. **Divisions are scored separately** (Novice, Junior, Open), and the **overall award counts every division**.
2. **A division counts only if it has 6 or more teams from at least 3 schools, with at least 4 prelims.**
3. **A team counts toward the field size only if it debated in more than half the prelims.**
4. **Byes and same-school walkovers need special treatment**, so they are kept as `BYE` and `WALKOVER` rows and are never converted into ordinary wins. Prelim byes and elim byes both appear as `BYE` rows.

`divisions.csv` supplies `num_prelims`, `num_teams`, `num_teams_debated_majority_prelims` and `num_schools` for rules 2 and 3.

## 4. Coverage: tournament x division -> status

"not offered" means the division did not run or is absent from the complete source: never a gap to fill.

| tournament (dates) | platform | Open | Junior | Novice |
|---|---|---|---|---|
| GGO - 2026 (Sep 25-26) | FTN | scraped | not offered | scraped (11 teams) |
| Rice University Classic - 2026 (Oct 3-4) | Tabroom | scraped (event `NPDA` is the only event; checked on the live Tabroom export) | not offered | not offered |
| Steve Hunt - 2026 (Oct 9-11) | SpeechWire | scraped (`Senior Parliamentary Debate`) | not offered | not offered (full 75-page results packet has no Junior/Novice parli; its other pages are IEs, IPDA, LD) |
| Crossman - 2026 (Oct 17) | FTN | scraped | not offered | scraped (24 teams) |
| Paul Winters - 2026 (Nov 7-8) | SpeechWire | scraped | scraped (19 teams; hand-transcribed) | not offered (packet has Novice IPDA only) |
| Grossmont Griffin - 2026 (Nov 14-15) | FTN | scraped | scraped (15 teams) | scraped (24 teams); all three use the Bronze/Gold format |
| The Bernacchi - 2026 (Nov 21, Day 2) | FTN | scraped | not offered | **partial**: prelims, quarters, semis; final not posted |
| I70 Lane - 2026 (Nov 20-22) | Tabroom | scraped | not offered | not offered (`Novice NPDA` listed with 0 entries, 0 rounds) |
| I70 Hunsaker - 2026 (Nov 21-22) | Tabroom | scraped | not offered | not offered (same) |

## 5. Known caveats and open decisions

Each item gives the rows involved and a suggested handling. "Decision" items are Paul's call.

1. **Griffin has no single champion (decision).** `Grossmont Griffin - 2026`, all three divisions. The tournament ran 4 prelims, then a **Bronze** round (Open 6 rows, Novice 6, Junior 4, including elim `BYE` rows), then Gold debates (labelled `Final` in the data). Open and Novice have 3 `Final` rows, Junior has 2; each is a separate debate and none is marked as the top one. `champion`/`finalist` are blank in `divisions.csv`; the Gold winners are in `notes`:
   - Open: Sam Rothstein & Alex Sur; Roman Galardi & Jaden Nakamura; Katie Daniher & Ethan Lee.
   - Junior: Logan Baker & Sandy Jabbour; Pierson Denny & Mariam Sleiman.
   - Novice: Davin Peng & Marissa Bonsness; Jjonah Swardstrom & Eli Durepo; Ethan Bennett & Ethan Tucker.
   Suggested handling: treat `round == 'Final'` rows at Griffin as Gold-round debates, do not assume a champion, and ask Paul how to score this format (section 7).
2. **Paul Winters Open: 3 forfeited prelims have no row (decision).** `Paul Winters - 2026`, Open: RICE MYRD (Madeleine Yuan & Ridhi Dondeti) R4 and R5, and SMC JPEO (Jasper Pacheco & Emma Owen) R4 are printed on the SpeechWire sheet as forfeits with no opponent, so the OCR parser emits no row. These Open rows are the existing 561 from `tools/h2h/matchups.csv`, which had to stay identical, so the forfeits were deliberately **omitted**. Effect: those two teams' parsed prelim losses are short by exactly those forfeits (these are the 2 W-L mismatches in `tools/h2h/validation.csv`). Forfeits are not debates, so `num_teams_debated_majority_prelims` is unaffected either way. Suggested handling: if Paul wants forfeits counted, add 3 forfeit rows (status `FORFEIT`, not a debate) or just treat the missing prelims as losses; do not add them silently.
3. **Griffin Bronze round-order fix exists only in the new output.** In `npda/2026-2027/matchups.csv` the 6 Griffin Open `Bronze` rows have `round_order` 104 (Bronze is played before the Gold/`Final` round). In `tools/h2h/matchups.csv` those same rows still have 109, i.e. sorted after the Final. All other columns of every Open row are identical to the existing file (verified, 561 rows). Suggested handling: use this folder's `round_order`; do not merge the two files by row position at Griffin. Fixing `build.py` is a separate decision.
4. **Bernacchi Novice final not posted.** `The Bernacchi - 2026`, Novice: elims stop at Semis (semifinal winners: Mateo Galarce & Jake Hammer (Diablo Valley College) over Alex Newton & Joseph Cabang (San Joaquin Delta College); Ian Flores & Suren Paterson (Diablo Valley College) over Abigail Gold & Acacia Lujan (Solano Community College)). `champion`/`finalist` blank, `notes` says PARTIAL. The FTN results page had no Novice final when printed on 2026-12-01. Suggested handling: leave Novice unfinished; re-print the FTN Novice NPDA results page for `https://forensicstournament.net/BernacchiDay2/26` once posted and re-run the generator, or get the result from the host.
5. **Likely duplicate names (no aliases added).** From `coverage.md`; new Junior/Novice names vs everything already in the data:

   | new name | where | similar name | where |
   |---|---|---|---|
   | Acacia Lujan | Bernacchi 2026 (Novice) | Acacia Lujon | existing data (4 rows) |
   | Alejandro Silva Lopez | Crossman 2026 (Novice) | Alicia Lopez | Crossman 2026 (Novice) |
   | JJ Somsuk | Paul Winters 2026 (Junior) | Jj Somsuk | existing data (12 rows) |
   | Jorge Gonzalez | Crossman + Griffin 2026 (Novice) | Jose Gonzalez | existing data (16 rows) |
   | Max Smith | Crossman + Griffin 2026 (Novice) | Madeline Smith | existing data (1 row) |
   | Max Smith | Crossman + Griffin 2026 (Novice) | Mason Smith | existing data (144 rows) |
   | Tvisha Bhardwaj | Griffin 2026 (Novice) | Vihaan Bhardwaj | existing data (11 rows) |

   Most are probably different people (Alejandro vs Alicia, Max vs Mason, Tvisha vs Vihaan); `JJ Somsuk` vs `Jj Somsuk` and `Acacia Lujan` vs `Lujon` look like the same person. Suggested handling: keep every name as written, key on the sorted name set, and ask Paul to confirm the two likely matches before merging anything.
6. **Paul Winters Junior is hand-transcribed.** `Paul Winters - 2026`, Junior (57 rows, note `manual transcription` or `manual transcription from packet page image`). The OCR reader mis-read team codes and sides on this page and dropped one team, so the prelim grid was read by eye from the page images of `source_pdfs/speechwire/Paul Winters - 2026 (full packet).pdf` into `tools/h2h/inputs/pw2026_parli_junior_transcription.csv`. Checked: all 45 prelim debates appear in both teams' cells with opposite results, opposite sides and the same judge; each team's W-L equals the sheet's Totals column; exactly one bye per round. The elim results page was read directly. Quarterfinal sides are given only for SMC RRVG v ORE ODJL, so `sides_known = N` on the other three quarterfinals (and on the byes). Confidence is high, but it is not machine-parsed.
7. **GGO Novice has a 3-person team.** FTN prints `Saul Ayar & 3_Person_Team RylanAlcantara & AhmadSapy` (Chabot College). Stored as three debaters: `Saul Ayar & Rylan Alcantara & Ahmad Sapy` (spaces added to the run-together names). It is the only 3-name team. Separately, 3 one-person teams exist: Akira Butler (I70 Hunsaker Open, 6 rows), McKayla Bosmond (I70 Lane Open, 5 rows), Esme Perez (Paul Winters Junior, 5 rows; the OCR reader had dropped this team). Suggested handling: score it as one team; ask Paul if a 3-person team is eligible.
8. **Griffin Novice R3 is a DOUBLE_WIN** (see 2.3). Suggested handling: treat as a win for both teams in prelim records, not a decided debate.
9. **No hybrid (two-school) teams were found.** No "(Hybrid)" tags in the 2026-27 FTN sheets, no cross-school Tabroom entries, no `/` in SpeechWire school text. This is "none detected", not a guarantee: SpeechWire/FTN text only marks a hybrid if the sheet does. `aff_school`/`neg_school` would use ` / ` if one appeared.
10. **Divisions that did not run:** Rice (only `NPDA`), Steve Hunt (only Senior = Open), I70 Lane and I70 Hunsaker (Novice NPDA registered with 0 entries and 0 rounds), plus the "not offered" cells in section 4. These are valid results, not missing data.
11. **OCR confidence.** Steve Hunt Open and Paul Winters Open (148 rows, note `OCR`) come from OCR of SpeechWire PDFs and are unchanged from the earlier repo build. One Steve Hunt team block (Parliamentary SY) was split across a page break and matched to **Daniel Siu & Jonathan Daoyan Yu** by school and code initials; treat that team's identity as lower confidence. All FTN rows are real PDF text; Tabroom rows are from the API export.
12. **Same-school elim walkovers** (5 rows, section 2.3). Prelim same-school meetings: none this season.

## 6. Verification already done, and how to re-run

Done (details in `coverage.md`):

- **Open unchanged:** the 561 Open rows equal the 561 2026-27 rows of `tools/h2h/matchups.csv` on all 17 original columns (same winners, statuses, notes, sources), except the Griffin Bronze `round_order` (item 3).
- **Prelim W-L vs the source's own standings:** every FTN division vs its tab report "N Wins" header, every Tabroom division vs the "Prelim Seeds" `WinPm` result, and Paul Winters Junior vs the grid Totals column. Byes count as wins and a W&W counts as a win for both. All matched. Steve Hunt Open matches the site record for 26/26 teams; Paul Winters Open for 26/28 (item 2).
- **Elim trees:** in each division every round's entrants equal the previous round's winners plus bye teams. Exactly one champion in every division with a single Final (Griffin and Bernacchi Novice excepted, items 1 and 4).
- **Junior/Novice sources re-checked on the live sites on 2026-12-01:** FTN results indexes for GGO, Crossman, Griffin and Bernacchi; Tabroom exports for Rice, I70 Lane, I70 Hunsaker (saved as `source_pdfs/tabroom/... (... check 2026-12-01).json`).

To re-run:

```
cd tools/h2h
python3 npda_divisions.py        # takes minutes (OCR plus the full Open build); rewrites matchups.csv, divisions.csv, coverage.md in npda/2026-2027/
```

Needs `python3` with `pdfplumber`, `node` (reads the `SCHOOL_ALIASES`/`NAME_ALIASES` objects from `index.html`), and `tesseract-ocr` plus poppler's `pdftoppm` for the SpeechWire OCR (`apt-get install tesseract-ocr poppler-utils`). The OCR text is cached under `tools/h2h/cache/` keyed by file path; when run from a different checkout path it re-OCRs (slow) and writes untracked cache files; delete them rather than committing them. `build.py` also reads extra sources from `NPTE_NEW_SOURCES` (default `/workspace/npte-rankings/new-sources`, used for e.g. `Steve Hunt - 2026 elim results.pdf`, `Rice University Classic - 2022.json`, `Paul Winters - 2024 PDFs/`). Set that variable to a folder with those files if the default path does not exist. `NPDA_DEBS_CACHE` (a pickle file path) optionally caches the Open build between runs. The script prints the check results to stdout. To add a tournament or division, add it to `SPEC` in `npda_divisions.py` and, for a new tournament, to `tools/h2h/inputs/tournament_calendar.csv`. Do not change `index.html`, `tournamentLogs` or `data/h2h.json`.

## 7. Confirm these with Paul. Do not guess.

The data contains no scoring rules. Before writing the calculator, ask Paul:

1. **Points per round and per win.** What does a prelim win, an elim round won, and each placement (champion, finalist, semi, quarter, octo) earn, per division? Is there a weighting like the NPTE site's, or something else entirely?
2. **How byes count.** Does a prelim bye earn a win/points? Does an elim bye earn the same as an elim win (the team advances)? Do byes count toward the "debated more than half the prelims" rule? (The data says a bye is not a debate.)
3. **How same-school walkovers count** (5 rows) and how the `DOUBLE_WIN` at Griffin Novice R3 counts.
4. **Champion points for Griffin** (no single champion; Bronze round then 2-3 parallel Gold debates) and for **Bernacchi Novice** (final not posted): who gets champion/finalist credit and for what?
5. **Tournament weighting.** Do all 9 tournaments count equally? Is there a per-school cap on counted teams or tournaments? How do the school points of a tournament combine across Novice, Junior and Open into the overall award (sum, weighting, or best-N)?
6. **Division eligibility edge cases.** The threshold is 6+ teams from 3+ schools and 4+ prelims: confirm that "prelims" excludes elim rounds, that GGO (3 prelims) therefore does not count in either division, and whether "more than half" means strictly more than half of the division's prelims (e.g. at least 3 of 5, at least 3 of 4).
7. **Teams and schools.** Is a 3-person team (GGO Novice) or a one-person team eligible? How are the two likely duplicate names (`JJ Somsuk`, `Acacia Lujan`) resolved? Are school names as written the right sweepstakes entities (for example `UC Berkeley` for "Parliamentary Debate at Berkeley")?
8. **Paul Winters forfeits.** Should the 3 missing forfeited Open prelims be added, and do forfeits count as losses or as non-debates for the rules above?
9. **Season scope.** Is this season-to-date, and will later tournaments be added by extending `SPEC` and the calendar?
