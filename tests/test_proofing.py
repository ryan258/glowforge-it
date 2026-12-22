"""Mode-agnostic preset audition and final-size proofing."""

import json
from pathlib import Path

from PIL import Image, ImageDraw
import pytest

from glowforge_it.batch import run_batch
from glowforge_it.cli import build_parser, main
from glowforge_it.proofing import load_audition_candidate, render_audition_sheet, run_audition
from glowforge_it.settings import ProcessingSettings, ValidationError, resolve_settings
from glowforge_it.workflow import WorkflowOptions


def candidate(name):
    args = build_parser().parse_args(["--preset", name])
    settings = resolve_settings(args)
    settings.validate()
    return name, settings


def source_image():
    image = Image.new("L", (80, 40), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((5, 5, 28, 34), fill=20)
    draw.ellipse((35, 5, 74, 34), fill=128)
    return image


def test_render_audition_sheet_uses_full_size_candidates_and_records_metrics(tmp_path):
    source_path = tmp_path / "art.png"
    source_image().save(source_path)

    sheet, metadata = render_audition_sheet(
        str(source_path),
        [candidate("photo-soft"), candidate("line-art")],
        width_in=1.0,
        height_in=1.0,
    )
    try:
        assert sheet.mode == "RGB"
        assert sheet.size[0] > 0 and sheet.size[1] > 0
        assert metadata["schema_version"] == "1.0"
        assert metadata["source"]["original_size"] == [80, 40]
        assert metadata["audition"]["display"]["machine_artifact"] is False
        assert metadata["audition"]["candidate_presets"] == ["photo-soft", "line-art"]
        assert len(metadata["candidates"]) == 2
        for record in metadata["candidates"]:
            assert record["output"]["size_px"] == [300, 300]
            assert record["output"]["physical_size_in"] == [1.0, 1.0]
            assert 0 <= record["burn"]["coverage"] <= 1
            assert record["display"]["machine_artifact"] is False
    finally:
        sheet.close()


def test_run_audition_publishes_sheet_and_recipe_record_atomically(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "proofs"
    input_dir.mkdir()
    source_path = input_dir / "art.png"
    source_image().save(source_path)
    original = source_path.read_bytes()

    result = run_audition(
        [str(input_dir)],
        str(output_dir),
        [candidate("photo-soft"), candidate("stamp")],
        width_in=1.0,
        height_in=1.0,
        quiet=True,
    )

    assert result
    assert result.written_count == 1
    item = result.items[0]
    assert item.status == "written"
    assert item.output_path.endswith("art_audition.png")
    assert item.manifest_path.endswith("art_audition.json")
    assert source_path.read_bytes() == original

    with Image.open(item.output_path) as sheet:
        assert sheet.mode == "RGB"
    metadata = json.loads((output_dir / "art_audition.json").read_text())
    assert metadata["outputs"]["art_audition.png"]["sha256"]
    assert metadata["candidates"][0]["recipe"]["contrast"] == 1.2
    assert metadata["candidates"][1]["preset"] == "stamp"

    skipped = run_audition(
        [str(input_dir)],
        str(output_dir),
        [candidate("photo-soft"), candidate("stamp")],
        width_in=1.0,
        height_in=1.0,
        existing="skip",
        quiet=True,
    )
    assert skipped
    assert skipped.skipped_count == 1
    assert skipped.items[0].status == "skipped"


def test_audition_dry_run_does_not_create_output_directory(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "proofs"
    input_dir.mkdir()
    source_image().save(input_dir / "art.png")

    result = run_audition(
        [str(input_dir)],
        str(output_dir),
        [candidate("photo-soft"), candidate("line-art")],
        width_in=1.0,
        height_in=1.0,
        dry_run=True,
        quiet=True,
    )

    assert result
    assert result.is_dry_run is True
    assert result.items[0].status == "planned"
    assert result.items[0].output_size == (300, 300)
    assert not output_dir.exists()


def test_audition_rejects_machine_artifact_workflow(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    source_image().save(input_dir / "art.png")

    result = run_audition(
        [str(input_dir)],
        str(tmp_path / "proofs"),
        [candidate("photo-soft")],
        workflow=WorkflowOptions(svg_operations=True),
        quiet=True,
    )

    assert not result
    assert result.exit_code == 2
    assert "mode-agnostic proof" in result.errors[0]


def test_cli_audition_writes_only_proof_artifacts(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "proofs"
    input_dir.mkdir()
    source_image().save(input_dir / "art.png")

    exit_code = main(
        [
            "--audition",
            "photo-soft",
            "line-art",
            "--input",
            str(input_dir),
            "-o",
            str(output_dir),
            "-w",
            "1",
            "-h",
            "1",
            "--quiet",
        ]
    )

    assert exit_code == 0
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "art_audition.json",
        "art_audition.png",
    ]


def test_audition_shares_the_batch_destination_namespace(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    source_image().save(input_dir / "art.png")
    source_image().save(input_dir / "art.jpg")
    candidates = [candidate("photo-soft"), candidate("line-art")]

    # art.png and art.jpg both want art_audition.*; nothing may be written.
    collided = run_audition([str(input_dir)], str(tmp_path / "proofs"), candidates, quiet=True)
    assert collided.exit_code == 1 and "both map to" in collided.errors[0]
    assert not list((tmp_path / "proofs").glob("*_audition.*"))

    (input_dir / "art.jpg").unlink()
    assert run_audition([str(input_dir)], str(tmp_path / "proofs"), candidates, quiet=True)
    reused = run_audition([str(input_dir)], str(tmp_path / "proofs"), candidates,
                          existing="skip", quiet=True)
    assert reused.skipped_count == 1


def test_audition_validation_failure_is_reported_not_silent(tmp_path, capsys):
    source = tmp_path / "a.png"
    source_image().save(source)
    assert main(["--input", str(source), "-o", str(tmp_path / "out"),
                 "--audition", "photo-soft", "--trim"]) == 2
    assert "Audition cannot combine with jig or trim" in capsys.readouterr().err


def test_audition_coverage_is_measured_over_the_shape_not_the_transparent_canvas(tmp_path):
    from glowforge_it.settings import ProcessingSettings
    source_path = tmp_path / "black.png"
    Image.new("L", (200, 200), 0).save(source_path)
    settings = ProcessingSettings(circle_cut=True, render_mode="silhouette")
    _, metadata = render_audition_sheet(str(source_path), [("solid", settings)])
    assert metadata["candidates"][0]["burn"]["coverage"] > 0.99  # was ~0.785 (pi/4) of the square canvas


def test_audition_skip_warns_on_other_build_but_export_stays_strict(tmp_path, capsys):
    source = tmp_path / "art.png"
    Image.new("L", (20, 20), 140).save(source)
    candidates = [("a", ProcessingSettings())]
    record = Path(run_audition([source], tmp_path / "out", candidates, quiet=True).items[0].manifest_path)
    data = json.loads(record.read_text())
    data["tool"]["identity"]["source_sha256"] = "0" * 64  # an edited checkout
    record.write_text(json.dumps(data))
    Image.new("L", (20, 20), 90).save(tmp_path / "new.png")
    result = run_audition([source, tmp_path / "new.png"], tmp_path / "out", candidates, existing="skip", quiet=True)
    assert [item.status for item in result.items] == ["skipped", "written"]
    assert "different build" in result.items[0].warnings[0] and "different build" in capsys.readouterr().err
    with pytest.raises(ValidationError, match="engine/runtime differs"):
        load_audition_candidate(record, "1")

    data["tool"]["identity"]["engine"] = "0.0.1"
    record.write_text(json.dumps(data))
    refused = run_audition([source], tmp_path / "out", candidates, existing="skip", quiet=True)
    assert not refused and "engine/runtime differs" in refused.errors[0]


@pytest.mark.parametrize("audition", [False, True])
def test_undecodable_source_is_a_transform_error(tmp_path, audition):
    source = tmp_path / "bad.png"
    Image.effect_noise((40, 40), 60).save(source)
    raw = bytearray(source.read_bytes())
    start = raw.index(b"IDAT") + 10
    raw[start:start + 20] = b"\xff" * 20  # the header still passes preflight
    source.write_bytes(raw)
    if audition:
        result = run_audition([source], tmp_path / "out", [("a", ProcessingSettings())], quiet=True)
    else:
        result = run_batch([source], tmp_path / "out", quiet=True)
    assert result.items[0].error_category == "transform_error"
    assert "Cannot decode the source image" in result.items[0].error_message
