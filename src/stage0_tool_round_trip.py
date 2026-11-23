"""Stage 0, step 2: one tool round trip by hand (two API calls, no loop).

Call 1: Claude sees a tool description and asks us to call the tool.
Our code: runs the tool (a plain Python function with fake data).
Call 2: we send the tool's result back; Claude writes the final answer.

Run from the repo root:
    venv/Scripts/python -m src.stage0_tool_round_trip
"""

import json

import anthropic
from dotenv import load_dotenv

import config

load_dotenv()
client = anthropic.Anthropic()


# --- The tool, as Claude sees it: a name, a description, and an input schema. ---
TOOLS = [
    {
        "name": "get_account",
        "description": "Look up one account in the CRM by its exact name. "
        "Returns the account's industry, city and account owner.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_name": {
                    "type": "string",
                    "description": "Exact account name, e.g. 'Maple Ridge Outfitters'",
                }
            },
            "required": ["account_name"],
        },
    }
]


# --- The tool, as our code runs it: a normal Python function. ---
FAKE_ACCOUNTS = {
    "Maple Ridge Outfitters": {"industry": "Retail", "city": "Buffalo", "owner": "Dana Lee"},
}


def get_account(account_name):
    """Return the account as a JSON string, or None if it does not exist."""
    account = FAKE_ACCOUNTS.get(account_name)
    if account is None:
        return None
    return json.dumps(account)


# --- Call 1: ask a question that needs the tool. ---
messages = [{"role": "user", "content": "Who owns Maple Ridge Outfitters?"}]

response = client.messages.create(
    model=config.MODEL,
    max_tokens=config.MAX_TOKENS,
    tools=TOOLS,
    messages=messages,
)
print("Call 1 stop reason:", response.stop_reason)

tool_calls = [block for block in response.content if block.type == "tool_use"]
if not tool_calls:
    print("Claude answered without using the tool. Nothing to run.")
    raise SystemExit

# --- Our code decides what runs. Here we just run the one tool we know. ---
tool_results = []
for call in tool_calls:
    print(f"Claude requested: {call.name}({call.input})  id={call.id}")

    result = get_account(call.input["account_name"])
    if result is None:
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": call.id,
            "content": "Error: no account with that name.",
            "is_error": True,
        })
    else:
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": call.id,
            "content": result,
        })
    print("We returned:", tool_results[-1]["content"])

# --- Call 2: send back Claude's own turn, then our tool results. ---
messages.append({"role": "assistant", "content": response.content})
messages.append({"role": "user", "content": tool_results})

response2 = client.messages.create(
    model=config.MODEL,
    max_tokens=config.MAX_TOKENS,
    tools=TOOLS,
    messages=messages,
)

print()
print("Call 2 stop reason:", response2.stop_reason)
print("Final reply:")
for block in response2.content:
    if block.type == "text":
        print(block.text)

print()
total_in = response.usage.input_tokens + response2.usage.input_tokens
total_out = response.usage.output_tokens + response2.usage.output_tokens
print(f"Tokens (both calls): {total_in} input, {total_out} output")
