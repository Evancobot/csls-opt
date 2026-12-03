"""Tests for JSON I/O and the parametric instance generator."""

import json
from pathlib import Path

import pytest

from cslsopt.generator import GeneratorError, generate_instance
from cslsopt.instance import Instance
from cslsopt.io_json import (
    InstanceLoadError,
    dumps_instance,
    dump_instance,
    load_instance,
    loads_instance,
)

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schema"


def test_shipped_example_loads():
    instance = load_instance(SCHEMA_DIR / "example_minimal.json")
    assert instance.periods == 2
    assert len(instance.stock) == 1
    assert instance.cutting.min_remnant_length == 15.0


def test_example_conforms_to_json_schema_contract():
    document = json.loads((SCHEMA_DIR / "example_minimal.json").read_text(encoding="utf-8"))
    schema = json.loads((SCHEMA_DIR / "instance.schema.json").read_text(encoding="utf-8"))
    assert set(document["costs"]) == set(schema["properties"]["costs"]["required"])
    assert document["stock"][0].keys() == set(schema["properties"]["stock"]["items"]["required"])


def test_round_trip_preserves_instance(tmp_path):
    instance = generate_instance(periods=4, items=6, sizes=2, seed=7)
    target = tmp_path / "instance.json"
    dump_instance(instance, target)
    reloaded = load_instance(target)
    assert reloaded == instance


def test_dump_is_byte_stable_across_calls_and_platforms(tmp_path):
    instance = generate_instance(periods=3, items=5, sizes=2, seed=11)
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    dump_instance(instance, first)
    dump_instance(instance, second)
    assert first.read_bytes() == second.read_bytes()
    # Canonical output is key-sorted and uses LF line endings.
    text = first.read_text(encoding="utf-8")
    assert "\r\n" not in text


def test_invalid_json_reports_location():
    with pytest.raises(InstanceLoadError, match="invalid JSON"):
        loads_instance("{not valid")


def test_field_error_reports_offending_path():
    bad = {
        "name": "x",
        "periods": 2,
        "stock": [{"id": "S1", "length": 100.0, "cost": 10.0, "supply_cap": 5}],
        "items": [{"id": "I1", "length": 40.0, "demand": [1]}],  # length mismatch
        "cutting": {"min_remnant_length": 10.0},
        "costs": {
            "holding_stock": 1.0,
            "holding_remnant": 0.5,
            "holding_item": 1.0,
            "setup": 20.0,
            "shortage": 10000.0,
        },
    }
    with pytest.raises(InstanceLoadError, match="demand"):
        loads_instance(json.dumps(bad))


def test_non_object_document_rejected():
    with pytest.raises(InstanceLoadError, match="JSON object"):
        loads_instance("[1, 2, 3]")


def test_generator_same_seed_is_identical_and_byte_stable():
    a = generate_instance(periods=5, items=8, sizes=3, seed=42)
    b = generate_instance(periods=5, items=8, sizes=3, seed=42)
    assert a == b
    assert dumps_instance(a) == dumps_instance(b)


def test_generator_different_seed_differs():
    a = generate_instance(periods=5, items=8, sizes=3, seed=1)
    b = generate_instance(periods=5, items=8, sizes=3, seed=2)
    assert a != b


def test_generated_instance_is_solvable_shape():
    instance = generate_instance(periods=3, items=5, sizes=2, seed=3)
    # Every demanded item must fit on at least one stock type (model validator).
    assert max(i.length for i in instance.items) <= min(s.length for s in instance.stock)
    assert len(instance.stock) == 2
    assert all(len(i.demand) == instance.periods for i in instance.items)


def test_generator_rejects_bad_parameters():
    with pytest.raises(GeneratorError):
        generate_instance(periods=0, items=5, sizes=2, seed=1)
    with pytest.raises(GeneratorError):
        generate_instance(periods=2, items=5, sizes=2, seed=1, demand_cv=9.0)
