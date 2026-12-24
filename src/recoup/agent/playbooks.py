"""The playbooks Recoup ships with: how the agent handles each kind of case, as Markdown files."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..constants import PLAYBOOK_FOR_CASE_TYPE, CaseType

PLAYBOOKS_DIR = Path(__file__).parent / "playbooks"


@dataclass(frozen=True)
class Playbook:
    case_type: CaseType
    title: str
    description: str
    instructions: str


@cache
def default_playbooks() -> tuple[Playbook, ...]:
    return tuple(_read_playbook(case_type, folder) for case_type, folder in PLAYBOOK_FOR_CASE_TYPE.items())


def _read_playbook(case_type: CaseType, folder: str) -> Playbook:
    """A SKILL.md is `name:` and `description:` between two `---` lines, a `# Title`, then the instructions."""
    _, frontmatter, body = (PLAYBOOKS_DIR / folder / "SKILL.md").read_text().split("---\n", 2)
    _, description = frontmatter.split("description:", 1)
    title, instructions = body.strip().split("\n", 1)
    return Playbook(case_type, title.removeprefix("# "), description.strip(), instructions.strip())
