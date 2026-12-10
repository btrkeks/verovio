#!/usr/bin/env python3
import argparse
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = '{http://www.w3.org/2000/svg}'
HREF = '{http://www.w3.org/1999/xlink}href'
FIXTURE = Path(__file__).with_name('fixtures') / 'beam-gestural-duration.mei'


class BeamGesturalDuration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(
            [args.verovio, '-r', args.resources, '-f', 'mei', '-t', 'svg', '-o', '-',
             '--breaks', 'none', '--header', 'none', '--footer', 'none', '--font', 'Bravura',
             '--adjust-page-height', str(FIXTURE)],
            text=True, capture_output=True, check=True,
        )
        if result.stderr:
            raise AssertionError(result.stderr)
        cls.svg = ET.fromstring(result.stdout)

    def group(self, group_id):
        group = self.svg.find(f'.//{SVG}g[@id="{group_id}"]')
        self.assertIsNotNone(group)
        return group

    def test_sixteenth_beams_span_both_stems(self):
        for group_id in ('half-beam', 'quarter-beam', 'chord-beam'):
            with self.subTest(group=group_id):
                polygons = self.group(group_id).findall(SVG + 'polygon')
                self.assertEqual(len(polygons), 2)
                spans = []
                for polygon in polygons:
                    xs = [int(point.split(',')[0]) for point in polygon.get('points').split()]
                    spans.append((min(xs), max(xs)))
                self.assertEqual(spans[0], spans[1], 'secondary beam should span the same stems as the primary')

    def test_visual_eighth_duration_keeps_one_beam(self):
        self.assertEqual(len(self.group('eighth-beam').findall(SVG + 'polygon')), 1)

    def test_dotted_half_noteheads_are_preserved(self):
        for group_id, head_count in [('half-note', 1), ('half-chord', 2)]:
            with self.subTest(group=group_id):
                group = self.group(group_id)
                glyphs = [use.get(HREF).split('-')[0]
                          for use in group.findall(f'.//{SVG}g[@class="notehead"]/{SVG}use')]
                self.assertEqual(glyphs, ['#E0A3'] * head_count)
                self.assertEqual(len(group.findall(f'{SVG}g[@class="dots"]/{SVG}ellipse')), head_count)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verovio', required=True)
    parser.add_argument('--resources', required=True)
    args, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
