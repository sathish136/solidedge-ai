"""python -m pytest plugins/wtt/tests  (or: python plugins/wtt/tests/test_rules.py)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from wtt_design.cli import EXAMPLE_BUILD, EXAMPLE_INPUTS
from wtt_design.rules import check_build, validate_inputs, BY_ID
from wtt_design import registry


def test_example_inputs_ready():
    assert validate_inputs(EXAMPLE_INPUTS).ok

def test_missing_inputs_block():
    rep = validate_inputs({})
    assert not rep.ok and {"IN1", "IN2", "IN3", "IN4", "IN6"} <= {f.rule for f in rep.findings if f.level == "ERROR"}

def test_bad_tube_and_sides():
    d = dict(EXAMPLE_INPUTS, frame={"main": "90x90x3"}, permeate_hose_side="feed")
    rules = {f.rule for f in validate_inputs(d).findings if f.level == "ERROR"}
    assert {"IN5", "S3"} <= rules

def test_example_build_clean():
    assert not [f for f in check_build(EXAMPLE_BUILD) if f.level == "ERROR"]

def test_build_errors_found():
    b = dict(EXAMPLE_BUILD, skid_overall=[2135, 2400, 6917], floor_to_base_beam=120,
             facing_ports=[{"a": "A", "b": "B", "od_a": 114.3, "od_b": 88.9}])
    rules = {f.rule for f in check_build(b) if f.level == "ERROR"}
    assert {"L1", "FR6c", "PV7"} <= rules

def test_rule_ids_unique():
    from wtt_design.rules.catalog import RULES
    assert len(BY_ID) == len(RULES)

def test_registry_finds_scripts():
    assert len(registry.tools(with_doc=False)) > 100
    assert registry.find("ro-pid-generator/generate").path.exists()


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
