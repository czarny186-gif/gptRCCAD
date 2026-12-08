"""Raport wydajności z dziennika activity.log (+ activity.old): ile trwały operacje, podglądy, zadania w tle, start programu,
zacięcia okna i wolne klatki - i od czego zacząć optymalizację. Bez Qt: działa też z wiersza poleceń
(python -m rccad.perfreport [folder]) i na dzienniku wysłanym przez użytkownika."""
import os
import re
import statistics
import sys
from collections import defaultdict

LINE = re.compile(r'^(\d\d:\d\d:\d\d\.\d{3}) \[(\d+)\] (.*)$')
END = re.compile(r'^(operacja|podgląd) koniec: (.*?) \| (ok|BŁĄD) \| ([\d.]+) s \| pamięć=(\S+)(?: MB)?(?: \| (.*))?$')
START = re.compile(r'^(operacja|podgląd): (.*?) \| (.*?) \| zaznaczone=(\d+) \| pamięć=')
TASK = re.compile(r'^zadanie koniec: (.*) (\d+) ms$')
STALL = re.compile(r'^zacięcie okna: ([\d.]+) s \| po: (.*)$')
FRAMES = re.compile(r'^klatki: (\d+) w ([\d.]+) s \| średnio ([\d.]+) ms \| maks (\d+) ms \| trójkąty=(\d+)')
TRI = re.compile(r'trójkąty=(\d+)')


def read_lines(folder):
    """Linie z activity.old i activity.log (w tej kolejności) - lista (plik, tekst)."""
    out = []
    for name in ('activity.old', 'activity.log'):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            with open(path, encoding='utf-8', errors='replace') as f:
                out += [(name, line.rstrip('\n')) for line in f]
    return out


def parse(lines):
    data = dict(sessions=0, system=[], startup=[], ops=[], tasks=[], stalls=[], frames=[], pending={})
    current = None
    for _, raw in lines:
        m = LINE.match(raw)
        if not m:
            continue
        clock, _thread, text = m.groups()
        if text == '=== start ===':
            data['sessions'] += 1
            current = dict(start=clock, stages={})
            data['startup'].append(current)
            continue
        if text.startswith('system: '):
            data['system'].append(text[8:])
            continue
        if current is not None and any(text.startswith(p) for p in ('ładowanie modułów', 'budowa okna', 'okno zbudowane', 'okno gotowe')):
            current['stages'][text.split(':')[0] if ':' in text else text] = clock
            continue
        s = START.match(text)
        if s:
            kind, label, scene, selected = s.groups()
            data['pending'][(kind, label)] = (clock, scene)
            continue
        e = END.match(text)
        if e:
            kind, label, status, seconds, memory, detail = e.groups()
            started = data['pending'].pop((kind, label), (None, ''))
            tri = TRI.search(started[1])
            data['ops'].append(dict(kind=kind, label=label, ok=status == 'ok', seconds=float(seconds), memory=memory, detail=detail or '',
                                    clock=started[0] or clock, scene=started[1], triangles=int(tri.group(1)) if tri else 0))
            continue
        t = TASK.match(text)
        if t:
            data['tasks'].append((t.group(1), int(t.group(2)) / 1000))
            continue
        st = STALL.match(text)
        if st:
            data['stalls'].append((clock, float(st.group(1)), st.group(2)))
            continue
        fr = FRAMES.match(text)
        if fr:
            n, span, mean, worst, tri = fr.groups()
            data['frames'].append((clock, int(n), float(span), float(mean), int(worst), int(tri)))
    return data


def _secs(clock):
    h, m, s = clock.split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def _stats(values):
    values = sorted(values)
    p90 = values[min(len(values) - 1, int(len(values) * .9))]
    return dict(n=len(values), total=sum(values), mean=sum(values) / len(values), median=statistics.median(values), p90=p90, worst=values[-1])


def _table(rows, header):
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '|'.join('---' for _ in header) + '|']
    lines += ['| ' + ' | '.join(str(c) for c in row) + ' |' for row in rows]
    return '\n'.join(lines)


def _fmt(x):
    return f'{x:.2f}'.replace('.', ',')


def build(folder):
    """Raport w Markdown z dzienników w folderze."""
    return render(parse(read_lines(folder)))


