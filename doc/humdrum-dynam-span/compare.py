#!/usr/bin/env python3
"""Compare corpus SVGs and measure three interleaved native load/render passes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import statistics
import subprocess
import time
import xml.etree.ElementTree as ET

from verify import render


def build_runner(checkout, output):
    flags = (checkout / 'build/CMakeFiles/verovio.dir/flags.make').read_text()
    includes = next(line.split(' = ', 1)[1] for line in flags.splitlines() if line.startswith('CXX_INCLUDES = '))
    objects = sorted(p for p in (checkout / 'build/CMakeFiles/verovio.dir').rglob('*.o')
                     if p.name != 'main.cpp.o')
    assert len(objects) > 100, 'Use the completed CLI build objects'
    command = ['c++', '-std=c++20', '-O3', '-DNDEBUG', *shlex.split(includes),
               str(Path(__file__).with_name('benchmark.cpp')), *map(str, objects), '-o', str(output)]
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True, help='Detached baseline checkout')
    parser.add_argument('--head', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--skip-regression', action='store_true')
    parser.add_argument('--round', type=int, default=1)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    pages = sorted((args.output / 'corpus').glob('*.krn'))
    assert len(pages) == 200
    resources = args.head / 'data'
    report = {'round': args.round, 'pages': 200, 'environment': {'load': os.getloadavg(), 'cpus': os.cpu_count(), 'affinity': sorted(os.sched_getaffinity(0)), 'scheduler': os.sched_getscheduler(0)},
              'corpus_sha256': hashlib.sha256(b''.join(p.read_bytes() for p in pages)).hexdigest(),
              'flags': 'inputFrom=humdrum breaks=encoded pageWidth=2100 adjustPageHeight=true header=none footer=none scale=40 xmlIdSeed=1',
              'timing': 'steady_clock around Toolkit::LoadData and RenderToSVG; sources/resources preloaded; output validation and writes excluded',
              'errors': 0, 'interleaving': 'Each 200-page sweep alternates both versions per page; starting side alternates by page and trial'}
    if not args.skip_regression:
        regression = []
        for i, source in enumerate(pages):
            outputs = {}
            for side, checkout in [('base', args.base), ('head', args.head)]:
                svg = render(checkout / 'build/verovio', resources, source, 'svg')
                root = ET.fromstring(svg)
                assert any(e.get('class') == 'note' for e in root.iter()), source
                folder = args.output / 'regression' / side
                folder.mkdir(parents=True, exist_ok=True)
                (folder / (source.stem + '.svg')).write_text(svg)
                outputs[side] = svg
            identical = outputs['base'] == outputs['head']
            regression.append({'page': source.name, 'identical': identical,
                               'base_sha256': hashlib.sha256(outputs['base'].encode()).hexdigest(),
                               'head_sha256': hashlib.sha256(outputs['head'].encode()).hexdigest()})
            if not identical:
                report['errors'] += 1
            if (i + 1) % 25 == 0:
                print(f'Regression {i + 1}/200, differences {report["errors"]}', flush=True)
        (args.output / 'regression.json').write_text(json.dumps({'round': args.round, 'pages': len(regression), 'identical': sum(row['identical'] for row in regression), 'results': regression}, indent=2) + '\n')
        assert not report['errors'], f'{report["errors"]} corpus SVG differences'
    manifest = args.output / 'manifest.txt'
    manifest.write_text('\n'.join(map(str, pages)) + '\n')
    runners = {}
    for side, checkout in [('base', args.base), ('head', args.head)]:
        runners[side] = args.output / ('benchmark-' + side)
        build_runner(checkout, runners[side])
    results = []
    for trial in range(3):
        processes = {}
        stderr_files = {}
        start = time.perf_counter()
        for side in ['base', 'head']:
            stderr_files[side] = (args.output / f'benchmark-{side}-{trial + 1}.stderr').open('w')
            command = [str(runners[side]), str(resources), str(manifest),
                       str(args.output / f'benchmark-{side}-{trial + 1}-sizes.txt')]
            processes[side] = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                stderr=stderr_files[side], text=True, bufsize=1)
            assert processes[side].stdout.readline().strip() == 'ready', f'{side} failed to initialize'
        page_results = []
        try:
            for index, source in enumerate(pages):
                pair = {'page': source.name}
                order = ['base', 'head'] if (index + trial) % 2 == 0 else ['head', 'base']
                for side in order:
                    process = processes[side]
                    process.stdin.write('render\n')
                    process.stdin.flush()
                    pair[side] = json.loads(process.stdout.readline())
                assert pair['base']['svg_bytes'] == pair['head']['svg_bytes'], source
                page_results.append(pair)
            for side, process in processes.items():
                measured = json.loads(process.stdout.readline())
                process.stdin.close()
                assert process.wait(timeout=60) == 0
                stderr_files[side].close()
                assert '[Error]' not in (args.output / f'benchmark-{side}-{trial + 1}.stderr').read_text()
                measured.update(side=side, trial=trial + 1, pair_wall_s=time.perf_counter() - start,
                                load=os.getloadavg())
                assert measured['pages'] == 200 and measured['svg_bytes'] > 100000
                results.append(measured)
                print(json.dumps(measured), flush=True)
        finally:
            for side, process in processes.items():
                if process.poll() is None:
                    process.kill()
                    process.wait()
                stderr_files[side].close()
        (args.output / f'perf-pages-{trial + 1}.json').write_text(json.dumps(page_results, indent=2) + '\n')
        (args.output / 'perf-runs.json').write_text(json.dumps(results, indent=2) + '\n')
    totals = {side: [row['total_ms'] for row in results if row['side'] == side] for side in runners}
    report['runs'] = results
    report['medians_ms'] = {side: statistics.median(values) for side, values in totals.items()}
    report['ranges_ms'] = {side: [min(values), max(values)] for side, values in totals.items()}
    report['head_change_percent'] = (report['medians_ms']['head'] / report['medians_ms']['base'] - 1) * 100
    report['aggregate_ms'] = {side: sum(values) for side, values in totals.items()}
    report['aggregate_change_percent'] = (report['aggregate_ms']['head'] / report['aggregate_ms']['base'] - 1) * 100
    report['cpu_medians_ms'] = {side: statistics.median(row['cpu_ms'] for row in results if row['side'] == side) for side in runners}
    report['cpu_change_percent'] = (report['cpu_medians_ms']['head'] / report['cpu_medians_ms']['base'] - 1) * 100
    report['pass'] = report['head_change_percent'] <= 2 and report['aggregate_change_percent'] <= 2
    assert len({row['svg_bytes'] for row in results}) == 1, 'Both versions must render the same work'
    for trial in range(1, 4):
        assert (args.output / f'benchmark-base-{trial}-sizes.txt').read_bytes() == (args.output / f'benchmark-head-{trial}-sizes.txt').read_bytes()
    (args.output / 'perf.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    raise SystemExit(not report['pass'])


if __name__ == '__main__':
    main()
