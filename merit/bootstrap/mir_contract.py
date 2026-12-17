"""Versioned, backend-neutral MIR contract for Merit bootstrap comparison.

MIR is the ordered operational boundary after semantic checking and before C
emission. It makes control flow, temporaries, ownership transfers, drops,
contracts, capabilities, and numeric behavior explicit so the backend cannot
accidentally define Merit semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Mapping, Sequence

from merit.bootstrap.representation_versions import IF_LOAN_MIR_SCHEMA, LOCAL_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA

MIR_SCHEMA = "bootstrap-mir-v1"
LOCAL_LOAN_EFFECT_KINDS = frozenset({"create", "use", "end"})

INSTRUCTION_KINDS = frozenset({
    "const", "copy", "move", "borrow", "load_field", "store_field",
    "binary", "convert", "call", "construct", "contract_check",
    "capability_check", "allocate", "deallocate", "drop", "nop",
    "print",
})
TERMINATOR_KINDS = frozenset({"return", "jump", "branch", "switch", "unreachable"})
OWNERSHIP_MODES = frozenset({"value", "owned", "borrowed", "mutable_borrow", "moved", "none", "local_reference"})
NUMERIC_POLICIES = frozenset({"exact", "checked", "wrapping", "saturating", "floating", "none"})
CONVERSION_POLICIES = frozenset({"exact", "checked", "round", "truncate", "reinterpret", "none"})
CONTRACT_KINDS = frozenset({"precondition", "postcondition", "invariant", "none"})


class MirContractError(ValueError):
    """Raised when MIR violates ``bootstrap-mir-v1``."""


@dataclass(frozen=True, slots=True)
class SourceSpan:
    start: int
    length: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.length < 0:
            raise MirContractError("source spans must be non-negative")

    def to_data(self) -> list[int]:
        return [self.start, self.length]


@dataclass(frozen=True, slots=True)
class MirType:
    name: str
    arguments: tuple["MirType", ...] = ()

    def __post_init__(self) -> None:
        if not self.name:
            raise MirContractError("MIR type name must be non-empty")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {"name": self.name}
        if self.arguments:
            data["arguments"] = [argument.to_data() for argument in self.arguments]
        return data


@dataclass(frozen=True, slots=True)
class MirLocal:
    local_id: int
    name: str
    type: MirType
    mutable: bool = False
    ownership: str = "value"
    source_binding_id: int | None = None

    def __post_init__(self) -> None:
        if self.local_id < 0:
            raise MirContractError("local IDs must be non-negative")
        if not self.name:
            raise MirContractError("local names must be non-empty")
        if self.ownership not in OWNERSHIP_MODES:
            raise MirContractError(f"unknown ownership mode: {self.ownership}")
        if self.source_binding_id is not None and self.source_binding_id < 0:
            raise MirContractError("source binding IDs must be non-negative")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "id": self.local_id,
            "name": self.name,
            "type": self.type.to_data(),
            "mutable": self.mutable,
            "ownership": self.ownership,
        }
        if self.source_binding_id is not None:
            data["source_binding_id"] = self.source_binding_id
        return data


@dataclass(frozen=True, slots=True)
class MirParameter:
    local_id: int
    mode: str = "value"

    def __post_init__(self) -> None:
        if self.local_id < 0:
            raise MirContractError("parameter local IDs must be non-negative")
        if self.mode not in {"value", "borrowed", "mutable_borrow"}:
            raise MirContractError(f"unknown parameter mode: {self.mode}")

    def to_data(self) -> dict[str, object]:
        return {"local": self.local_id, "mode": self.mode}


@dataclass(frozen=True, slots=True)
class MirInstruction:
    instruction_id: int
    kind: str
    result: int | None = None
    operands: tuple[int, ...] = ()
    symbol: str | None = None
    value: object | None = None
    span: SourceSpan | None = None
    ownership: str = "none"
    numeric_policy: str = "none"
    conversion_policy: str = "none"
    contract_kind: str = "none"
    capabilities: tuple[str, ...] = ()
    specialization: tuple[MirType, ...] = ()

    def __post_init__(self) -> None:
        if self.instruction_id < 0:
            raise MirContractError("instruction IDs must be non-negative")
        if self.kind not in INSTRUCTION_KINDS:
            raise MirContractError(f"unknown MIR instruction kind: {self.kind}")
        if self.result is not None and self.result < 0:
            raise MirContractError("result local IDs must be non-negative")
        if any(operand < 0 for operand in self.operands):
            raise MirContractError("operand local IDs must be non-negative")
        if self.ownership not in OWNERSHIP_MODES:
            raise MirContractError(f"unknown ownership mode: {self.ownership}")
        if self.numeric_policy not in NUMERIC_POLICIES:
            raise MirContractError(f"unknown numeric policy: {self.numeric_policy}")
        if self.conversion_policy not in CONVERSION_POLICIES:
            raise MirContractError(f"unknown conversion policy: {self.conversion_policy}")
        if self.contract_kind not in CONTRACT_KINDS:
            raise MirContractError(f"unknown contract kind: {self.contract_kind}")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise MirContractError("capability requirements must be unique")
        if any(not capability for capability in self.capabilities):
            raise MirContractError("capability names must be non-empty")
        if self.specialization and self.kind != "call":
            raise MirContractError("generic specialization is only valid on call instructions")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "id": self.instruction_id,
            "kind": self.kind,
            "operands": list(self.operands),
            "ownership": self.ownership,
            "numeric_policy": self.numeric_policy,
            "conversion_policy": self.conversion_policy,
            "contract_kind": self.contract_kind,
        }
        if self.result is not None:
            data["result"] = self.result
        if self.symbol is not None:
            data["symbol"] = self.symbol
        if self.value is not None:
            data["value"] = self.value
        if self.span is not None:
            data["span"] = self.span.to_data()
        if self.capabilities:
            data["capabilities"] = list(self.capabilities)
        if self.specialization:
            data["specialization"] = [argument.to_data() for argument in self.specialization]
        return data


@dataclass(frozen=True, slots=True)
class MirTerminator:
    kind: str
    operands: tuple[int, ...] = ()
    targets: tuple[int, ...] = ()
    cases: tuple[int, ...] = ()
    span: SourceSpan | None = None

    def __post_init__(self) -> None:
        if self.kind not in TERMINATOR_KINDS:
            raise MirContractError(f"unknown MIR terminator kind: {self.kind}")
        if any(value < 0 for value in self.operands + self.targets):
            raise MirContractError("terminator references must be non-negative")
        if self.kind == "return" and len(self.targets) != 0:
            raise MirContractError("return terminators cannot have targets")
        if self.kind == "jump" and len(self.targets) != 1:
            raise MirContractError("jump terminators require exactly one target")
        if self.kind == "branch" and (len(self.operands) != 1 or len(self.targets) != 2):
            raise MirContractError("branch terminators require one condition and two targets")
        if self.kind == "switch":
            if len(self.operands) != 1 or len(self.targets) != len(self.cases) + 1:
                raise MirContractError("switch requires one operand, case targets, and a default target")
        if self.kind == "unreachable" and (self.operands or self.targets or self.cases):
            raise MirContractError("unreachable terminators cannot carry references")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "kind": self.kind,
            "operands": list(self.operands),
            "targets": list(self.targets),
        }
        if self.cases:
            data["cases"] = list(self.cases)
        if self.span is not None:
            data["span"] = self.span.to_data()
        return data


@dataclass(frozen=True, slots=True)
class MirBlock:
    block_id: int
    instructions: tuple[MirInstruction, ...]
    terminator: MirTerminator

    def __post_init__(self) -> None:
        if self.block_id < 0:
            raise MirContractError("block IDs must be non-negative")

    def to_data(self) -> dict[str, object]:
        return {
            "id": self.block_id,
            "instructions": [instruction.to_data() for instruction in self.instructions],
            "terminator": self.terminator.to_data(),
        }


@dataclass(frozen=True, slots=True)
class MirLocalLoanEffect:
    """One ordered, source-anchored effect on a non-owning local loan."""

    kind: str
    instruction_id: int
    reference_binding_id: int
    origin_binding_id: int
    span: SourceSpan
    permission: str = "shared_read"
    join_block_id: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in LOCAL_LOAN_EFFECT_KINDS:
            raise MirContractError("unknown local loan effect kind")
        if self.span.length == 0:
            raise MirContractError("local loan effect requires a non-empty source span")
        if min(self.instruction_id, self.reference_binding_id, self.origin_binding_id) < 0:
            raise MirContractError("local loan effect IDs must be non-negative")
        if self.reference_binding_id == self.origin_binding_id:
            raise MirContractError("local loan cannot originate from itself")
        if self.permission != "shared_read":
            raise MirContractError("unknown local loan permission")
        if self.join_block_id is not None and (self.kind != "end" or self.join_block_id < 0):
            raise MirContractError("only a loan end may anchor to a join block")

    def to_data(self) -> dict[str, object]:
        data = {
            "kind": self.kind,
            "instruction_id": self.instruction_id,
            "reference_binding_id": self.reference_binding_id,
            "origin_binding_id": self.origin_binding_id,
            "permission": self.permission,
            "span": self.span.to_data(),
        }
        if self.join_block_id is not None:
            data["join_block_id"] = self.join_block_id
        return data


@dataclass(frozen=True, slots=True)
class MirPathLoanEnd:
    """An arm-local loan end anchored to entry or its final use in MIR v4."""

    reference_binding_id: int
    origin_binding_id: int
    arm_block_id: int
    boundary: str
    span: SourceSpan
    instruction_id: int | None = None

    def __post_init__(self) -> None:
        if min(self.reference_binding_id, self.origin_binding_id, self.arm_block_id) < 0:
            raise MirContractError("path loan end IDs must be non-negative")
        if self.boundary not in {"arm_entry", "after_instruction"}:
            raise MirContractError("unknown path loan end boundary")
        if (self.boundary == "arm_entry") != (self.instruction_id is None):
            raise MirContractError("path loan end anchor does not match its boundary")
        if self.instruction_id is not None and self.instruction_id < 0:
            raise MirContractError("path loan end instruction ID must be non-negative")
        if self.span.length == 0:
            raise MirContractError("path loan end requires a non-empty source span")

    def to_data(self) -> dict[str, object]:
        data = {
            "reference_binding_id": self.reference_binding_id,
            "origin_binding_id": self.origin_binding_id,
            "arm_block_id": self.arm_block_id,
            "boundary": self.boundary,
            "span": self.span.to_data(),
        }
        if self.instruction_id is not None:
            data["instruction_id"] = self.instruction_id
        return data


@dataclass(frozen=True, slots=True)
class MirFunction:
    name: str
    return_type: MirType
    locals: tuple[MirLocal, ...]
    blocks: tuple[MirBlock, ...]
    entry_block: int
    capabilities: tuple[str, ...] = ()
    parameters: tuple[MirParameter, ...] = ()
    return_mode: str = "value"
    borrowed_origin: int | None = None
    exported: bool = False
    local_loan_effects: tuple[MirLocalLoanEffect, ...] = ()
    path_loan_ends: tuple[MirPathLoanEnd, ...] = ()

    def __post_init__(self) -> None:
        if not self.name:
            raise MirContractError("function names must be non-empty")
        if self.entry_block < 0:
            raise MirContractError("entry block IDs must be non-negative")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise MirContractError("function capability requirements must be unique")
        if any(not capability for capability in self.capabilities):
            raise MirContractError("function capability names must be non-empty")
        if self.return_mode not in {"value", "borrowed", "mutable_borrow"}:
            raise MirContractError(f"unknown function return mode: {self.return_mode}")
        parameter_ids = [parameter.local_id for parameter in self.parameters]
        if len(set(parameter_ids)) != len(parameter_ids):
            raise MirContractError("function parameter locals must be unique")
        locals_by_id = {local.local_id: local for local in self.locals}
        for parameter in self.parameters:
            local = locals_by_id.get(parameter.local_id)
            if local is None:
                raise MirContractError("function parameters must reference declared locals")
            if parameter.mode != "value" and local.ownership != parameter.mode:
                raise MirContractError("borrowed parameter mode must match local ownership")
        if self.return_mode == "value":
            if self.borrowed_origin is not None:
                raise MirContractError("value returns cannot declare a borrowed origin")
        else:
            if self.borrowed_origin not in parameter_ids:
                raise MirContractError("borrowed returns require a parameter origin")
            origin = next(parameter for parameter in self.parameters if parameter.local_id == self.borrowed_origin)
            if origin.mode == "value":
                raise MirContractError("borrowed returns require a borrowed parameter origin")
            if self.return_mode == "mutable_borrow" and origin.mode != "mutable_borrow":
                raise MirContractError("mutable borrowed returns require a mutable-borrow origin")
        _validate_function(self)
        if self.path_loan_ends:
            _validate_path_local_loan_effects(self)
        elif any(effect.join_block_id is not None for effect in self.local_loan_effects):
            _validate_if_join_local_loan_effects(self)
        else:
            _validate_local_loan_effects(self)

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "name": self.name,
            "return_type": self.return_type.to_data(),
            "locals": [local.to_data() for local in self.locals],
            "blocks": [block.to_data() for block in self.blocks],
            "entry_block": self.entry_block,
            "capabilities": list(self.capabilities),
        }
        if self.parameters:
            data["parameters"] = [parameter.to_data() for parameter in self.parameters]
        if self.return_mode != "value":
            data["return_mode"] = self.return_mode
            data["borrowed_origin"] = self.borrowed_origin
        if self.exported:
            data["exported"] = True
        if self.local_loan_effects:
            data["local_loan_effects"] = [effect.to_data() for effect in self.local_loan_effects]
        if self.path_loan_ends:
            data["path_loan_ends"] = [end.to_data() for end in self.path_loan_ends]
        return data


@dataclass(frozen=True, slots=True)
class MirDestructor:
    target: MirType
    locals: tuple[MirLocal, ...]
    blocks: tuple[MirBlock, ...]
    entry_block: int

    def __post_init__(self) -> None:
        if self.entry_block < 0:
            raise MirContractError("destructor entry block IDs must be non-negative")
        if not self.locals or self.locals[0].name != "self":
            raise MirContractError("destructors require self as local 0")
        if self.locals[0].local_id != 0 or self.locals[0].type != self.target:
            raise MirContractError("destructor self local must have its target type")
        if self.locals[0].ownership != "mutable_borrow":
            raise MirContractError("destructor self local must be a mutable borrow")
        _validate_executable(self.locals, self.blocks, self.entry_block)

    def to_data(self) -> dict[str, object]:
        return {
            "target": self.target.to_data(),
            "locals": [local.to_data() for local in self.locals],
            "blocks": [block.to_data() for block in self.blocks],
            "entry_block": self.entry_block,
        }


@dataclass(frozen=True, slots=True)
class MirModule:
    name: str
    functions: tuple[MirFunction, ...]
    schema: str = MIR_SCHEMA
    destructors: tuple[MirDestructor, ...] = ()

    def __post_init__(self) -> None:
        if self.schema not in {MIR_SCHEMA, LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
            raise MirContractError(f"unsupported MIR schema {self.schema!r}")
        if bool(any(function.local_loan_effects for function in self.functions)) != (self.schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}):
            raise MirContractError("versioned local-loan MIR requires effects; MIR v1 cannot contain them")
        has_join = any(effect.join_block_id is not None for function in self.functions
                       for effect in function.local_loan_effects)
        if has_join != (self.schema == IF_LOAN_MIR_SCHEMA):
            raise MirContractError("MIR v3 requires a join-anchored loan end; MIR v2 forbids it")
        if bool(any(function.path_loan_ends for function in self.functions)) != (self.schema == PATH_LOAN_MIR_SCHEMA):
            raise MirContractError("MIR v4 requires path ends; older MIR forbids them")
        if self.schema == MIR_SCHEMA and any(
            any(local.ownership == "local_reference" for local in function.locals)
            or any(instruction.ownership == "local_reference" for block in function.blocks for instruction in block.instructions)
            for function in self.functions
        ):
            raise MirContractError("MIR v1 cannot contain local references")
        if not self.name:
            raise MirContractError("module name must be non-empty")
        names = [function.name for function in self.functions]
        if len(set(names)) != len(names):
            raise MirContractError("duplicate MIR function name")
        targets = [destructor.target for destructor in self.destructors]
        if len(set(targets)) != len(targets):
            raise MirContractError("duplicate MIR destructor target")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "schema": self.schema,
            "name": self.name,
            "functions": [function.to_data() for function in self.functions],
        }
        if self.destructors:
            data["destructors"] = [destructor.to_data() for destructor in self.destructors]
        return data


def _validate_function(function: MirFunction) -> None:
    _validate_executable(function.locals, function.blocks, function.entry_block)


def _validate_path_local_loan_effects(function: MirFunction) -> None:
    """Prove two arm-local ends before direct scalar owner writes."""
    if len(function.blocks) != 4 or function.entry_block != function.blocks[0].block_id:
        raise MirContractError("MIR v4 requires one entry, two arms, and one join")
    entry, then_arm, else_arm, join = function.blocks
    if (entry.terminator.kind != "branch" or
        entry.terminator.targets != (then_arm.block_id, else_arm.block_id) or
        any(arm.terminator.kind != "jump" or arm.terminator.targets != (join.block_id,)
            for arm in (then_arm, else_arm)) or
        join.terminator.kind != "return" or not join.instructions):
        raise MirContractError("MIR v4 requires both arms to reach one nonempty join")
    references = [local for local in function.locals if local.ownership == "local_reference"]
    if len(references) != 1 or references[0].source_binding_id is None:
        raise MirContractError("MIR v4 requires one resolved local reference")
    reference = references[0]
    creates = [effect for effect in function.local_loan_effects if effect.kind == "create"]
    uses = [effect for effect in function.local_loan_effects if effect.kind == "use"]
    if len(creates) != 1 or any(effect.kind == "end" for effect in function.local_loan_effects):
        raise MirContractError("MIR v4 requires one create and two separate path ends")
    create = creates[0]
    owners = [local for local in function.locals if local.source_binding_id == create.origin_binding_id]
    if (len(owners) != 1 or owners[0].ownership != "value" or
        owners[0].type.name != "i32" or not owners[0].mutable or
        create.reference_binding_id != reference.source_binding_id):
        raise MirContractError("MIR v4 requires one mutable scalar loan origin")
    owner = owners[0]
    create_instruction = next((instruction for instruction in entry.instructions
                               if instruction.instruction_id == create.instruction_id), None)
    if (create_instruction is None or create_instruction.kind != "borrow" or
        create_instruction.result != reference.local_id or
        create_instruction.operands != (owner.local_id,)):
        raise MirContractError("MIR v4 create does not match the entry borrow")
    if tuple(end.arm_block_id for end in function.path_loan_ends) != (then_arm.block_id, else_arm.block_id):
        raise MirContractError("MIR v4 path ends must follow then/else arm order")
    if any(effect.reference_binding_id != create.reference_binding_id or
           effect.origin_binding_id != create.origin_binding_id or
           effect.join_block_id is not None for effect in function.local_loan_effects):
        raise MirContractError("MIR v4 loan effect identity differs")
    if any(end.reference_binding_id != create.reference_binding_id or
           end.origin_binding_id != create.origin_binding_id for end in function.path_loan_ends):
        raise MirContractError("MIR v4 path end identity differs")
    instruction_blocks = {instruction.instruction_id: block.block_id
                          for block in function.blocks for instruction in block.instructions}
    instructions = {instruction.instruction_id: instruction
                    for block in function.blocks for instruction in block.instructions}
    locals_by_id = {local.local_id: local for local in function.locals}

    def pure_scalar_source(local_id: int, before: int, seen: frozenset[int] = frozenset()) -> bool:
        local = locals_by_id.get(local_id)
        if (local is None or local.type.name != "i32" or local.ownership != "value"
            or local_id in seen):
            return False
        if local.source_binding_id is not None:
            return True
        definitions = [instruction for instruction in instructions.values()
                       if instruction.result == local_id and instruction.instruction_id < before]
        if len(definitions) != 1:
            return False
        definition = definitions[0]
        if definition.kind == "const":
            return type(definition.value) is int
        if definition.kind in {"copy", "binary"}:
            return bool(definition.operands and all(
                pure_scalar_source(operand, definition.instruction_id, seen | {local_id})
                for operand in definition.operands))
        return False

    for instruction in entry.instructions:
        if instruction.instruction_id <= create.instruction_id:
            continue
        if (instruction.result == owner.local_id or
            instruction.kind in {"drop", "move", "deallocate", "store_field", "call"}
            and owner.local_id in instruction.operands):
            raise MirContractError("MIR v4 owner effect before the branch is unproven")
    recorded_uses = [effect.instruction_id for effect in uses]
    if len(set(recorded_uses)) != len(recorded_uses):
        raise MirContractError("MIR v4 duplicates a reference use")
    if any(instruction_blocks.get(effect.instruction_id) not in (then_arm.block_id, else_arm.block_id)
           or reference.local_id not in instructions[effect.instruction_id].operands for effect in uses):
        raise MirContractError("MIR v4 use must read the reference in an arm")
    previous = (-1, -1)
    for effect in function.local_loan_effects:
        key = (effect.instruction_id, {"create": 0, "use": 1}[effect.kind])
        if key <= previous:
            raise MirContractError("MIR v4 loan effects are not deterministically ordered")
        previous = key
    for block in function.blocks:
        if reference.local_id in block.terminator.operands:
            raise MirContractError("MIR v4 local reference escapes through a terminator")
        for instruction in block.instructions:
            if (reference.local_id in instruction.operands and
                instruction.instruction_id not in recorded_uses):
                raise MirContractError("MIR v4 reference use lacks an explicit effect")
            if instruction.result == reference.local_id and instruction.instruction_id != create.instruction_id:
                raise MirContractError("MIR v4 reference is overwritten")
    writes = 0
    for arm, end in zip((then_arm, else_arm), function.path_loan_ends):
        arm_uses = [instruction_id for instruction_id in recorded_uses
                    if instruction_blocks[instruction_id] == arm.block_id]
        if arm_uses:
            if end.boundary != "after_instruction" or end.instruction_id != max(arm_uses):
                raise MirContractError("MIR v4 path end must follow the arm's final use")
            if end.span != instructions[end.instruction_id].span:
                raise MirContractError("MIR v4 path end span must identify the final use")
        elif end.boundary != "arm_entry" or end.instruction_id is not None:
            raise MirContractError("MIR v4 unused arm loan must end at entry")
        for instruction in arm.instructions:
            before_end = end.boundary == "after_instruction" and instruction.instruction_id <= end.instruction_id
            if instruction.kind in {"drop", "move", "deallocate", "store_field"} and owner.local_id in instruction.operands:
                raise MirContractError("MIR v4 owner invalidated inside an arm")
            if instruction.kind == "call" and owner.local_id in instruction.operands:
                raise MirContractError("MIR v4 owner call effect is unproven")
            if instruction.kind == "call" and reference.local_id not in instruction.operands:
                raise MirContractError("MIR v4 call without a proven loan use is unsupported")
            if instruction.result == owner.local_id:
                if (before_end or instruction.kind != "copy" or len(instruction.operands) != 1
                    or not pure_scalar_source(instruction.operands[0], instruction.instruction_id)):
                    raise MirContractError("MIR v4 owner write precedes path end or is not a scalar copy")
                writes += 1
    if not writes:
        raise MirContractError("MIR v4 requires a path-local scalar owner write")
    if any(reference.local_id in instruction.operands for instruction in join.instructions):
        raise MirContractError("MIR v4 reference use after path end")


def _validate_if_join_local_loan_effects(function: MirFunction) -> None:
    """Prove one common loan end before the first instruction of an if join."""
    if len(function.blocks) != 4 or function.entry_block != function.blocks[0].block_id:
        raise MirContractError("MIR v3 requires one entry, two arms, and one join")
    entry, then_arm, else_arm, join = function.blocks
    if (entry.terminator.kind != "branch" or
        entry.terminator.targets != (then_arm.block_id, else_arm.block_id) or
        any(arm.terminator.kind != "jump" or arm.terminator.targets != (join.block_id,)
            for arm in (then_arm, else_arm)) or
        join.terminator.kind != "return" or not join.instructions):
        raise MirContractError("MIR v3 requires both if arms to reach a nonempty join")
    locals_by_binding = {local.source_binding_id: local for local in function.locals
                         if local.source_binding_id is not None}
    if len(locals_by_binding) != sum(local.source_binding_id is not None for local in function.locals):
        raise MirContractError("MIR v3 source binding IDs must be unique")
    references = [local for local in function.locals if local.ownership == "local_reference"]
    if len(references) != 1:
        raise MirContractError("MIR v3 requires exactly one local reference")
    reference = references[0]
    effects = function.local_loan_effects
    creates = [effect for effect in effects if effect.kind == "create"]
    uses = [effect for effect in effects if effect.kind == "use"]
    ends = [effect for effect in effects if effect.kind == "end"]
    if len(creates) != 1 or not uses or len(ends) != 1:
        raise MirContractError("MIR v3 requires one complete loan and recorded branch uses")
    create, end = creates[0], ends[0]
    if (end.join_block_id != join.block_id or
        end.instruction_id != join.instructions[0].instruction_id or
        any(effect.join_block_id is not None for effect in (*creates, *uses))):
        raise MirContractError("MIR v3 loan end must anchor to join-block entry")
    if any(effect.reference_binding_id != reference.source_binding_id or
           effect.origin_binding_id != create.origin_binding_id for effect in effects):
        raise MirContractError("MIR v3 loan identities differ")
    owner = locals_by_binding.get(create.origin_binding_id)
    if owner is None or owner.ownership == "local_reference":
        raise MirContractError("MIR v3 loan origin is unknown")
    owned_bindings = {local.local_id for local in function.locals
                      if local.ownership == "owned" and local.source_binding_id is not None}
    if owned_bindings - {owner.local_id}:
        raise MirContractError("MIR v3 cannot prove another owned source binding")
    if any(instruction.kind == "copy" and (
        instruction.result in owned_bindings or
        any(operand in owned_bindings for operand in instruction.operands))
           for block in function.blocks for instruction in block.instructions):
        raise MirContractError("MIR v3 cannot copy an owned local")
    entry_by_id = {instruction.instruction_id: instruction for instruction in entry.instructions}
    borrow = entry_by_id.get(create.instruction_id)
    if (borrow is None or borrow.kind != "borrow" or borrow.result != reference.local_id
        or borrow.operands != (owner.local_id,)):
        raise MirContractError("MIR v3 loan creation must match entry borrow")
    if owner.local_id in owned_bindings:
        initializations = [instruction for instruction in entry.instructions
                           if instruction.result == owner.local_id and instruction.kind == "move"
                           and instruction.instruction_id < create.instruction_id]
        cleanup = [instruction for instruction in join.instructions
                   if instruction.kind in {"drop", "move"} and
                   owner.local_id in instruction.operands]
        if len(initializations) != 1 or len(cleanup) != 1:
            raise MirContractError("MIR v3 owned origin requires one initialization and cleanup")
        if any(owner.local_id in instruction.operands for instruction in
               join.instructions if instruction.instruction_id > cleanup[0].instruction_id):
            raise MirContractError("MIR v3 owned origin used after cleanup")
    arm_instructions = {instruction.instruction_id: instruction
                        for arm in (then_arm, else_arm) for instruction in arm.instructions}
    recorded_uses = set()
    for effect in uses:
        instruction = arm_instructions.get(effect.instruction_id)
        if instruction is None or reference.local_id not in instruction.operands:
            raise MirContractError("MIR v3 use must read the reference in an if arm")
        if effect.instruction_id in recorded_uses:
            raise MirContractError("MIR v3 duplicates a reference use")
        recorded_uses.add(effect.instruction_id)
    previous = (-1, -1)
    rank = {"create": 0, "use": 1, "end": 2}
    for effect in effects:
        key = (effect.instruction_id, rank[effect.kind])
        if key <= previous:
            raise MirContractError("MIR v3 loan effects are not deterministically ordered")
        previous = key
    if not create.instruction_id < min(recorded_uses) <= max(recorded_uses) < end.instruction_id:
        raise MirContractError("MIR v3 loan effects cross the join out of order")
    for block in function.blocks:
        if reference.local_id in block.terminator.operands:
            raise MirContractError("MIR v3 local reference escapes through a terminator")
        for instruction in block.instructions:
            if (reference.local_id in instruction.operands and
                instruction.instruction_id not in recorded_uses):
                raise MirContractError("MIR v3 reference use lacks an explicit effect")
            if instruction.result == reference.local_id and instruction.instruction_id != create.instruction_id:
                raise MirContractError("MIR v3 local reference is overwritten")
    for block in (entry, then_arm, else_arm):
        for instruction in block.instructions:
            if block is entry and instruction.instruction_id <= create.instruction_id:
                continue
            if (instruction.kind in {"drop", "move", "deallocate"} and
                owner.local_id in instruction.operands):
                raise MirContractError("MIR v3 owner invalidated before join")
            if instruction.result == owner.local_id:
                raise MirContractError("MIR v3 owner written before join")
            if (instruction.kind in {"store_field", "call"} and
                owner.local_id in instruction.operands):
                raise MirContractError("MIR v3 owner effect before join is unproven")
            if (instruction.kind == "borrow" and instruction.ownership == "mutable_borrow"
                and owner.local_id in instruction.operands):
                raise MirContractError("MIR v3 mutable borrow conflicts with live loan")


def _validate_local_loan_effects(function: MirFunction) -> None:
    if not function.local_loan_effects:
        return
    if len(function.blocks) != 1 or function.blocks[0].terminator.kind != "return":
        raise MirContractError("MIR v2 local loans require proven straight-line control flow")
    instructions = {instruction.instruction_id: instruction for block in function.blocks for instruction in block.instructions}
    ownership_by_local = {local.local_id: local.ownership for local in function.locals}
    for instruction in instructions.values():
        if instruction.kind == "copy" and (
            ownership_by_local.get(instruction.result) == "owned"
            or any(ownership_by_local.get(operand) == "owned" for operand in instruction.operands)
        ):
            raise MirContractError("MIR v2 cannot copy an owned local")
    source_binding_ids = [local.source_binding_id for local in function.locals if local.source_binding_id is not None]
    bindings = set(source_binding_ids)
    references = {local.source_binding_id for local in function.locals if local.ownership == "local_reference"}
    locals_by_binding = {local.source_binding_id: local.local_id for local in function.locals if local.source_binding_id is not None}
    if len(source_binding_ids) != len(bindings):
        raise MirContractError("local loan source binding IDs must be unique")
    active: dict[int, int] = {}
    finished: set[int] = set()
    recorded_uses: set[tuple[int, int]] = set()
    loan_starts: dict[int, int] = {}
    loan_ends: dict[int, int] = {}
    loan_origins: dict[int, int] = {}
    previous = (-1, -1, -1)
    rank = {"create": 0, "use": 1, "end": 2}
    for effect in function.local_loan_effects:
        key = (effect.instruction_id, rank[effect.kind], effect.reference_binding_id)
        if key <= previous:
            raise MirContractError("local loan effects must be deterministically ordered")
        previous = key
        if effect.instruction_id not in instructions:
            raise MirContractError("local loan effect references an unknown instruction")
        if effect.reference_binding_id not in bindings or effect.origin_binding_id not in bindings:
            raise MirContractError("local loan effect references an unknown source binding")
        if effect.reference_binding_id not in references:
            raise MirContractError("local loan effect requires a local-reference binding")
        if effect.origin_binding_id in references:
            raise MirContractError("local loan cannot originate from another local reference")
        if effect.kind == "create":
            instruction = instructions[effect.instruction_id]
            if (instruction.kind != "borrow"
                or instruction.result != locals_by_binding[effect.reference_binding_id]
                or instruction.operands != (locals_by_binding[effect.origin_binding_id],)):
                raise MirContractError("local loan creation must match a borrow instruction")
            if effect.reference_binding_id in active or effect.reference_binding_id in finished:
                raise MirContractError("duplicate local loan creation")
            active[effect.reference_binding_id] = effect.origin_binding_id
            loan_starts[effect.reference_binding_id] = effect.instruction_id
            loan_origins[effect.reference_binding_id] = locals_by_binding[effect.origin_binding_id]
        elif active.get(effect.reference_binding_id) != effect.origin_binding_id:
            raise MirContractError("local loan use/end has no matching active origin")
        elif effect.kind == "use" and locals_by_binding[effect.reference_binding_id] not in instructions[effect.instruction_id].operands:
            raise MirContractError("local loan use must read the reference local")
        elif effect.kind == "use":
            recorded_uses.add((effect.instruction_id, effect.reference_binding_id))
        elif effect.kind == "end":
            del active[effect.reference_binding_id]
            finished.add(effect.reference_binding_id)
            loan_ends[effect.reference_binding_id] = effect.instruction_id
    if active:
        raise MirContractError("local loan missing end effect")
    if references != finished:
        raise MirContractError("every local reference requires one complete loan")
    for reference, start in loan_starts.items():
        owner_local = loan_origins[reference]
        end = loan_ends[reference]
        for instruction in instructions.values():
            if not start < instruction.instruction_id <= end:
                continue
            if instruction.kind in {"drop", "move", "deallocate"} and owner_local in instruction.operands:
                raise MirContractError("owner resource invalidated while local loan is live")
            if instruction.result == owner_local:
                raise MirContractError("owner binding written while local loan is live")
            if instruction.kind == "store_field" and instruction.operands and instruction.operands[0] == owner_local:
                raise MirContractError("owner field written while local loan is live")
            if instruction.kind == "call" and owner_local in instruction.operands:
                raise MirContractError("unproven owner call while local loan is live")
            if (instruction.kind == "borrow" and instruction.ownership == "mutable_borrow"
                and owner_local in instruction.operands):
                raise MirContractError("mutable borrow conflicts with live local loan")
    owned_bindings = {
        local.local_id for local in function.locals
        if local.ownership == "owned" and local.source_binding_id is not None
    }
    live_owned: set[int] = {parameter.local_id for parameter in function.parameters
                            if parameter.local_id in owned_bindings}
    for instruction in function.blocks[0].instructions:
        if any(operand in owned_bindings and operand not in live_owned
               for operand in instruction.operands):
            raise MirContractError("owned local used after move or drop")
        consumed = instruction.operands[0] if instruction.kind in {"move", "drop"} and instruction.operands else None
        if consumed in owned_bindings:
            live_owned.remove(consumed)
        if instruction.result in owned_bindings:
            if instruction.kind != "move" or instruction.result in live_owned:
                raise MirContractError("owned local requires one proven move initialization")
            live_owned.add(instruction.result)
    if any(operand in owned_bindings for operand in function.blocks[0].terminator.operands):
        raise MirContractError("owned return requires explicit transfer proof")
    if live_owned:
        raise MirContractError("owned local reaches return without cleanup or transfer")
    reference_by_local = {locals_by_binding[binding]: binding for binding in references}
    for block in function.blocks:
        if any(operand in reference_by_local for operand in block.terminator.operands):
            raise MirContractError("local reference cannot escape through a terminator")
        for instruction in block.instructions:
            for operand in instruction.operands:
                reference = reference_by_local.get(operand)
                if reference is not None and (instruction.instruction_id, reference) not in recorded_uses:
                    raise MirContractError("local reference use has no explicit loan effect")
            if instruction.result in reference_by_local and instruction.kind != "borrow":
                raise MirContractError("local reference cannot be overwritten")


def _validate_executable(
    locals_: tuple[MirLocal, ...], blocks: tuple[MirBlock, ...], entry_block: int
) -> None:
    local_ids = [local.local_id for local in locals_]
    block_ids = [block.block_id for block in blocks]
    instruction_ids = [instruction.instruction_id for block in blocks for instruction in block.instructions]
    if len(set(local_ids)) != len(local_ids):
        raise MirContractError("duplicate MIR local ID")
    if len(set(block_ids)) != len(block_ids):
        raise MirContractError("duplicate MIR block ID")
    if len(set(instruction_ids)) != len(instruction_ids):
        raise MirContractError("duplicate MIR instruction ID")
    local_set = set(local_ids)
    block_set = set(block_ids)
    if entry_block not in block_set:
        raise MirContractError("entry block does not exist")
    for block in blocks:
        previous = -1
        for instruction in block.instructions:
            if instruction.instruction_id <= previous:
                raise MirContractError("instructions within a block must be strictly ordered")
            previous = instruction.instruction_id
            if instruction.result is not None and instruction.result not in local_set:
                raise MirContractError(f"instruction {instruction.instruction_id} writes unknown local {instruction.result}")
            for operand in instruction.operands:
                if operand not in local_set:
                    raise MirContractError(f"instruction {instruction.instruction_id} reads unknown local {operand}")
            if instruction.kind == "binary" and instruction.numeric_policy == "none":
                raise MirContractError("binary instructions require an explicit numeric policy")
            if instruction.kind == "convert" and instruction.conversion_policy == "none":
                raise MirContractError("convert instructions require an explicit conversion policy")
            if instruction.kind == "contract_check" and instruction.contract_kind == "none":
                raise MirContractError("contract checks require an explicit contract kind")
            if instruction.kind == "capability_check" and not instruction.capabilities:
                raise MirContractError("capability checks require at least one capability")
            if instruction.kind in {"move", "borrow", "drop", "deallocate"} and not instruction.operands:
                raise MirContractError(f"{instruction.kind} instructions require an operand")
            if instruction.kind == "print":
                if instruction.result is not None or len(instruction.operands) != 1:
                    raise MirContractError("print instructions require one operand and no result")
            if instruction.kind == "construct":
                if instruction.result is None or not instruction.symbol:
                    raise MirContractError("construct instructions require a result and a symbol")
            if instruction.kind == "load_field":
                if instruction.result is None or len(instruction.operands) != 1 or not instruction.symbol:
                    raise MirContractError("load_field instructions require one operand, a result, and a symbol")
        for operand in block.terminator.operands:
            if operand not in local_set:
                raise MirContractError(f"terminator reads unknown local {operand}")
        for target in block.terminator.targets:
            if target not in block_set:
                raise MirContractError(f"terminator references unknown block {target}")
    _validate_reachable_blocks(blocks, entry_block)


def _validate_reachable(function: MirFunction) -> None:
    _validate_reachable_blocks(function.blocks, function.entry_block)


def _validate_reachable_blocks(blocks: tuple[MirBlock, ...], entry_block: int) -> None:
    by_id = {block.block_id: block for block in blocks}
    reachable: set[int] = set()
    pending = [entry_block]
    while pending:
        block_id = pending.pop()
        if block_id in reachable:
            continue
        reachable.add(block_id)
        pending.extend(by_id[block_id].terminator.targets)
    if reachable != set(by_id):
        missing = sorted(set(by_id) - reachable)
        raise MirContractError(f"unreachable MIR blocks: {missing}")


def canonical_mir_json(module: MirModule) -> str:
    return json.dumps(module.to_data(), sort_keys=True, separators=(",", ":"))


def _parse_span(data: object | None) -> SourceSpan | None:
    if data is None:
        return None
    if not isinstance(data, list) or len(data) != 2 or not all(isinstance(value, int) for value in data):
        raise MirContractError("MIR spans must be [start, length]")
    return SourceSpan(data[0], data[1])


def parse_mir_type(data: object) -> MirType:
    if not isinstance(data, Mapping):
        raise MirContractError("MIR type must be an object")
    name = data.get("name")
    arguments = data.get("arguments", [])
    if not isinstance(name, str) or not name:
        raise MirContractError("MIR type name must be non-empty")
    if not isinstance(arguments, list):
        raise MirContractError("MIR type arguments must be a list")
    return MirType(name, tuple(parse_mir_type(argument) for argument in arguments))


def _validate_v2_type(data: object) -> None:
    if not isinstance(data, Mapping):
        raise MirContractError("MIR type must be an object")
    _require_v2_keys(data, {"name", "arguments"}, {"arguments"})
    arguments = data.get("arguments", [])
    if not isinstance(arguments, list):
        raise MirContractError("MIR type arguments must be a list")
    for argument in arguments:
        _validate_v2_type(argument)


def _validate_v2_executable(data: Mapping[str, object]) -> None:
    locals_data = data.get("locals")
    blocks_data = data.get("blocks")
    if not isinstance(locals_data, list) or not isinstance(blocks_data, list):
        raise MirContractError("locals and blocks must be lists")
    for local in locals_data:
        if not isinstance(local, Mapping):
            raise MirContractError("local entries must be objects")
        _require_v2_keys(local, {"id", "name", "type", "mutable", "ownership", "source_binding_id"}, {"source_binding_id"})
        _validate_v2_type(local.get("type"))
    for block in blocks_data:
        if not isinstance(block, Mapping):
            raise MirContractError("block entries must be objects")
        _require_v2_keys(block, {"id", "instructions", "terminator"})
        instructions = block.get("instructions")
        if not isinstance(instructions, list):
            raise MirContractError("block instructions must be a list")
        for instruction in instructions:
            if not isinstance(instruction, Mapping):
                raise MirContractError("instruction entries must be objects")
            _require_v2_keys(instruction, {"id", "kind", "operands", "ownership", "numeric_policy", "conversion_policy", "contract_kind", "result", "symbol", "value", "span", "capabilities", "specialization"}, {"result", "symbol", "value", "span", "capabilities", "specialization"})
            specialization = instruction.get("specialization", [])
            if not isinstance(specialization, list):
                raise MirContractError("instruction specialization must be a type list")
            for argument in specialization:
                _validate_v2_type(argument)
        terminator = block.get("terminator")
        if not isinstance(terminator, Mapping):
            raise MirContractError("terminator must be an object")
        _require_v2_keys(terminator, {"kind", "operands", "targets", "cases", "span"}, {"cases", "span"})


def _parse_executable(
    raw_executable: Mapping[str, object], label: str
) -> tuple[tuple[MirLocal, ...], tuple[MirBlock, ...], int]:
    locals_data = raw_executable.get("locals")
    blocks_data = raw_executable.get("blocks")
    if not isinstance(locals_data, list) or not isinstance(blocks_data, list):
        raise MirContractError(f"{label} locals and blocks must be lists")
    locals_: list[MirLocal] = []
    for raw in locals_data:
        if not isinstance(raw, Mapping):
            raise MirContractError("local entries must be objects")
        source_binding = raw.get("source_binding_id")
        locals_.append(MirLocal(
            int(raw.get("id", -1)), str(raw.get("name", "")), parse_mir_type(raw.get("type")),
            bool(raw.get("mutable", False)), str(raw.get("ownership", "value")),
            None if source_binding is None else int(source_binding),
        ))
    blocks: list[MirBlock] = []
    for raw_block in blocks_data:
        if not isinstance(raw_block, Mapping):
            raise MirContractError("block entries must be objects")
        instructions_data = raw_block.get("instructions")
        terminator_data = raw_block.get("terminator")
        if not isinstance(instructions_data, list) or not isinstance(terminator_data, Mapping):
            raise MirContractError("blocks require instruction lists and terminator objects")
        instructions: list[MirInstruction] = []
        for raw in instructions_data:
            if not isinstance(raw, Mapping):
                raise MirContractError("instruction entries must be objects")
            operands = raw.get("operands", [])
            caps = raw.get("capabilities", [])
            specialization = raw.get("specialization", [])
            if not isinstance(operands, list) or not all(isinstance(value, int) for value in operands):
                raise MirContractError("instruction operands must be integer lists")
            if not isinstance(caps, list) or not all(isinstance(value, str) for value in caps):
                raise MirContractError("instruction capabilities must be string lists")
            if not isinstance(specialization, list):
                raise MirContractError("instruction specialization must be a type list")
            result = raw.get("result")
            instructions.append(MirInstruction(
                int(raw.get("id", -1)), str(raw.get("kind", "")),
                None if result is None else int(result), tuple(operands),
                raw.get("symbol") if isinstance(raw.get("symbol"), str) else None,
                raw.get("value"), _parse_span(raw.get("span")), str(raw.get("ownership", "none")),
                str(raw.get("numeric_policy", "none")), str(raw.get("conversion_policy", "none")),
                str(raw.get("contract_kind", "none")), tuple(caps),
                tuple(parse_mir_type(argument) for argument in specialization),
            ))
        term_operands = terminator_data.get("operands", [])
        targets = terminator_data.get("targets", [])
        cases = terminator_data.get("cases", [])
        if not all(isinstance(values, list) and all(isinstance(value, int) for value in values) for values in (term_operands, targets, cases)):
            raise MirContractError("terminator operands, targets, and cases must be integer lists")
        terminator = MirTerminator(
            str(terminator_data.get("kind", "")), tuple(term_operands), tuple(targets), tuple(cases),
            _parse_span(terminator_data.get("span")),
        )
        blocks.append(MirBlock(int(raw_block.get("id", -1)), tuple(instructions), terminator))
    return tuple(locals_), tuple(blocks), int(raw_executable.get("entry_block", -1))


def parse_mir(data: Mapping[str, object]) -> MirModule:
    schema = data.get("schema")
    if schema not in {MIR_SCHEMA, LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
        raise MirContractError(f"expected MIR schema {MIR_SCHEMA!r}")
    if schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
        _require_v2_keys(data, {"schema", "name", "functions", "destructors"}, {"destructors"})
    name = data.get("name")
    functions_data = data.get("functions")
    if not isinstance(name, str) or not name:
        raise MirContractError("module name must be non-empty")
    if not isinstance(functions_data, list):
        raise MirContractError("functions must be a list")
    destructors_data = data.get("destructors", [])
    if not isinstance(destructors_data, list):
        raise MirContractError("destructors must be a list")
    functions: list[MirFunction] = []
    for raw_function in functions_data:
        if not isinstance(raw_function, Mapping):
            raise MirContractError("function entries must be objects")
        if schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
            allowed = {"name", "return_type", "locals", "blocks", "entry_block", "capabilities", "parameters", "return_mode", "borrowed_origin", "exported", "local_loan_effects"}
            if schema == PATH_LOAN_MIR_SCHEMA:
                allowed.add("path_loan_ends")
            _require_v2_keys(raw_function, allowed,
                             {"parameters", "return_mode", "borrowed_origin", "exported", "local_loan_effects", "path_loan_ends"})
            _validate_v2_type(raw_function.get("return_type"))
            _validate_v2_executable(raw_function)
        elif "local_loan_effects" in raw_function:
            raise MirContractError("MIR v1 cannot contain local loan effects")
        capabilities = raw_function.get("capabilities", [])
        if not isinstance(capabilities, list) or not all(isinstance(value, str) for value in capabilities):
            raise MirContractError("function capabilities must be strings")
        locals_, blocks, entry_block = _parse_executable(raw_function, "function")
        parameters_data = raw_function.get("parameters", [])
        if not isinstance(parameters_data, list):
            raise MirContractError("function parameters must be a list")
        parameters: list[MirParameter] = []
        for raw_parameter in parameters_data:
            if not isinstance(raw_parameter, Mapping):
                raise MirContractError("function parameter entries must be objects")
            if schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
                _require_v2_keys(raw_parameter, {"local", "mode"})
            parameters.append(MirParameter(
                int(raw_parameter.get("local", -1)), str(raw_parameter.get("mode", "value"))
            ))
        raw_origin = raw_function.get("borrowed_origin")
        effects: list[MirLocalLoanEffect] = []
        if schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
            raw_effects = raw_function.get("local_loan_effects", [])
            if not isinstance(raw_effects, list):
                raise MirContractError("local loan effects must be a list")
            for raw_effect in raw_effects:
                if not isinstance(raw_effect, Mapping):
                    raise MirContractError("local loan effects must be objects")
                allowed = {"kind", "instruction_id", "reference_binding_id", "origin_binding_id", "permission", "span"}
                if schema == IF_LOAN_MIR_SCHEMA:
                    allowed.add("join_block_id")
                _require_v2_keys(raw_effect, allowed, {"join_block_id"} if schema == IF_LOAN_MIR_SCHEMA else frozenset())
                ids = (raw_effect["instruction_id"], raw_effect["reference_binding_id"], raw_effect["origin_binding_id"])
                if any(type(value) is not int for value in ids):
                    raise MirContractError("local loan effect IDs must be integers")
                span = _parse_span(raw_effect["span"])
                if span is None:
                    raise MirContractError("local loan effect requires a source span")
                join_block = raw_effect.get("join_block_id")
                if join_block is not None and type(join_block) is not int:
                    raise MirContractError("MIR v3 join block ID must be an integer")
                effects.append(MirLocalLoanEffect(raw_effect["kind"], *ids, span,
                                                  raw_effect["permission"], join_block))
        path_ends: list[MirPathLoanEnd] = []
        if schema == PATH_LOAN_MIR_SCHEMA:
            raw_ends = raw_function.get("path_loan_ends")
            if raw_ends is not None and (not isinstance(raw_ends, list) or len(raw_ends) != 2):
                raise MirContractError("MIR v4 path loan ends require exactly two records")
            if raw_ends is None:
                raw_ends = []
            for raw_end in raw_ends:
                if not isinstance(raw_end, Mapping):
                    raise MirContractError("path loan ends must be objects")
                _require_v2_keys(raw_end, {"reference_binding_id", "origin_binding_id", "arm_block_id",
                                           "boundary", "span", "instruction_id"}, {"instruction_id"})
                ids = (raw_end["reference_binding_id"], raw_end["origin_binding_id"],
                       raw_end["arm_block_id"])
                if any(type(value) is not int for value in ids):
                    raise MirContractError("path loan end IDs must be integers")
                instruction_id = raw_end.get("instruction_id")
                if instruction_id is not None and type(instruction_id) is not int:
                    raise MirContractError("path loan end instruction ID must be an integer")
                end_span = _parse_span(raw_end["span"])
                if end_span is None:
                    raise MirContractError("path loan end requires a source span")
                path_ends.append(MirPathLoanEnd(*ids, raw_end["boundary"], end_span,
                                                 instruction_id))
        functions.append(MirFunction(
            str(raw_function.get("name", "")), parse_mir_type(raw_function.get("return_type")),
            locals_, blocks, entry_block, tuple(capabilities), tuple(parameters),
            str(raw_function.get("return_mode", "value")),
            None if raw_origin is None else int(raw_origin),
            bool(raw_function.get("exported", False)),
            tuple(effects),
            tuple(path_ends),
        ))
    destructors: list[MirDestructor] = []
    for raw_destructor in destructors_data:
        if not isinstance(raw_destructor, Mapping):
            raise MirContractError("destructor entries must be objects")
        if schema in {LOCAL_LOAN_MIR_SCHEMA, IF_LOAN_MIR_SCHEMA, PATH_LOAN_MIR_SCHEMA}:
            _require_v2_keys(raw_destructor, {"target", "locals", "blocks", "entry_block"})
            _validate_v2_type(raw_destructor.get("target"))
            _validate_v2_executable(raw_destructor)
        locals_, blocks, entry_block = _parse_executable(raw_destructor, "destructor")
        destructors.append(MirDestructor(
            parse_mir_type(raw_destructor.get("target")), locals_, blocks, entry_block,
        ))
    return MirModule(name, tuple(functions), schema, tuple(destructors))


def _require_v2_keys(data: Mapping[str, object], allowed: set[str], optional: set[str] = frozenset()) -> None:
    if set(data) - allowed or (allowed - optional) - set(data):
        raise MirContractError("MIR v2 contains unknown or missing semantic fields")


def load_mir_json(text: str) -> MirModule:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise MirContractError(f"invalid MIR JSON: {error}") from error
    if not isinstance(data, Mapping):
        raise MirContractError("MIR root must be an object")
    return parse_mir(data)
