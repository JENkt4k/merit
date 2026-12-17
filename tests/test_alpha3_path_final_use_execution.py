"""RM3 per-arm final use preserves interpreter and native execution."""

import pytest

from test_alpha3_local_borrow_execution import parity


@pytest.mark.parametrize("condition", [0, 1])
@pytest.mark.parametrize(
    ("body", "expected_true", "expected_false"),
    [
        ("if (c) { print(r); x=2; } else { print(r); } print(x);",
         "1\n2\n", "1\n1\n"),
        ("if (c) { x=2; } else { print(r); } print(x);",
         "2\n", "1\n1\n"),
        ("if (c) { print(r); x=2; } else { print(r); x=3; } print(x);",
         "1\n2\n", "1\n3\n"),
        ("if (c) { inspect(r); x=2; } else { print(r); } print(x);",
         "2\n", "1\n1\n"),
    ],
)
def test_path_final_use_execution(body, expected_true, expected_false, condition, tmp_path):
    functions = "fn inspect(borrow value:i32)->i32 { return value; }" if "inspect" in body else ""
    source = (f"module rm3\n{functions}\nfn main()->i32 {{ "
              f"var c:i32={condition}; var x:i32=1; let r: borrow i32=borrow x; "
              f"{body} return 0; }}")
    expected = expected_true if condition else expected_false
    assert parity(source, tmp_path) == (expected, expected)
