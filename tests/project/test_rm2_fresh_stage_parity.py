"""Fresh public compiler stages independently emit the bounded RM2 v6 corpus."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

from merit.bootstrap import self_hosting as sh
from merit.bootstrap.mir_contract import parse_mir
from merit.bootstrap.resolved_source_function_bundle import (
    BUNDLE_MAGIC,
    IF_LOAN_PROJECT_ARTIFACT_BUNDLE_VERSION,
    decode_native_project_artifact_transport,
)
from merit.project.project_request import (
    ProjectRequest,
    ProjectRequestUnit,
    encode_project_request,
)
from merit.project.replacement_prepare import (
    _LOCAL_LOAN_DIAGNOSTIC_MAGIC,
    _LOCAL_LOAN_DIAGNOSTIC_VERSION,
)


ACCEPTED = {
    "I01-true": (
        "module probe\nfn main()->i32 { var x:i32=1; "
        "let r: borrow i32=borrow x; if (x) { print(r); } "
        "x=2; print(x); return 0; }\n",
        b"1\n2\n",
    ),
    "I01-false": (
        "module probe\nfn main()->i32 { var x:i32=0; "
        "let r: borrow i32=borrow x; if (x) { print(r); } "
        "x=2; print(x); return 0; }\n",
        b"2\n",
    ),
    "I02": (
        "module probe\nstruct Box { value:i32; } destructor Box { print(9); } "
        "fn main()->i32 { var c:i32=1; let x:Box=Box {value:1}; "
        "let r: borrow Box=borrow x; if (c) { print(r.value); } "
        "else { print(r.value); } drop(x); return 0; }\n",
        b"1\n9\n",
    ),
    "I03": (
        "module probe\nfn inspect(borrow value:i32)->i32 { return value; } "
        "fn main()->i32 { var c:i32=1; var x:i32=1; "
        "let r: borrow i32=borrow x; if (c) { inspect(r); } "
        "else { print(0); } x=2; print(x); return 0; }\n",
        b"2\n",
    ),
}

REJECTED = {
    "I04": ("if (c) { x=2; } print(r);", 5402),
    "I05": ("if (c) { drop(x); } print(r);", 5402),
    "I06": ("if (c) { return r; } print(r);", 5403),
    "I07": ("if (c) { unknown(r); } print(r);", None),
    "I08": ("if (c) { print(r); } while (c) { print(r); }", 5403),
}


def _request(source: str) -> bytes:
    return encode_project_request(ProjectRequest(
        "probe", "src/main.mrt",
        (ProjectRequestUnit("src/main.mrt", source.encode("utf-8")),),
        header_exports=(),
    ))


def test_fresh_public_stages_agree_on_rm2_v6(tmp_path: Path) -> None:
    stages = sh.build_stages(tmp_path / "rm2-stages")
    assert sh.compare_stage_bytes(stages)
    for case, (source, _) in ACCEPTED.items():
        observations = [sh.run_probe(stage.executable, _request(source)) for stage in stages]
        assert len(set(observations)) == 1, case
        status, stdout, stderr = observations[0]
        assert status == 0, (case, stderr)
        transport = decode_native_project_artifact_transport(
            int(line) for line in stdout.splitlines()
        )
        assert transport.version == IF_LOAN_PROJECT_ARTIFACT_BUNDLE_VERSION, case
        assert parse_mir(json.loads(transport.canonical_mir_bytes)).schema == "bootstrap-mir-v3", case
        assert transport.c_source_bytes and transport.c_header_bytes, case
    for case, (body, code) in REJECTED.items():
        source = (
            "module probe\nfn main()->i32 { var c:i32=1; var x:i32=1; "
            f"let r: borrow i32=borrow x; {body} return 0; }}\n"
        )
        observations = [sh.run_probe(stage.executable, _request(source)) for stage in stages]
        assert len(set(observations)) == 1, case
        status, stdout, stderr = observations[0]
        assert status != 0, case
        assert b"replacement driver status 907" in stderr, case
        rows = [int(line) for line in stdout.splitlines()]
        assert rows[:3] == [BUNDLE_MAGIC, IF_LOAN_PROJECT_ARTIFACT_BUNDLE_VERSION, 0], case
        if code is not None:
            assert rows[3:6] == [
                _LOCAL_LOAN_DIAGNOSTIC_MAGIC, _LOCAL_LOAN_DIAGNOSTIC_VERSION, code,
            ], case

    # Test the installed public command, C compilation, and runtime at every
    # independently built stage, beyond comparison of producer bytes.
    for case, (source, expected) in ACCEPTED.items():
        artifacts = []
        for stage in stages:
            project = tmp_path / f"public-{case}-{stage.name}"
            source_path = project / "src" / "main.mrt"
            source_path.parent.mkdir(parents=True)
            source_path.write_text(source, encoding="utf-8", newline="\n")
            (project / "Merit.toml").write_text(
                '[package]\nname="probe"\nentry="src/main.mrt"\n'
                'sources=["src/**/*.mrt"]\n', encoding="utf-8", newline="\n",
            )
            output = tmp_path / f"program-{case}-{stage.name}"
            command = (str(sh.project_command()), "build", str(project),
                       "--compiler-path", str(stage.executable), "-o", str(output))
            built = subprocess.run(command, capture_output=True, timeout=3600)
            assert built.returncode == 0, (case, stage.name, built.stderr.decode(errors="replace"))
            executable = Path(built.stdout.decode().strip())
            ran = subprocess.run((str(executable),), capture_output=True, timeout=30)
            assert ran.returncode == 0, (case, stage.name, ran.stderr)
            assert ran.stdout.replace(b"\r\n", b"\n") == expected, (case, stage.name)
            manifest = json.loads((project / ".merit" / "replacement-build-v1.json").read_text(
                encoding="utf-8"
            ))
            assert manifest["producer_protocol"].endswith("bundle-v6"), (case, stage.name)
            artifacts.append(tuple(
                (project / ".merit" / manifest["native_artifacts"][label]["path"]).read_bytes()
                for label in ("canonical_mir", "c_source", "c_header")
            ))
        assert len(set(artifacts)) == 1, case
