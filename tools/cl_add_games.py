#!/usr/bin/env python3
"""Add finished games' box scores to CourtLens's cl-data.js (cloud daily refresh).

Usage:
  python3 cl_add_games.py --base cl-data.js --games games.json --out cl-data.js [--schedule schedule.json]

games.json: a list of finished games, each
  {"date": "2026-12-14",            # the game's US Eastern date
   "away": "TOR", "home": "CHA",    # NBA tricodes
   "away_pts": 99, "home_pts": 110, # final score
   "players": [{"name": "Scottie Barnes", "team": "TOR", "min": 36, "pts": 29,
                "fgm": 10, "fga": 20, "tpm": 0, "tpa": 2, "ftm": 9, "fta": 12,
                "oreb": 1, "dreb": 5, "reb": 6, "ast": 6, "stl": 1, "blk": 1,
                "tov": 1, "pf": 2, "pm": -4}, ...]}   # only players who played
schedule.json (optional): upcoming games for the S| line, a list of
  {"id": "0022600366", "utc": "2026-12-16T00:00:00Z", "away": "SAS", "home": "CLE",
   "arena": "Rocket Arena - Cleveland", "tv": ""}

What it changes in cl-data.js, and nothing else:
  - P| lines: each player's game log, season totals and games played, current team,
    and the vs-opponent history for the upcoming schedule (newest 3 games vs each opponent);
  - T| line: two team-game entries per game (date MMDD, team, opp, home, W/L, pts, opp pts, possessions);
  - S| line: only when --schedule is given (games already listed keep their TV and arena text);
  - rtg: moved by the change in box-score ratings, so it stays on StatMuse's scale;
  - asof: only the "Stats through ..." part.
inj, the L| lineups line, Q| positions and the "Injuries as of" text are left exactly as they were.
Every game is checked (points = 2*FGM + 3PM + FTM per player, REB = OREB + DREB, player points add
up to the final score); a game that fails is skipped and reported, and nothing is written if no
game passes or a structure check fails. Games already in the file are skipped, so it is safe to
run twice. Standard library only.
"""
import argparse, json, re, sys, unicodedata, datetime as dt

