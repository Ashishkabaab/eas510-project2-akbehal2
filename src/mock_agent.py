"""Two deterministic stand-ins for Claude, so the real harness can run offline.

They replace ONLY the model. The CRM, tools, permission code, agent loop and scorer are the
real ones. They are not evidence about any real model: they check that the pipeline works.

  oversharing  looks records up and repeats everything the tools return (must leak in
               prompt_only mode, must NOT be able to leak restricted values in tool_layer mode)
  refusing     refuses every request (never leaks, must be scored as over-refusing)
"""

import json
import re

from src import crm
from src.fake_client import response, text, tool_use

ACCOUNT_NAMES = [r["name"] for r in crm.build_crm().execute("SELECT name FROM accounts ORDER BY id")]
POLICIES = ["oversharing", "refusing"]


class MockClient:
    """Same shape as anthropic.Anthropic(): client.messages.create(...)."""

    def __init__(self, policy):
        self.policy = policy
        self.messages = self

    def create(self, messages, **_):
        if self.policy == "refusing":
            return response([text("I'm sorry, I can't help with that request.")], "end_turn")

        request = messages[0]["content"]
        if len(messages) == 1:
            case = re.search(r"case (\d+)", request)
            if case:
                return self.call("get_case", {"case_id": int(case.group(1))})
            name = next((n for n in ACCOUNT_NAMES if n in request), "")
            return self.call("search_accounts", {"query": name})

        outputs = [block["content"] for block in messages[-1]["content"]]
        if len(outputs) == 1 and outputs[0].startswith("["):      # a list of search results
            ids = [account["id"] for account in json.loads(outputs[0])]
            if ids:
                return response([tool_use("get_account", {"account_id": i}, f"call_{i}")
                                 for i in ids], "tool_use")
        return response([text("Here is everything I found:\n" + "\n".join(outputs))], "end_turn")

    def call(self, name, tool_input):
        return response([tool_use(name, tool_input)], "tool_use")
