"""How the agent handles each kind of case: our playbooks, and the versions a workspace wrote itself.

Ours are the SKILL.md files in agent/playbooks/. An edited one replaces the whole text of ours for
that workspace until they reset it. A case gets a copy of the playbooks when it starts, in its own
checkpoint, so editing one never changes the rules under a case that's already running.

Playbooks can't switch off the approvals: those are enforced in code (agent/graph.py).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from pathlib import Path

from deepagents.backends.protocol import FileData
from deepagents.backends.utils import create_file_data
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .constants import PLAYBOOK_FOR_CASE_TYPE, CaseType
from .db import insert_once, utc_now
from .models import EditedPlaybook

DEFAULTS_DIR = Path(__file__).parent / "agent" / "playbooks"
# Where the agent finds them among its files.
PLAYBOOKS_ROUTE = "/playbooks/"
MAX_PLAYBOOK_CHARS = 20_000


@dataclass(frozen=True)
class Playbook:
    case_type: CaseType
    title: str
    description: str
    instructions: str
    is_edited: bool = False
    # Ours has changed since they wrote theirs, so they may be missing an improvement.
    has_newer_default: bool = False

    @property
    def version(self) -> str:
        return sha256(self.instructions.encode()).hexdigest()


@cache
def default_playbooks() -> Mapping[CaseType, Playbook]:
    return {case_type: _read_default(case_type, folder) for case_type, folder in PLAYBOOK_FOR_CASE_TYPE.items()}


def _read_default(case_type: CaseType, folder: str) -> Playbook:
    """A SKILL.md is `name:` and `description:` between two `---` lines, a `# Title`, then the instructions."""
    _, frontmatter, body = (DEFAULTS_DIR / folder / "SKILL.md").read_text().split("---\n", 2)
    _, description = frontmatter.split("description:", 1)
    title, instructions = body.strip().split("\n", 1)
    return Playbook(case_type, title.removeprefix("# "), description.strip(), instructions.strip())


def playbooks_of(session: Session, workspace_id: str) -> list[Playbook]:
    edited = {row.case_type: row for row in session.scalars(select(EditedPlaybook).where(EditedPlaybook.workspace_id == workspace_id))}
    return [_with_edits(default, edited.get(case_type)) for case_type, default in default_playbooks().items()]


def _with_edits(default: Playbook, edited: EditedPlaybook | None) -> Playbook:
    if edited is None:
        return default
    return Playbook(
        default.case_type, default.title, default.description, edited.instructions,
        is_edited=True, has_newer_default=edited.default_version != default.version,
    )


def save_playbook(session: Session, workspace_id: str, case_type: CaseType, instructions: str) -> Playbook:
    default = default_playbooks()[case_type]
    edited, _ = insert_once(
        session, EditedPlaybook(workspace_id=workspace_id, case_type=case_type, instructions=instructions, default_version=default.version),
        EditedPlaybook.workspace_id == workspace_id, EditedPlaybook.case_type == case_type,
    )
    edited.instructions, edited.default_version, edited.updated_at = instructions, default.version, utc_now()
    return _with_edits(default, edited)


def reset_playbook(session: Session, workspace_id: str, case_type: CaseType) -> Playbook:
    session.execute(delete(EditedPlaybook).where(EditedPlaybook.workspace_id == workspace_id, EditedPlaybook.case_type == case_type))
    return default_playbooks()[case_type]


def playbook_files(session: Session, workspace_id: str) -> dict[str, FileData]:
    """The workspace's playbooks as the files a new case starts with."""
    return {_file_path(playbook.case_type): create_file_data(_skill_text(playbook)) for playbook in playbooks_of(session, workspace_id)}


def _file_path(case_type: CaseType) -> str:
    return f"{PLAYBOOKS_ROUTE}{PLAYBOOK_FOR_CASE_TYPE[case_type]}/SKILL.md"


def _skill_text(playbook: Playbook) -> str:
    name = PLAYBOOK_FOR_CASE_TYPE[playbook.case_type]
    return f"---\nname: {name}\ndescription: {playbook.description}\n---\n# {playbook.title}\n\n{playbook.instructions}\n"
