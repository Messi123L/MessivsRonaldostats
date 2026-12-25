#!/usr/bin/env python3
"""Refresh the app's data. Usage: python3 update.py
Downloads the public JSON behind messivsronaldo.app, checks that it is consistent,
then writes index.html (from template.html), matches.csv, goals.csv, assists.csv,
tables.json (every statistics sheet) and extra.json (heatmaps, shootouts, quizzes, article links).
Prints CHANGED or SAME. On any failed check it exits with an error and writes nothing."""
import csv, html, io, json, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / 'site' if (HERE / 'site').is_dir() else HERE
BASE = 'https://www.messivsronaldo.app/page-data/'
WHO = ('Messi', 'Ronaldo')

def curl(url):
    return subprocess.run(['curl', '-sSf', '--compressed', '--retry', '5', '--retry-all-errors', '-m', '120', url],
                          capture_output=True, check=True, text=True).stdout

cache = {}
def get(page):
    if page not in cache:
        cache[page] = json.loads(curl(f'{BASE}{page}/page-data.json'))['result']
    return cache[page]

def all_paths():
    """Every page of the site, from the query that its own 404 page uses."""
    for h in get('404').get('staticQueryHashes') or json.loads(curl(f'{BASE}404/page-data.json')).get('staticQueryHashes', []):
        d = json.loads(curl(f'{BASE}sq/d/{h}.json'))['data']
        if 'allSitePage' in d:
            return [e['node']['path'].strip('/') for e in d['allSitePage']['edges']]
    sys.exit('CHECK FAILED: the list of pages was not found. Nothing was written.')

def nodes(data, name):
    return [e['node'] for e in data[name]['edges']]

def val(v):
    return '' if v is None or v == '-' else v

def iso(o):
    d, m = o['date'].split('-')
    return f"{o['year']}-{m}-{d}"

def spot(g):
    """Where the shot crossed the line, where he received the ball, and how far he carried it."""
    m, c = g.get('mouth') or {}, g.get('receipt') or {}
    return [val(m.get('y')), val(m.get('z')), val(c.get('x')), val(c.get('y')), val(g.get('carry'))]

def total(rows, key):
    return sum(float(r[key]) for r in rows if val(r[key]) != '')

STATS = ('goals assists apps minsPlayed pens pensMissed hatTricks freeKicks insideBox outsideBox left right head other '
         'shots shotsOnTarget keyPasses successfulDribbles throughballs aerialDuels bigChancesCreated motm avgRating').split()

def stat_rows(data, suffix, tag=lambda s: s):
    pair = [{r['competition']: r for r in nodes(data, f'allSheet{w}{suffix}')} for w in WHO]
    num = lambda r: [None if val(r.get(k)) == '' else round(float(r[k]), 2) for k in STATS]
    return [[tag(c), num(pair[0][c]), num(pair[1][c])] for c in pair[0] if c in pair[1]]

# One entry per statistics sheet of the site: sheet name, then (pattern for the row name, table title).
SHEETS = [
    ('AllTimeStats', [
        ('^All Goals Including Youth$', 'Including youth teams'),
        ('^H2H|vs Each Other|^Finals$', 'Games against each other'),
        ('^By Age', 'Up to each age'),
        ('^(Age|At Age)', 'At each age'),
        ('(Home|Away|Neutral) Games', 'Home, away and neutral'),
        ('^In Spain|El Clasico', 'Together in Spain'),
        ('Barcelona|Inter Miami|Paris|PSG|Sporting|Manchester United|Man U|Real Madrid|Juventus|Al Nassr', 'By club'),
        ('Since|^League Rank', 'Since a given season'),
        ('^(vs|Against)', 'Against the top sides of the league'),
        ('', 'Career by competition')]),
    ('ClubStats', [('', 'Club football, season by season')]),
    ('CalYearStats', [('', 'Each calendar year')]),
    ('IntStats', [('', 'National team, year by year')]),
    ('TopXStats', [('', 'Against the top and bottom of the league, by season')]),
    ('LeagueRanks', [('', 'By UEFA rank of the league')]),
    ('UefaTopXStats', [('', 'Against UEFA ranked clubs')]),
    ('IntTopXStats', [('', 'Against FIFA ranked countries')]),
    ('TeamsFromX', [('', 'Against big clubs and their countries')]),
    ('AdditionalSeasonStats', [('', 'Defending and kinds of key pass')]),
]

