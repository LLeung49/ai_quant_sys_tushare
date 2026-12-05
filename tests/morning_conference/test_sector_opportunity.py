"""Compare fixed old opportunity rules with the same offline inputs."""
import importlib.util
import sys
from pathlib import Path

import pytest

from morning_conference.sector_rotation2 import sector_opportunities as new

spec = importlib.util.spec_from_file_location('c11_legacy_rules', Path(__file__).resolve().parents[1] / 'fixtures/c11/legacy_rules.py')
old = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = old
spec.loader.exec_module(old)


@pytest.mark.parametrize('lifecycle', ['exit','divergence','crowded','trending','emerging','repair','neutral'])
@pytest.mark.parametrize('labels', ['', 'pulse_up','pulse_down','pulse_up,pulse_down','volume_spike'])
@pytest.mark.parametrize('confidence', [.599, .6])
def test_fixed_rule_parity(lifecycle, labels, confidence):
    row = {'score_eligible': 1, 'lifecycle_state': lifecycle, 'phase_confirmed': 'neutral', 'phase_confidence': confidence, 'participation_score': .2, 'rank_change_5d': 1}
    direction = old.classify_short_term_direction(labels)
    state = old.classify_opportunity(row, direction)
    evidence = old.build_evidence(row, direction, state)
    got = new.evaluate_opportunity(row, labels)
    assert got['direction'] == direction
    assert got['candidate_status'] == state.value
    assert got['playbook'] == old.map_playbook(state).value
    for name in ('support_count','conflict_count','confidence_level','primary_reason','reasons','risk_flags'):
        assert got[name] == getattr(evidence, name)


def test_absent_short_term_is_not_empty_labels():
    medium = [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','lifecycle_state':'trending'}]
    present = [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','short_term_labels':None}]
    assert new.combine_opportunities(medium,present)['opportunities'][0]['candidate_status'] == 'trend_continue'
    row = new.combine_opportunities(medium,[])['opportunities'][0]
    assert row['candidate_status'] is None and row['availability'] == 'not_available'


def test_invalid_input_and_duplicate_names():
    medium = [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','phase_confidence':float('nan')}]
    short = [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','short_term_labels':'pulse_up'}]
    row = new.combine_opportunities(medium, short)['opportunities'][0]
    assert row['candidate_status'] is None
    with pytest.raises(ValueError,match='duplicate_sector'):
        new.combine_opportunities(medium+medium,short)


@pytest.mark.parametrize('phase', ['neutral','accel_down','reversal_confirmed'])
@pytest.mark.parametrize('lifecycle', ['trending','repair','exit','neutral'])
def test_legacy_phase_precedence(phase, lifecycle):
    row={'score_eligible':1,'lifecycle_state':lifecycle,'phase_confirmed':phase}
    for labels in ('pulse_up','pulse_down','pulse_up,pulse_down',''):
        direction=old.classify_short_term_direction(labels)
        assert new.evaluate_opportunity(row, labels)['candidate_status']==old.classify_opportunity(row,direction).value


def test_partial_and_ineligible_have_distinct_results():
    m=[{'sector_name':'A','score_eligible':1,'coverage_status':'partial','lifecycle_state':'trending'},
       {'sector_name':'B','score_eligible':0,'coverage_status':'complete'}]
    s=[{'sector_name':'A','score_eligible':1,'coverage_status':'complete','short_term_labels':''},
       {'sector_name':'B','score_eligible':1,'coverage_status':'complete','short_term_labels':'pulse_up'}]
    result=new.combine_opportunities(m,s)
    assert result['availability']=='partial'
    assert result['opportunities'][0]['candidate_status']=='trend_continue'
    assert result['opportunities'][0]['availability']=='partial'
    assert result['opportunities'][1]['candidate_status'] is None
    assert result['counts']=={'available':0,'partial':1,'not_available':1}
