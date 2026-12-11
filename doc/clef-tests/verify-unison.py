#!/usr/bin/env python3
import argparse
import subprocess
import unittest
import xml.etree.ElementTree as E
from pathlib import Path

M = '{http://www.music-encoding.org/ns/mei}'
ID = '{http://www.w3.org/XML/1998/namespace}id'
S = '{http://www.w3.org/2000/svg}'
HERE = Path(__file__).resolve().parent
args = None


def render(source, mode, name):
    result = subprocess.run([args.runner, args.resources, mode, str(HERE / 'options.json'), 'unused'],
                            input=source.encode(), capture_output=True)
    (Path(args.output) / f'{name}.{mode}').write_bytes(result.stdout)
    assert result.returncode == 0 and not result.stderr, (name, mode, result.stderr)
    return E.fromstring(result.stdout)


def notehead_x(svg, note_id):
    note = next(e for e in svg.iter(S + 'g') if e.get('id') == note_id)
    head = next(e for e in note.iter(S + 'g') if 'notehead' in e.get('class', '').split())
    return [float(use.get('transform').split('(')[1].split(',')[0]) for use in head.iter(S + 'use')]


class KeySignatureUnison(unittest.TestCase):
    """Chopin Ballade 1 bar 14: E-flat with a cautionary flat in one voice, from the key in the other."""

    def test_unison_shares_one_notehead(self):
        source = (HERE / 'fixtures/unison/cautionary-and-key.krn').read_text()
        for name, text in [('cautionary', source), ('plain', source.replace('2.e-X', '2.e-'))]:
            with self.subTest(name=name):
                mei = render(text, 'mei', name)
                notes = {e.get(ID): e for e in mei.iter(M + 'note')}
                self.assertEqual(notes['note-L8F3'].get('accid.ges'), 'f',
                                 'UNISON_ACCID_GES: key-signature E-flat must keep its gestural flat')
                svg = render(text, 'svg', name)
                self.assertEqual(notehead_x(svg, 'note-L8F2'), notehead_x(svg, 'note-L8F3'),
                                 'UNISON_NOTEHEAD: the two voices must share one notehead position')


def note_group(svg, note_id):
    return next(e for e in svg.iter(S + 'g') if e.get('id') == note_id)


def dot_xs(svg, note_id):
    dots = [e for e in note_group(svg, note_id).iter(S + 'g') if 'dots' in e.get('class', '').split()]
    return [float(ellipse.get('cx')) for group in dots for ellipse in group.iter(S + 'ellipse')]


def stem_line(svg, note_id):
    stem = next(e for e in note_group(svg, note_id).iter(S + 'g') if 'stem' in e.get('class', '').split())
    move, line = next(stem.iter(S + 'path')).get('d').split('L')
    x1, y1 = (float(v) for v in move.strip(' M').split())
    x2, y2 = (float(v) for v in line.split())
    return x1, min(y1, y2), max(y1, y2)


def staff_space(svg):
    staff = next(e for e in svg.iter(S + 'g') if 'staff' in e.get('class', '').split())
    ys = sorted(float(p.get('d').split()[1]) for p in staff.findall(S + 'path')[:5])
    return ys[1] - ys[0]


MERGE = '!LO:N:unison=merge'
CHOPIN = (HERE / 'fixtures/unison/chopin-op28-1.krn').read_text()
FLAG = (HERE / 'fixtures/unison/dotted-against-flag.krn').read_text()


