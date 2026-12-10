#!/usr/bin/env python3
import argparse
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

MEI = '{http://www.music-encoding.org/ns/mei}'
FIXTURE = Path(__file__).with_name('fixtures') / 'barline-fermatas.krn'


class BarlineFermatas(unittest.TestCase):
    def measures(self, rdf=False):
        kern = FIXTURE.read_text()
        if rdf:
            kern = kern.replace(';<', ';dd').replace(';>', ';u')
            kern += '!!!RDF**kern: dd = below\n!!!RDF**kern: u = above\n'
        result = subprocess.run(
            [args.verovio, '-r', args.resources, '-f', 'humdrum', '-t', 'mei', '-o', '-', '-'],
            input=kern, text=True, capture_output=True, check=True,
        )
        self.assertEqual(result.stderr, '')
        return {measure.get('n'): measure for measure in ET.fromstring(result.stdout).iter(MEI + 'measure')}

    def test_shared_barlines_with_fermatas(self):
        for rdf in (False, True):
            measures = self.measures(rdf)
            for number, expected in (
                ('1', [('1', 'above'), ('2', 'below')]),
                ('2', [('1', 'above'), ('2', 'above')]),
                ('3', [('1', 'above'), ('1', 'below')]),
                ('4', []),
            ):
                with self.subTest(rdf=rdf, measure=number):
                    measure = measures[number]
                    self.assertIn(measure.get('right'), (None, 'single'))
                    self.assertEqual(list(measure.iter(MEI + 'barLine')), [])
                    self.assertEqual(
                        sorted((f.get('staff'), f.get('place')) for f in measure.findall(MEI + 'fermata')),
                        expected,
                    )

    def test_different_barline_styles(self):
        measures = self.measures()
        for number, forms in [('5', ['single']), ('6', ['dbl', 'single'])]:
            with self.subTest(measure=number):
                measure = measures[number]
                self.assertEqual(measure.get('right'), 'invis')
                self.assertEqual(sorted(bar.get('form') for bar in measure.iter(MEI + 'barLine')), forms)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verovio', required=True)
    parser.add_argument('--resources', required=True)
    args, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
