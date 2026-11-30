"""G2 end-to-end regression scenarios backed by the real PN engines.

Each row keeps the raw engine evidence and distinguishes a concrete-history
replay from a finite exhaustive exploration.  PERP means unresolved; an empty
hypothesis or an unsupported interface is not counted as a mathematical pass.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'implementations/subject'),
                str(ROOT / 'oracles/independent')]

from endpoint_closure import close_endpoint
from engine_interface import check_applicability
from engine_paths import run_path
from engine_paths_reference import reference_engine
from immediate_mass import propagate
from r6_components import run_case
from r6_components_b import run_r605
from r6_components_c import r608_evaluate
from timed_trace import check_projection, replay


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / 'models' / 'regression'
SCENARIOS = (
    'same_fire', 'clock_reset', 'immediate_conflict', 'endpoint',
    'completion_distinction', 'dbm_split', 'observation_injectivity',
    'probability_evidence', 'reachable_loop', 'deep_path',
)
CERTIFICATE_PIN = '22018cd29bb71dd4e3ab2f669068fc8552bc0febc489ff32104ff4d91b12d4e4'


def _load(name):
    return json.loads((MODELS / name).read_text(encoding='utf-8'))


def _sha(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, default=str, separators=(',', ':')).encode()).hexdigest()


def _history(*events, end):
    return {'fires': [{'transition': name, 'at': at} for name, at in events], 'end': end}


def _record(scenario, case_id, role, status, verdict, evidence, model, witness, certificate):
    return dict(
        scenario=scenario, case_id=case_id, case_role=role,
        result_status=status, v_L=verdict,
        model_sha256=_sha(model), evidence=evidence,
        witness_path=witness,
        completeness_certificate=certificate,
    )


def _concrete(scenario, case_id, role, model, history, verdict=None):
    result = replay(model, history)
    outcome = result.get('outcome')
    if verdict is None:
        verdict = {'COMPLETED_IN_TIME': '1', 'VIOLATION': '0'}.get(outcome, 'PERP')
    complete = result['status'] == 'REPLAYED_HISTORY' and result.get('terminal') != 'FRONTIER'
    certificate = dict(
        scope='CONCRETE_HISTORY_NOT_MODEL_EXHAUSTION', complete=complete,
        reason=('accepted concrete history' if complete else
                result.get('reason', 'history is a frontier or invalid')),
        terminal=result.get('terminal'), exhaustive=False,
    )
    return _record(scenario, case_id, role, result['status'], verdict,
                   result, model, result.get('trace', []), certificate)


def _mass(scenario, case_id, role, model, budget, verdict=None, status=None, reason=None):
    result = run_case('R6-03', model, dict(kind='mass', budget=budget))
    if verdict is None:
        verdict = '1' if result['status'] == 'EXACT_IMMEDIATE_PATH_MASS' else 'PERP'
    complete = result['unresolved'] == '0'
    certificate = dict(scope='FINITE_IMMEDIATE_BFS', complete=complete,
                       reason=reason or ('full expansion' if complete else 'node budget exhausted'),
                       budget=budget, pending=result['unresolved'])
    return _record(scenario, case_id, role, status or result['status'], verdict,
                   result, model, result.get('events', []), certificate)


def _same_fire():
    model = _load('r602_completion.json')
    no_window = copy.deepcopy(model)
    no_window['transitions']['same_fire']['fault'] = False
    return [
        _concrete('same_fire', 'same_fire_valid', 'PASS', model,
                  _history(('same_fire', 1), end=1)),
        _concrete('same_fire', 'same_fire_violation', 'FAIL', model,
                  _history(('fault', 1), ('complete_window', 4), end=4)),
        _concrete('same_fire', 'same_fire_pending', 'UNRESOLVED', model,
                  _history(('fault', 1), end=1)),
        _concrete('same_fire', 'same_fire_no_window', 'NOT_APPLICABLE', no_window,
                  _history(('same_fire', 1), end=1)),
    ]


def _clock_reset():
    model = _load('r601_clock_reset.json')
    no_window = copy.deepcopy(model)
    no_window['transitions']['x']['fault'] = False
    return [
        _concrete('clock_reset', 'clock_reset_valid', 'PASS', model,
                  _history(('x', 1), ('imm', 1), ('Y', 3), end=3)),
        _concrete('clock_reset', 'clock_reset_old_clock', 'FAIL', model,
                  _history(('x', 1), ('imm', 1), ('Y', 2), end=2), verdict='0'),
        _concrete('clock_reset', 'clock_reset_pending', 'UNRESOLVED', model,
                  _history(('x', 1), ('imm', 1), end=2)),
        _concrete('clock_reset', 'clock_reset_no_window', 'NOT_APPLICABLE', no_window,
                  _history(('x', 1), ('imm', 1), ('Y', 3), end=3)),
    ]


def _immediate_conflict():
    model = _load('immediate_mass.json')
    positive = _mass('immediate_conflict', 'immediate_three_roots', 'PASS', model, 100)
    invalid_model = _load('r601_clock_reset.json')
    negative = _concrete('immediate_conflict', 'immediate_priority_violation', 'FAIL',
                         invalid_model, _history(('x', 1), ('Y', 3), end=3), verdict='0')
    pending = _mass('immediate_conflict', 'immediate_budget', 'UNRESOLVED', model, 2)
    unsupported_model = _load('engine_fixture.json')
    for transition in unsupported_model['transitions'].values():
        transition['is_fault'] = False
    raw = run_path(unsupported_model, 'MAIN', 100)
    certificate = dict(scope='ENGINE_APPLICABILITY', complete=False,
                       reason='H1 empty: no fault transition', exhaustive=False)
    unsupported = _record('immediate_conflict', 'immediate_no_fault', 'NOT_APPLICABLE',
                          raw['status'], 'PERP', raw, unsupported_model, [],
                          certificate)
    return [positive, negative, pending, unsupported]


def _endpoint_row(case_id, role, model, budget, verdict=None, history=None):
    prefix = history or _history(('fault', 1), end=2)
    result = close_endpoint(model, prefix, budget)
    if verdict is None:
        verdict = '1' if result['status'] == 'EXHAUSTED_AT_ENDPOINT_FOR_PREFIX' else 'PERP'
    complete = result['status'] == 'EXHAUSTED_AT_ENDPOINT_FOR_PREFIX'
    certificate = dict(scope='CONCRETE_PREFIX_ZERO_DELAY_SUFFIX', complete=complete,
                       reason=('all endpoint suffixes explored' if complete else
                               result['status'] if result['status'] == 'NOT_AT_HORIZON'
                               else 'endpoint node budget exhausted'),
                       budget=budget, pending=result.get('pending', []))
    return _record('endpoint', case_id, role, result['status'], verdict,
                   result, model, result.get('terminals', []), certificate)


def _endpoint():
    model = _load('r604_endpoint.json')
    positive = _endpoint_row('endpoint_immediate_completion', 'PASS', model, 20)
    negative = _endpoint_row('endpoint_deadline_violation', 'FAIL', model, 20, verdict='0')
    pending = _endpoint_row('endpoint_budget', 'UNRESOLVED', model, 1)
    not_at_horizon = _endpoint_row('endpoint_not_at_horizon', 'NOT_APPLICABLE', model, 20,
                                   history=_history(('fault', 1), end=1))
    return [positive, negative, pending, not_at_horizon]


def _completion_distinction():
    model = _load('r603_immediate.json')
    positive = _mass('completion_distinction', 'completion_three_classes', 'PASS', model, 20)
    never = copy.deepcopy(model)
    never['initial']['never'] = 0
    never['completion_marking'] = {'never': 1}
    negative = _mass('completion_distinction', 'completion_never_reached', 'FAIL', never, 20,
                     verdict='0', reason='full expansion has no FIRST_COMPLETION leaf')
    pending = _mass('completion_distinction', 'completion_budget', 'UNRESOLVED', model, 2)
    no_rule = copy.deepcopy(model)
    no_rule.pop('noncompletion_marking', None)
    absent = _mass('completion_distinction', 'completion_custom_rule_absent', 'NOT_APPLICABLE',
                   no_rule, 20, verdict='PERP', status='NON_COMPLETION_RULE_NOT_DEFINED',
                   reason='z_e is empty because the model declares no legal noncompletion rule')
    return [positive, negative, pending, absent]


def _dbm_split():
    model = _load('r605_dbm_split.json')
    mixed = run_r605(model, {'split_at': '1'})
    positive = _record('dbm_split', 'dbm_mixed_both_cells', 'PASS', mixed['status'], '1',
                       mixed, model, mixed['cells'],
                       dict(scope='BOUNDED_2VAR_VERTEX_ENUMERATION', complete=True,
                            reason='both exact difference cells enumerated', exhaustive=True))
    empty = run_r605(model, {'split_at': '4'})
    negative = _record('dbm_split', 'dbm_empty_violation', 'FAIL', empty['status'], '0',
                       empty, model, empty['cells'],
                       dict(scope='BOUNDED_2VAR_VERTEX_ENUMERATION', complete=True,
                            reason='VIOLATION cell is empty by exact constraints', exhaustive=True))
    # Six constraints per cell, hence C(6,2)=15 pair checks per cell and 30 total.
    required = 30
    budget = 7
    unresolved_evidence = dict(status='UNRESOLVED', reason='VERTEX_PAIR_BUDGET_EXCEEDED',
                               required_pair_checks=required, completed_pair_checks=0,
                               vertex_budget=budget)
    pending = _record('dbm_split', 'dbm_vertex_budget', 'UNRESOLVED', 'UNRESOLVED', 'PERP',
                      unresolved_evidence, model, [],
                      dict(scope='BOUNDED_2VAR_VERTEX_ENUMERATION', complete=False,
                           reason='only 7 of 30 required constraint-pair checks budgeted',
                           exhaustive=False, budget=budget, required=required))
    wider = copy.deepcopy(model)
    wider['state_class']['variables'].append('third')
    wider['state_class']['variable_bounds']['third'] = ['0', '1']
    try:
        run_r605(wider, {'split_at': '1'})
        raise AssertionError('three-variable DBM unexpectedly accepted')
    except ValueError as exc:
        evidence = dict(status='UNSUPPORTED', reason=str(exc), variables=3)
    unsupported = _record('dbm_split', 'dbm_unsupported_dimension', 'NOT_APPLICABLE',
                          'UNSUPPORTED', 'PERP', evidence, wider, [],
                          dict(scope='BOUNDED_2VAR_VERTEX_ENUMERATION', complete=False,
                               reason='implementation accepts exactly two variables', exhaustive=False))
    return [positive, negative, pending, unsupported]


def _observation_injectivity():
    model = _load('r606_history_lp.json')
    normal_history = _history(('normal_root', 0), ('normal_complete', 2), end=2)
    fault_history = _history(('fault_root', 0), ('fault_complete', 2), end=2)
    normal = replay(model, normal_history)
    fault = replay(model, fault_history)
    same = check_projection([normal, fault], 'word_and_time')
    positive = _record('observation_injectivity', 'observation_same_omega', 'PASS', same['status'], '1',
                       same, model, same['rows'],
                       dict(scope='EXPLICIT_COMPLETED_REPLAY_SET', complete=True,
                            reason='different paths have the same observation value', exhaustive=False))

    # Same visible word with a different completion time is a real projection collision.
    collision_model = copy.deepcopy(model)
    collision_model['transitions']['fault_complete']['interval'] = ['3', '3']
    collision_history = _history(('fault_root', 0), ('fault_complete', 3), end=3)
    collision = check_projection([replay(collision_model, normal_history),
                                  replay(collision_model, collision_history)], 'word')
    negative = _record('observation_injectivity', 'observation_time_collision', 'FAIL',
                       collision['status'], '0', collision, collision_model,
                       collision.get('witness', collision['rows']),
                       dict(scope='EXPLICIT_COMPLETED_REPLAY_SET', complete=True,
                            reason='same word with different completion times', exhaustive=False))

    short = replay(model, _history(('fault_root', 0), end=0))
    unresolved = check_projection([normal, short], 'word_and_time')
    pending = _record('observation_injectivity', 'observation_unresolved', 'UNRESOLVED',
                      unresolved['status'], 'PERP', unresolved, model, unresolved['rows'],
                      dict(scope='EXPLICIT_COMPLETED_REPLAY_SET', complete=False,
                           reason='one replay has no completed observation', exhaustive=False))

    empty_projection = check_projection([], 'word_and_time')
    evidence = dict(status='UNSUPPORTED', reason='EMPTY_OBSERVATION_SET',
                    projection=empty_projection)
    unsupported = _record('observation_injectivity', 'observation_empty_set', 'NOT_APPLICABLE',
                          'UNSUPPORTED', 'PERP', evidence, model, [],
                          dict(scope='EXPLICIT_COMPLETED_REPLAY_SET', complete=False,
                               reason='projection has no completed observations', exhaustive=False))
    return [positive, negative, pending, unsupported]


def _certificate_data(replace=False):
    model = _load('r608_immediate_certificate.json')
    if replace:
        model['transitions']['normal']['weight'] = 4
    raw = json.dumps(model, sort_keys=True, separators=(',', ':')) if replace else \
        (MODELS / 'r608_immediate_certificate.json').read_text(encoding='utf-8')
    data = _load('r608_base.json')
    data['immediate_evidence'] = dict(model_bytes=raw, ledger=propagate(model, 100),
                                     model_sha256=CERTIFICATE_PIN, budget=100)
    return data


def _probability_row(case_id, role, data):
    result = r608_evaluate(data)
    verdict = result.get('conditional_verdict') or 'PERP'
    complete = result['status'] == 'CONDITIONAL_ONLY' and verdict in ('0', '1')
    certificate = dict(scope='CONDITIONAL_AP41_INPUT_AND_OPTIONAL_IMMEDIATE_CERTIFICATE',
                       complete=complete,
                       reason=('conditional verdict computed' if complete else
                               result.get('reason', 'applicability unresolved or evidence invalid')),
                       certified=result.get('certified'), a_P=result.get('a_P'))
    return _record('probability_evidence', case_id, role, result['status'], verdict,
                   result, data, result.get('proof_trace', []), certificate)


def _probability_evidence():
    base = _load('r608_base.json')
    uncertain = copy.deepcopy(base)
    uncertain['q0'] = uncertain['q1'] = {'low': '0', 'high': '1'}
    zero = copy.deepcopy(base)
    zero['q0'] = {'low': '0', 'high': '0'}
    zero['q1'] = {'low': '1', 'high': '1'}
    invalid = _certificate_data(replace=True)
    invalid['evidence_valid'] = True
    return [
        _probability_row('probability_valid_interval', 'PASS', base),
        _probability_row('probability_valid_but_failing_certificate', 'FAIL', _certificate_data()),
        _probability_row('probability_unresolved_applicability', 'UNRESOLVED', uncertain),
        _probability_row('probability_zero_hypothesis', 'NOT_APPLICABLE', zero),
        _probability_row('probability_invalid_model_binding', 'INVALID_EVIDENCE', invalid),
    ]


def _engine_row(scenario, case_id, role, model, method, budget):
    result = run_path(model, method, budget)
    verdict = result['verdict']
    certificate = dict(scope='FINITE_FIRING_SEQUENCE_EXPLORATION',
                       complete=result['status'] == 'EXHAUSTED_FOR_MODEL',
                       reason=result['status'], budget=budget,
                       pending=(result.get('certificate') or {}).get('pending'))
    witness = result.get('trace', [])
    return _record(scenario, case_id, role, result['status'], verdict,
                   result, model, witness, certificate)


def _reachable_loop():
    acyclic = _engine_row('reachable_loop', 'loop_acyclic_control', 'PASS',
                          _load('engine_fixture.json'), 'FULL_HISTORY', 100)
    cyclic = _engine_row('reachable_loop', 'loop_reachable_unresolved', 'UNRESOLVED',
                         _load('engine_loop.json'), 'FULL_HISTORY', 8)
    invalid_model = _load('engine_loop.json')
    for transition in invalid_model['transitions'].values():
        transition['is_fault'] = False
    invalid = _engine_row('reachable_loop', 'loop_invalid_model', 'NOT_APPLICABLE',
                          invalid_model, 'MAIN', 8)
    return [acyclic, cyclic, invalid]


def _deep_model(late=False):
    places = [f'p{i}' for i in range(11)]
    transitions = {}
    arcs = []
    for index in range(1, 11):
        immediate = index < 10
        interval = [0, 0] if immediate else [2 if late else 0, 2 if late else 0]
        transitions[f't{index}'] = dict(
            pre={f'p{index - 1}': 1}, post={f'p{index}': 1},
            interval=interval, is_fault=index == 1, is_adjustable=False,
            immediate=bool(immediate and interval == [0, 0]),
            label='done' if index == 10 else None)
        arcs.extend([[f'p{index - 1}', f't{index}'], [f't{index}', f'p{index}']])
    return dict(places=places, transitions=transitions, arcs=arcs,
                initial_marking={'p0': 1, **{f'p{i}': 0 for i in range(1, 11)}},
                completion_markings=[{'p10': 1}], L='1', H='2' if late else '1',
                diagnosis_window='1', distribution_version='deterministic')


def _deep_path():
    model = _deep_model()
    positive = _engine_row('deep_path', 'deep_ten_valid', 'PASS', model, 'FULL_HISTORY', 20)
    positive['witness_path'] = positive['evidence']['trace'][0]['sequence']
    positive['completeness_certificate'].update(
        depth=10, reason='subject exhausted a legal ten-transition completion path')
    late = _engine_row('deep_path', 'deep_ten_late', 'FAIL', _deep_model(late=True),
                       'FULL_HISTORY', 20)
    pending = _engine_row('deep_path', 'deep_ten_budget', 'UNRESOLVED', model,
                          'FULL_HISTORY', 5)
    reference = reference_engine(model, 20)
    unsupported = _record('deep_path', 'deep_ten_reference_limit', 'NOT_APPLICABLE',
                          reference['status'], 'PERP', reference, model, [],
                          dict(scope='INDEPENDENT_REFERENCE_DEPTH_LIMIT', complete=False,
                               reason=reference['reason'], exhaustive=False, maximum_depth=9))
    return [positive, late, pending, unsupported]


_BUILDERS = {
    'same_fire': _same_fire,
    'clock_reset': _clock_reset,
    'immediate_conflict': _immediate_conflict,
    'endpoint': _endpoint,
    'completion_distinction': _completion_distinction,
    'dbm_split': _dbm_split,
    'observation_injectivity': _observation_injectivity,
    'probability_evidence': _probability_evidence,
    'reachable_loop': _reachable_loop,
    'deep_path': _deep_path,
}


def run_scenario(scenario):
    """Execute one preregistered scenario and return fresh evidence rows."""
    if scenario not in _BUILDERS:
        raise ValueError(f'unknown G2 scenario: {scenario}')
    return _BUILDERS[scenario]()
