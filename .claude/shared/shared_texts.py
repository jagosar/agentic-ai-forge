"""The sections the judges' prompts share, written from one source into each agent (design 0107, issue 352).

    python3 .claude/shared/shared_texts.py            writes every section of judges.md into its agents
    python3 .claude/shared/shared_texts.py --check    lists the agents that differ from it; exit 3 when one does

A maintainer's tool: it is not installed in a project, which gets the agents already written.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "judges.md"
AGENTS = HERE.parent / "agents"
SECTION_RE = re.compile(r"^<!-- section:(.*)-->$")
ONLY_RE = re.compile(r"^<!-- (?:only: (.+)|all) -->$")
AGENT_RE = re.compile(r"\s*([\w-]+)\s*(?:\(([^)]*)\))?\s*(?:,|$)")
VALUE_RE = re.compile(r'\s*(\w+)="([^"]*)"\s*(?:,|$)')
NAME_RE = re.compile(r"\{(\w+)\}")
USAGE = "Usage: shared_texts.py [--check]"


class SourceError(ValueError):
    """The source cannot be read as its head says, or an agent lacks one of its headings."""


def _all_of(pattern, text, what):
    """Every match of a pattern that must cover the whole text, or SourceError."""
    found, at = [], 0
    while at < len(text):
        match = pattern.match(text, at)
        if not match or match.end() == at:
            raise SourceError(f"{what} cannot be read: {text.strip()}")
        found.append(match)
        at = match.end()
    return found


def _agents(text):
    """{agent: {name: value}} of a section line's list."""
    found = {m.group(1): {v.group(1): v.group(2) for v in _all_of(VALUE_RE, m.group(2) or "", "a list of values")}
             for m in _all_of(AGENT_RE, text, "a list of agents")}
    if not found:
        raise SourceError("a section names no agent")
    return found


def _section(agents, lines):
    parts, only = [], None
    for line in lines:
        marker = ONLY_RE.match(line)
        if marker:
            only = [a.strip() for a in marker.group(1).split(",")] if marker.group(1) else None
            unknown = [a for a in only or [] if a not in agents]
            if unknown:
                raise SourceError(f"an only line names {', '.join(unknown)}, which its section does not")
            continue
        parts.append((only, line))
    heading = next((line for _, line in parts if line.strip()), "")
    if not heading.startswith("# "):
        raise SourceError(f"a section of {', '.join(agents)} does not start with a heading")
    if sum(1 for _, line in parts if line.startswith("# ")) > 1:  # an agent's section ends at such a line
        raise SourceError(f"{heading}: a second line starts with '# ', where the section would be cut in its agents")
    return {"heading": heading, "agents": agents, "parts": parts}


def sections(text):
    """The source's sections, in order: {"heading", "agents": {name: {var: value}}, "parts": [(agents or None, line)]}."""
    found, current = [], None
    for line in text.replace("\r\n", "\n").split("\n"):
        start = SECTION_RE.match(line)
        if start:
            current = (_agents(start.group(1)), [])
            found.append(current)
        elif current:
            current[1].append(line)
    return [_section(agents, lines) for agents, lines in found]


def rendered(section, agent):
    """That section's text for one agent, ending with one line break."""
    values = section["agents"][agent]

    def value(match):
        if match.group(1) not in values:
            raise SourceError(f"{section['heading']}: {agent} gives no value to {match.group(1)}")
        return values[match.group(1)]

    lines = [line for only, line in section["parts"] if only is None or agent in only]
    text = "\n".join(lines).strip("\n")
    return NAME_RE.sub(value, text[text.index(section["heading"]):]) + "\n"


def _span(section, agent, body):
    """(start, end) of the section's lines in an agent's text: from its heading to the line before the next one."""
    lines, heading = body.split("\n"), section["heading"]
    at = [i for i, line in enumerate(lines) if line == heading]
    if len(at) != 1:
        raise SourceError(f"{agent} has the heading {heading!r} {len(at)} times, not once")
    end = next((i for i in range(at[0] + 1, len(lines)) if lines[i].startswith("# ")), len(lines))
    return at[0], end


def applied(section, agent, body):
    """The agent's text with that section replaced; a blank line is kept before the next heading."""
    lines = body.split("\n")
    start, end = _span(section, agent, body)
    new = rendered(section, agent).rstrip("\n").split("\n")
    return "\n".join(lines[:start] + new + ([""] if end < len(lines) else [""]) + lines[end:])


def _current(section, agent, body):
    start, end = _span(section, agent, body)
    return "\n".join(body.split("\n")[start:end]).rstrip("\n") + "\n"


def _loaded(source, agents):
    """(sections, {agent: text}) of the source and of every agent it names."""
    source, agents = source or SOURCE, agents or AGENTS
    try:
        found = sections(source.read_text(encoding="utf-8"))
        names = sorted({agent for section in found for agent in section["agents"]})
        bodies = {a: (agents / f"{a}.md").read_text(encoding="utf-8").replace("\r\n", "\n") for a in names}
    except OSError as error:
        raise SourceError(f"cannot read {error.filename}") from error
    if not found:
        raise SourceError(f"{source.name} holds no section")
    return found, bodies


def differences(source=None, agents=None):
    """[(agent, heading)] whose text in the agent is not the source's; [] when every copy agrees."""
    found, bodies = _loaded(source, agents)
    return [(agent, section["heading"]) for section in found for agent in section["agents"]
            if _current(section, agent, bodies[agent]) != rendered(section, agent)]


def write(source=None, agents=None):
    """Writes every section into its agents; the agents it changed. Nothing is written when anything is wrong."""
    found, bodies = _loaded(source, agents)
    new = dict(bodies)
    for section in found:
        for agent in section["agents"]:
            new[agent] = applied(section, agent, new[agent])
    changed = sorted(agent for agent in new if new[agent] != bodies[agent])
    for agent in changed:
        with open((agents or AGENTS) / f"{agent}.md", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(new[agent])
    return changed


def main(argv):
    if argv not in ([], ["--check"]):
        print(USAGE, file=sys.stderr)
        return 1
    try:
        if argv:
            found = differences()
            for agent, heading in found:
                print(f"{agent}: {heading} differs from {SOURCE.name}; edit the source and run shared_texts.py")
            return 3 if found else 0
        changed = write()
        print("written: " + ", ".join(changed) if changed else "every agent already agrees with the source")
        return 0
    except SourceError as error:
        print(f"shared_texts: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
