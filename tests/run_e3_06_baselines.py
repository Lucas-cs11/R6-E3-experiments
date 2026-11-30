"""E3-06 baseline comparison: TINA projection tier (SHARED_PROJECTION_ONLY)."""
import csv
import hashlib
import json
import math
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/e3_06'
AXES = ('machine_counts', 'part_type_counts', 'operations_per_part', 'wip_bounds',
        'unobservable_ratios', 'fault_locations', 'interval_width_factors', 'adjustable_ratios')


def sample_configs(n, seed):
    rows = [r for r in csv.DictReader((ROOT / 'contracts/domain_index.csv').open(newline=''))
            if r['static_validity'] == 'VALID_BY_FROZEN_RULE']
    rng = random.Random(seed)
    ordered = sorted(rows, key=lambda r: r['candidate_id'])
    rng.shuffle(ordered)
    picked = ordered[:n]
    coverage = {a: {} for a in AXES}
    for r in picked:
        for a in AXES:
            coverage[a][r[a]] = coverage[a].get(r[a], 0) + 1
    return picked, coverage


def load_legacy():
    """Per-config TINA verdicts from the RAW parse (9,138 rows).

    NOTE: tina_all_merged.csv is the RETRACTED artifact (all rows marked
    unbounded); it must never be used as comparison data.  Aggregate corrected
    counts (104,212 bounded / 3,308 undetermined) come from the independent
    raw replay summary and are reported as context only.
    """
    path = ROOT / 'baseline_readonly/e2/results/tina_all_107520.csv'
    rows = {}
    with path.open(newline='') as handle:
        for r in csv.DictReader(handle):
            rows[r['candidate_id']] = r
    return rows


def load_replay_aggregate():
    path = ROOT / 'runs/math_p0/tina_raw_replay/replay.stdout.json'
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    return data.get('final', {})


def load_engine_rows(shard_dir):
    """Collect MAIN-method rows already executed in the release shards (if present)."""
    executed = {}
    for f in sorted(Path(shard_dir).glob('shard_*.csv')):
        with f.open(newline='') as handle:
            for r in csv.DictReader(handle):
                if r['method_id'] != 'MAIN':
                    continue
                if r['result_status'] in ('NOT_EXECUTED',):
                    continue
                executed[r['candidate_id']] = r
    return executed


