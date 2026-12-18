"""uv run --with pyyaml --with pytest pytest tapes/moves/test_gen_moves.py"""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("gen_moves", Path(__file__).with_name("gen_moves.py"))
gm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gm)

DIMS = {
    "delta": {"symbol": "δ", "name": "d", "toggle": "delta_sensitive", "effect": "grounding"},
    "attr": {"symbol": "A", "name": "a", "toggle": "attribution_gated", "effect": "gated"},
}
REGISTRY = {"crush": {"name": "Crush", "signature": "crush",
                      "chit_toggles": {"delta_sensitive": False, "attribution_gated": True},
                      "nats": {"publishes": ["crush.graphiti.discovered.v1"]}}}
SIGS = {"crush": {"glyph": "◇", "color": "#0EA5E9", "accent": "#38BDF8", "voice": "companion"}}
CATALOG = {"field-brief": {"category": "software-development", "description": "brief", "path": "x"}}


def cast(moves):
    return {"dimensions": DIMS, "dimension_by_category": {"software-development": "delta"},
            "cast": [{"agent": "crush", "launch": "crush-pmoves", "moves": moves}]}


def test_moves_are_charged_by_the_agents_toggles():
    (f,) = gm.build(cast([{"skill": "field-brief"}, {"signal": "crush.graphiti.discovered.v1", "dim": "attr"}]),
                    REGISTRY, SIGS, CATALOG)
    assert [(m["dim"], m["charged"]) for m in f["moves"]] == [("delta", False), ("attr", True)]
    assert f["charged"] == {"attr"}


@pytest.mark.parametrize("move, needle", [
    ({"skill": "no-such-skill"}, "not in the PMOVES-skills catalog"),
    ({"signal": "made.up.v1", "dim": "attr"}, "does not list made.up.v1"),
    ({"signal": "crush.graphiti.discovered.v1"}, "has no hyperdimension"),
])
def test_cast_cannot_name_what_the_sources_lack(move, needle):
    with pytest.raises(gm.CastError, match=needle):
        gm.build(cast([move]), REGISTRY, SIGS, CATALOG)


def test_unknown_agent_is_refused():
    c = cast([])
    c["cast"][0]["agent"] = "ghost"
    with pytest.raises(gm.CastError, match="ghost"):
        gm.build(c, REGISTRY, SIGS, CATALOG)


def test_tape_is_valid_vhs_shape():
    (f,) = gm.build(cast([{"skill": "field-brief"}]), REGISTRY, SIGS, CATALOG)
    tape = gm.fighter_tape(f, DIMS)
    allowed = ("Output", "Set", "Type", "Enter", "Sleep", "Hide", "Show", "Ctrl+U", "#")
    assert all(line.startswith(allowed) for line in tape.splitlines() if line)
    assert '"cursor": "#0EA5E9"' in tape


def test_unknown_signature_override_is_refused():
    c = cast([])
    c["cast"][0]["signature"] = "no-such-signature"
    with pytest.raises(gm.CastError, match="no-such-signature"):
        gm.build(c, REGISTRY, SIGS, CATALOG)


def test_missing_registry_signature_still_falls_back():
    reg = {"crush": dict(REGISTRY["crush"], signature="unlisted")}
    (f,) = gm.build(cast([]), reg, SIGS, CATALOG)
    assert f["sig_key"] is None
