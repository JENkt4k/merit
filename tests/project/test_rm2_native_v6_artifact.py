"""A bounded if loan must publish a complete native v6 project artifact."""

from pathlib import Path
import json
import os
import shutil
import subprocess
import pytest

from merit.bootstrap.resolved_source_function_bundle import decode_native_project_artifact_transport
from merit.bootstrap.resolved_source_function_bundle import LOCAL_LOAN_PROJECT_ARTIFACT_BUNDLE_VERSION
from merit.compiler import Checker, CompileError, parse
from merit.project.build import build, interpret
from merit.project.loader import load_project
from merit.project.project_request import encode_loaded_project_request
from merit.project.replacement import build_replacement_project
from merit.project.replacement_loader import load_replacement_project
from merit.project.replacement_prepare import NativeReplacementDriver, prepare_replacement_artifacts
from merit.project.replacement_prepare import _native_local_loan_failure


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "examples/projects/bootstrap_lexer"
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            f"module probe\nfn main()->i32 {{ var x:i32={condition}; "
            "let r: borrow i32=borrow x; if (x) { print(r); } "
            "x=2; print(x); return 0; }\n",
            f"{condition}\n2\n" if condition else "2\n",
        )
        for condition in (0, 1)
    ] + [
        (
            "module probe\nstruct Box { value:i32; } "
            "destructor Box { print(9); } "
            "fn main()->i32 { var c:i32=1; let x:Box=Box {value:1}; "
            "let r: borrow Box=borrow x; if (c) { print(r.value); } "
            "else { print(r.value); } drop(x); return 0; }\n",
            "1\n9\n",
        ),
        (
            "module probe\nfn inspect(borrow value:i32)->i32 { return value; } "
            "fn main()->i32 { var c:i32=1; var x:i32=1; "
            "let r: borrow i32=borrow x; if (c) { inspect(r); } "
            "else { print(0); } x=2; print(x); return 0; }\n",
            "2\n",
        )
    ],
    ids=["one-arm-false", "one-arm-true", "both-arms-owned-destructor", "borrowed-call"],
)
def test_native_if_loan_v6_public_artifact_executes(tmp_path: Path, monkeypatch, source: str, expected: str) -> None:
    Checker(parse(source)).check()
    compiler_root = tmp_path / "compiler"
    shutil.copytree(PROJECT, compiler_root, ignore=shutil.ignore_patterns("build", ".merit"))
    compiler_manifest = compiler_root / "Merit.toml"
    compiler_manifest.write_text(
        compiler_manifest.read_text(encoding="utf-8")
        + '\n[executable]\nadapter = "stdin-string-i32"\nentry = "emit_native_project_artifacts"\n',
        encoding="utf-8", newline="\n",
    )
    _, _, compiler = build(load_project(compiler_manifest), tmp_path / "build" / "compiler")
    project_root = tmp_path / "input"
    (project_root / "src").mkdir(parents=True)
    (project_root / "Merit.toml").write_text(
        '[package]\nname = "probe"\nentry = "src/main.mrt"\n'
        'sources = ["src/**/*.mrt"]\n', encoding="utf-8", newline="\n",
    )
    (project_root / "src/main.mrt").write_text(source, encoding="utf-8", newline="\n")
    project = load_project(project_root / "Merit.toml")
    request = encode_loaded_project_request(project)
    result = subprocess.run([str(compiler)], input=request, capture_output=True)
    assert result.returncode == 0, (result.returncode, result.stderr.decode(errors="replace"))
    transport = decode_native_project_artifact_transport(int(line) for line in result.stdout.splitlines())
    assert transport.version == 6
    mir = json.loads(transport.canonical_mir_bytes)
    assert mir["schema"] == "bootstrap-mir-v3"
    loan_functions = [function for function in mir["functions"] if function.get("local_loan_effects")]
    assert len(loan_functions) == 1
    assert loan_functions[0]["local_loan_effects"][-1]["join_block_id"] >= 0
    generated = tmp_path / "generated.c"
    generated.write_bytes(transport.c_source_bytes)
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    assert cc is not None
    env = os.environ.copy()
    env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
    env["TEMP"] = env["TMP"] = str(tmp_path)
    executable = tmp_path / "generated-program.exe"
    compiled = subprocess.run([cc, "-std=c11", str(generated), "-o", str(executable)],
                              capture_output=True, env=env)
    assert compiled.returncode == 0, compiled.stderr.decode(errors="replace")
    native_output = subprocess.run([str(executable)], check=True, capture_output=True, env=env).stdout.decode()
    assert native_output.replace("\r\n", "\n") == interpret(project) == expected
    replacement = load_replacement_project(project_root / "Merit.toml")
    prepared = prepare_replacement_artifacts(replacement, NativeReplacementDriver(compiler))
    assert json.loads(prepared.manifest_path.read_text(encoding="utf-8"))["producer_protocol"] == (
        "merit-project-request-v1/resolved-source-function-bundle-v6"
    )
    monkeypatch.setenv("PATH", env["PATH"])
    monkeypatch.setenv("TEMP", env["TEMP"])
    monkeypatch.setenv("TMP", env["TMP"])
    public = build_replacement_project(replacement, tmp_path / "public-build" / "program")
    assert subprocess.run([str(public.executable)], check=True, capture_output=True, env=env).stdout.decode().replace("\r\n", "\n") == native_output.replace("\r\n", "\n")