K = ['min', 'pts', 'reb', 'oreb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'pf', 'pm']


def norm(s):
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', s)
    return re.sub(r'[^a-z]', '', s)


def num(x):
    x = round(float(x), 1)
    return int(x) if x == int(x) else x


def load(path):
    s = open(path, encoding='utf-8').read()
    return json.loads(s[s.index('{'):s.rindex('}') + 1])


def ent_date(e):  # log entry -> 'yymmdd'
    return e.split(',', 1)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--games', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--schedule')
    ap.add_argument('--report')
    a = ap.parse_args()

    base = load(a.base)
    raw = base['raw'].split('\n')
    other = [l for l in raw if not l[:2] in ('S|', 'T|', 'P|')]
    s_line = next(l for l in raw if l.startswith('S|'))
    t_line = next(l for l in raw if l.startswith('T|'))
    P = [l.split('|') for l in raw if l.startswith('P|')]
    n_lines_before = len(raw)

    # existing team games: (mmdd, team) -> fields
    T = {}
    for x in t_line[2:].split(';'):
        if x:
            f = x.split(',')
            T[(f[0], f[1])] = f
    T_before = dict(T)
    players = {p[1]: p for p in P}
    by_norm = {}
    for p in P:
        by_norm.setdefault(norm(p[1]), []).append(p[1])

    games = json.load(open(a.games, encoding='utf-8'))
    report = {'added': [], 'skipped': [], 'failed': []}
    new_rows = []  # (name, team, log-entry)
    for g in games:
        d = g['date']
        mmdd, yymmdd = d[5:7] + d[8:10], d[2:4] + d[5:7] + d[8:10]
        tag = f"{d} {g['away']}@{g['home']}"
        if (mmdd, g['away']) in T or (mmdd, g['home']) in T:
            report['skipped'].append(tag + ' (already in)'); continue
        errs = []
        tot = {g['away']: dict.fromkeys(K, 0), g['home']: dict.fromkeys(K, 0)}
        for pl in g['players']:
            v = {k: int(pl.get(k, 0) or 0) for k in K + ['dreb']}
            if pl['team'] not in tot:
                errs.append(f"{pl['name']}: team {pl['team']}"); continue
            if v['pts'] != 2 * v['fgm'] + v['tpm'] + v['ftm']:
                errs.append(f"{pl['name']}: points don't match shots")
            if pl.get('dreb') is not None and v['reb'] != v['oreb'] + v['dreb']:
                errs.append(f"{pl['name']}: rebounds don't add up")
            if v['fgm'] > v['fga'] or v['tpm'] > v['tpa'] or v['ftm'] > v['fta'] or v['tpa'] > v['fga']:
                errs.append(f"{pl['name']}: makes > attempts")
            for k in K:
                tot[pl['team']][k] += v[k]
        for side, pts in ((g['away'], g['away_pts']), (g['home'], g['home_pts'])):
            if tot[side]['pts'] != int(pts):
                errs.append(f"{side} players' points {tot[side]['pts']} != final {pts}")
        if int(g['away_pts']) == int(g['home_pts']):
            errs.append('tied score, not final')
        if errs:
            report['failed'].append({'game': tag, 'problems': errs}); continue
        for side, opp, home, pts, opts in ((g['away'], g['home'], '0', g['away_pts'], g['home_pts']),
                                           (g['home'], g['away'], '1', g['home_pts'], g['away_pts'])):
            A, B = tot[side], tot[opp]
            pa = A['fga'] - A['oreb'] + A['tov'] + 0.44 * A['fta']
            pb = B['fga'] - B['oreb'] + B['tov'] + 0.44 * B['fta']
            wl = 'W' if int(pts) > int(opts) else 'L'
            T[(mmdd, side)] = [mmdd, side, opp, home, wl, str(int(pts)), str(int(opts)), str(num((pa + pb) / 2))]
        for pl in g['players']:
            team = pl['team']
            opp = g['home'] if team == g['away'] else g['away']
            home = '1' if team == g['home'] else '0'
            wl = T[(mmdd, team)][4]
            # use the spelling CourtLens already has for this player, if any
            cands = by_norm.get(norm(pl['name']), [])
            name = next((c for c in cands if players[c][2] == team), cands[0] if cands else pl['name'])
            e = ','.join([yymmdd, team, opp, home + wl] + [str(int(pl.get(k, 0) or 0)) for k in K])
            new_rows.append((name, team, e))
        report['added'].append(tag)

    if not report['added'] and not a.schedule:
        print(json.dumps(report, indent=1)); print('nothing to add'); return 1

    # ---- apply player rows
    for name, team, e in new_rows:
        p = players.get(name)
        if p is None:
            p = ['P', name, team, '0', ','.join(['0'] * 16), '', '', '']
            players[name] = p
            report.setdefault('new_players', []).append(name)
        log = [x for x in p[5].split(';') if x]
        if any(ent_date(x) == ent_date(e) for x in log):
            continue
        log.append(e)
        log.sort(key=ent_date, reverse=True)
        p[5] = ';'.join(log)
        p[3] = str(len(log))
        tt = [int(x) for x in p[4].split(',')]
        ev = [int(x) for x in e.split(',')[4:]]
        p[4] = ','.join(str(x + y) for x, y in zip(tt, ev))
        p[2] = log[0].split(',')[1]

    # ---- schedule
    if a.schedule:
        old = {x.split(',')[0]: x.split(',') for x in s_line[2:].split(';') if x}
        sch = json.load(open(a.schedule, encoding='utf-8'))
        clean = lambda s: re.sub(r'[,;|\n]', ' ', str(s or '')).strip()
        rows = []
        for s in sorted(sch, key=lambda s: (s['utc'], s['id'])):
            o = old.get(s['id'])
            rows.append([s['id'], s['utc'], s['away'], s['home'], o[4] if o else clean(s.get('arena')), o[5] if o and len(o) > 5 else clean(s.get('tv'))])
        if rows:
            s_line = 'S|' + ';'.join(','.join(r) for r in rows)
    opps = {}
    for x in s_line[2:].split(';'):
        f = x.split(',')
        if len(f) >= 4:
            opps.setdefault(f[2], set()).add(f[3]); opps.setdefault(f[3], set()).add(f[2])

    # ---- vs-opponent history, from the old vs lists plus this season's logs
    for p in players.values():
        pool = {}
        for chunk in (p[6] or '').split('~'):
            if ':' in chunk:
                for e in chunk[chunk.index(':') + 1:].split(';'):
                    if e: pool[(ent_date(e), e.split(',')[2])] = e
        for e in (p[5] or '').split(';'):
            if e: pool[(ent_date(e), e.split(',')[2])] = e
        parts = []
        for o in sorted(opps.get(p[2], ())):
            es = sorted((e for (dd, oo), e in pool.items() if oo == o), key=ent_date, reverse=True)[:3]
            parts.append(f"{o}:" + ';'.join(es))
        p[6] = '~'.join(parts)

    # ---- team games line, ratings
    def rat(tg):
        acc = {}
        for f in tg.values():
            r = acc.setdefault(f[1], [0, 0, 0.0]); r[0] += int(f[5]); r[1] += int(f[6]); r[2] += float(f[7])
        return {t: (100 * r[0] / r[2], 100 * r[1] / r[2]) for t, r in acc.items() if r[2]}
    # the season runs Oct to Jun, so sort MMDD by season order
    sk = lambda mmdd: (0 if int(mmdd[:2]) >= 9 else 1, mmdd)
    tv = sorted(T.values(), key=lambda f: f[1])
    tv.sort(key=lambda f: sk(f[0]), reverse=True)  # stable: newest date first, teams A-Z within a date
    t_new = 'T|' + ';'.join(','.join(f) for f in tv)
    r0, r1 = rat(T_before), rat(T)
    rtg = {}
    for t, v in (base.get('rtg') or {}).items():
        if t in r0 and t in r1:
            rtg[t] = [num(v[0] + r1[t][0] - r0[t][0]), num(v[1] + r1[t][1] - r0[t][1])]
        else:
            rtg[t] = v

    # ---- players order: newest game first, then name, both descending (as the PC builder did)
    plist = sorted(players.values(), key=lambda p: (p[5].split(';')[0][:6] if p[5] else '', p[1]), reverse=True)
    plist = [p for p in plist if p[5]]
    newraw = [s_line, t_new] + other + ['|'.join(p) for p in plist]
    # keep the original line order for S, T, Q, L
    order = {k: i for i, k in enumerate(l[:2] for l in raw if l[:2] != 'P|')}
    head = sorted([l for l in newraw if l[:2] != 'P|'], key=lambda l: order.get(l[:2], 99))
    newraw = head + ['|'.join(p) for p in plist]

    latest = max(p[5].split(';')[0][:6] for p in plist)
    d = dt.date(2000 + int(latest[:2]), int(latest[2:4]), int(latest[4:6]))
    stats_txt = f"Stats through {d.strftime('%b')} {d.day}, {d.year}"
    asof = base.get('asof', '')
    asof = re.sub(r'^Stats through [^·]*?(?=\s*·|$)', stats_txt, asof) if asof.startswith('Stats through') else stats_txt + (' · ' + asof if asof else '')

    out = dict(base)
    out['raw'] = '\n'.join(newraw)
    out['rtg'] = rtg
    out['asof'] = asof

    # ---- structure checks
    problems = []
    if len(plist) < 400: problems.append(f'only {len(plist)} players')
    if len(newraw) - len(plist) != n_lines_before - len(P): problems.append('non-player lines changed in number')
    if len(T) < len(T_before): problems.append('fewer team games')
    if out['inj'] != base['inj']: problems.append('inj changed')
    if [l for l in newraw if l.startswith('L|')] != [l for l in raw if l.startswith('L|')]: problems.append('L| changed')
    if problems:
        print(json.dumps(report, indent=1)); print('STRUCTURE CHECK FAILED:', '; '.join(problems)); return 3
    text = 'window.__CL=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';'
    load_back = json.loads(text[text.index('{'):text.rindex('}') + 1])
    assert load_back['raw'] == out['raw']
    open(a.out, 'w', encoding='utf-8').write(text)
    report['stats_through'] = str(d)
    report['players'] = len(plist)
    report['team_games'] = len(T)
    print(json.dumps(report, indent=1))
    if a.report:
        json.dump(report, open(a.report, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