def main(n=200, seed=20261128, shard_dir=None, out_dir=None):
    out_dir = Path(out_dir or OUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    picked, coverage = sample_configs(n, seed)
    legacy = load_legacy()
    engine = load_engine_rows(shard_dir) if shard_dir else {}
    rows = []
    for r in picked:
        cid = r['candidate_id']
        old = legacy.get(cid)
        eng = engine.get(cid)
        if old is None:
            rows.append({'candidate_id': cid, 'tina_status': 'NOT_IN_LEGACY_LEDGER',
                         'tina_bounded': '', 'engine_status': (eng or {}).get('result_status', 'NOT_YET'),
                         'engine_verdict': (eng or {}).get('v_L', ''),
                         'comparison': 'MISSING'})
            continue
        bounded = old['tina_bounded']
        if eng is None:
            rows.append({'candidate_id': cid, 'tina_status': 'BOUNDED' if bounded == 'True' else 'TIMEOUT',
                         'tina_bounded': bounded, 'engine_status': 'NOT_YET',
                         'engine_verdict': '', 'comparison': 'ENGINE_PENDING'})
            continue
        rows.append({'candidate_id': cid, 'tina_status': 'BOUNDED' if bounded == 'True' else 'TIMEOUT',
                     'tina_bounded': bounded, 'engine_status': eng['result_status'],
                     'engine_verdict': eng.get('v_L', ''),
                     'comparison': 'BOTH_PRESENT'})
    with (out_dir / 'b2_tina_comparison.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {'sample': len(rows), 'in_legacy': sum(r['tina_status'] != 'NOT_IN_LEGACY_LEDGER' for r in rows),
               'legacy_source': 'tina_all_107520.csv (raw parse; merged file retracted and excluded)',
               'replay_aggregate': load_replay_aggregate(),
               'tina_bounded': sum(r['tina_status'] == 'BOUNDED' for r in rows),
               'tina_timeout': sum(r['tina_status'] == 'TIMEOUT' for r in rows),
               'engine_executed': sum(r['comparison'] == 'BOTH_PRESENT' for r in rows),
               'missing': sum(r['comparison'] == 'MISSING' for r in rows),
               'coverage': coverage, 'tier': 'SHARED_PROJECTION_ONLY'}
    (out_dir / 'b2_tina_comparison_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))
    return summary


PRISM_SHA256 = '6d4677b6ab64daa16a8bb5ad05f79c46313ad67835cb8445ee770e7f57f611c8'
SIRIO_COMMIT = '5bb689933b3db47b96d33d34e10230cca608003d'
RATES = (
    ('1', '1'), ('1', '2'), ('2', '1'), ('0.5', '1'), ('1', '0.5'),
    ('1.5', '2.5'), ('2.5', '1.5'), ('0.75', '1.25'), ('1.25', '0.75'), ('3', '2'),
)


def comparison_counts(rows):
    """Fixed three-way comparison accounting; absent rows stay visible."""
    return {key: sum(r.get('comparison') == key for r in rows)
            for key in ('MATCH', 'MISMATCH', 'NOT_COMPARED')}


def ctmc_specs():
    return [
        {'index': i + 1, 'model_id': f'CTMC_RACE_{i + 1:02d}',
         'rate_normal': normal, 'rate_fault': fault, 'deadline': '1'}
        for i, (normal, fault) in enumerate(RATES)
    ]


def sirio_density(spec):
    """Five exponential and five uniform models, fixed before execution."""
    return 'EXP' if spec['index'] % 2 else 'UNIF'


def ctmc_fault_by_deadline(rate_normal, rate_fault, deadline):
    """P(first transition is fault and occurs by deadline) for a two-race CTMC."""
    total = rate_normal + rate_fault
    if total <= 0 or deadline < 0:
        raise ValueError('rates must have positive sum and deadline must be nonnegative')
    return (rate_fault / total) * (1.0 - math.exp(-total * deadline))


def uniform_cdf(value, upper):
    if upper <= 0:
        raise ValueError('uniform upper bound must be positive')
    return min(1.0, max(0.0, value / upper))


def both_completion_by_deadline(rate_normal, rate_fault, density, deadline=1.0):
    """P(both independent persistent timers complete by deadline)."""
    if density == 'EXP':
        return ((1.0 - math.exp(-rate_normal * deadline))
                * (1.0 - math.exp(-rate_fault * deadline)))
    if density == 'UNIF':
        return (uniform_cdf(deadline, 2.0 / rate_normal)
                * uniform_cdf(deadline, 2.0 / rate_fault))
    raise ValueError(f'unknown density {density}')


def parse_prism_probability(text):
    match = re.search(r'(?im)^\s*Result:\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?)', text)
    if not match:
        raise ValueError('PRISM result value absent')
    value = float(match.group(1))
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f'invalid PRISM probability {value}')
    return value


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_rows(path, fieldnames, rows):
    with Path(path).open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def prism_model(spec):
    return f"""ctmc

label \"fault\" = s=2;
label \"normal\" = s=1;

module observation_monitor
    s : [0..2] init 0;
    [] s=0 -> {spec['rate_normal']}:(s'=1) + {spec['rate_fault']}:(s'=2);
endmodule
"""


def run_prism(prism_bin, out_dir=OUT):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work = ROOT / 'runs/e3_06/prism'
    work.mkdir(parents=True, exist_ok=True)
    prism_bin = Path(prism_bin).resolve()
    rows = []
    for spec in ctmc_specs():
        model = work / f"{spec['model_id']}.ctmc"
        model.write_text(prism_model(spec), encoding='utf-8')
        stdout_path = work / f"{spec['model_id']}.stdout.log"
        stderr_path = work / f"{spec['model_id']}.stderr.log"
        expected = ctmc_fault_by_deadline(
            float(spec['rate_normal']), float(spec['rate_fault']), float(spec['deadline']))
        command = [str(prism_bin), str(model), '-pf',
                   f"P=? [ F<={spec['deadline']} \"fault\" ]", '-epsilon', '1e-12']
        returncode = -1
        try:
            proc = subprocess.run(command, text=True, capture_output=True, timeout=90)
            returncode = proc.returncode
            stdout_path.write_text(proc.stdout, encoding='utf-8')
            stderr_path.write_text(proc.stderr, encoding='utf-8')
            if proc.returncode != 0:
                status = 'UNSUPPORTED' if 'not supported' in proc.stderr.lower() else 'FAILED'
                observed = None
            else:
                status = 'EXHAUSTED_FOR_MODEL'
                observed = parse_prism_probability(proc.stdout)
        except subprocess.TimeoutExpired as exc:
            status = 'TIMEOUT'
            observed = None
            stdout_path.write_text(exc.stdout or '', encoding='utf-8')
            stderr_path.write_text(exc.stderr or '', encoding='utf-8')
        except Exception as exc:
            status = 'FAILED'
            observed = None
            stderr_path.write_text(f'{type(exc).__name__}: {exc}\n', encoding='utf-8')
        error = abs(observed - expected) if observed is not None else None
        comparison = 'NOT_COMPARED'
        if error is not None:
            comparison = 'MATCH' if error <= 1e-8 else 'MISMATCH'
        rows.append({
            'model_id': spec['model_id'], 'tool': 'PRISM', 'tool_version': '4.11',
            'density': 'EXP', 'rate_normal': spec['rate_normal'],
            'rate_fault': spec['rate_fault'], 'deadline': spec['deadline'],
            'query': f"P=? [ F<={spec['deadline']} \"fault\" ]",
            'result_status': status, 'comparison': comparison,
            'prism_probability': '' if observed is None else repr(observed),
            'engine_probability': repr(expected), 'absolute_error': '' if error is None else repr(error),
            'returncode': returncode, 'model_sha256': sha256_file(model),
            'stdout_log': str(stdout_path.relative_to(ROOT)),
            'stderr_log': str(stderr_path.relative_to(ROOT)),
            'command_json': json.dumps(command),
        })
    fields = ['model_id', 'tool', 'tool_version', 'density', 'rate_normal', 'rate_fault',
              'deadline', 'query', 'result_status', 'comparison', 'prism_probability',
              'engine_probability', 'absolute_error', 'returncode', 'model_sha256',
              'stdout_log', 'stderr_log', 'command_json']
    write_rows(out_dir / 'b3_prism_comparison.csv', fields, rows)
    summary = {'models': len(rows), **comparison_counts(rows),
               'result_status_counts': {s: sum(r['result_status'] == s for r in rows)
                                        for s in sorted({r['result_status'] for r in rows})},
               'tier': 'EXACT_REDUCED_ONLY', 'tool_version': '4.11',
               'prism_archive_sha256': PRISM_SHA256}
    (out_dir / 'b3_prism_comparison_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))
    return summary


def sirio_failure_rows(specs, detail, status='FAILED'):
    rows = []
    for spec in specs:
        rows.append({'model_id': spec['model_id'], 'density': sirio_density(spec),
                     'result_status': status, 'observed_probability': '', 'probability_mass': '',
                     'state_count': '', 'completion_condition': 'all_done > 1',
                     'persistent_enabling': 'NOT_MEASURED', 'error_detail': detail})
    return rows


def run_sirio(sirio_home, sirio_deps, java_bin='java', javac_bin='javac', out_dir=OUT):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work = ROOT / 'runs/e3_06/sirio'
    classes = work / 'classes'
    classes.mkdir(parents=True, exist_ok=True)
    specs = ctmc_specs()
    models = work / 'models.tsv'
    with models.open('w', encoding='utf-8') as handle:
        handle.write('model_id\trate_normal\trate_fault\tdensity\n')
        for spec in specs:
            handle.write(f"{spec['model_id']}\t{spec['rate_normal']}\t{spec['rate_fault']}\t{sirio_density(spec)}\n")
    jar = Path(sirio_home).resolve() / 'target/sirio-2.0.5.jar'
    deps_path = Path(sirio_deps)
    jar_sha = sha256_file(jar) if jar.is_file() else 'MISSING'
    source = ROOT / 'baselines/SirioSmoke.java'
    raw_csv = work / 'sirio_raw.csv'
    raw_rows = None
    java_returncode = -1
    compile_returncode = -1
    setup_error = ''
    if not jar.is_file() or not deps_path.is_file():
        setup_error = f'missing Sirio jar or dependency classpath: {jar}, {deps_path}'
    else:
        classpath = f"{jar}:{deps_path.read_text(encoding='utf-8').strip()}"
        try:
            compile_proc = subprocess.run([javac_bin, '-cp', classpath, '-d', str(classes), str(source)],
                                          text=True, capture_output=True, timeout=120)
            compile_returncode = compile_proc.returncode
            (work / 'javac.stdout.log').write_text(compile_proc.stdout, encoding='utf-8')
            (work / 'javac.stderr.log').write_text(compile_proc.stderr, encoding='utf-8')
        except Exception as exc:
            setup_error = f'javac {type(exc).__name__}: {exc}'
        if compile_returncode == 0:
            try:
                proc = subprocess.run([java_bin, '-cp', f'{classes}:{classpath}', 'SirioSmoke',
                                       str(models), str(raw_csv)],
                                      text=True, capture_output=True, timeout=300)
                java_returncode = proc.returncode
                (work / 'java.stdout.log').write_text(proc.stdout, encoding='utf-8')
                (work / 'java.stderr.log').write_text(proc.stderr, encoding='utf-8')
                if raw_csv.is_file():
                    raw_rows = list(csv.DictReader(raw_csv.open(newline='', encoding='utf-8')))
            except subprocess.TimeoutExpired as exc:
                (work / 'java.stdout.log').write_text(exc.stdout or '', encoding='utf-8')
                (work / 'java.stderr.log').write_text(exc.stderr or '', encoding='utf-8')
                raw_rows = sirio_failure_rows(specs, 'Java process exceeded 300 seconds', 'TIMEOUT')
            except Exception as exc:
                setup_error = f'java {type(exc).__name__}: {exc}'
    if raw_rows is None:
        detail = setup_error or (f'javac exit {compile_returncode}' if compile_returncode else f'java exit {java_returncode}')
        raw_rows = sirio_failure_rows(specs, detail)
    if len(raw_rows) != 10 or {r['model_id'] for r in raw_rows} != {s['model_id'] for s in specs}:
        raw_rows = sirio_failure_rows(specs, 'Sirio harness row count or model identity mismatch')
    by_id = {s['model_id']: s for s in specs}
    rows = []
    for raw in raw_rows:
        spec = by_id[raw['model_id']]
        density = sirio_density(spec)
        expected = both_completion_by_deadline(
            float(spec['rate_normal']), float(spec['rate_fault']), density)
        observed = None
        if raw['result_status'] == 'EXHAUSTED_FOR_MODEL':
            try:
                observed = float(raw['observed_probability'])
                if not math.isfinite(observed):
                    observed = None
            except ValueError:
                observed = None
        error = abs(observed - expected) if observed is not None else None
        comparison = 'NOT_COMPARED'
        if error is not None:
            comparison = 'MATCH' if error <= 1e-5 else 'MISMATCH'
        rows.append({
            'model_id': spec['model_id'], 'tool': 'Sirio', 'tool_version': '2.0.5',
            'sirio_commit': SIRIO_COMMIT, 'sirio_jar_sha256': jar_sha,
            'density': density, 'rate_normal': spec['rate_normal'], 'rate_fault': spec['rate_fault'],
            'deadline': '1', 'query': 'P(all_done=2 at t=1); independent persistent timers',
            'result_status': raw['result_status'], 'comparison': comparison,
            'sirio_probability': '' if observed is None else repr(observed),
            'engine_probability': repr(expected), 'absolute_error': '' if error is None else repr(error),
            'probability_mass': raw.get('probability_mass', ''), 'state_count': raw.get('state_count', ''),
            'density_support': ('SUPPORTED' if raw['result_status'] == 'EXHAUSTED_FOR_MODEL' and observed is not None
                                else 'UNSUPPORTED' if raw['result_status'] == 'UNSUPPORTED' else 'NOT_MEASURED'),
            'persistent_enabling': raw.get('persistent_enabling', '') if observed is not None else 'NOT_MEASURED',
            'completion_marking': raw.get('completion_condition', ''),
            'error_detail': raw.get('error_detail', ''),
            'raw_csv': str(raw_csv.relative_to(ROOT)),
        })
    fields = ['model_id', 'tool', 'tool_version', 'sirio_commit', 'sirio_jar_sha256',
              'density', 'rate_normal', 'rate_fault', 'deadline', 'query', 'result_status',
              'comparison', 'sirio_probability', 'engine_probability', 'absolute_error',
              'probability_mass', 'state_count', 'density_support', 'persistent_enabling',
              'completion_marking', 'error_detail', 'raw_csv']
    write_rows(out_dir / 'b4_sirio_smoke.csv', fields, rows)
    summary = {'models': len(rows), **comparison_counts(rows),
               'result_status_counts': {s: sum(r['result_status'] == s for r in rows)
                                        for s in sorted({r['result_status'] for r in rows})},
               'density_counts': {d: sum(r['density'] == d for r in rows) for d in ('EXP', 'UNIF')},
               'density_support_counts': {d: sum(r['density'] == d and r['density_support'] == 'SUPPORTED' for r in rows)
                                          for d in ('EXP', 'UNIF')},
               'persistent_enabling_pass': sum(r['persistent_enabling'] == 'PASS' for r in rows),
               'completion_marking': 'all_done > 1', 'tool_version': '2.0.5',
               'sirio_commit': SIRIO_COMMIT, 'sirio_jar_sha256': jar_sha,
               'tier': 'ADAPTED_INTERFACE_SMOKE_ONLY'}
    (out_dir / 'b4_sirio_smoke_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=('tina', 'prism', 'sirio'), default='tina')
    parser.add_argument('--sample', type=int, default=200)
    parser.add_argument('--seed', type=int, default=20261128)
    parser.add_argument('--shard-dir', default=None)
    parser.add_argument('--prism-bin', default=None)
    parser.add_argument('--sirio-home', default=None)
    parser.add_argument('--sirio-deps', default=None)
    parser.add_argument('--java-bin', default='java')
    parser.add_argument('--javac-bin', default='javac')
    args = parser.parse_args()
    if args.mode == 'tina':
        main(args.sample, args.seed, args.shard_dir)
        raise SystemExit(0)
    if args.mode == 'prism':
        if not args.prism_bin:
            parser.error('--prism-bin is required for prism mode')
        summary = run_prism(args.prism_bin)
    else:
        if not args.sirio_home or not args.sirio_deps:
            parser.error('--sirio-home and --sirio-deps are required for sirio mode')
        summary = run_sirio(args.sirio_home, args.sirio_deps, args.java_bin, args.javac_bin)
    raise SystemExit(0 if summary['MATCH'] == 10 and summary['MISMATCH'] == 0 else 1)
