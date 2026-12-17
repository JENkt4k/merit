"""Fail-closed, checked-source HIR lowering for straight-line RM1 probes.

This is an oracle-side representation producer. It does not authorize the
replacement driver to accept local references.
"""

from __future__ import annotations

from merit.compiler import Checker, parse

from .hir_contract import (
    IF_LOAN_HIR_SCHEMA, LOCAL_LOAN_HIR_SCHEMA, PATH_LOAN_HIR_SCHEMA,
    HirBinding, HirLocalLoan, HirPathLoanEnd, HirModule, HirNode,
    HirType, SourceSpan,
)


class LocalBorrowSourceHirError(ValueError):
    """Checked source exceeds this bounded representation producer."""


def lower_checked_local_borrow_source_hir(source: str, function_name: str = "main") -> HirModule:
    """Produce canonical v2 HIR from a checked straight-line source function.

    The supported subset is intentionally explicit: integer literals, local
    bindings, direct one-argument calls, and a value return. Other accepted
    source forms must wait for complete source lowering.
    """
    program = parse(source)
    checker = Checker(program).check()
    function = next((item for item in program.functions if item.name == function_name), None)
    if function is None or function.params or function.pre or function.post or function.requires_caps:
        raise LocalBorrowSourceHirError("unsupported RM1 source function contract")
    if function.return_mode != "value":
        raise LocalBorrowSourceHirError("borrowed returns cannot enter local-loan HIR")
    if function.return_type != "i32":
        raise LocalBorrowSourceHirError("unsupported RM1 source return type")
    _, _, path_writes = checker.prove_local_loans(function)

    line_starts = [0]
    for index, character in enumerate(source):
        if character == "\n":
            line_starts.append(index + 1)

    def span(raw) -> SourceSpan:
        position = program.span(raw)
        if position is None or position.line > len(line_starts) or position.end_line > len(line_starts):
            raise LocalBorrowSourceHirError("missing source span")
        start = line_starts[position.line - 1] + position.column - 1
        end = line_starts[position.end_line - 1] + position.end_column - 1
        return SourceSpan(start, end - start)

    bindings: list[HirBinding] = []
    binding_types: dict[int, HirType] = {}
    nodes: list[HirNode] = []
    loans: list[HirLocalLoan] = []
    path_ends: list[HirPathLoanEnd] = []

    def emit(kind: str, type_: HirType, raw, **fields) -> int:
        node_id = len(nodes)
        nodes.append(HirNode(node_id, kind, type_, span=span(raw), **fields))
        return node_id

    def value(raw) -> int:
        node = program.node(raw)
        if node.kind == "number" and node.atom_value.isdigit():
            return emit("literal", HirType("i32"), raw, value=int(node.atom_value))
        if node.kind == "string":
            return emit("literal", HirType("String"), raw, value=node.atom_value)
        if node.kind == "var" and raw.binding_id is not None:
            type_ = binding_types.get(raw.binding_id.serial)
            if type_ is not None:
                return emit("identifier", type_, raw, binding_id=raw.binding_id.serial)
        if node.kind == "struct_init":
            struct = program.structs.get(node.constructed_type)
            if (struct is None or len(struct.fields) != 1
                or struct.fields[0].type_name != "i32"
                or struct.name in program.destructors
                or set(node.field_values) != {struct.fields[0].name}):
                raise LocalBorrowSourceHirError("unsupported RM1 owned aggregate shape")
            field_value = value(node.field_values[struct.fields[0].name])
            if nodes[field_value].type != HirType("i32"):
                raise LocalBorrowSourceHirError("unsupported RM1 aggregate field value")
            return emit("constructor", HirType(struct.name), raw,
                        children=(field_value,), symbol=struct.name)
        if node.kind == "field":
            base = value(node.field_base)
            struct = program.structs.get(nodes[base].type.name)
            if (struct is None or len(struct.fields) != 1
                or struct.fields[0].name != node.field_name
                or struct.fields[0].type_name != "i32"):
                raise LocalBorrowSourceHirError("unsupported RM1 field read")
            return emit("field", HirType("i32"), raw,
                        children=(base,), symbol=node.field_name)
        if node.kind == "call" and len(node.arguments) == 1:
            callee = next((item for item in program.functions if item.name == node.callee_name), None)
            if (callee is not None and callee.return_mode == "value"
                and callee.return_type == "i32" and len(callee.params) == 1
                and callee.params[0].mode == "borrow"):
                argument = value(node.arguments[0])
                if nodes[argument].type.name != callee.params[0].type_name:
                    raise LocalBorrowSourceHirError("borrowed call argument type is not represented")
                return emit("call", HirType("i32"), raw,
                            children=(argument,), symbol=node.callee_name)
        raise LocalBorrowSourceHirError(f"unsupported RM1 source expression: {node.kind}")

    def lower_statement(raw) -> int:
        node = program.node(raw)
        if node.kind in {"let", "local_borrow"}:
            binding = raw.binding_id
            if binding is None:
                raise LocalBorrowSourceHirError("unresolved local binding")
            type_ = HirType(node.declared_type)
            aggregate = program.structs.get(type_.name)
            supported_aggregate = (aggregate is not None and len(aggregate.fields) == 1
                                   and aggregate.fields[0].type_name == "i32"
                                   and aggregate.name not in program.destructors)
            if type_.name not in {"i32", "String"} and not supported_aggregate:
                raise LocalBorrowSourceHirError("unsupported RM1 source binding type")
            binding_types[binding.serial] = type_
            mode = ("local_reference" if node.kind == "local_borrow" else
                    "owned" if type_.name == "String" or supported_aggregate else "value")
            bindings.append(HirBinding(binding.serial, binding.name, type_,
                                       node.mutable if node.kind == "let" else False,
                                       mode, span(raw)))
            if node.kind == "local_borrow":
                origin = node.initializer
                if origin.binding_id is None or origin.binding_id.serial not in binding_types:
                    raise LocalBorrowSourceHirError("unresolved local loan origin")
                origin_id = value(origin)
                borrowed = emit("borrow", type_, origin, children=(origin_id,),
                                binding_id=origin.binding_id.serial, ownership="local_reference")
                loans.append(HirLocalLoan(binding.serial, origin.binding_id.serial, span(raw)))
                initializer = borrowed
            else:
                initializer = value(node.initializer)
            return emit("let", type_, raw, children=(initializer,),
                        binding_id=binding.serial, ownership=mode)
        elif node.kind == "expr":
            return value(node.expression)
        elif node.kind == "print":
            printed = value(node.expression)
            return emit("print", HirType("unit"), raw, children=(printed,))
        elif node.kind == "with_cap":
            nested = tuple(lower_statement(statement) for statement in node.nested_body)
            return emit("capability_scope", HirType("unit"), raw,
                        children=nested, capabilities=(node.capability_name,))
        elif node.kind == "if":
            if program.node(node.condition).kind not in {"number", "var"}:
                raise LocalBorrowSourceHirError("unsupported RM2 if condition")
            condition = value(node.condition)
            then_body = tuple(lower_statement(statement) for statement in node.then_body)
            then_block = emit("block", HirType("unit"), raw, children=then_body)
            else_body = tuple(lower_statement(statement) for statement in node.else_body)
            else_block = emit("block", HirType("unit"), raw, children=else_body)
            if any(id(statement) in path_writes for arm in (node.then_body, node.else_body)
                   for statement in arm):
                if len(loans) != 1 or not node.else_body:
                    raise LocalBorrowSourceHirError("RM3 path end requires one proven loan and two arms")
                loan = loans[0]
                condition_span = span(node.condition)
                then_open = source.find("{", condition_span.start + condition_span.length)
                if then_open < 0:
                    raise LocalBorrowSourceHirError("RM3 then arm has no opening brace")
                then_end = span(node.then_body[-1]).start + span(node.then_body[-1]).length if node.then_body else then_open + 1
                then_close = source.find("}", then_end)
                else_open = source.find("{", then_close + 1) if then_close >= 0 else -1
                if else_open < 0:
                    raise LocalBorrowSourceHirError("RM3 else arm has no opening brace")
                for arm, lowered, block_id, opening in (
                    (node.then_body, then_body, then_block, then_open),
                    (node.else_body, else_body, else_block, else_open),
                ):
                    final = next((index for index in range(len(arm) - 1, -1, -1)
                                  if loan.reference_binding_id in
                                  {binding.serial for binding in checker.local_references_in(arm[index])
                                   if binding is not None}), None)
                    if final is None:
                        path_ends.append(HirPathLoanEnd(loan.reference_binding_id,
                                                         loan.origin_binding_id, block_id,
                                                         "arm_entry", SourceSpan(opening, 1)))
                    else:
                        final_span = nodes[lowered[final]].span
                        if final_span is None:
                            raise LocalBorrowSourceHirError("RM3 final use has no source span")
                        path_ends.append(HirPathLoanEnd(loan.reference_binding_id,
                                                         loan.origin_binding_id, block_id,
                                                         "after_instruction", final_span,
                                                         lowered[final]))
            return emit("if", HirType("unit"), raw,
                        children=(condition, then_block, else_block))
        elif node.kind == "assign":
            target = node.assignment_target
            if program.node(target).kind != "var" or target.binding_id is None:
                raise LocalBorrowSourceHirError("unsupported RM1 assignment place")
            type_ = binding_types.get(target.binding_id.serial)
            if type_ != HirType("i32"):
                raise LocalBorrowSourceHirError("unsupported RM1 assignment type")
            initializer = value(node.assigned_value)
            return emit("assign", type_, raw, children=(initializer,),
                        binding_id=target.binding_id.serial)
        elif node.kind == "drop":
            binding = raw.binding_id
            if binding is None or binding.serial not in binding_types:
                raise LocalBorrowSourceHirError("unresolved RM1 drop binding")
            return emit("drop", binding_types[binding.serial], raw,
                        binding_id=binding.serial)
        elif node.kind == "return":
            result = value(node.expression)
            return emit("return", HirType(function.return_type), raw,
                        children=(result,))
        else:
            raise LocalBorrowSourceHirError(f"unsupported RM1 source statement: {node.kind}")
    statements = tuple(lower_statement(raw) for raw in function.body)
    if not loans:
        raise LocalBorrowSourceHirError("source function has no local loan")
    return_type = HirType(function.return_type)
    root = emit("function", return_type, function, children=statements, symbol=function.name)
    schema = (PATH_LOAN_HIR_SCHEMA if path_ends else
              IF_LOAN_HIR_SCHEMA if any(node.kind == "if" for node in nodes) else
              LOCAL_LOAN_HIR_SCHEMA)
    return HirModule(program.module, tuple(bindings), tuple(nodes), (root,),
                     schema, tuple(sorted(loans, key=lambda item: item.reference_binding_id)),
                     tuple(path_ends))
