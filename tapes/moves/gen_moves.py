#!/usr/bin/env python3
"""Render a video-game style move list for each PMOVES agent, as VHS tapes.

    uv run --with pyyaml tapes/moves/gen_moves.py --pmoves-root ../PMOVES.AI
    vhs tapes/moves/select.tape && vhs tapes/moves/crush.tape   # from the repo root

Reads, never writes, PMOVES.AI:
  pmoves/config/agent_registry.yaml    class, type, stage, layers, NATS, chit_toggles
  pmoves/config/agent_signatures.yaml  glyph, colour, accent, voice
  skills/PMOVES-skills/skills/...      the catalog each move's skill must exist in
                                       (override with --skills-root)

Writes into this directory:
  cards/<agent>.ans   the ANSI move card a tape cats (committed, so a tape
                      renders without a PMOVES.AI checkout)
  <agent>.tape        one tape per agent, themed in its signature colour
  select.tape         the roster, every agent with its charged dimensions

Exits 1 when cast.yaml names an agent, signature, skill or signal that the
sources do not have. --check only reports whether the committed files are
current (exit 1 when they are not).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
WIDTH = 92
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"

# Tokyo Night, the palette the existing Crush tapes use. A tape swaps in the
# agent's signature colour for the cursor and selection only.
BASE_THEME = {
    "name": "PMOVES",
    "black": "#15161e", "red": "#f7768e", "green": "#9ece6a", "yellow": "#e0af68",
    "blue": "#7aa2f7", "magenta": "#bb9af7", "cyan": "#7dcfff", "white": "#a9b1d6",
    "brightBlack": "#414868", "brightRed": "#f7768e", "brightGreen": "#9ece6a",
    "brightYellow": "#e0af68", "brightBlue": "#7aa2f7", "brightMagenta": "#bb9af7",
    "brightCyan": "#7dcfff", "brightWhite": "#c0caf5",
    "background": "#1a1b26", "foreground": "#c0caf5",
    "selection": "#33467c", "cursor": "#c0caf5",
}
FALLBACK_SIG = {"glyph": "○", "color": "#64748B", "accent": "#94A3B8", "voice": "unsigned"}


class CastError(Exception):
    pass


def fg(hex_colour: str) -> str:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"\x1b[38;2;{r};{g};{b}m"


def visible_len(s: str) -> int:
    return len(re.sub(r"\x1b\[[0-9;]*m", "", s))


def clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    try:
        data = yaml.safe_load(text[3:end]) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def load_catalog(skills_root: Path) -> dict[str, dict]:
    """name -> {category, description, path}; skills/<category>/<name> or skills/<name>."""
    base = skills_root / "skills" if (skills_root / "skills").is_dir() else skills_root
    out: dict[str, dict] = {}
    for md in sorted(base.rglob("SKILL.md")):
        rel = md.parent.relative_to(base).parts
        if not rel or len(rel) > 2:
            continue
        meta = frontmatter(md)
        name = str(meta.get("name") or rel[-1])
        out[name] = {
            "category": rel[0],
            "description": str(meta.get("description") or ""),
            "path": "/".join(rel),
        }
    return out


def load_registry(pmoves_root: Path) -> dict[str, dict]:
    data = yaml.safe_load((pmoves_root / "pmoves/config/agent_registry.yaml").read_text())
    agents = data.get("agents", data)
    if isinstance(agents, list):
        agents = {a.get("name") or a.get("id"): a for a in agents}
    return {k: v for k, v in agents.items() if isinstance(v, dict)}


def load_signatures(pmoves_root: Path) -> dict[str, dict]:
    data = yaml.safe_load((pmoves_root / "pmoves/config/agent_signatures.yaml").read_text())
    return data.get("signatures", {})


def title(name: str) -> str:
    return " ".join(w.upper() if w in {"pr", "ci", "mcp", "chit", "a0", "nats", "pmoves", "cgp", "glm"} else w.capitalize()
                    for w in re.split(r"[-_.]", name) if w)


def build(cast: dict, registry: dict, signatures: dict, catalog: dict) -> list[dict]:
    dims = cast["dimensions"]
    by_cat = cast.get("dimension_by_category", {})
    errors: list[str] = []
    fighters = []
    for entry in cast["cast"]:
        aid = entry["agent"]
        reg = registry.get(aid)
        if reg is None:
            errors.append(f"{aid}: not in agent_registry.yaml")
            continue
        override = entry.get("signature")
        if override and override not in signatures:
            errors.append(f"{aid}: signature override {override} is not in agent_signatures.yaml")
            continue
        sig_key = override or reg.get("signature")
        sig = signatures.get(sig_key)
        if sig is None:
            # Only an agent with no explicit override falls back to the grey card.
            sig = dict(FALLBACK_SIG)
            sig_key = None
        toggles = reg.get("chit_toggles") or {}
        charged = {d for d, spec in dims.items() if toggles.get(spec["toggle"])}
        published = set((reg.get("nats") or {}).get("publishes") or [])
        moves = []
        for m in entry.get("moves", []):
            if "skill" in m:
                sk = catalog.get(m["skill"])
                if sk is None:
                    errors.append(f"{aid}: skill {m['skill']} is not in the PMOVES-skills catalog")
                    continue
                dim = m.get("dim") or by_cat.get(sk["category"])
                kind, name, effect = "skill", m["skill"], sk["description"]
            else:
                if m["signal"] not in published:
                    errors.append(f"{aid}: registry does not list {m['signal']} under nats.publishes")
                    continue
                dim = m.get("dim")
                kind, name, effect = "signal", m["signal"], f"publishes {m['signal']} on NATS"
            if dim not in dims:
                errors.append(f"{aid}: {name} has no hyperdimension (set dim: or dimension_by_category)")
                continue
            moves.append({"kind": kind, "name": name, "dim": dim, "effect": effect,
                          "charged": dim in charged})
        fighters.append({
            "id": aid, "reg": reg, "sig": sig, "sig_key": sig_key,
            "launch": entry.get("launch", ""), "charged": charged, "moves": moves,
        })
    if errors:
        raise CastError("\n".join(errors))
    return fighters


def card(f: dict, dims: dict) -> str:
    sig, reg = f["sig"], f["reg"]
    c, acc = fg(sig["color"]), fg(sig.get("accent", sig["color"]))
    muted = fg("#565f89")
    rule = muted + "─" * WIDTH + RESET
    name = str(reg.get("name") or f["id"]).upper()
    stats = f"{reg.get('class', '?')} · {reg.get('primary_type', '?')}/{reg.get('secondary_type', '-')} · {reg.get('evolution_stage', '?')}"
    head = f" {c}{BOLD}{sig['glyph']}  {name}{RESET}"
    head += " " * max(2, WIDTH - visible_len(head) - len(stats) - 1) + f"{muted}{stats}{RESET}"
    bars = []
    for d, spec in dims.items():
        on = d in f["charged"]
        bars.append(f"{(acc if on else muted)}{spec['symbol']} {'■' if on else '□'}{RESET}")
    dim_line = f" {BOLD}HYPERDIMENSIONS{RESET}  " + "   ".join(bars)
    dim_line += f"   {muted}{len(f['charged'])}/{len(dims)} charged{RESET}"
    layers = " ".join(reg.get("layers") or [])
    sigtxt = f["sig_key"] or "no signature yet"
    lines = [
        rule, head, rule, dim_line,
        f" {muted}layers{RESET} {layers}   {muted}voice{RESET} {sig.get('voice', '?')}   {muted}signature{RESET} {sigtxt}",
        f" {muted}enter {RESET}{f['launch']}",
        rule, f" {BOLD}MOVE LIST{RESET}",
    ]
    for i, m in enumerate(f["moves"], 1):
        spec = dims[m["dim"]]
        mark = f"{acc}{spec['symbol']:>2} ⚡{RESET}" if m["charged"] else f"{muted}{spec['symbol']:>2} ·{RESET}"
        label = title(m["name"]) if m["kind"] == "skill" else "Signal: " + m["name"].removesuffix(".v1")
        tag = "skill" if m["kind"] == "skill" else "nats"
        lines.append(f"  {c}{i}{RESET}  {BOLD}{clip(label, 34):<34}{RESET} {mark}  {muted}{tag} {m['name']}{RESET}")
        lines.append(f"       {clip(m['effect'], WIDTH - 8)}")
    lines += [rule, f" {muted}⚡ charged: this agent's chit_toggles let that dimension steer the move   · inert{RESET}", ""]
    return "\n".join(lines) + "\n"


def q(s: str) -> str:
    """A VHS Type string; backticks avoid escaping double quotes."""
    if "`" in s:
        raise CastError(f"cannot type a backtick in a tape: {s}")
    return f"`{s}`"


def tape_header(output: str, theme: dict) -> list[str]:
    return [
        f"Output {output}",
        'Set FontFamily "JetBrains Mono Nerd Font"',
        "Set FontSize 14",
        "Set Width 1400",
        "Set Height 800",
        "Set Padding 20",
        f"Set Theme {json.dumps(theme, ensure_ascii=False)}",
        'Set Shell "bash"',
        "Set TypingSpeed 40ms",
        "",
    ]


def fighter_tape(f: dict, dims: dict) -> str:
    theme = dict(BASE_THEME, name=f"PMOVES {f['id']}", cursor=f["sig"]["color"],
                 selection=f["sig"].get("accent", f["sig"]["color"]))
    out = tape_header(f"tapes/moves/out/{f['id']}.gif", theme)
    out += [
        "# Generated by tapes/moves/gen_moves.py from cast.yaml; edit those, not this file.",
        "Hide",
        "Type `clear`", "Enter",
        "Show",
        f"Type {q('cat tapes/moves/cards/' + f['id'] + '.ans')}", "Enter",
        "Sleep 3s",
    ]
    for i, m in enumerate(f["moves"], 1):
        state = "charged" if m["charged"] else "inert"
        spec = dims[m["dim"]]
        out += [
            f"Type {q(f'# move {i}: {m['name']}  [{spec['symbol']} {state}: {spec['effect']}]')}",
            "Sleep 1500ms",
            "Ctrl+U",
        ]
    out += ["Sleep 2s", ""]
    return "\n".join(out)


def select_card(fighters: list[dict], dims: dict) -> str:
    muted = fg("#565f89")
    lines = [muted + "─" * WIDTH + RESET, f" {BOLD}PMOVES · SELECT YOUR AGENT{RESET}",
             muted + "─" * WIDTH + RESET]
    for f in fighters:
        c = fg(f["sig"]["color"])
        dimtxt = " ".join(spec["symbol"] if d in f["charged"] else "·" for d, spec in dims.items())
        name = str(f["reg"].get("name") or f["id"])
        lines.append(f"  {c}{BOLD}{f['sig']['glyph']}  {name:<20}{RESET} {dimtxt:<14} "
                     f"{muted}{len(f['moves'])} moves · {f['reg'].get('evolution_stage', '?')}{RESET}")
    lines += [muted + "─" * WIDTH + RESET, ""]
    return "\n".join(lines) + "\n"


def select_tape(fighters: list[dict]) -> str:
    out = tape_header("tapes/moves/out/select.gif", BASE_THEME)
    out += [
        "# Generated by tapes/moves/gen_moves.py from cast.yaml; edit those, not this file.",
        "Hide", "Type `clear`", "Enter", "Show",
        "Type `cat tapes/moves/cards/select.ans`", "Enter", "Sleep 3s",
    ]
    for f in fighters:
        out += [f"Type {q('# ' + f['sig']['glyph'] + ' ' + f['id'] + ' -> vhs tapes/moves/' + f['id'] + '.tape')}",
                "Sleep 800ms", "Ctrl+U"]
    out += ["Sleep 2s", ""]
    return "\n".join(out)


def render(fighters: list[dict], dims: dict) -> dict[Path, str]:
    files: dict[Path, str] = {HERE / "cards/select.ans": select_card(fighters, dims),
                              HERE / "select.tape": select_tape(fighters)}
    for f in fighters:
        files[HERE / f"cards/{f['id']}.ans"] = card(f, dims)
        files[HERE / f"{f['id']}.tape"] = fighter_tape(f, dims)
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pmoves-root", type=Path, required=True, help="a PMOVES.AI checkout")
    ap.add_argument("--skills-root", type=Path,
                    help="a PMOVES-skills checkout (default: <pmoves-root>/skills/PMOVES-skills)")
    ap.add_argument("--cast", type=Path, default=HERE / "cast.yaml")
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed files are stale")
    args = ap.parse_args(argv)

    skills_root = args.skills_root or args.pmoves_root / "skills/PMOVES-skills"
    cast = yaml.safe_load(args.cast.read_text())
    try:
        fighters = build(cast, load_registry(args.pmoves_root), load_signatures(args.pmoves_root),
                         load_catalog(skills_root))
        files = render(fighters, cast["dimensions"])
    except CastError as e:
        print(f"[moves] cast.yaml does not match the sources:\n{e}", file=sys.stderr)
        return 1

    stale = [p for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    if args.check:
        for p in stale:
            print(f"[moves] stale: {p.relative_to(HERE)}", file=sys.stderr)
        return 1 if stale else 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(files[p], encoding="utf-8")
    print(f"[moves] {len(fighters)} agents, {sum(len(f['moves']) for f in fighters)} moves, "
          f"{len(stale)} file(s) written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