def build_tables(pages):
    tables = {}
    for sheet, titles in SHEETS:
        for pg in pages:
            data = cache[pg].get('data') or {}
            for i, w in enumerate(WHO):
                if f'allSheet{w}{sheet}' not in data:
                    continue
                for n in nodes(data, f'allSheet{w}{sheet}'):
                    name = n['competition']
                    title = next(t for pat, t in titles if re.search(pat, name))
                    if sheet == 'IntTopXStats' and pg.endswith('competitive') and 'ompetitive' not in name:
                        name += ', competitive games'
                    row = tables.setdefault(title, {}).setdefault((name, n.get('year') or ''), [{}, {}])[i]
                    for k, v in n.items():
                        if k not in ('id', 'competition', 'year') and val(v) != '':
                            row[k] = f'{float(v):g}' if re.fullmatch(r'-?\d+(\.\d+)?', str(v)) else str(v)
    out = []
    for title, rows in tables.items():
        cols = [k for k in ORDER if any(k in x for pair in rows.values() for x in pair)]
        extra = sorted({k for pair in rows.values() for x in pair for k in x} - set(cols))
        cols += extra
        out.append({'title': title, 'cols': cols, 'rows': [[a, y] + [[x.get(c, '') for c in cols] if x else 0 for x in pair]
                                                           for (a, y), pair in rows.items() if any(float(x.get('apps') or x.get('goals') or 0) for x in pair)]})
    return out

ORDER = ('apps goals assists minsPlayed goalsPerGame minsPerGoal minsPerGoalContribution hatTricks pens pensMissed penWon freeKicks freeKickAttempts fkc '
         'insideBox outsideBox left right head other shots shotsOnTarget shotsPerGoal xg xgc keyPasses bigChancesCreated xa xac throughballs successfulDribbles '
         'aerialDuels motm avgRating deflectedAssist reboundGkAssist reboundPostAssist penWonAssist ownGoalAssist tackles interceptions clearances shotsBlocked '
         'passesBlocked crossesBlocked pressures openPlayKps setPieceKps cornerKps freeKickKps throwinKps crossKps throughballKps longKps shortKps otherKps').split()

def donated():
    """Penalties left to a team mate. The site keeps these only in the page's text."""
    t = curl('https://www.messivsronaldo.app/detailed-stats/penalties-donated/')
    t = re.sub(r'<(script|style|svg|nav|header)[\s\S]*?</\1>', '', t)
    lines = [x.strip() for x in html.unescape(re.sub(r'<[^>]+>', '\n', t)).split('\n') if x.strip() not in ('', '~')]
    rows = []
    for name in ('Team-mate penalties while on the pitch', 'Donated, as first-choice taker', 'Potential hat-tricks given up', 'Donated while already on 2 goals'):
        i = lines.index(name)
        rows.append([name, int(lines[i + 1]), int(lines[i + 2])])
    games, i = [], 0
    while i < len(lines):
        if re.fullmatch(r'\d\d/\d\d/\d{4}', lines[i]):
            j = i + 1
            while j < len(lines) and lines[j] != 'finished on':
                j += 1
            part = [x for x in lines[i + 1:j] if x != '\u00b7']
            if len(part) == 6 and part[5] in WHO:
                d = lines[i].split('/')
                games.append([WHO.index(part[5]), f'{d[2]}-{d[1]}-{d[0]}'] + part[:5] + [lines[j + 1]])
            i = j
        i += 1
    if [sum(g[0] == k for g in games) for k in (0, 1)] != rows[2][1:]:
        raise ValueError('the list does not match its total')
    return {'rows': rows, 'games': games}

