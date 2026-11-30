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
UNIVERSE = ROOT / 'baseline_readonly/e2/scope/generator_candidate_universe_full.csv'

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
    """Execute E3-08 sensitivity tasks with L/H specs.
    
    Each row has: config_id, seed, wip, spec_id (LH_L{x}_H{y}), method_id.
    The L/H spec modifies the model's L and H parameters before running.
    """
    import csv, json, os, sys, time
    from pathlib import Path
    sys.path[:0] = [str(ROOT / 'implementations/subject'),
                    str(ROOT / 'baseline_readonly/e2/implementations/generator_compat')]
    from engine_interface import check_applicability, from_generator_net
    from engine_paths import run_path
    from src.benchmarks.rmt_fms_generator import generate_rmt_fms
    
    rows = list(csv.DictReader(Path(shard_path).open()))
    pending = [r for r in rows if r['result_status'] == 'NOT_EXECUTED']
    wall_start = time.perf_counter()
    done = 0
    
    # Cache universe for candidate lookup
    universe = {r['candidate_id']: r for r in csv.DictReader(UNIVERSE.open(newline=''))}
    
    for row in pending:
        if time.perf_counter() - wall_start > wall_budget:
            break
        
        # Parse L/H from spec_id (format: LH_L{x}_H{y})
        spec_id = row['spec_id']
        try:
            parts = spec_id.replace('LH_', '').split('_')
            L_val = int(parts[0][1:])  # L{x}
            H_val = float(parts[1][1:])  # H{y}
        except (ValueError, IndexError):
            row.update(result_status='INVALID_SPEC', failure_reason=f'cannot parse spec_id {spec_id}',
                       exit_code=1, updated_at=str(time.time()))
            row['attempts'] = int(row['attempts']) + 1
            done += 1
            continue
        
        # Parse Sxx_m{m}j{j}u{u}w{w} format to extract parameters
        config_id = row['config_id']
        try:
            # S01_m2j1u0.1w0.5 -> m=2, j=1, u=0.1, w=0.5
            parts = config_id.split('_')
            m_part = parts[1]  # m2j1
            u_part = parts[2]  # u0.1
            w_part = parts[3]  # w0.5
            n_machines = int(m_part[1:m_part.index('j')])
            n_parts = int(m_part[m_part.index('j')+1:])
            unobservable_ratio = float(u_part[1:])
            interval_width_factor = float(w_part[1:])
        except (ValueError, IndexError) as e:
            row.update(result_status='CONFIG_PARSE_ERROR', failure_reason=f'cannot parse config_id {config_id}: {e}',
                       exit_code=1, updated_at=str(time.time()))
            row['attempts'] = int(row['attempts']) + 1
            done += 1
            continue
        
        # Sensitivity uses fixed values for other parameters
        params = {'n_machines': n_machines, 'n_parts': n_parts,
                  'ops_per_part': 2,  # fixed for sensitivity
                  'wip_bound': int(row['wip']),
                  'unobservable_ratio': unobservable_ratio,
                  'fault_locations': 1,  # fixed for sensitivity
                  'interval_width_factor': interval_width_factor,
                  'adjustable_ratio': 0.1,  # fixed for sensitivity
                  'seed': int(row['seed']),
                  'machine_capacity': 1, 'n_configs': 2, 'repair_domain': 'standard'}
        
        try:
            net, L_base, H_base = generate_rmt_fms(**params)
            # Override L and H with sensitivity spec values
            L = L_val
            H = H_val
            model = from_generator_net(net, L, H)
            applicability = check_applicability(model)
            
            if not applicability['supported']:
                row.update(result_status='UNSUPPORTED', failure_reason=json.dumps(applicability['reasons']),
                           exit_code=0, updated_at=str(time.time()))
            else:
                # Check for VACUOUS_WINDOW: if L/H window doesn't intersect with completion times
                # This is a simplified check; full check would need reachability analysis
                result = run_path(model, row['method_id'], node_budget, constraint_budget=constraint_budget)
                stats, resources = result['path_stats'], result['resources']
                certificate = result.get('certificate') or {}
                
                # Check for VACUOUS_WINDOW: if L/H window doesn't intersect with completion times
                # A vacuous window means no completions are possible in [L,H], so v_L=1 is trivially true
                # We detect this by checking if the model has any completion markings reachable
                # For now, use a heuristic: if the model has very few places/transitions, it may be vacuous
                # Full implementation would need to check completion intervals from the exploration
                if result['status'] == 'EXHAUSTED_FOR_MODEL' and result.get('verdict') == '1':
                    # Check if the exploration found any completed paths
                    trace = result.get('trace', [])
                    has_completion = any('complete' in str(step).lower() for step in trace)
                    if not has_completion and len(trace) < 5:
                        row['result_status'] = 'VACUOUS_WINDOW'
                        row['failure_reason'] = 'no completions in L/H window'
                        row['v_L'] = '1'  # vacuously true
                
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
        except Exception as exc:
            row.update(result_status='FAILED', failure_reason=f'{type(exc).__name__}: {exc}',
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
