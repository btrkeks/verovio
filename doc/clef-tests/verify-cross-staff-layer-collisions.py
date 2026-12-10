#!/usr/bin/env python3
import argparse
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

MEI = '{http://www.music-encoding.org/ns/mei}'
SVG = '{http://www.w3.org/2000/svg}'
ET.register_namespace('', MEI[1:-1])
FIXTURE = Path(__file__).with_name('fixtures') / 'cross-staff-layer-collisions.mei'


class CrossStaffLayerCollisions(unittest.TestCase):
    @staticmethod
    def render(mei):
        result = subprocess.run(
            [args.verovio, '-r', args.resources, '-f', 'mei', '-t', 'svg', '-o', '-',
             '--breaks', 'none', '--header', 'none', '--footer', 'none', '--font', 'Bravura',
             '--adjust-page-height', '-'],
            input=mei, text=True, capture_output=True, check=True,
        )
        if result.stderr:
            raise AssertionError(result.stderr)
        return ET.fromstring(result.stdout)

    @classmethod
    def setUpClass(cls):
        cls.svg = cls.render(FIXTURE.read_text())

    def group(self, group_id):
        group = self.svg.find(f'.//{SVG}g[@id="{group_id}"]')
        self.assertIsNotNone(group)
        return group

    def head_position(self, note_id):
        head = self.group(note_id).find(f'{SVG}g[@class="notehead"]/{SVG}use')
        match = re.match(r'translate\((-?\d+), (-?\d+)\)', head.get('transform'))
        self.assertIsNotNone(match)
        return tuple(map(int, match.groups()))

    def assert_heads_separated(self, first_x, second_x):
        # At the default scale a staff space is 180 units and a Bravura head is about 212.
        self.assertGreaterEqual(abs(first_x - second_x), 200)
        self.assertLessEqual(abs(first_x - second_x), 290)

    def assert_second_is_clear(self):
        bx, by = self.head_position('second-upper')
        ax, ay = self.head_position('second-lower')
        self.assertEqual(ay - by, 90)
        self.assert_heads_separated(bx, ax)

        dots = self.group('dotted-chord').findall(f'{SVG}g[@class="dots"]/{SVG}ellipse')
        self.assertEqual(len(dots), 2)
        bass_staff_dot, = (dot for dot in dots if abs(int(dot.get('cy')) - by) <= 90)
        dot_x, dot_radius = int(bass_staff_dot.get('cx')), int(bass_staff_dot.get('rx'))
        self.assertGreater(dot_x - dot_radius, max(bx, ax) + 200)
        tie = self.group('crossed-tie').find(SVG + 'path')
        start_x = int(re.match(r'M(-?\d+),', tie.get('d')).group(1))
        self.assertGreater(start_x, dot_x + dot_radius)
        self.assertEqual(self.head_position('bass')[0], min(bx, ax))
        self.assertIsNotNone(self.group('bass-tie').find(SVG + 'path'))

    def test_second_from_two_layers_on_the_same_source_staff(self):
        self.assert_second_is_clear()

    def test_second_with_the_split_chord_in_the_later_source_layer(self):
        root = ET.parse(FIXTURE).getroot()
        staff = root.find(f'.//{MEI}measure/{MEI}staff[@n="1"]')
        first, second = staff
        first.set('n', '2')
        second.set('n', '1')
        staff.remove(second)
        staff.insert(0, second)
        self.svg = self.render(ET.tostring(root, encoding='unicode'))
        self.assert_second_is_clear()

    def test_unison_with_different_heads_from_two_source_staves(self):
        half_x, half_y = self.head_position('unison-half')
        quarter_x, quarter_y = self.head_position('unison-quarter')
        self.assertEqual(half_y, quarter_y)
        self.assert_heads_separated(half_x, quarter_x)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verovio', required=True)
    parser.add_argument('--resources', required=True)
    args, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
