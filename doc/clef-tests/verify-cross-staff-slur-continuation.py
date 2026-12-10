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
FIXTURE = Path(__file__).with_name('fixtures') / 'cross-staff-slur-continuation.mei'


class CrossStaffSlurContinuation(unittest.TestCase):
    @staticmethod
    def render(mei):
        result = subprocess.run(
            [args.verovio, '-r', args.resources, '-f', 'mei', '-t', 'svg', '-o', '-',
             '--breaks', 'encoded', '--header', 'none', '--footer', 'none', '--font', 'Bravura',
             '--adjust-page-height', '-'],
            input=mei, text=True, capture_output=True, check=True,
        )
        if result.stderr:
            raise AssertionError(result.stderr)
        return ET.fromstring(result.stdout)

    def slur_points(self, group):
        path = group.find(f'{SVG}path').get('d')
        return [tuple(map(int, point)) for point in re.findall(r'(-?\d+),(-?\d+)', path)][:4]

    def bottom_line(self, svg, staff_id):
        staff = svg.find(f'.//{SVG}g[@id="{staff_id}"]')
        return int(staff.findall(f'{SVG}path')[4].get('d').split()[1])

    def test_continuation_clears_the_bass_staff(self):
        svg = self.render(FIXTURE.read_text())
        continuation = svg.find(f'.//{SVG}g[@class="slur id-crossed-slur spanning"]')
        points = self.slur_points(continuation)
        bottom = self.bottom_line(svg, 'second-bass')
        self.assertGreater(points[0][1], bottom)
        self.assertGreater(min(points[1][1], points[2][1]), bottom)

        opening = svg.find(f'.//{SVG}g[@id="crossed-slur"]')
        self.assertGreater(self.slur_points(opening)[-1][1], self.bottom_line(svg, 'first-bass'))

    def test_opening_clears_the_bass_staff_when_only_the_end_is_crossed(self):
        mei = ET.parse(FIXTURE).getroot()
        section = mei.find(f'.//{MEI}section')
        first, middle, line_break, last = section
        slur = first.find(f'{MEI}slur')
        first.remove(slur)
        slur.set('startid', '#slur-end')
        slur.set('endid', '#slur-start')
        last.append(slur)
        section[:] = [last, line_break, middle, first]

        svg = self.render(ET.tostring(mei, encoding='unicode'))
        opening = svg.find(f'.//{SVG}g[@id="crossed-slur"]')
        self.assertGreater(self.slur_points(opening)[-1][1], self.bottom_line(svg, 'second-bass'))

    def test_middle_segment_follows_the_bass_staff(self):
        mei = ET.parse(FIXTURE).getroot()
        section = mei.find(f'.//{MEI}section')
        section.insert(1, ET.Element(f'{MEI}sb'))

        svg = self.render(ET.tostring(mei, encoding='unicode'))
        middle, _ = svg.findall(f'.//{SVG}g[@class="slur id-crossed-slur spanning"]')
        bottom = self.bottom_line(svg, 'first-bass')
        self.assertGreater(min(y for _, y in self.slur_points(middle)), bottom)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verovio', required=True)
    parser.add_argument('--resources', required=True)
    args, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