@pytest.fixture(scope="module")
def native_compiler(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("rm2-native-compiler")
    compiler_root = root / "compiler"
    shutil.copytree(PROJECT, compiler_root, ignore=shutil.ignore_patterns("build", ".merit"))
    manifest = compiler_root / "Merit.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + '\n[executable]\nadapter = "stdin-string-i32"\nentry = "emit_native_project_artifacts"\n',
        encoding="utf-8", newline="\n",
    )
    _, _, executable = build(load_project(manifest), root / "build" / "compiler")
    return executable


def test_unrelated_helper_if_keeps_rm1_v5(tmp_path: Path, native_compiler: Path) -> None:
    source = (
        "module probe\nfn helper(value:i32)->i32 { if (value) { return 1; } return 0; } "
        "fn main()->i32 { let x:i32=1; let r: borrow i32=borrow x; "
        "print(r); return 0; }\n"
    )
    Checker(parse(source)).check()
    project_root = tmp_path / "input"
    (project_root / "src").mkdir(parents=True)
    (project_root / "Merit.toml").write_text(
        '[package]\nname = "probe"\nentry = "src/main.mrt"\n'
        'sources = ["src/**/*.mrt"]\n', encoding="utf-8", newline="\n",
    )
    (project_root / "src/main.mrt").write_text(source, encoding="utf-8", newline="\n")
    request = encode_loaded_project_request(load_project(project_root / "Merit.toml"))
    result = subprocess.run([str(native_compiler)], input=request, capture_output=True)
    assert result.returncode == 0, (result.returncode, result.stderr)
    transport = decode_native_project_artifact_transport(int(line) for line in result.stdout.splitlines())
    assert transport.version == LOCAL_LOAN_PROJECT_ARTIFACT_BUNDLE_VERSION


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("if (c) { x=2; } print(r);", "M5402"),
        ("if (c) { drop(x); } print(r);", "M5402"),
        ("if (c) { print(r); x=2; }", "M5402"),
        ("if (c) { print(r); } else { x=2; }", "M5402"),
        ("if (c) { return r; } print(r);", "M5403"),
        ("if (c) { unknown(r); } print(r);", "M3004"),
        ("if (c) { print(r); } while (c) { print(r); }", "M5403"),
    ],
    ids=[
        "write-before-use", "drop-before-use", "write-after-arm-use",
        "write-in-other-arm", "escape", "unknown-call", "loop-after-join",
    ],
)
def test_native_if_loan_rejection_precedes_artifact_publication(
    tmp_path: Path, native_compiler: Path, body: str, code: str,
) -> None:
    source = (
        "module probe\nfn main()->i32 { var c:i32=1; var x:i32=1; "
        f"let r: borrow i32=borrow x; {body} return 0; }}\n"
    )
    with pytest.raises(CompileError) as caught:
        Checker(parse(source)).check()
    assert caught.value.code == code
    project_root = tmp_path / "input"
    (project_root / "src").mkdir(parents=True)
    (project_root / "Merit.toml").write_text(
        '[package]\nname = "probe"\nentry = "src/main.mrt"\n'
        'sources = ["src/**/*.mrt"]\n', encoding="utf-8", newline="\n",
    )
    (project_root / "src/main.mrt").write_text(source, encoding="utf-8", newline="\n")
    request = encode_loaded_project_request(load_project(project_root / "Merit.toml"))
    result = subprocess.run([str(native_compiler)], input=request, capture_output=True)
    assert result.returncode != 0
    assert b"replacement driver status 907" in result.stderr
    assert result.stdout.splitlines()[:3] == [b"1297236550", b"6", b"0"]
    if code.startswith("M54"):
        diagnostic = _native_local_loan_failure(result.stdout, request)
        assert diagnostic is not None, result.stdout
        assert diagnostic.code == code
        assert diagnostic.primary.path == "src/main.mrt"
        primary = caught.value.span
        assert primary is not None
        assert (
            diagnostic.primary.line, diagnostic.primary.column,
            diagnostic.primary.end_line, diagnostic.primary.end_column,
        ) == (primary.line, primary.column, primary.end_line, primary.end_column)
        assert len(diagnostic.notes) == len(caught.value.notes)
        for (_, native_note), oracle_note in zip(diagnostic.notes, caught.value.notes):
            expected_note = oracle_note.span
            assert expected_note is not None
            assert (
                native_note.line, native_note.column,
                native_note.end_line, native_note.end_column,
            ) == (
                expected_note.line, expected_note.column,
                expected_note.end_line, expected_note.end_column,
            )
