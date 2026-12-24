"""The playbooks people read in Settings are the ones the agent follows."""

from fastapi.testclient import TestClient

from recoup.api import create_app
from recoup.constants import PLAYBOOK_FOR_CASE_TYPE


def test_settings_lists_every_playbook_as_the_agent_reads_it(database):
    playbooks = {playbook["case_type"]: playbook for playbook in TestClient(create_app(database)).get("/playbooks").json()}

    assert list(playbooks) == list(PLAYBOOK_FOR_CASE_TYPE)
    subscription = playbooks["subscription"]
    assert subscription["title"] == "Forgotten or unwanted subscription"
    assert subscription["description"].startswith("A subscription, free trial")
    assert subscription["instructions"].startswith("## 1. Get the facts straight")
    assert "Mark the case won only when" in subscription["instructions"]
