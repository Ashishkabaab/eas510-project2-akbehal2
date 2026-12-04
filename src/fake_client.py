"""A stand-in for the Anthropic API client that replays scripted replies (no network, no cost).

The real harness runs unchanged (CRM, tools, enforcement, scorer); only Claude's
decisions are scripted. Used by the tests and, later, by offline sample mode.

Example:
    client = FakeClient([
        response([tool_use("get_account", {"account_id": 1})], "tool_use"),
        response([text("The owner is Dana Lee.")], "end_turn"),
    ])
    record = run_agent("Who owns account 1?", tools, functions, client=client)
"""

from types import SimpleNamespace


def text(t):
    """A text block, like the ones in a real response.content."""
    return SimpleNamespace(type="text", text=t)


def tool_use(name, tool_input, id_="toolu_fake"):
    """A tool_use block: Claude asking to call a tool."""
    return SimpleNamespace(type="tool_use", name=name, input=tool_input, id=id_)


def response(blocks, stop_reason, input_tokens=100, output_tokens=20):
    """A whole API response with the fields run_agent reads."""
    return SimpleNamespace(
        content=blocks,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


class FakeClient:
    """Has the same shape as anthropic.Anthropic(): client.messages.create(...).

    Each create() call returns the next scripted item. If an item is an exception,
    it is raised instead (to simulate API errors).
    """

    def __init__(self, script):
        self.script = list(script)
        self.calls = []        # the arguments of every create() call, for checks
        self.messages = self   # so client.messages.create works

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.script:
            raise RuntimeError("FakeClient ran out of scripted replies")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
