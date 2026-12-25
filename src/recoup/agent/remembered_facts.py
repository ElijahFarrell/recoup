"""Tells the model what we know about the user from their other cases.

Read fresh for every model call and never written to the conversation, so a case that has been
running for weeks knows about a change at once, and forgets what the user deleted.
"""

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import SystemMessage

from ..memory import facts_for_agent


class RememberedFacts(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        context = request.runtime.context
        with context.database.transaction() as session:
            facts = facts_for_agent(session, context.case_id)
        if not facts:
            return handler(request)
        instructions = request.system_message.content_blocks if request.system_message else []
        return handler(request.override(system_message=SystemMessage(content_blocks=[*instructions, {"type": "text", "text": facts}])))
