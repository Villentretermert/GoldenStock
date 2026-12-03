"""The release record cannot silently turn missing or synthetic evidence into GO."""
import copy
import pytest
from evaluation.acceptance import assess, GATES, POLICY
from test_update_benchmark import completed_record


def complete_record():
    commit = 'a' * 40
    rows = [dict(id=key, status='passed', method=method, data_kind=kind,
                 reviewer='Synthetic unit-test role', reference='Synthetic unit-test receipt',
                 note='Unit test only', candidate_commit=commit)
            for key, (method, kind) in GATES.items()]
    next(row for row in rows if row['id'] == 'ai_quality')['metrics'] = dict(
        expected=100, correct=95, answered=100, emitted=100, documents=6,
        blind_holdout=True, protocol_approved=True, human_reviewed=True)
    next(row for row in rows if row['id'] == 'daily_workload')['update_benchmark'] = completed_record()
    next(row for row in rows if row['id'] == 'source_coverage')['corpus'] = dict(
        development_documents=30, development_facts=500, holdout_documents=6, holdout_facts=100,
        human_reviewed=True, families_separated=True, duplicates_excluded=True)
    return dict(policy=POLICY, candidate_commit=commit, as_of='2026-11-24',
                open_critical_defects=0, gates=rows)


def test_acceptance_boundary_and_critical_defects():
    record = complete_record()
    assert assess(record)['decision'] == 'GO'
    assert assess(record)['quality']['accuracy'] == .95
    record['open_critical_defects'] = 1
    assert assess(record)['blockers'] == ['critical_defects']
    for row in record['gates']:
        row['status'] = 'pending'
    assert len(assess(record)['blockers']) == len(GATES) + 1


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'unknown', 'synthetic', 'revision', 'status', 'reviewer'])
def test_invalid_acceptance_evidence(change):
    record = complete_record()
    row = next(r for r in record['gates'] if r['id'] == 'remote_access')
    if change == 'missing': record['gates'].pop()
    if change == 'duplicate': record['gates'].append(copy.deepcopy(row))
    if change == 'unknown': row['id'] = 'unexpected'
    if change == 'synthetic': row['data_kind'] = 'synthetic'
    if change == 'revision': row['candidate_commit'] = 'b' * 40
    if change == 'status': row['status'] = 'waived'
    if change == 'reviewer': row['reviewer'] = ' '
    with pytest.raises(ValueError): assess(record)


@pytest.mark.parametrize('field,value', [
    ('correct',94), ('expected',99), ('documents',5), ('emitted',101),
    ('blind_holdout',False), ('protocol_approved',False), ('human_reviewed',False)])
def test_insufficient_real_quality_is_no_go(field, value):
    record = complete_record()
    m = next(row for row in record['gates'] if row['id'] == 'ai_quality')['metrics']
    m[field] = value
    if field == 'expected': m['answered'] = 99
    assert assess(record)['blockers'] == ['ai_quality']


@pytest.mark.parametrize('field,value', [('correct',True), ('emitted',float('nan')), ('expected',-1), ('answered',94)])
def test_impossible_quality_counts_rejected(field, value):
    record = complete_record()
    next(row for row in record['gates'] if row['id'] == 'ai_quality')['metrics'][field] = value
    with pytest.raises(ValueError): assess(record)


def test_daily_workload_requires_actual_update_evidence():
    record = complete_record()
    row = next(row for row in record['gates'] if row['id'] == 'daily_workload')
    row.pop('update_benchmark')
    with pytest.raises(ValueError): assess(record)
    row['update_benchmark'] = completed_record(601)
    result = assess(record)
    assert result['blockers'] == ['daily_workload']
    assert result['update_measurement']['elapsed_seconds'] == '601'
    row['update_benchmark']['candidate_commit'] = 'b' * 40
    with pytest.raises(ValueError): assess(record)


@pytest.mark.parametrize('policy', ['gs024-v1', 'gs024-v2'])
def test_legacy_policy_is_not_silently_accepted(policy):
    record = complete_record()
    record['policy'] = policy
    with pytest.raises(ValueError): assess(record)


def test_future_measurement_cannot_sign_an_older_release_record():
    record = complete_record()
    record['as_of'] = '2026-11-23'
    with pytest.raises(ValueError): assess(record)


@pytest.mark.parametrize('field,value', [
    ('development_documents',24), ('development_facts',400),
    ('holdout_documents',5), ('holdout_facts',99),
    ('human_reviewed',False), ('families_separated',False), ('duplicates_excluded',False)])
def test_separate_corpus_minimums_and_human_review_are_required(field, value):
    record=complete_record()
    corpus=next(r for r in record['gates'] if r['id']=='source_coverage')['corpus']
    corpus[field]=value
    # Isolate coverage assessment from a contradictory quality sample.
    if field.startswith('holdout_'):
        next(r for r in record['gates'] if r['id']=='ai_quality')['status']='pending'
    assert 'source_coverage' in assess(record)['blockers']


@pytest.mark.parametrize('value', [True, -1, 500.0, '500'])
def test_invalid_working_counts_are_rejected(value):
    record=complete_record()
    next(r for r in record['gates'] if r['id']=='source_coverage')['corpus']['development_facts']=value
    with pytest.raises(ValueError): assess(record)


def test_narrative_coverage_signoff_cannot_omit_corpus_counts():
    record=complete_record()
    next(r for r in record['gates'] if r['id']=='source_coverage').pop('corpus')
    with pytest.raises(ValueError): assess(record)


@pytest.mark.parametrize('field,value', [('documents',7), ('expected',101)])
def test_quality_sample_must_fit_the_reviewed_reserve(field,value):
    record=complete_record()
    next(r for r in record['gates'] if r['id']=='ai_quality')['metrics'][field]=value
    with pytest.raises(ValueError, match='exceeds'): assess(record)
