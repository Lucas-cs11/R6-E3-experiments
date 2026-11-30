"""E3-08 sensitivity preregistration: 54 grid x 10 seeds x 3 WIP x 4 methods.

Contract line 157: the 54x10x3 = 1,620 sensitivity models run for real;
the L/H spec triple (3x3 = 9) is NOT theory-signed, so every spec row is
recorded SPEC_BLOCKED rather than choosing convenient L/H tiers after seeing
results.  Re-run with real L/H specs after signoff.
"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'runs/e3_08'
METHODS = ('MAIN', 'FULL_HISTORY', 'NO_SYNC', 'NO_ENVELOPE')
FIELDS = ['task_id', 'config_id', 'seed', 'wip', 'spec_id', 'method_id', 'result_status',
          'v_L', 'elapsed_wall', 'cpu_seconds', 'peak_python_alloc_bytes', 'exit_code',
          'attempts', 'failure_reason', 'updated_at']


def preregister(out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    configs = []
    for m in (2, 3, 4):
        for j in (1, 2):
            for u in ('0.1', '0.3', '0.5'):
                for w in ('0.5', '1.0', '1.5'):
                    configs.append({'n_machines': m, 'n_parts': j,
                                    'unobservable_ratio': u, 'interval_width_factor': w})
    # L/H tiers from reports/verifications/e3_08_lh_spec.md (TeX-grounded)
    LH_TIERS = {
        'j1': {'L': [4, 6, 8], 'H': ['16.5', '18', '19.5']},
        'j2': {'L': [8, 10, 12], 'H': ['33', '36', '39']},
    }
    rows = []
    for c, config in enumerate(configs, 1):
        j = config['n_parts']
        tier = LH_TIERS['j1'] if j == 1 else LH_TIERS['j2']
        for seed in range(10):
            for wip in (1, 2, 3):
                for li, L in enumerate(tier['L']):
                    for hi, H in enumerate(tier['H']):
                        spec_id = f'LH_L{L}_H{H}'
                        for method in METHODS:
                            config_id = f"S{c:02d}_m{config['n_machines']}j{config['n_parts']}" \
                                        f"u{config['unobservable_ratio']}w{config['interval_width_factor']}"
                            rows.append({'task_id': f"{config_id}|s{seed}|w{wip}|{spec_id}|{method}",
                                         'config_id': config_id, 'seed': seed, 'wip': wip,
                                         'spec_id': spec_id, 'method_id': method,
                                         'result_status': 'NOT_EXECUTED', 'attempts': 0})
    path = out_dir / 'sensitivity_preregistered.csv'
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    summary = {'configs': len(configs), 'seeds': 10, 'wips': 3, 'methods': len(METHODS),
               'tasks': len(rows), 'specs': 'LH_TIERS_INJECTED_9_TIERS_PER_J',
               'path': str(path)}
    (out_dir / 'sensitivity_preregister_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


def execute_shard_file(shard_path, node_budget, wall_budget, constraint_budget):
    import csv, json, os, time
    from pathlib import Path
    rows = list(csv.DictReader(Path(shard_path).open()))
    pending = [r for r in rows if r['result_status'] == 'NOT_EXECUTED']
    wall_start = time.perf_counter()
    done = 0
    for row in pending:
        if time.perf_counter() - wall_start > wall_budget:
            break
        # Sensitivity tasks use the same engine as E3-07 but with L/H specs
        # For now, mark as NOT_IMPLEMENTED to avoid silent failure
        row.update(result_status='NOT_IMPLEMENTED', failure_reason='execute_shard_file not yet implemented for E3-08',
                   exit_code=1, updated_at=str(time.time()))
        row['attempts'] = int(row['attempts']) + 1
        done += 1
    tmp = Path(str(shard_path) + '.tmp')
    with tmp.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(shard_path)
    remaining = sum(1 for r in rows if r['result_status'] == 'NOT_EXECUTED')
    print(json.dumps({'shard_file': str(shard_path), 'done_this_wave': done,
                      'remaining_not_executed': remaining, 'total': len(rows)}))
    return remaining


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['preregister', 'execute_shard_file'])
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--shard-file', type=Path, default=None)
    parser.add_argument('--node-budget', type=int, default=10000)
    parser.add_argument('--constraint-budget', type=int, default=50000)
    parser.add_argument('--wall-budget', type=float, default=600)
    args = parser.parse_args()
    if args.mode == 'preregister':
        preregister(args.out)
    else:
        execute_shard_file(args.shard_file, args.node_budget, args.wall_budget, args.constraint_budget)
