"""E3-07 full-logic batch infrastructure: pre-registration and resumable runs.

Contract item 1: every expected config×spec×method task ID is written first
with status NOT_EXECUTED; real runs then update rows in place.  The candidate
V0 domain (seed=0, 107,520 valid configs × 4 methods) is used only as the
pre-registration population; if the signed domain differs, regenerate.
Nothing here executes the full domain before signoff.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'implementations/subject'),
                str(ROOT / 'baseline_readonly/e2/implementations/generator_compat')]
from engine_interface import check_applicability, from_generator_net  # noqa: E402
from engine_paths import run_path  # noqa: E402
from src.benchmarks.rmt_fms_generator import generate_rmt_fms  # noqa: E402

UNIVERSE = ROOT / 'baseline_readonly/e2/scope/generator_candidate_universe_full.csv'
OUT = ROOT / 'runs/e3_07'
METHODS = ('MAIN', 'FULL_HISTORY', 'NO_SYNC', 'NO_ENVELOPE')
TERMINAL_STATUSES = {'EXHAUSTED_FOR_MODEL', 'UNRESOLVED', 'UNSUPPORTED', 'FAILED',
                     'NOT_RUNNABLE_PROVENANCE'}
FIELDS = ['task_id', 'candidate_id', 'spec_id', 'method_id', 'result_status', 'v_L',
          'witness_path', 'completeness_certificate', 'timed_trace', 'symbolic_state_count',
          'synchronized_pair_count', 'LP_count', 'elapsed_wall', 'cpu_seconds',
          'peak_python_alloc_bytes', 'exit_code', 'attempts', 'failure_reason',
          'model_sha256', 'updated_at']


def preregister(out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [r for r in csv.DictReader(UNIVERSE.open(newline='')) if r['static_validity'] == 'VALID_BY_FROZEN_RULE']
    path = out_dir / 'preregistered_tasks.csv'
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for r in rows:
            for method in METHODS:
                writer.writerow({'task_id': f"{r['candidate_id']}|L{''}|H{''}|{method}",
                                 'candidate_id': r['candidate_id'], 'spec_id': 'L,H:default',
                                 'method_id': method, 'result_status': 'NOT_EXECUTED',
                                 'attempts': 0})
    summary = {'tasks': len(rows) * len(METHODS), 'configs': len(rows), 'methods': len(METHODS),
               'domain': 'CANDIDATE_V0_107520_seed0_UNTIL_SIGNOFF', 'path': str(path)}
    (out_dir / 'preregister_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def execute_shard(out_dir, shard_index, shard_count, node_budget, limit=None, wall_budget=None, constraint_budget=None):
    """Resumable: only NOT_EXECUTED rows in this shard are attempted."""
    path = out_dir / 'preregistered_tasks.csv'
    rows = list(csv.DictReader(path.open()))
    shard_rows = [r for i, r in enumerate(rows) if i % shard_count == shard_index]
    pending = [r for r in shard_rows if r['result_status'] == 'NOT_EXECUTED']
    if limit:
        pending = pending[:limit]
    log_dir = out_dir / 'logs'
    log_dir.mkdir(exist_ok=True)
    done = 0
    wall_start = time.perf_counter()
    for row in pending:
        if wall_budget is not None and time.perf_counter() - wall_start > wall_budget:
            break
        candidate = next(r for r in csv.DictReader(UNIVERSE.open(newline=''))
                         if r['candidate_id'] == row['candidate_id'])
        params = {'n_machines': int(candidate['machine_counts']), 'n_parts': int(candidate['part_type_counts']),
                  'ops_per_part': int(candidate['operations_per_part']), 'wip_bound': int(candidate['wip_bounds']),
                  'unobservable_ratio': float(candidate['unobservable_ratios']),
                  'fault_locations': int(candidate['fault_locations']),
                  'interval_width_factor': float(candidate['interval_width_factors']),
                  'adjustable_ratio': float(candidate['adjustable_ratios']), 'seed': int(candidate['seed']),
                  'machine_capacity': 1, 'n_configs': 2, 'repair_domain': 'standard'}
        log = {'task_id': row['task_id'], 'started': time.time()}
        try:
            net, L, H = generate_rmt_fms(**params)
            model = from_generator_net(net, L, H)
            applicability = check_applicability(model)
            if not applicability['supported']:
                row.update(result_status='UNSUPPORTED', failure_reason=json.dumps(applicability['reasons']),
                           exit_code=0, updated_at=str(time.time()))
            else:
                result = run_path(model, row['method_id'], node_budget, constraint_budget=constraint_budget)
                stats, resources = result['path_stats'], result['resources']
                certificate = result.get('certificate') or {}
                row.update(result_status=result['status'], v_L=result.get('verdict'),
                           model_sha256=certificate.get('model_sha256', ''),
                           witness_path=json.dumps(result.get('trace'))[:2000],
                           completeness_certificate=json.dumps(certificate, sort_keys=True),
                           symbolic_state_count=stats.get('state_classes'),
                           synchronized_pair_count=stats.get('sync_pairs'),
                           LP_count=stats.get('lp_calls'),
                           elapsed_wall=resources.get('wall_seconds'),
                           cpu_seconds=resources.get('cpu_seconds'),
                           peak_python_alloc_bytes=resources.get('peak_memory_bytes'),
                           exit_code=0, updated_at=str(time.time()))
            log['result_status'] = row['result_status']
        except Exception as exc:  # real failure: keep row NOT_EXECUTED? no — mark FAILED, keep log
            row.update(result_status='FAILED', failure_reason=f'{type(exc).__name__}: {exc}',
                       exit_code=1, updated_at=str(time.time()))
            log.update(result_status='FAILED', error=str(exc))
        row['attempts'] = int(row['attempts']) + 1
        (log_dir / f"{_sha(row['task_id'])[:16]}.json").write_text(json.dumps(log, indent=2) + '\n')
        done += 1
        if done % 100 == 0:
            _write_back(path, rows)
            print(f'shard {shard_index}: {done}/{len(pending)}', flush=True)
    _write_back(path, rows)
    summary = {'shard': shard_index, 'attempted': done, 'remaining_not_executed':
               sum(1 for r in rows if r['result_status'] == 'NOT_EXECUTED')}
    print(json.dumps(summary, indent=2))


def _write_back(path, rows):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


_UNIVERSE_CACHE = None


def _universe():
    global _UNIVERSE_CACHE
    if _UNIVERSE_CACHE is None:
        _UNIVERSE_CACHE = {r['candidate_id']: r for r in
                           csv.DictReader(UNIVERSE.open(newline=''))}
    return _UNIVERSE_CACHE


def _run_one(task):
    """Worker: compute one (candidate, method) row result."""
    candidate_id, method_id, node_budget, constraint_budget = task
    candidate = _universe()[candidate_id]
    params = {'n_machines': int(candidate['machine_counts']), 'n_parts': int(candidate['part_type_counts']),
              'ops_per_part': int(candidate['operations_per_part']), 'wip_bound': int(candidate['wip_bounds']),
              'unobservable_ratio': float(candidate['unobservable_ratios']),
              'fault_locations': int(candidate['fault_locations']),
              'interval_width_factor': float(candidate['interval_width_factors']),
              'adjustable_ratio': float(candidate['adjustable_ratios']), 'seed': int(candidate['seed']),
              'machine_capacity': 1, 'n_configs': 2, 'repair_domain': 'standard'}
    try:
        net, L, H = generate_rmt_fms(**params)
        model = from_generator_net(net, L, H)
        applicability = check_applicability(model)
        if not applicability['supported']:
            return {'result_status': 'UNSUPPORTED',
                    'failure_reason': json.dumps(applicability['reasons']), 'exit_code': 0}
        result = run_path(model, method_id, node_budget, constraint_budget=constraint_budget)
        stats, resources = result['path_stats'], result['resources']
        certificate = result.get('certificate') or {}
        return {'result_status': result['status'], 'v_L': result.get('verdict'),
                'model_sha256': certificate.get('model_sha256', ''),
                'witness_path': json.dumps(result.get('trace'))[:2000],
                'completeness_certificate': json.dumps(certificate, sort_keys=True),
                'symbolic_state_count': stats.get('state_classes'),
                'synchronized_pair_count': stats.get('sync_pairs'),
                'LP_count': stats.get('lp_calls'),
                'elapsed_wall': resources.get('wall_seconds'),
                'cpu_seconds': resources.get('cpu_seconds'),
                'peak_python_alloc_bytes': resources.get('peak_memory_bytes'),
                'exit_code': 0}
    except Exception as exc:
        return {'result_status': 'FAILED', 'failure_reason': f'{type(exc).__name__}: {exc}',
                'exit_code': 1}


def execute_shard_file(shard_path, node_budget, wall_budget, constraint_budget, workers=None):
    import os
    from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
    rows = list(csv.DictReader(Path(shard_path).open()))
    pending = [r for r in rows if r['result_status'] == 'NOT_EXECUTED']
    wall_start = time.perf_counter()
    done = 0
    workers = int(workers or os.environ.get('E3_WORKERS', '4'))
    if not pending:
        print(json.dumps({'shard_file': str(shard_path), 'done_this_wave': 0,
                          'remaining_not_executed': 0, 'total': len(rows)}))
        return 0
    # pre-warm universe cache in the parent (each worker builds its own on first use)
    _universe()
    futures = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        queue = iter(pending)
        try:
            for row in queue:
                if time.perf_counter() - wall_start > wall_budget:
                    break
                task = (row['candidate_id'], row['method_id'], node_budget, constraint_budget)
                futures[pool.submit(_run_one, task)] = row
                if len(futures) >= workers * 2:
                    finished, _ = wait(list(futures), return_when=FIRST_COMPLETED)
                    for future in finished:
                        row_done = futures.pop(future)
                        result = future.result()
                        row_done.update(result)
                        row_done['attempts'] = int(row_done['attempts']) + 1
                        row_done['updated_at'] = str(time.time())
                        done += 1
            # drain outstanding tasks, bounded so the job never overruns the
            # platform kill window (wall budget + 90s grace, then cancel)
            drain_deadline = wall_start + wall_budget + 90
            while futures and time.perf_counter() < drain_deadline:
                finished, _ = wait(list(futures), return_when=FIRST_COMPLETED,
                                   timeout=max(1, drain_deadline - time.perf_counter()))
                if not finished:
                    for future in list(futures):
                        future.cancel()
                    break
                for future in finished:
                    row_done = futures.pop(future)
                    try:
                        result = future.result()
                    except Exception as exc:
                        result = {'result_status': 'FAILED',
                                  'failure_reason': f'{type(exc).__name__}: {exc}', 'exit_code': 1}
                    row_done.update(result)
                    row_done['attempts'] = int(row_done['attempts']) + 1
                    row_done['updated_at'] = str(time.time())
                    done += 1
        finally:
            pass
    tmp = Path(str(shard_path) + '.tmp')
    with tmp.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(shard_path)
    remaining = sum(1 for r in rows if r['result_status'] == 'NOT_EXECUTED')
    print(json.dumps({'shard_file': str(shard_path), 'done_this_wave': done,
                      'remaining_not_executed': remaining, 'total': len(rows)}))
    return remaining


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['preregister', 'execute', 'execute_shard_file'])
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--shard-index', type=int, default=0)
    parser.add_argument('--shard-count', type=int, default=1)
    parser.add_argument('--node-budget', type=int, default=10000)
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--wall-budget', type=float, default=None)
    parser.add_argument('--constraint-budget', type=int, default=None)
    parser.add_argument('--shard-file', type=Path, default=None)
    args = parser.parse_args()
    if args.mode == 'preregister':
        preregister(args.out)
    elif args.mode == 'execute_shard_file':
        execute_shard_file(args.shard_file, args.node_budget, args.wall_budget or 240,
                           args.constraint_budget)
    else:
        execute_shard(args.out, args.shard_index, args.shard_count, args.node_budget, args.limit,
                      args.wall_budget, args.constraint_budget)
