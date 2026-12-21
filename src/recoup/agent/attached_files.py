"""Shows the model a case's files, only for the length of one call.

The conversation in the checkpoint holds file ids. Putting the bytes there would write every
photo again at each step of every run. Files come from the user, on their message, or from the
agent opening one in a connected account, on that tool's result.
"""

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage

from ..files import model_content

FILE_IDS_KEY = "file_ids"


def message_with_files(text: str, file_ids: list[str]) -> HumanMessage:
    return HumanMessage(content=text, additional_kwargs={FILE_IDS_KEY: file_ids} if file_ids else {})


class AttachedFiles(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        file_ids = [file_id for message in request.messages for file_id in _file_ids(message)]
        if not file_ids:
            return handler(request)
        blocks = model_content(request.runtime.context.database, file_ids)
        return handler(request.override(messages=_with_files(request.messages, blocks)))


def _file_ids(message: BaseMessage) -> list[str]:
    return message.additional_kwargs.get(FILE_IDS_KEY, [])


def _with_files(messages: list[BaseMessage], blocks: dict[str, list[dict]]) -> list[BaseMessage]:
    shown: list[BaseMessage] = []
    opened: list[dict] = []  # tool results can only hold text, so their files follow in a message of their own
    for message in messages:
        if opened and not isinstance(message, ToolMessage):
            shown.append(HumanMessage(content=opened))
            opened = []
        file_blocks = [block for file_id in _file_ids(message) for block in blocks.get(file_id, [])]
        if isinstance(message, ToolMessage):
            opened += file_blocks
        elif file_blocks:
            message = message.model_copy(update={"content": [{"type": "text", "text": message.content}, *file_blocks]})
        shown.append(message)
    return [*shown, HumanMessage(content=opened)] if opened else shown
