#!/usr/bin/env python3
import argparse
import subprocess
import unittest
import xml.etree.ElementTree as ET

MEI = '{http://www.music-encoding.org/ns/mei}'
SVG = '{http://www.w3.org/2000/svg}'
HREF = '{http://www.w3.org/1999/xlink}href'
ID = '{http://www.w3.org/XML/1998/namespace}id'


class ScoreDefPrefix(unittest.TestCase):
    def render(self, kern, output='mei'):
        breaks = 'encoded' if '!!LO:LB:' in kern else 'none'
        result = subprocess.run(
            [args.verovio, '-r', args.resources, '-f', 'humdrum', '-t', output, '-o', '-',
             '--breaks', breaks, '--header', 'none', '--footer', 'none', '--font', 'Bravura', '-'],
            input=kern, text=True, capture_output=True, check=True,
        )
        self.assertEqual(result.stderr, '')
        return ET.fromstring(result.stdout)

    def measures(self, kern):
        root = self.render(kern)
        measure = root.find(f'.//{MEI}measure[@n="2"]')
        self.assertIsNotNone(measure)
        section = next(element for element in root.iter() if measure in element)
        return list(section), measure

    def assert_meter(self, meter, count, unit, symbol, visible=None):
        self.assertIsNotNone(meter)
        self.assertEqual(
            (meter.get('count'), meter.get('unit'), meter.get('sym'), meter.get('visible')),
            (count, unit, symbol, visible),
        )

    def test_standalone_common_and_cut_time(self):
        for token, count, symbol, glyph in [('c', '4', 'common', 'E08A'), ('c|', '2', 'cut', 'E08B')]:
            with self.subTest(token=token):
                kern = f'**kern\n*clefG2\n*M2/4\n=1\n2c\n=2\n*met({token})\n1r\n==\n*-\n'
                siblings, measure = self.measures(kern)
                definition = siblings[siblings.index(measure) - 1]
                self.assertEqual(definition.tag, MEI + 'scoreDef')
                self.assert_meter(definition.find(MEI + 'meterSig'), count, count, symbol)
                self.assertIsNotNone(measure.find(f'.//{MEI}mRest'))
                svg = self.render(kern, 'svg')
                glyphs = [use.get(HREF).split('-')[0] for group in svg.iter(SVG + 'g')
                          if group.get('class') == 'meterSig' for use in group.iter(SVG + 'use')]
                self.assertEqual(glyphs.count('#' + glyph), 1)

                opening = f'**kern\n*clefG2\n*met({token})\n=1\n1c\n==\n*-\n'
                self.assert_meter(self.render(opening).find(f'.//{MEI}meterSig'), count, count, symbol)

    def test_meter_scope_and_existing_meter_forms(self):
        kern = ('**kern\t**kern\n*clefF4\t*clefG2\n*M2/4\t*M2/4\n=1\t=1\n2C\t2c\n'
                '=2\t=2\n*M3/4\t*\n*met(c)\t*met(c)\n2.C\t2.c\n==\t==\n*-\t*-\n')
        siblings, measure = self.measures(kern)
        definition = siblings[siblings.index(measure) - 1]
        self.assertIsNone(definition.find(MEI + 'meterSig'))
        for staff, count in [('1', '4'), ('2', '3')]:
            meter = definition.find(f'.//{MEI}staffDef[@n="{staff}"]/{MEI}meterSig')
            self.assert_meter(meter, count, '4', 'common')

        kern = '**kern\n*clefG2\n*M2/4\n=1\n2c\n=2\n*M2/1\n*met()\n0r\n==\n*-\n'
        siblings, measure = self.measures(kern)
        definition = siblings[siblings.index(measure) - 1]
        self.assert_meter(definition.find(MEI + 'meterSig'), '2', '1', None, 'false')

        mensural = '**mens\n*clefC3\n*met(C)\n=1\nMc\n=2\n*met(C|)\nMd\n==\n*-\n'
        root = self.render(mensural)
        self.assertIsNone(root.find(f'.//{MEI}meterSig'))
        self.assertIsNotNone(root.find(f'.//{MEI}mensur'))

    def test_later_clefs_follow_the_prefix_meter(self):
        kern = ('**kern\n*clefG2\n*k[f#]\n*M3/4\n=1\n2.c\n=2\n'
                '*clefF4\n*k[]\n*M4/4\n*met(c)\n*clefG2\n*clefG2\n*clefF4\n1C\n==\n*-\n')
        siblings, measure = self.measures(kern)
        definition = siblings[siblings.index(measure) - 1]
        clef = definition.find(f'.//{MEI}staffDef/{MEI}clef')
        self.assertIsNotNone(clef)
        self.assertEqual((clef.get('shape'), clef.get('line')), ('F', '4'))
        self.assert_meter(definition.find(MEI + 'meterSig'), '4', '4', 'common')
        layer = measure.find(f'{MEI}staff/{MEI}layer')
        self.assertEqual([(child.tag, child.get('shape')) for child in layer],
                         [(MEI + 'clef', 'G'), (MEI + 'clef', 'F'), (MEI + 'note', None)])

    def test_repeat_start_clef_placement(self):
        for repeat, brk, clef_first in [
            ('=2!|:', False, False),
            ('=2!|:', True, False),
            ('=2!|:', True, True),
        ]:
            with self.subTest(repeat=repeat, break_before=brk, clef_first=clef_first):
                kern = '**kern\n*clefF4\n*k[]\n*M3/4\n=1\n2.C\n'
                if brk:
                    kern += '!!LO:LB:g=original\n'
                if not brk and not clef_first:
                    kern += '=||\n'
                preamble = '*clefG2\n*k[f#]\n*M2/4' if clef_first else '*k[f#]\n*M2/4\n*clefG2'
                kern += f'{repeat}\n{preamble}\n2d\n==\n*-\n'
                siblings, measure = self.measures(kern)
                self.assertEqual(measure.get('left'), 'rptstart')
                index = siblings.index(measure)
                definition = siblings[index - 1]
                self.assertEqual(definition.tag, MEI + 'scoreDef')
                self.assertEqual(siblings[index - 2].tag == MEI + 'sb', brk)
                in_prefix = brk and clef_first
                owner = definition if in_prefix else measure
                other = measure if in_prefix else definition
                clef = owner.find(f'.//{MEI}clef')
                self.assertIsNotNone(clef)
                self.assertEqual((clef.get('shape'), clef.get('line')), ('G', '2'))
                self.assertIsNone(other.find(f'.//{MEI}clef'))
                if not in_prefix:
                    layer = measure.find(f'{MEI}staff/{MEI}layer')
                    self.assertIs(layer[0], clef)

    def test_split_restating_a_clef_keeps_the_visible_copy(self):
        # Burgmüller Op. 100 No. 3, m. 86: the split restates the clef in both layers and hides one copy.
        for repeat in ['=2:|!', '=2']:
            with self.subTest(repeat=repeat):
                kern = ('**kern\t**kern\n*clefF4\t*clefG2\n*M3/4\t*M3/4\n=1\t=1\n2.C\t2.c\n'
                        f'{repeat}\t{repeat}\n*^\t*\n*clefF4yy\t*clefF4\t*\n8r\t2.F\t2.cc\n'
                        '8D\t.\t.\n2E\t.\t.\n==\t==\t==\n*v\t*v\t*\n*-\t*-\n')
                root = self.render(kern)
                clefs = {clef.get(ID): clef.get('visible') for clef in root.iter(MEI + 'clef')}
                self.assertIn('clef-L8F2', clefs)
                self.assertIsNone(clefs['clef-L8F2'])
                self.assertNotIn('clef-L8F1', clefs)

    def test_double_repeat_barlines_stay_joined(self):
        kern = '**kern\n*clefF4\n*M2/4\n=1\n2C\n=2:|!|:\n*clefG2\n2d\n==\n*-\n'
        siblings, measure = self.measures(kern)
        previous = siblings[siblings.index(measure) - 1]
        self.assertEqual((previous.tag, previous.get('right'), measure.get('left')),
                         (MEI + 'measure', 'rptend', 'rptstart'))
        clef = measure.find(f'{MEI}staff/{MEI}layer/{MEI}clef')
        self.assertIsNotNone(clef)

        svg = self.render(kern, 'svg')
        previous_group = svg.find(f'.//{SVG}g[@id="{previous.get(ID)}"]')
        barlines = previous_group.findall(f'{SVG}g[@class="barLine"]')
        self.assertEqual(len(barlines), 1)
        self.assertEqual(len(barlines[0].findall(SVG + 'path')), 3)
        dots = [use for use in barlines[0].findall(SVG + 'use') if use.get(HREF).startswith('#E044-')]
        self.assertEqual(len(dots), 4)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verovio', required=True)
    parser.add_argument('--resources', required=True)
    args, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
