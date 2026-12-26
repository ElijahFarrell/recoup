"""The email accounts a person connected, by address.

Composio knows an account by its own id, and a new one comes with every sign-in. We remember emails and
conversations by address instead, so reconnecting an account picks up where it was.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .constants import ConnectorName
from .db import Database, insert_once
from .models import ConnectedEmail, User

MAX_ACCOUNTS = 5  # of one kind. Every search goes through all of them.


@dataclass(frozen=True)
class EmailAccount:
    address: str
    # What Composio calls it. None leaves the choice to Composio.
    account_id: str | None = None


def accounts_of(session: Session, owner_id: str, connector: ConnectorName) -> list[EmailAccount]:
    """The one emails go out from by default comes first: the user's choice, or else their oldest."""
    rows = session.scalars(
        select(ConnectedEmail)
        .where(ConnectedEmail.owner_id == owner_id, ConnectedEmail.connector == connector)
        .order_by(ConnectedEmail.connected_at, ConnectedEmail.account_id)
    ).all()
    # Someone can sign in to the same address twice. The newer sign-in counts, in the older one's place.
    by_address = {row.address: EmailAccount(row.address, row.account_id) for row in rows}
    default = next((row.address for row in rows if row.is_default), None)
    return sorted(by_address.values(), key=lambda account: account.address != default)


def ids_of(session: Session, owner_id: str, connector: ConnectorName, address: str) -> set[str]:
    """Every sign-in to one address."""
    return set(session.scalars(select(ConnectedEmail.account_id).where(
        ConnectedEmail.owner_id == owner_id, ConnectedEmail.connector == connector, ConnectedEmail.address == address,
    )))


def set_default(session: Session, owner_id: str, connector: ConnectorName, address: str) -> None:
    session.execute(
        update(ConnectedEmail)
        .where(ConnectedEmail.owner_id == owner_id, ConnectedEmail.connector == connector)
        .values(is_default=ConnectedEmail.address == address)
    )


def remember_accounts(
    database: Database, owner_id: str, active: Mapping[str, ConnectorName], find_address: Callable[[str, ConnectorName], str | None]
) -> None:
    """Bring our list in line with Composio's `active` ones, oldest first. Only a new one has to be asked for its address."""
    with database.transaction() as session:
        known = set(session.scalars(select(ConnectedEmail.account_id).where(ConnectedEmail.owner_id == owner_id)))
    addresses = {account_id: find_address(account_id, name) for account_id, name in active.items() if account_id not in known}
    gone = known - active.keys()
    if not any(addresses.values()) and not gone:
        return
    with database.transaction() as session:
        if session.get(User, owner_id) is None:
            return  # they deleted their account meanwhile
        for account_id, address in addresses.items():
            if address:
                row = ConnectedEmail(account_id=account_id, owner_id=owner_id, connector=active[account_id], address=address.lower())
                insert_once(session, row, ConnectedEmail.account_id == account_id)
        session.execute(delete(ConnectedEmail).where(ConnectedEmail.owner_id == owner_id, ConnectedEmail.account_id.in_(gone)))
