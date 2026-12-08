import os
import tempfile
import unittest

from rccad import activity, perfreport

LOG = """10:00:00.000 [1] === start ===
10:00:00.010 [2] ładowanie modułów: start
10:00:08.000 [2] ładowanie modułów: koniec
10:00:08.010 [1] budowa okna: start
10:00:12.000 [1] okno zbudowane
10:00:14.000 [1] okno gotowe
10:01:00.000 [1] operacja: Wycięcie | sketch=7 solid=7 trójkąty=29886 | zaznaczone=0 | pamięć=1000 MB
10:01:40.000 [1] operacja koniec: Wycięcie | ok | 40.00 s | pamięć=1100 MB
10:02:00.000 [1] podgląd: extrude | sketch=1 trójkąty=0 | zaznaczone=0 | pamięć=900 MB
10:02:00.200 [1] podgląd koniec: extrude | ok | 0.20 s | pamięć=900 MB
10:02:10.000 [1] operacja: Ofset | sketch=2 trójkąty=0 | zaznaczone=0 | pamięć=900 MB
10:02:15.000 [1] operacja koniec: Ofset | BŁĄD | 5.00 s | pamięć=900 MB | w wątku okna
10:02:15.100 [1] zacięcie okna: 5.00 s | po: ofset: liczenie 5.00 s
10:02:20.000 [1] klatki: 100 w 5.0 s | średnio 12.0 ms | maks 90 ms | trójkąty=30000
10:02:30.000 [3] zadanie koniec: Teselacja LOD 4 1500 ms
"""


class PerfReportTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        with open(os.path.join(self.folder, 'activity.log'), 'w', encoding='utf-8') as f:
            f.write(LOG)

    def test_parse_reads_every_kind_of_line(self):
        data = perfreport.parse(perfreport.read_lines(self.folder))
        self.assertEqual(data['sessions'], 1)
        self.assertEqual([o['label'] for o in data['ops']], ['Wycięcie', 'extrude', 'Ofset'])
        self.assertEqual(data['ops'][0]['seconds'], 40.0)
        self.assertEqual(data['ops'][0]['triangles'], 29886)
        self.assertFalse(data['ops'][2]['ok'])
        self.assertEqual(data['stalls'][0][1], 5.0)
        self.assertEqual(data['frames'][0][4], 90)
        self.assertEqual(data['tasks'], [('Teselacja LOD 4', 1.5)])

    def test_report_ranks_by_total_time_and_names_stalls(self):
        text = perfreport.build(self.folder)
        self.assertIn('# Raport wydajności RCCAD', text)
        self.assertLess(text.index('Wycięcie'), text.index('extrude'))
        self.assertIn('Zacięcia okna', text)
        self.assertIn('14,00 s', text)            # start do „okno gotowe"
        self.assertIn('Od czego zacząć optymalizację', text)

    def test_empty_folder_gives_report_without_crash(self):
        text = perfreport.build(tempfile.mkdtemp())
        self.assertIn('Za mało danych', text)


class ActivityTests(unittest.TestCase):
    def test_frames_log_only_slow_windows(self):
        folder = tempfile.mkdtemp()
        activity.start(folder)
        frames = activity.Frames()
        frames.WINDOW = 0.0
        frames.record(0.001)
        frames.record(0.2, lambda: 1234)
        activity._file.flush()
        with open(os.path.join(folder, 'activity.log'), encoding='utf-8') as handle:
            text = handle.read()
        self.assertIn('klatki: 1', text)
        self.assertIn('trójkąty=1234', text)
        self.assertEqual(text.count('klatki:'), 1)
        activity._file.close()
        activity._file = None


if __name__ == '__main__':
    unittest.main()
