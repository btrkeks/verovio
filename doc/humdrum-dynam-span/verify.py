#!/usr/bin/env python3
"""Verify worded Humdrum spans through the built Verovio command-line tool."""
import argparse
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

MEI = '{http://www.music-encoding.org/ns/mei}'
SVG = '{http://www.w3.org/2000/svg}'
XML_ID = '{http://www.w3.org/XML/1998/namespace}id'
FIXTURES = Path(__file__).resolve().parent


def render(binary, resources, source, kind, input_format='humdrum'):
    command = [str(binary), '-r', str(resources), '-f', input_format, '-t', kind,
               '--xml-id-seed', '1', '--breaks', 'encoded', '--page-width', '2100',
               '--adjust-page-height', '--header', 'none', '--footer', 'none',
               '--scale', '40', '-o', '-', str(source)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode or not result.stdout.strip():
        raise AssertionError(f'{source.name}: render failed: {result.stderr}')
    if any(message in result.stderr.lower() for message in ['[error]', 'font could not be loaded']):
        raise AssertionError(result.stderr)
    return result.stdout


def content(element):
    text = ''.join(t for t in element.itertext() if t.strip() or '\n' not in t)
    return ' '.join(text.replace('\u2060', '').replace('\u00a0', ' ').split())


def groups(svg, class_name):
    return [e for e in svg.iter(SVG + 'g') if class_name in e.get('class', '').split()]


def verify(case, mei, svg):
    ids = [e.get(XML_ID) for e in mei.iter() if e.get(XML_ID)]
    assert len(ids) == len(set(ids)), 'MEI IDs must be unique, including p< tokens'
    elements = mei.findall('.//' + MEI + case['element'])
    if case['element'] == 'dynam':
        spans = [e for e in elements if e.get('tstamp2')]
        assert len(spans) == 1, f'Expected one worded span, got {len(spans)}'
        element = spans[0]
        assert not mei.findall('.//' + MEI + 'hairpin'), 'Worded span must replace the wedge'
        levels = [content(e) for e in elements if not e.get('tstamp2')]
        assert levels == case.get('levels', []), levels
        rend = next((e for e in element.iter(MEI + 'rend') if e.get('fontstyle')), None)
        assert rend is not None and rend.get('fontstyle') == case.get('style', 'italic')
    else:
        assert len(elements) == 1
        element = elements[0]
    if case.get('level_attrs'):
        levels = [e for e in elements if not e.get('tstamp2')]
        for level, attrs in zip(levels, case['level_attrs'], strict=True):
            for key, value in attrs.items():
                assert level.get(key) == value, (key, level.attrib)
    if case.get('supplied'):
        assert element.find('.//' + MEI + 'supplied') is not None, 'Level editorial marking must survive inside span'
    if case.get('level_color'):
        assert any(e.get('color') == case['level_color'] for e in element.iter(MEI + 'rend'))
    if case.get('gap'):
        assert '\u00a0' in ''.join(element.itertext()), 'Merged level needs a nonbreaking space'
    if 'text' in case:
        assert content(element) == case['text'], content(element)
    for key, expected in case['attrs'].items():
        assert element.get(key) == expected, f'{key}: {element.get(key)!r} != {expected!r}'
    matching = [e for e in svg.iter(SVG + 'g') if e.get('id') == element.get(XML_ID)
                or e.get('data-id') == element.get(XML_ID)
                or 'id-' + element.get(XML_ID) in e.get('class', '').split()]
    assert matching, 'Imported element must render'
    rectangles = [r for g in matching for r in g.iter(SVG + 'rect')]
    assert bool(rectangles) == case['dashes'], f'Unexpected dash rectangles: {len(rectangles)}'
    if case.get('gap'):
        texts = [t for g in matching for t in g.iter(SVG + 'tspan')]
        assert any(t.text and t.text.startswith('\u2060\u00a0') for t in texts), 'Gap must survive SVG text splitting'
        assert any(t.get('font-family') in ['Leipzig', 'Bravura', 'Leland'] for t in texts), 'Level must render as a music glyph'
    if 'systems' in case:
        systems = groups(svg, 'system')
        assert len(systems) == case['systems'], len(systems)
        for system in systems:
            assert any(True for g in matching if g in list(system.iter())
                       for r in g.iter(SVG + 'rect')), 'Dashes must continue in every system'
    if case.get('aligned'):
        levels = [g for g in groups(svg, 'dynam') if g not in matching]
        span_text = next(t for g in matching for t in g.iter(SVG + 'text'))
        assert all(t.get('y') == span_text.get('y')
                   for g in levels for t in g.iter(SVG + 'text')), 'Dynamics must share a baseline'
    if case.get('side'):
        span_text = next(t for g in matching for t in g.iter(SVG + 'text'))
        staff_number = case['attrs']['staff']
        staff_id = next(e.get(XML_ID) for e in mei.iter(MEI + 'staff') if e.get('n') == staff_number)
        staff = next(g for g in groups(svg, 'staff') if g.get('id') == staff_id)
        lines = [p for p in staff.findall(SVG + 'path') if p.get('d', '').startswith('M')]
        ys = [float(p.get('d').split()[1]) for p in lines]
        y = float(span_text.get('y'))
        assert y < min(ys) if case['side'] == 'above' else y > max(ys), (y, ys)
    return {'element': case['element'], 'attributes': dict(element.attrib),
            'dash_rectangles': len(rectangles), 'systems': len(groups(svg, 'system'))}


def raster_gap(svg, output, mei):
    from PIL import Image, ImageChops

    mei = ET.fromstring(mei)
    span = next(e for e in mei.iter(MEI + 'dynam') if e.get('tstamp2'))
    level = next((e for e in mei.iter(MEI + 'dynam')
                  if not e.get('tstamp2') and e.get('tstamp') == span.get('tstamp')), None)
    bounds, masks = [], []
    for part in ['level', 'word']:
        root = ET.fromstring(svg)
        root.set('visibility', 'hidden')
        span_group = next(g for g in groups(root, 'dynam') if g.get('id') == span.get(XML_ID))
        if level is not None:
            selected = [next(g for g in groups(root, 'dynam') if g.get('id') == level.get(XML_ID))] if part == 'level' else [span_group.find(SVG + 'text')]
        else:
            children = list(span_group.find(SVG + 'text'))
            selected = children[:-1] if part == 'level' else children[-1:]
        if part == 'level':
            assert any(t.get('font-family') in ['Leipzig', 'Bravura', 'Leland']
                       for element in selected for t in element.iter(SVG + 'tspan')) or any(
                           True for element in selected for use in element.iter(SVG + 'use')
                           if 'E52' in use.get('{http://www.w3.org/1999/xlink}href', '')), 'Level must retain its music glyph after rendering'
        for element in selected:
            element.set('visibility', 'visible')
            element.set('fill', 'black')
        path = output.with_name(output.name + '-' + part + '.svg')
        ET.register_namespace('', SVG[1:-1])
        path.write_text(ET.tostring(root, encoding='unicode'))
        png = path.with_suffix('.png')
        subprocess.run(['rsvg-convert', '-b', 'white', '-z', '2', str(path), '-o', str(png)], check=True)
        pixels = Image.open(png).convert('RGB')
        ink = ImageChops.difference(pixels, Image.new('RGB', pixels.size, 'white')).convert('L')
        masks.append(ink.point(lambda value: 255 if value > 64 else 0))
        bounds.append(masks[-1].getbbox())
        assert bounds[-1], f'{part} must have visible ink'
    overlap = ImageChops.multiply(*masks).histogram()[255]
    horizontal = bounds[1][0] - bounds[0][2]
    vertical = max(bounds[1][1] - bounds[0][3], bounds[0][1] - bounds[1][3])
    gap = max(horizontal, vertical)
    assert overlap == 0 and gap >= 3, f'Level and word need visible separation: gap {gap}px, overlap {overlap}px'
    return {'level_ink_bounds': bounds[0], 'word_ink_bounds': bounds[1],
            'gap_pixels_at_2x': gap, 'intersecting_pixels': overlap}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--base-binary', type=Path)
    parser.add_argument('--resources', type=Path, default=FIXTURES.parents[1] / 'data')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--png', action='store_true', help='Rasterize SVGs with rsvg-convert')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, case in json.loads((FIXTURES / 'expected.json').read_text()).items():
        source = FIXTURES / (name + '.krn')
        mei = render(args.binary, args.resources, source, 'mei')
        svg = render(args.binary, args.resources, source, 'svg')
        (args.output / (name + '.mei')).write_text(mei)
        (args.output / (name + '.svg')).write_text(svg)
        try:
            report[name] = verify(case, ET.fromstring(mei), ET.fromstring(svg))
            if case.get('unchanged') and args.base_binary:
                for kind, actual in [('mei', mei), ('svg', svg)]:
                    expected = render(args.base_binary, args.resources, source, kind)
                    if kind == 'mei':
                        expected_root, actual_root = ET.fromstring(expected), ET.fromstring(actual)
                        expected = ET.tostring(expected_root.find('.//' + MEI + 'music'))
                        actual = ET.tostring(actual_root.find('.//' + MEI + 'music'))
                    assert actual == expected, f'Legacy {kind} changed'
            if args.png:
                subprocess.run(['rsvg-convert', '-b', 'white', '-z', '2', str(args.output / (name + '.svg')),
                                '-o', str(args.output / (name + '.png'))], check=True)
            imported = ET.fromstring(mei)
            span = next((e for e in imported.iter(MEI + 'dynam') if e.get('tstamp2')), None)
            simultaneous_level = span is not None and (
                '\u2060\u00a0' in ''.join(span.itertext()) or any(
                    not e.get('tstamp2') and e.get('tstamp') == span.get('tstamp')
                    for e in imported.iter(MEI + 'dynam')))
            if case.get('ink_separation'):
                assert simultaneous_level, 'Expected a simultaneous level and span'
            if simultaneous_level:
                exported_svg = render(args.binary, args.resources, args.output / (name + '.mei'), 'svg', 'mei')
                (args.output / (name + '.roundtrip.svg')).write_text(exported_svg)
                if args.png:
                    report[name]['raster_gap'] = raster_gap(svg, args.output / name, mei)
                    report[name]['roundtrip_gap'] = raster_gap(exported_svg, args.output / (name + '.roundtrip'), mei)
            print(f'PASS {name}', flush=True)
        except Exception as error:
            report[name] = {'error': str(error)}
            print(f'FAIL {name}: {error}', flush=True)
    timemap = render(args.binary, args.resources, FIXTURES / 'dash-cresc.krn', 'timemap')
    assert json.loads(timemap), 'The dashed fixture must export a nonempty timemap'
    (args.output / 'dash-cresc.timemap.json').write_text(timemap)
    (args.output / 'fixtures.json').write_text(json.dumps(report, indent=2) + '\n')
    failures = sum('error' in result for result in report.values())
    print(f'{len(report) - failures}/{len(report)} fixtures passed')
    raise SystemExit(bool(failures))


if __name__ == '__main__':
    main()