class ExplicitUnisonMerge(unittest.TestCase):
    """!LO:N:unison=merge shares one notehead between dotted and undotted unisons (Chopin Op. 28 No. 1)."""

    def assert_shared(self, svg, dotted, plain):
        self.assertEqual(notehead_x(svg, dotted), notehead_x(svg, plain),
                         'UNISON_MERGE: the dotted and undotted voices must share one notehead')
        self.assertEqual(len(dot_xs(svg, dotted)), 1, 'UNISON_MERGE_DOT: the dotted note keeps its dot')
        self.assertEqual(dot_xs(svg, plain), [], 'UNISON_MERGE_DOT: the undotted note draws no dot')

    def test_cross_staff_shares_notehead(self):
        """Bars 1-4: bass dotted G3 against the cross-staff treble 16th G3, both stems up."""
        svg = render(CHOPIN, 'svg', 'chopin-merge')
        for bar in (13, 21, 29, 37):
            with self.subTest(bar=bar):
                self.assert_shared(svg, f'note-L{bar}F1', f'note-L{bar}F3')
                self.assertGreater(min(dot_xs(svg, f'note-L{bar}F1')), stem_line(svg, f'note-L{bar}F3')[0],
                                   'UNISON_MERGE_DOT: the dot must sit right of the shared up-stems')

    def test_cross_staff_merge_keeps_bass_beam_low(self):
        """The cross-staff stem leaves the shared head, so it must not push the bass beam up."""
        merged = render(CHOPIN, 'svg', 'chopin-merge')
        split = render(CHOPIN.replace(MERGE, '!'), 'svg', 'chopin-default')
        space = staff_space(merged)
        for bar in (13, 21, 29, 37):
            with self.subTest(bar=bar):
                _, merged_top, merged_bottom = stem_line(merged, f'note-L{bar}F1')
                _, split_top, split_bottom = stem_line(split, f'note-L{bar}F1')
                self.assertLessEqual(abs((merged_bottom - merged_top) - (split_bottom - split_top)), space,
                                     'UNISON_MERGE_BEAM: the bass beam stem must keep its unmerged length')

    def test_same_staff_shares_notehead(self):
        """Bars 5-6: treble dotted E4 (stem down) against the 16th E4 (stem up)."""
        svg = render(CHOPIN, 'svg', 'chopin-merge')
        for bar in (45, 53):
            with self.subTest(bar=bar):
                self.assert_shared(svg, f'note-L{bar}F4', f'note-L{bar}F3')
                up_stem_x = stem_line(svg, f'note-L{bar}F3')[0]
                self.assertGreater(min(dot_xs(svg, f'note-L{bar}F4')), up_stem_x,
                                   'UNISON_MERGE_DOT: the dot must clear the opposite up-stem')

    def test_either_note_may_carry_the_directive(self):
        moved = CHOPIN.replace(f'{MERGE}\t!\t!\t!', f'!\t!\t{MERGE}\t!')
        moved = moved.replace(f'!\t!\t!\t{MERGE}', f'!\t!\t{MERGE}\t!')
        svg = render(moved, 'svg', 'chopin-merge-other-voice')
        self.assert_shared(svg, 'note-L13F1', 'note-L13F3')
        self.assert_shared(svg, 'note-L45F4', 'note-L45F3')

    def test_dot_clears_unbeamed_flag(self):
        """8A against 4.A: the dot of the shared head moves past the 8th's flag."""
        flagged = render(FLAG, 'svg', 'flag-merge')
        beamed = render(FLAG.replace('8A/\t4.A\\\n8c/', '8A/L\t4.A\\\n8c/J'), 'svg', 'flag-merge-beamed')
        self.assert_shared(flagged, 'note-L7F2', 'note-L7F1')
        self.assert_shared(beamed, 'note-L7F2', 'note-L7F1')
        self.assertGreater(dot_xs(flagged, 'note-L7F2')[0] - dot_xs(beamed, 'note-L7F2')[0],
                           staff_space(flagged) / 2, 'UNISON_MERGE_FLAG: the dot must clear the flag')

    def test_mei_keeps_directive(self):
        notes = {e.get(ID): e for e in render(CHOPIN, 'mei', 'chopin-merge').iter(M + 'note')}
        self.assertIn('unison-merge', notes['note-L13F1'].get('type', '').split())
        self.assertNotIn('unison-merge', notes['note-L13F3'].get('type', '').split())


class DefaultUnisonSplit(unittest.TestCase):
    """Without the directive, dotted and undotted unisons keep Verovio's side-by-side heads."""

    def test_unmarked_dotted_unisons_stay_split(self):
        for name, source, pairs in [('chopin-default', CHOPIN, [('note-L13F1', 'note-L13F3'),
                                                                ('note-L45F4', 'note-L45F3')]),
                                    ('flag-default', FLAG, [('note-L7F2', 'note-L7F1')])]:
            svg = render(source.replace(MERGE, '!'), 'svg', name)
            for dotted, plain in pairs:
                with self.subTest(name=name, note=dotted):
                    self.assertNotEqual(notehead_x(svg, dotted), notehead_x(svg, plain),
                                        'UNISON_DEFAULT: unmarked dotted unisons must not merge')

    def test_split_directive_separates_equal_unisons(self):
        source = ('**kern\n*clefF4\n*M3/4\n*^\n=1\t=1\n{}\t!\n4A/\t4A\\\n2c/\t2F\\\n'
                  '==\t==\n*v\t*v\n*-\n')
        merged = render(source.format('!'), 'svg', 'equal-default')
        self.assertEqual(notehead_x(merged, 'note-L7F1'), notehead_x(merged, 'note-L7F2'))
        split = render(source.format('!LO:N:unison=split'), 'svg', 'equal-split')
        self.assertNotEqual(notehead_x(split, 'note-L7F1'), notehead_x(split, 'note-L7F2'),
                            'UNISON_SPLIT: unison=split must draw two noteheads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner', required=True)
    parser.add_argument('--resources', required=True)
    parser.add_argument('--output', required=True)
    args, remaining = parser.parse_known_args()
    Path(args.output).mkdir(parents=True, exist_ok=True)
    unittest.main(argv=['verify-unison.py', *remaining])
