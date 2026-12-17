"""Checked RM3 source emits two strictly validated path ends in HIR v4."""

from dataclasses import replace
import json

import pytest

from merit.bootstrap.hir_contract import HirContractError, canonical_hir_json, load_hir_json
from merit.bootstrap.local_borrow_source_hir import lower_checked_local_borrow_source_hir
from merit.bootstrap.hir_to_mir import lower_hir_to_mir
from merit.bootstrap.mir_contract import MirContractError, canonical_mir_json, load_mir_json


@pytest.mark.parametrize("arms", [
    "if 1 { print(r); x=2; } else { print(r); }",
    "if 1 { x=2; } else { print(r); }",
    "if 1 { print(r); x=2; } else { print(r); x=3; }",
    "if 1 { inspect(r); x=2; } else { print(r); }",
])
def test_checked_path_source_emits_canonical_hir_v4(arms):
    source = ("module rm3\nfn inspect(borrow value:i32)->i32 { return value; }\n"
              "fn main()->i32 { var x:i32=1; let r: borrow i32=borrow x; "
              f"{arms} print(x); return 0; }}")
    hir = lower_checked_local_borrow_source_hir(source)
    assert hir.schema == "bootstrap-hir-v4"
    assert [end.boundary for end in hir.path_loan_ends] == [
        "arm_entry" if "{ x=2; }" in arms else "after_instruction",
        "after_instruction",
    ]
    canonical = canonical_hir_json(hir)
    assert load_hir_json(canonical) == hir
    assert canonical_hir_json(lower_checked_local_borrow_source_hir(source)) == canonical
    data = json.loads(canonical)
    data["schema"] = "bootstrap-hir-v3"
    with pytest.raises(HirContractError):
        load_hir_json(json.dumps(data))
    with pytest.raises(HirContractError):
        replace(hir, path_loan_ends=hir.path_loan_ends[:1])
    mir = lower_hir_to_mir(hir)
    assert mir.schema == "bootstrap-mir-v4"
    assert len(mir.functions[0].path_loan_ends) == 2
    assert load_mir_json(canonical_mir_json(mir)) == mir
    with pytest.raises(MirContractError):
        replace(mir, schema="bootstrap-mir-v3")


def test_path_end_readers_reject_missing_duplicate_and_wrong_arm_records():
    source = ("module rm3\nfn main()->i32 { var x:i32=1; "
              "let r: borrow i32=borrow x; "
              "if 1 { print(r); x=2; } else { print(r); } return 0; }")
    hir = lower_checked_local_borrow_source_hir(source)
    ends = hir.path_loan_ends
    for broken in (ends[:1], (ends[0], ends[0]), (ends[1], ends[0]),
                   (replace(ends[0], after_node_id=ends[1].after_node_id), ends[1])):
        with pytest.raises(HirContractError):
            replace(hir, path_loan_ends=broken)
    mir = lower_hir_to_mir(hir)
    function = mir.functions[0]
    ends = function.path_loan_ends
    for broken in (ends[:1], (ends[0], ends[0]), (ends[1], ends[0]),
                   (replace(ends[0], instruction_id=ends[1].instruction_id), ends[1])):
        with pytest.raises(MirContractError):
            replace(function, path_loan_ends=broken)
    with pytest.raises(MirContractError):
        replace(function, local_loan_effects=function.local_loan_effects[:1])


def test_old_readers_reject_new_semantics_and_v4_rejects_unknown_fields():
    source = ("module rm3\nfn main()->i32 { var x:i32=1; "
              "let r: borrow i32=borrow x; "
              "if 1 { print(r); x=2; } else { print(r); } return 0; }")
    hir = lower_checked_local_borrow_source_hir(source)
    hir_data = json.loads(canonical_hir_json(hir))
    hir_data["path_loan_ends"][0]["unexpected"] = 1
    with pytest.raises(HirContractError):
        load_hir_json(json.dumps(hir_data))
    mir = lower_hir_to_mir(hir)
    mir_data = json.loads(canonical_mir_json(mir))
    mir_data["schema"] = "bootstrap-mir-v3"
    with pytest.raises(MirContractError):
        load_mir_json(json.dumps(mir_data))
    mir_data["schema"] = "bootstrap-mir-v4"
    mir_data["functions"][0]["path_loan_ends"][0]["unexpected"] = 1
    with pytest.raises(MirContractError):
        load_mir_json(json.dumps(mir_data))


def test_v4_readers_reject_impure_owner_assignment_source():
    source = ("module rm3\nfn inspect(borrow value:i32)->i32 { return value; }\n"
              "fn main()->i32 { var x:i32=1; let r: borrow i32=borrow x; "
              "if 1 { inspect(r); x=2; } else { print(r); } return 0; }")
    hir = lower_checked_local_borrow_source_hir(source)
    branch = next(node for node in hir.nodes if node.kind == "if")
    arm = hir.nodes[branch.children[1]]
    _, assign_id = arm.children
    literal_id = hir.nodes[assign_id].children[0]
    broken_nodes = tuple(replace(node, kind="call", symbol="inspect") if node.node_id == literal_id
                         else node for node in hir.nodes)
    with pytest.raises(HirContractError, match="pure scalar"):
        replace(hir, nodes=broken_nodes)
    mir = lower_hir_to_mir(hir)
    function = mir.functions[0]
    then_arm = function.blocks[1]
    call = next(instruction for instruction in then_arm.instructions if instruction.kind == "call")
    owner_local = next(local.local_id for local in function.locals if local.name == "x")
    broken_instructions = tuple(
        replace(instruction, operands=(call.result,))
        if instruction.kind == "copy" and instruction.result == owner_local else instruction
        for instruction in then_arm.instructions
    )
    broken_blocks = (function.blocks[0], replace(then_arm, instructions=broken_instructions),
                     *function.blocks[2:])
    with pytest.raises(MirContractError, match="scalar copy"):
        replace(function, blocks=broken_blocks)