def build_extra(pages):
    heat = [[{'season': x['season'], 'teams': x['teams'], 'parts': [[' and '.join(x[k]['competitions']), x[k]['matches'], x[k]['covered'], x[k]['weight'], x[k]['grid']]
                                                                    for k in ('league', 'ucl') if (x.get(k) or {}).get('grid')]}
             for x in get('detailed-stats/heatmaps')['pageContext']['heatmaps'][w]] for w in WHO]
    so = get('detailed-stats/penalty-shootouts')['pageContext']
    shoot = [[i, iso(x)] + [val(x[k]) for k in ('competition', 'round', 'homeAway', 'team', 'opponent', 'scoreTeam', 'scoreOpponent', 'penScore')]
             + [int(bool(x['won'])), x['kick'] or '', x['taker'] or ''] for i, w in enumerate(WHO) for x in so[w.lower()]]
    quiz = []
    for pg in pages:
        if pg.startswith('quizzes/'):
            q = get(pg)['pageContext']['quiz']
            quiz.append({'title': q['title'], 'time': q['timeLimit'], 'names': [a['name'] for a in q['answers']], 'forms': q['forms']})
    art = get('articles')['data']
    links = [[e['node']['frontmatter'][k] for k in ('title', 'date', 'slug')] for g in ('pinnedPosts', 'regularPosts') for e in art[g]['edges']]
    # The site also carries betting promotions. Keep only articles about the two players.
    links = [x for x in links if re.search('messi|ronaldo', ' '.join(x), re.I) and not re.search(r'bet|casino|odds|gambl|punt|slot|wager|predict', ' '.join(x), re.I)]
    try:
        given = donated()
    except Exception as e:
        print('WARNING: penalties left to team mates were not read:', e, file=sys.stderr)
        given = None
    return {'heat': heat, 'shootouts': shoot, 'donated': given, 'quizzes': quiz, 'articles': links}

all_pages = []

