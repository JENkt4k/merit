"""Versioned, backend-neutral HIR contract for Merit bootstrap comparison.

This module defines the semantic interchange boundary after AST lowering and
before MIR construction.  It is intentionally independent of parser records,
Python object identity, allocation addresses, and backend-specific details.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Iterable, Mapping, Sequence

HIR_SCHEMA = "bootstrap-hir-v1"
LOCAL_LOAN_HIR_SCHEMA = "bootstrap-hir-v2"
IF_LOAN_HIR_SCHEMA = "bootstrap-hir-v3"
PATH_LOAN_HIR_SCHEMA = "bootstrap-hir-v4"

NODE_KINDS = frozenset({
    "module", "function", "parameter", "block", "let", "assign", "return",
    "if", "while", "match", "match_arm", "call", "field", "constructor", "print",
    "identifier", "literal", "binary", "conversion", "contract_check",
    "capability_scope", "drop", "move", "borrow", "invalid",
})
OWNERSHIP_MODES = frozenset({"value", "owned", "borrowed", "mutable_borrow", "moved", "none", "local_reference"})
CONVERSION_POLICIES = frozenset({"exact", "checked", "round", "truncate", "reinterpret", "none"})
NUMERIC_POLICIES = frozenset({"exact", "checked", "wrapping", "saturating", "floating", "none"})


class HirContractError(ValueError):
    """Raised when HIR violates ``bootstrap-hir-v1``."""


@dataclass(frozen=True, slots=True)
class SourceSpan:
    start: int
    length: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.length < 0:
            raise HirContractError("source spans must be non-negative")

    def to_data(self) -> list[int]:
        return [self.start, self.length]


@dataclass(frozen=True, slots=True)
class HirType:
    name: str
    arguments: tuple["HirType", ...] = ()

    def __post_init__(self) -> None:
        if not self.name:
            raise HirContractError("HIR type name must be non-empty")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {"name": self.name}
        if self.arguments:
            data["arguments"] = [argument.to_data() for argument in self.arguments]
        return data


@dataclass(frozen=True, slots=True)
class HirBinding:
    binding_id: int
    name: str
    type: HirType
    mutable: bool = False
    ownership: str = "value"
    span: SourceSpan | None = None

    def __post_init__(self) -> None:
        if self.binding_id < 0:
            raise HirContractError("binding IDs must be non-negative")
        if not self.name:
            raise HirContractError("binding names must be non-empty")
        if self.ownership not in OWNERSHIP_MODES:
            raise HirContractError(f"unknown ownership mode: {self.ownership}")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "id": self.binding_id,
            "name": self.name,
            "type": self.type.to_data(),
            "mutable": self.mutable,
            "ownership": self.ownership,
        }
        if self.span is not None:
            data["span"] = self.span.to_data()
        return data


@dataclass(frozen=True, slots=True)
class HirLocalLoan:
    """Source-established identity of one immutable function-local reference."""

    reference_binding_id: int
    origin_binding_id: int
    span: SourceSpan
    permission: str = "shared_read"

    def __post_init__(self) -> None:
        if self.reference_binding_id < 0 or self.origin_binding_id < 0:
            raise HirContractError("local loan binding IDs must be non-negative")
        if self.span.length == 0:
            raise HirContractError("local loan requires a non-empty source span")
        if self.reference_binding_id == self.origin_binding_id:
            raise HirContractError("local loan cannot originate from itself")
        if self.permission != "shared_read":
            raise HirContractError("unknown local loan permission")

    def to_data(self) -> dict[str, object]:
        return {
            "reference_binding_id": self.reference_binding_id,
            "origin_binding_id": self.origin_binding_id,
            "permission": self.permission,
            "span": self.span.to_data(),
        }


@dataclass(frozen=True, slots=True)
class HirPathLoanEnd:
    """One branch-local end of an immutable loan in HIR v4."""

    reference_binding_id: int
    origin_binding_id: int
    arm_block_id: int
    boundary: str
    span: SourceSpan
    after_node_id: int | None = None

    def __post_init__(self) -> None:
        if min(self.reference_binding_id, self.origin_binding_id, self.arm_block_id) < 0:
            raise HirContractError("path loan end IDs must be non-negative")
        if self.boundary not in {"arm_entry", "after_instruction"}:
            raise HirContractError("unknown path loan end boundary")
        if (self.boundary == "arm_entry") != (self.after_node_id is None):
            raise HirContractError("path loan end anchor does not match its boundary")
        if self.after_node_id is not None and self.after_node_id < 0:
            raise HirContractError("path loan end node ID must be non-negative")
        if self.span.length == 0:
            raise HirContractError("path loan end requires a non-empty source span")

    def to_data(self) -> dict[str, object]:
        data = {
            "reference_binding_id": self.reference_binding_id,
            "origin_binding_id": self.origin_binding_id,
            "arm_block_id": self.arm_block_id,
            "boundary": self.boundary,
            "span": self.span.to_data(),
        }
        if self.after_node_id is not None:
            data["after_node_id"] = self.after_node_id
        return data


@dataclass(frozen=True, slots=True)
class HirNode:
    node_id: int
    kind: str
    type: HirType
    children: tuple[int, ...] = ()
    span: SourceSpan | None = None
    binding_id: int | None = None
    symbol: str | None = None
    value: object | None = None
    ownership: str = "none"
    numeric_policy: str = "none"
    conversion_policy: str = "none"
    capabilities: tuple[str, ...] = ()
    generic_arguments: tuple[HirType, ...] = ()

    def __post_init__(self) -> None:
        if self.node_id < 0:
            raise HirContractError("node IDs must be non-negative")
        if self.kind not in NODE_KINDS:
            raise HirContractError(f"unknown HIR node kind: {self.kind}")
        if self.binding_id is not None and self.binding_id < 0:
            raise HirContractError("binding references must be non-negative")
        if self.ownership not in OWNERSHIP_MODES:
            raise HirContractError(f"unknown ownership mode: {self.ownership}")
        if self.numeric_policy not in NUMERIC_POLICIES:
            raise HirContractError(f"unknown numeric policy: {self.numeric_policy}")
        if self.conversion_policy not in CONVERSION_POLICIES:
            raise HirContractError(f"unknown conversion policy: {self.conversion_policy}")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise HirContractError("capability requirements must be unique")
        if any(not capability for capability in self.capabilities):
            raise HirContractError("capability names must be non-empty")
        if self.generic_arguments and self.kind != "call":
            raise HirContractError("generic arguments are only valid on call nodes")

    def to_data(self) -> dict[str, object]:
        data: dict[str, object] = {
            "id": self.node_id,
            "kind": self.kind,
            "type": self.type.to_data(),
            "children": list(self.children),
            "ownership": self.ownership,
            "numeric_policy": self.numeric_policy,
            "conversion_policy": self.conversion_policy,
        }
        if self.span is not None:
            data["span"] = self.span.to_data()
        if self.binding_id is not None:
            data["binding_id"] = self.binding_id
        if self.symbol is not None:
            data["symbol"] = self.symbol
        if self.value is not None:
            data["value"] = self.value
        if self.capabilities:
            data["capabilities"] = list(self.capabilities)
        if self.generic_arguments:
            data["generic_arguments"] = [argument.to_data() for argument in self.generic_arguments]
        return data


@dataclass(frozen=True, slots=True)
class HirModule:
    name: str
    bindings: tuple[HirBinding, ...]
    nodes: tuple[HirNode, ...]
    roots: tuple[int, ...]
    schema: str = HIR_SCHEMA
    local_loans: tuple[HirLocalLoan, ...] = ()
    path_loan_ends: tuple[HirPathLoanEnd, ...] = ()

    def __post_init__(self) -> None:
        if self.schema not in {HIR_SCHEMA, LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
            raise HirContractError(f"unsupported HIR schema {self.schema!r}")
        if bool(self.local_loans) != (self.schema in {LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}):
            raise HirContractError("versioned local-loan HIR requires loans; HIR v1 cannot contain them")
        if bool(self.path_loan_ends) != (self.schema == PATH_LOAN_HIR_SCHEMA):
            raise HirContractError("HIR v4 requires path ends; older HIR forbids them")
        if not self.name:
            raise HirContractError("module name must be non-empty")
        _validate_module(self)

    def to_data(self) -> dict[str, object]:
        data = {
            "schema": self.schema,
            "name": self.name,
            "bindings": [binding.to_data() for binding in self.bindings],
            "nodes": [node.to_data() for node in self.nodes],
            "roots": list(self.roots),
        }
        if self.local_loans:
            data["local_loans"] = [loan.to_data() for loan in self.local_loans]
        if self.path_loan_ends:
            data["path_loan_ends"] = [end.to_data() for end in self.path_loan_ends]
        return data


def _validate_module(module: HirModule) -> None:
    if module.local_loans:
        control_nodes = [node for node in module.nodes if node.kind in {"if", "while", "match"}]
        if module.schema == LOCAL_LOAN_HIR_SCHEMA and control_nodes:
            raise HirContractError("HIR v2 local loans require straight-line control flow")
        if module.schema in {IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA} and (
            len(module.local_loans) != 1 or len(control_nodes) != 1 or control_nodes[0].kind != "if"
        ):
            raise HirContractError("if-loan HIR requires one local loan and one if join")
        if module.schema in {IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
            by_id = {node.node_id: node for node in module.nodes}
            branch = control_nodes[0]
            if (len(branch.children) != 3 or
                any(by_id.get(child) is None for child in branch.children) or
                any(by_id[child].kind != "block" for child in branch.children[1:])):
                raise HirContractError("HIR v3 if requires two explicit arm blocks")
            reachable: set[int] = set()
            pending = list(module.roots)
            while pending:
                node_id = pending.pop()
                if node_id not in by_id or node_id in reachable:
                    continue
                reachable.add(node_id)
                pending.extend(by_id[node_id].children)
            if reachable != set(by_id):
                raise HirContractError("HIR v3 contains unreachable semantic nodes")
    binding_ids = [binding.binding_id for binding in module.bindings]
    if len(set(binding_ids)) != len(binding_ids):
        raise HirContractError("duplicate HIR binding ID")
    node_ids = [node.node_id for node in module.nodes]
    if len(set(node_ids)) != len(node_ids):
        raise HirContractError("duplicate HIR node ID")

    binding_set = set(binding_ids)
    binding_by_id = {binding.binding_id: binding for binding in module.bindings}
    if module.schema == HIR_SCHEMA and (any(binding.ownership == "local_reference" for binding in module.bindings)
                                       or any(node.ownership == "local_reference" for node in module.nodes)):
        raise HirContractError("HIR v1 cannot contain local references")
    previous_reference = -1
    for loan in module.local_loans:
        if loan.reference_binding_id <= previous_reference:
            raise HirContractError("local loans require unique ascending reference binding IDs")
        previous_reference = loan.reference_binding_id
        if loan.reference_binding_id not in binding_set or loan.origin_binding_id not in binding_set:
            raise HirContractError("local loan references an unknown binding")
        if binding_by_id[loan.reference_binding_id].mutable:
            raise HirContractError("local reference binding must be immutable")
        if binding_by_id[loan.reference_binding_id].ownership != "local_reference":
            raise HirContractError("local loan requires a local-reference binding")
        if binding_by_id[loan.origin_binding_id].ownership == "local_reference":
            raise HirContractError("local loan cannot originate from another local reference")
        if binding_by_id[loan.reference_binding_id].type != binding_by_id[loan.origin_binding_id].type:
            raise HirContractError("local loan reference and origin types differ")
    node_set = set(node_ids)
    for root in module.roots:
        if root not in node_set:
            raise HirContractError(f"unknown root node ID: {root}")
    for node in module.nodes:
        if module.schema == HIR_SCHEMA and node.kind == "print":
            raise HirContractError("HIR v1 cannot contain RM1 print statements")
        for child in node.children:
            if child not in node_set:
                raise HirContractError(f"node {node.node_id} references unknown child {child}")
            if child >= node.node_id:
                raise HirContractError("HIR nodes must use deterministic postorder child references")
        if node.binding_id is not None and node.binding_id not in binding_set:
            raise HirContractError(
                f"node {node.node_id} references unknown binding {node.binding_id}"
            )
        if node.kind in {"identifier", "let", "assign", "parameter", "move", "borrow", "drop"}:
            if node.binding_id is None:
                raise HirContractError(f"{node.kind} node requires a binding ID")
        if node.kind == "conversion" and node.conversion_policy == "none":
            raise HirContractError("conversion nodes require an explicit conversion policy")
        if node.kind == "binary" and node.numeric_policy == "none":
            raise HirContractError("binary nodes require an explicit numeric policy")
        if node.kind == "capability_scope" and not node.capabilities:
            raise HirContractError("capability scopes require at least one capability")

    _validate_acyclic(module.nodes)
    if module.schema == PATH_LOAN_HIR_SCHEMA:
        by_id = {node.node_id: node for node in module.nodes}
        branch = next(node for node in module.nodes if node.kind == "if")
        _validate_path_loan_ends(module, branch, by_id)


def _validate_path_loan_ends(module: HirModule, branch: HirNode,
                             by_id: Mapping[int, HirNode]) -> None:
    loan = module.local_loans[0]
    arms = (by_id[branch.children[1]], by_id[branch.children[2]])
    if len(module.path_loan_ends) != 2:
        raise HirContractError("HIR v4 requires exactly one path end per if arm")
    if tuple(end.arm_block_id for end in module.path_loan_ends) != tuple(arm.node_id for arm in arms):
        raise HirContractError("HIR v4 path ends must follow then/else arm order")
    if any(end.reference_binding_id != loan.reference_binding_id or
           end.origin_binding_id != loan.origin_binding_id for end in module.path_loan_ends):
        raise HirContractError("HIR v4 path end loan identity differs")

    def reads_reference(node_id: int) -> bool:
        node = by_id[node_id]
        return ((node.kind == "identifier" and node.binding_id == loan.reference_binding_id)
                or any(reads_reference(child) for child in node.children))

    def pure_scalar(node_id: int) -> bool:
        node = by_id[node_id]
        if node.type.name != "i32":
            return False
        if node.kind == "literal":
            return type(node.value) is int
        if node.kind == "identifier":
            binding = next((item for item in module.bindings if item.binding_id == node.binding_id), None)
            return bool(binding and binding.type.name == "i32" and binding.ownership == "value")
        if node.kind == "binary" and node.numeric_policy in {"checked", "exact"}:
            return len(node.children) == 2 and all(pure_scalar(child) for child in node.children)
        return False

    writes = 0
    for arm, end in zip(arms, module.path_loan_ends):
        uses = [index for index, statement in enumerate(arm.children)
                if reads_reference(statement)]
        last_use = max(uses, default=-1)
        if last_use < 0:
            if end.boundary != "arm_entry" or end.after_node_id is not None:
                raise HirContractError("HIR v4 unused arm loan must end at arm entry")
        elif end.boundary != "after_instruction" or end.after_node_id != arm.children[last_use]:
            raise HirContractError("HIR v4 path end must follow the arm's final reference use")
        elif end.span != by_id[end.after_node_id].span:
            raise HirContractError("HIR v4 path end span must identify the final use statement")
        for index, statement_id in enumerate(arm.children):
            statement = by_id[statement_id]
            if statement.kind == "assign" and statement.binding_id == loan.origin_binding_id:
                if index <= last_use:
                    raise HirContractError("HIR v4 owner write precedes path final use")
                if len(statement.children) != 1 or not pure_scalar(statement.children[0]):
                    raise HirContractError("HIR v4 owner write requires a pure scalar source")
                writes += 1
            if statement.kind in {"drop", "move"} and statement.binding_id == loan.origin_binding_id:
                raise HirContractError("HIR v4 cannot invalidate the owner inside an arm")
    if not writes:
        raise HirContractError("HIR v4 requires a path-local owner write")
    function = next((by_id[root] for root in module.roots if branch.node_id in by_id[root].children), None)
    if function is None:
        raise HirContractError("HIR v4 if is not in a function body")
    branch_index = function.children.index(branch.node_id)
    if any(reads_reference(statement) for statement in function.children[branch_index + 1:]):
        raise HirContractError("HIR v4 reference use after path end")
    owner = next(binding for binding in module.bindings if binding.binding_id == loan.origin_binding_id)
    if not owner.mutable or owner.type.name != "i32" or owner.ownership != "value":
        raise HirContractError("HIR v4 requires a mutable scalar owner")


def _validate_acyclic(nodes: Sequence[HirNode]) -> None:
    by_id = {node.node_id: node for node in nodes}
    visiting: set[int] = set()
    complete: set[int] = set()

    def visit(node_id: int) -> None:
        if node_id in complete:
            return
        if node_id in visiting:
            raise HirContractError("HIR child graph contains a cycle")
        visiting.add(node_id)
        for child in by_id[node_id].children:
            visit(child)
        visiting.remove(node_id)
        complete.add(node_id)

    for node in nodes:
        visit(node.node_id)


def canonical_hir_json(module: HirModule) -> str:
    """Return deterministic compact JSON for differential comparison."""

    return json.dumps(module.to_data(), sort_keys=True, separators=(",", ":"))


def parse_hir_type(data: object) -> HirType:
    if not isinstance(data, Mapping):
        raise HirContractError("HIR type must be an object")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise HirContractError("HIR type name must be non-empty")
    raw_arguments = data.get("arguments", [])
    if not isinstance(raw_arguments, list):
        raise HirContractError("HIR type arguments must be a list")
    return HirType(name, tuple(parse_hir_type(argument) for argument in raw_arguments))


def _validate_v2_type(data: object) -> None:
    if not isinstance(data, Mapping):
        raise HirContractError("HIR type must be an object")
    _require_keys(data, {"name", "arguments"}, {"arguments"})
    arguments = data.get("arguments", [])
    if not isinstance(arguments, list):
        raise HirContractError("HIR type arguments must be a list")
    for argument in arguments:
        _validate_v2_type(argument)


def _parse_span(data: object | None) -> SourceSpan | None:
    if data is None:
        return None
    if not isinstance(data, list) or len(data) != 2 or not all(isinstance(v, int) for v in data):
        raise HirContractError("HIR spans must be [start, length]")
    return SourceSpan(data[0], data[1])


def parse_hir(data: Mapping[str, object]) -> HirModule:
    schema = data.get("schema")
    if schema not in {HIR_SCHEMA, LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
        if schema is None:
            raise HirContractError(f"expected HIR schema {HIR_SCHEMA!r}")
        raise HirContractError(f"unsupported HIR schema {schema!r}")
    if schema in {LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
        allowed = {"schema", "name", "bindings", "nodes", "roots", "local_loans"}
        if schema == PATH_LOAN_HIR_SCHEMA:
            allowed.add("path_loan_ends")
        _require_keys(data, allowed)
    elif "local_loans" in data:
        raise HirContractError("HIR v1 cannot contain local loan records")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise HirContractError("module name must be non-empty")
    raw_bindings = data.get("bindings")
    raw_nodes = data.get("nodes")
    raw_roots = data.get("roots")
    if not isinstance(raw_bindings, list) or not isinstance(raw_nodes, list) or not isinstance(raw_roots, list):
        raise HirContractError("bindings, nodes, and roots must be lists")

    bindings: list[HirBinding] = []
    for raw in raw_bindings:
        if not isinstance(raw, Mapping):
            raise HirContractError("binding entries must be objects")
        if schema in {LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
            _require_keys(raw, {"id", "name", "type", "mutable", "ownership", "span"}, {"span"})
            _validate_v2_type(raw.get("type"))
        bindings.append(HirBinding(
            int(raw.get("id", -1)),
            str(raw.get("name", "")),
            parse_hir_type(raw.get("type")),
            bool(raw.get("mutable", False)),
            str(raw.get("ownership", "value")),
            _parse_span(raw.get("span")),
        ))

    nodes: list[HirNode] = []
    for raw in raw_nodes:
        if not isinstance(raw, Mapping):
            raise HirContractError("node entries must be objects")
        if schema in {LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
            _require_keys(raw, {"id", "kind", "type", "children", "span", "binding_id", "symbol", "value", "ownership", "numeric_policy", "conversion_policy", "capabilities", "generic_arguments"}, {"children", "span", "binding_id", "symbol", "value", "numeric_policy", "conversion_policy", "capabilities", "generic_arguments"})
            _validate_v2_type(raw.get("type"))
            raw_arguments = raw.get("generic_arguments", [])
            if not isinstance(raw_arguments, list):
                raise HirContractError("node generic arguments must be type lists")
            for argument in raw_arguments:
                _validate_v2_type(argument)
        raw_children = raw.get("children", [])
        raw_capabilities = raw.get("capabilities", [])
        raw_generic_arguments = raw.get("generic_arguments", [])
        if not isinstance(raw_children, list) or not all(isinstance(v, int) for v in raw_children):
            raise HirContractError("node children must be integer lists")
        if not isinstance(raw_capabilities, list) or not all(isinstance(v, str) for v in raw_capabilities):
            raise HirContractError("node capabilities must be string lists")
        if not isinstance(raw_generic_arguments, list):
            raise HirContractError("node generic arguments must be type lists")
        binding_id = raw.get("binding_id")
        nodes.append(HirNode(
            int(raw.get("id", -1)),
            str(raw.get("kind", "")),
            parse_hir_type(raw.get("type")),
            tuple(raw_children),
            _parse_span(raw.get("span")),
            None if binding_id is None else int(binding_id),
            raw.get("symbol") if isinstance(raw.get("symbol"), str) else None,
            raw.get("value"),
            str(raw.get("ownership", "none")),
            str(raw.get("numeric_policy", "none")),
            str(raw.get("conversion_policy", "none")),
            tuple(raw_capabilities),
            tuple(parse_hir_type(argument) for argument in raw_generic_arguments),
        ))
    if not all(isinstance(root, int) for root in raw_roots):
        raise HirContractError("roots must be integer node IDs")
    loans: list[HirLocalLoan] = []
    if schema in {LOCAL_LOAN_HIR_SCHEMA, IF_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA}:
        raw_loans = data.get("local_loans")
        if not isinstance(raw_loans, list) or not raw_loans:
            raise HirContractError("HIR v2 requires a non-empty local_loans list")
        for raw in raw_loans:
            if not isinstance(raw, Mapping):
                raise HirContractError("local loan entries must be objects")
            _require_keys(raw, {"reference_binding_id", "origin_binding_id", "permission", "span"})
            if type(raw["reference_binding_id"]) is not int or type(raw["origin_binding_id"]) is not int:
                raise HirContractError("local loan binding IDs must be integers")
            span = _parse_span(raw["span"])
            if span is None:
                raise HirContractError("local loan requires a source span")
            loans.append(HirLocalLoan(raw["reference_binding_id"], raw["origin_binding_id"], span, raw["permission"]))
    path_ends: list[HirPathLoanEnd] = []
    if schema == PATH_LOAN_HIR_SCHEMA:
        raw_ends = data.get("path_loan_ends")
        if not isinstance(raw_ends, list) or len(raw_ends) != 2:
            raise HirContractError("HIR v4 requires exactly two path loan ends")
        for raw in raw_ends:
            if not isinstance(raw, Mapping):
                raise HirContractError("path loan ends must be objects")
            _require_keys(raw, {"reference_binding_id", "origin_binding_id", "arm_block_id",
                                "boundary", "span", "after_node_id"}, {"after_node_id"})
            ids = (raw["reference_binding_id"], raw["origin_binding_id"], raw["arm_block_id"])
            if any(type(value) is not int for value in ids):
                raise HirContractError("path loan end IDs must be integers")
            after = raw.get("after_node_id")
            if after is not None and type(after) is not int:
                raise HirContractError("path loan end anchor must be an integer")
            end_span = _parse_span(raw["span"])
            if end_span is None:
                raise HirContractError("path loan end requires a source span")
            path_ends.append(HirPathLoanEnd(*ids, raw["boundary"], end_span, after))
    return HirModule(name, tuple(bindings), tuple(nodes), tuple(raw_roots), schema,
                     tuple(loans), tuple(path_ends))


def _require_keys(data: Mapping[str, object], allowed: set[str], optional: set[str] = frozenset()) -> None:
    if set(data) - allowed or (allowed - optional) - set(data):
        raise HirContractError("HIR v2 contains unknown or missing semantic fields")


def load_hir_json(text: str) -> HirModule:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise HirContractError(f"invalid HIR JSON: {error}") from error
    if not isinstance(data, Mapping):
        raise HirContractError("HIR root must be an object")
    return parse_hir(data)