def render(data):
    out = ['# Raport wydajności RCCAD', '']
    ops = data['ops']
    out.append(f'Sesji w dzienniku: {data["sessions"]} · zapisanych operacji i podglądów: {len(ops)} · zadań w tle: {len(data["tasks"])} · '
               f'zacięć okna: {len(data["stalls"])}')
    if data['system']:
        out += ['', '## Sprzęt i środowisko', ''] + [f'- {s}' for s in dict.fromkeys(data['system'])][-3:]
    # start programu
    starts = []
    for sess in data['startup']:
        st = sess['stages']
        if 'okno gotowe' in st:
            starts.append((sess['start'], _secs(st['okno gotowe']) - _secs(sess['start'])))
    if starts:
        values = [d for _, d in starts if 0 <= d < 600]
        if values:
            out += ['', '## Uruchamianie programu', '',
                    f'Do „okno gotowe": średnio {_fmt(sum(values) / len(values))} s, najdłużej {_fmt(max(values))} s ({len(values)} uruchomień).']
    # statystyki według operacji
    groups = defaultdict(list)
    for o in ops:
        groups[(o['kind'], o['label'])].append(o['seconds'])
    if groups:
        total = sum(sum(v) for v in groups.values()) or 1
        rows = []
        for (kind, label), values in sorted(groups.items(), key=lambda kv: -sum(kv[1])):
            s = _stats(values)
            rows.append((kind, label, s['n'], _fmt(s['total']), f'{100 * s["total"] / total:.0f}%', _fmt(s['median']), _fmt(s['p90']), _fmt(s['worst'])))
        out += ['', '## Gdzie ucieka czas (według łącznego czasu)', '',
                _table(rows[:30], ['rodzaj', 'operacja', 'razy', 'razem s', 'udział', 'mediana s', 'p90 s', 'maks s'])]
    # najwolniejsze
    slow = sorted(ops, key=lambda o: -o['seconds'])[:25]
    if slow:
        rows = [(o['clock'][:8], o['kind'], o['label'], _fmt(o['seconds']), o['scene'] or '-', o['memory'], 'BŁĄD' if not o['ok'] else '', o['detail']) for o in slow]
        out += ['', '## 25 najwolniejszych operacji', '', _table(rows, ['godz.', 'rodzaj', 'operacja', 's', 'scena przed operacją', 'pamięć MB', 'stan', 'uwagi'])]
    # zacięcia okna
    if data['stalls']:
        groups = defaultdict(list)
        for _, secs, after in data['stalls']:
            groups[after].append(secs)
        rows = [(label, len(v), _fmt(sum(v)), _fmt(max(v))) for label, v in sorted(groups.items(), key=lambda kv: -sum(kv[1]))[:15]]
        out += ['', '## Zacięcia okna (wątek okna zablokowany > 0,25 s)', '',
                'Czas, w którym okno nie reagowało. „Po" to ostatnia czynność zapisana tuż przed zacięciem.', '',
                _table(rows, ['po czynności', 'razy', 'razem s', 'maks s'])]
    # wolne klatki
    if data['frames']:
        worst = sorted(data['frames'], key=lambda f: -f[4])[:10]
        out += ['', '## Wolne klatki widoku (strona CPU)', '',
                _table([(f[0][:8], f[1], f'{f[3]:.0f}'.replace('.', ','), f[4], f[5]) for f in worst], ['godz.', 'klatek w oknie 5 s', 'średnio ms', 'maks ms', 'trójkąty'])]
    # zadania w tle
    if data['tasks']:
        groups = defaultdict(list)
        for label, secs in data['tasks']:
            groups[label].append(secs)
        rows = [(label, len(v), _fmt(sum(v)), _fmt(max(v))) for label, v in sorted(groups.items(), key=lambda kv: -sum(kv[1]))[:15]]
        out += ['', '## Zadania w tle (najdłuższe łącznie)', '', _table(rows, ['zadanie', 'razy', 'razem s', 'maks s'])]
    out += ['', '## Od czego zacząć optymalizację', '']
    hints = []
    for total, (kind, label) in sorted(((sum(v), k) for k, v in _group(ops).items()), reverse=True)[:3]:
        hints.append(f'„{label}" ({kind}): łącznie {_fmt(total)} s.')
    if data['stalls']:
        hints.append(f'okno zablokowane łącznie {_fmt(sum(s[1] for s in data["stalls"]))} s: operacje liczone w wątku okna warto przenieść do procesu roboczego.')
    out += [f'{i + 1}. {h}' for i, h in enumerate(hints)] or ['Za mało danych: pracuj w programie i wygeneruj raport ponownie.']
    return '\n'.join(out) + '\n'


def _group(ops):
    groups = defaultdict(list)
    for o in ops:
        groups[(o['kind'], o['label'])].append(o['seconds'])
    return groups


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    folder = argv[0] if argv else os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~/.local/share')), 'RCCAD')
    sys.stdout.write(build(folder))


if __name__ == '__main__':
    main()
