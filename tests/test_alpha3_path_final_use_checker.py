"""RM3's bounded per-arm final-use checker contract."""

import pytest

from merit.compiler import Checker, CompileError, parse


def check(body: str, *, condition: int = 1, functions: str = "") -> None:
    source = (
        f"module rm3\n{functions}\n"
        "fn main()->i32 { "
        f"var c:i32={condition}; var x:i32=1; "
        "let r: borrow i32=borrow x; "
        f"{body} return 0; }}\n"
    )
    Checker(parse(source)).check()


@pytest.mark.parametrize("condition", [0, 1])
@pytest.mark.parametrize(
    "body",
    [
        "if (c) { print(r); x=2; } else { print(r); } print(x);",
        "if (c) { x=2; } else { print(r); } print(x);",
        "if (c) { print(r); x=2; } else { print(r); x=3; } print(x);",
        "if (c) { inspect(r); x=2; } else { print(r); } print(x);",
    ],
)
def test_path_final_use_allows_direct_scalar_write(body: str, condition: int) -> None:
    functions = "fn inspect(borrow value:i32)->i32 { return value; }" if "inspect" in body else ""
    check(body, condition=condition, functions=functions)


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("if (c) { x=2; print(r); } else { print(r); }", "M5402"),
        ("if (c) { x=2; } else { print(r); } print(r);", "M5402"),
        ("if (c) { print(r); unknown(r); x=2; } else { print(r); }", "M3004"),
        ("if (c) { print(r); drop(x); } else { print(r); }", "M5402"),
        ("if (c) { print(r); x=2; print(r); } else { print(r); }", "M5402"),
        ("if (c) { if (c) { print(r); } x=2; } else { print(r); }", "M5403"),
        ("if (c) { print(r); x=change(); } else { print(r); }", "M5402"),
        ("if (c) { print(r); x=r; } else { print(r); }", "M5402"),
    ],
)
def test_path_final_use_rejects_unproved_effect(body: str, code: str) -> None:
    with pytest.raises(CompileError) as caught:
        check(body)
    assert caught.value.code == code


def test_same_path_write_requires_mutable_scalar_origin() -> None:
    source = ("module rm3\nfn main()->i32 { let x:i32=1; "
              "let r: borrow i32=borrow x; if 1 { print(r); x=2; } "
              "else { print(r); } return 0; }")
    with pytest.raises(CompileError) as caught:
        Checker(parse(source)).check()
    assert caught.value.code == "M5402"


def test_conflict_keeps_owner_site_and_creation_note() -> None:
    source = (
        "module rm3\nfn main()->i32 { var c:i32=1; var x:i32=1; "
        "let r: borrow i32=borrow x; "
        "if (c) { x=2; print(r); } else { print(r); } return 0; }\n"
    )
    with pytest.raises(CompileError) as caught:
        Checker(parse(source)).check()
    assert caught.value.code == "M5402"
    assert caught.value.span is not None
    assert caught.value.span.line == 2
    assert source.splitlines()[1][caught.value.span.column - 1] == "x"
    assert any(note.span is not None and "created" in note.message
               for note in caught.value.notes)