def main():
    all_pages.extend(all_paths())
    wanted = [p for p in all_pages if re.match(r'(club-stats|calendar-year-stats|international-stats|detailed-stats|all-time-stats|quizzes)(/|$)', p)
              and not re.search(r'-scored-against-most|-assist(ed)?-\w+-most|-scored-in-most|by-manager|by-shirt-number|bingo', p)]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(get, wanted))
    index = get('index')['data']
    core = {'keys': STATS, 'built': get('1000-goals-countdown')['data']['siteBuildMetadata']['buildTime']}
    core['career'] = stat_rows(index, 'AllTimeStats')
    core['versus'] = (stat_rows(get('all-time-stats/vs-top-sides')['data'], 'AllTimeStats', lambda s: f'League: {s}')
                      + stat_rows(get('international-stats/fifa-rankings')['data'], 'IntTopXStats', lambda s: f'International: {s} in FIFA ranking')
                      + stat_rows(get('detailed-stats/record-in-finals')['data'], 'AllTimeStats'))
    core['h2h'] = stat_rows(get('all-time-stats/games-vs-each-other')['data'], 'AllTimeStats')
    ages = stat_rows(get('all-time-stats/stats-by-age')['data'], 'AllTimeStats')
    core['age'] = sorted([int(a[0].split()[1]), a[1][:3], a[2][:3]] for a in ages)
    core['honours'] = [[h['honour'], h['mcount'] or '', h['myears'] or '', h['rcount'] or '', h['ryears'] or '', h['awardType'] or '', h['type'] or '']
                       for h in nodes(get('honours-and-achievements')['data'], 'allSheetHonours')]
    rec = get('records')['data']
    core['records'] = [[[r['type'] or '', r['recordText'], r['stat'] or ''] for r in nodes(rec, f'allSheet{w}Records')
                        if r['hide'] in (None, 'n') and r['recordText']] for w in WHO]

    cards = get('detailed-stats/red-and-yellow-cards')['data']
    MF = ('homeAway season competition round team opponent scoreTeam scoreOpponent penScore goals assists allAssists minsPlayed started rating '
          'shots shotsOnTarget keyPasses bigChancesCreated successfulDribbles throughballs aerialDuels xg xa pens pensMissed penWon hatTricks '
          'freeKicks insideBox outsideBox left right head other motm manager shirt stadium city country freeKickAttempts deflectedAssist reboundGkAssist '
          'reboundPostAssist ownGoalAssist penWonAssist notes h2H opponentLeaguePosition ftScore longestGoal').split()
    GF = 'goalTime scoreBefore type where assistedBy opponentGoalkeeper homeAway season competition round team opponent manager shirt stadium city country x y videoLink distance gameState matchWinner aggregateBefore matchNotes started minsPlayed opponentLeaguePosition videoLink2'.split()
    AF = 'assistTime scoreBefore assistType playerAssisted homeAway season competition round team opponent manager shirt videoLink gameState matchWinner aggregateBefore stadium city country videoLink2'.split()
    points = get('detailed-stats/points-contribution')['data']
    matches, goals, assists = [], [], []
    for i, w in enumerate(WHO):
        low, off = w.lower(), core['career'][0][i + 1]
        ms = get(f'match-histories/{low}-match-history')['pageContext']['matches']
        gs = get(f'{low}-all-goals')['pageContext']['goals']
        xs = get(f'{low}-all-assists')['pageContext']['assists']
        cs = nodes(cards, f'allSheet{w}MatchHistory')
        opta = [a for a in xs if a['assistType'] == 'opta']
        for name, a, b in (('games', len(ms), off[2]), ('goals', total(ms, 'goals'), off[0]), ('assists', total(ms, 'assists'), off[1]),
                           ('minutes', total(ms, 'minsPlayed'), off[3]), ('goal list', len(gs), off[0]), ('assist list', len(opta), off[1]),
                           ('card list', len(cs), len(ms))):
            if a != b:
                sys.exit(f'CHECK FAILED: {w} {name}: {a} is not {b}. Nothing was written.')
        card = {}
        for c in cs:
            card[(iso(c), c['opponent'])] = c['cards'] or ''
        pts = {(iso(x), x['competition']): [val(x['gPointsWon']), val(x['gaPointsWon'])] for x in nodes(points, f'allSheet{w}MatchHistory')}
        matches += [[i, iso(m)] + [val(m.get(k)) for k in MF] + [card.get((iso(m), m['opponent']), '')] + pts.get((iso(m), m['competition']), ['', '']) for m in sorted(ms, key=iso, reverse=True)]
        goals += [[i, n, iso(g)] + [val(g.get(k)) for k in GF] + spot(g) for n, g in sorted(((int(g['number']), g) for g in gs), key=lambda t: -t[0])]
        assists += [[i, iso(a)] + [val(a.get(k)) for k in AF] + [' '.join(a['assistTags'] or [])] for a in sorted(xs, key=iso, reverse=True)]

    tables = build_tables(wanted)
    years = next(t for t in tables if t['title'] == 'Each calendar year')
    for i, w in enumerate(WHO):
        for col, off in (('goals', 0), ('assists', 1), ('apps', 2)):
            c = years['cols'].index(col)
            got = sum(float(r[2 + i][c] or 0) for r in years['rows'] if r[0] == 'Club and Country' and r[2 + i])
            if got != core['career'][0][i + 1][off]:
                sys.exit(f'CHECK FAILED: {w} {col} by calendar year: {got} is not {core["career"][0][i + 1][off]}. Nothing was written.')
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))

    def table(head, rows):
        s = io.StringIO()
        out = csv.writer(s, lineterminator='\n')
        out.writerow(head)
        out.writerows(rows)
        return s.getvalue()

    old = OUT / 'matches.csv'
    if old.exists() and len(matches) < old.read_text().count('\n') - 1:
        sys.exit('CHECK FAILED: fewer matches than last time. Nothing was written.')
    files = {
        'matches.csv': table(['p', 'date'] + MF + ['cards', 'gPoints', 'gaPoints'], matches),
        'goals.csv': table(['p', 'n', 'date'] + GF + ['mouthY', 'mouthZ', 'fromX', 'fromY', 'carry'], goals),
        'assists.csv': table(['p', 'date'] + AF + ['tags'], assists),
        'tables.json': dump(tables),
        'extra.json': dump(build_extra(all_pages)),
        'index.html': (HERE / 'template.html').read_text().replace(
            '/*CORE*/null', json.dumps(core, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')),
    }
    stable = lambda s: s.replace(core['built'], '')
    changed = False
    for name, text in files.items():
        p = OUT / name
        before = p.read_text() if p.exists() else ''
        if name == 'index.html' and '"built":"' in before:
            before = before.replace(before.split('"built":"')[1].split('"')[0], '')
        if stable(before) != stable(text):
            changed = True
        p.write_text(text)
    a, b = core['career'][0][1:]
    print('CHANGED' if changed else 'SAME', f"| Messi {a[0]:g} goals, {a[1]:g} assists, {a[2]:g} games | Ronaldo {b[0]:g} goals, {b[1]:g} assists, {b[2]:g} games | site built {core['built']}")

main()
