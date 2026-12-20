# Agent move lists (VHS)

One tape per PMOVES agent, styled as a fighting-game move list: the agent's
glyph and colour, its class, type and stage, which of the five hyperdimensions
steer it, and its moves (skills from PMOVES-skills and the NATS signals it
publishes). `select.tape` is the roster.

```bash
# from the repo root, with a PMOVES.AI checkout beside this one
uv run --with pyyaml tapes/moves/gen_moves.py --pmoves-root ../PMOVES.AI
vhs tapes/moves/select.tape
vhs tapes/moves/crush.tape          # GIFs land in tapes/moves/out/ (ignored)
```

## Where each part comes from

| On the card | Source |
|---|---|
| glyph, colour, voice | `pmoves/config/agent_signatures.yaml` |
| class, type, stage, layers, NATS signals | `pmoves/config/agent_registry.yaml` |
| δ κ Hz F A, charged or not | the agent's `chit_toggles` in the registry, read against the geometry state vector in `pmoves/docs/AGENTS/PMOVES_HYPERDIMENSIONS_CONTROL_PLANE.md` |
| moves and their effect text | the skill's `SKILL.md` in PMOVES-skills; a signal must be in the agent's `nats.publishes` |
| which moves, which dimension a skill category leans on | `cast.yaml` (the only hand-written part) |

A move is **charged** (⚡) when the agent's toggles let that dimension steer it,
and **inert** (·) when they don't. The generator refuses any agent, skill or
signal the sources don't have, so a card shows only what the fleet has.

The tapes cat the committed card and then type each move as a comment,
clearing the line without running it. Nothing in a tape launches an agent.

## Known gaps

- Several moves are skills that reach PMOVES-skills' hardened branch with
  PMOVES-skills #9 and #10. Until those merge and PMOVES.AI moves its pin, run
  the generator with `--skills-root` pointing at a checkout that has them.
- OpenCode, Kimi Code and Archon have no entry in `agent_signatures.yaml`, so
  they show the grey ○ placeholder.
- The registry gives Agent Zero the `claude-opus` signature; `cast.yaml`
  overrides it with `agent-zero-codex` so its card differs from Claude Code's.
- `dimension_by_category` is a proposal; edit it, then regenerate.

Tests: `uv run --with pyyaml --with pytest pytest tapes/moves/test_gen_moves.py`
