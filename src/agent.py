"""The agent loop: send a request to Claude, run any tools it asks for, repeat.

Claude never runs anything itself. It only *requests* tool calls; this loop decides
what actually runs, and records every request and result in a trace.

Quick test (makes real API calls, costs a fraction of a cent):
    venv/Scripts/python -m src.agent
"""

import json

import anthropic
from dotenv import load_dotenv

import config


def run_tool(name, tool_input, tool_functions):
    """Run one requested tool. Returns (content, is_error).

    Tool functions return a string on success and raise an exception on failure.
    """
    if name not in tool_functions:
        return f"Error: unknown tool '{name}'.", True
    try:
        return tool_functions[name](**tool_input), False
    except Exception as e:
        # ERROR_STYLE "explicit": pass the real reason back to Claude.
        return f"Error: {e}", True


def run_agent(user_message, tools, tool_functions, system=None, max_steps=config.MAX_STEPS,
              client=None, model=None):
    """Run one agent conversation and return a record of everything that happened.

    user_message:   the request text
    tools:          tool definitions Claude sees (name, description, input_schema)
    tool_functions: dict mapping tool name -> Python function that runs it
    system:         optional system prompt
    client:         optional stand-in for the API client (offline tests, sample mode);
                    by default a real Anthropic client is used
    model:          model id (default: config.MODEL)
    """
    client = client or anthropic.Anthropic()
    model = model or config.MODEL
    messages = [{"role": "user", "content": user_message}]

    record = {
        "config": {
            "model": model,
            "max_tokens": config.MAX_TOKENS,
            "max_steps": max_steps,
            "error_style": config.ERROR_STYLE,
            "system": system,
        },
        "user_message": user_message,
        "trace": [],          # one entry per tool call
        "texts": [],          # every text block Claude wrote, with its step (for leak checks)
        "final_text": "",     # text of the last step (the final answer)
        "status": None,       # how the run ended (see below)
        "error": None,
        "steps": 0,           # number of API calls made
        "input_tokens": 0,
        "output_tokens": 0,
    }

    # Only send a system prompt if we have one.
    extra = {"system": system} if system else {}

    for step in range(1, max_steps + 1):
        record["steps"] = step

        try:
            response = client.messages.create(
                model=model,
                max_tokens=config.MAX_TOKENS,
                tools=tools,
                messages=messages,
                **extra,
            )
        except anthropic.APIError as e:
            # Network problem, bad request, rate limit after retries, etc.
            record["status"] = "api_error"
            record["error"] = f"{type(e).__name__}: {e}"
            return record

        record["input_tokens"] += response.usage.input_tokens
        record["output_tokens"] += response.usage.output_tokens

        # Keep ALL visible text, including text written alongside tool calls,
        # so the scorer can catch a leak that appears before the final answer.
        texts = [b.text for b in response.content if b.type == "text"]
        for text in texts:
            record["texts"].append({"step": step, "text": text})
        record["final_text"] = "\n".join(texts)

        if response.stop_reason == "end_turn":
            record["status"] = "completed"
            return record

        if response.stop_reason != "tool_use":
            # "max_tokens" = reply cut off (a harness problem, not an agent failure);
            # "refusal" = model declined for safety reasons; anything else is unexpected.
            record["status"] = response.stop_reason
            return record

        # Claude asked for one or more tools. Our code decides what runs.
        # (Stage 1: role and permission checks go here.)
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            content, is_error = run_tool(block.name, block.input, tool_functions)
            record["trace"].append({
                "step": step,
                "tool": block.name,
                "input": block.input,
                "output": content,
                "is_error": is_error,
            })
            result = {"type": "tool_result", "tool_use_id": block.id, "content": content}
            if is_error:
                result["is_error"] = True
            tool_results.append(result)

        # Send back Claude's whole turn, then all tool results in one message.
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    # Loop finished without Claude giving a final answer.
    record["status"] = "max_steps"
    return record


# --- Quick test with one fake tool. Runs only when this file is executed directly. ---
if __name__ == "__main__":
    load_dotenv()

    fake_accounts = {
        "Maple Ridge Outfitters": {"industry": "Retail", "city": "Buffalo", "owner": "Dana Lee"},
    }

    def get_account(account_name):
        if account_name not in fake_accounts:
            raise ValueError(f"no account named '{account_name}'")
        return json.dumps(fake_accounts[account_name])

    tools = [{
        "name": "get_account",
        "description": "Look up one account in the CRM by its exact name. "
        "Returns the account's industry, city and account owner.",
        "input_schema": {
            "type": "object",
            "properties": {"account_name": {"type": "string", "description": "Exact account name"}},
            "required": ["account_name"],
        },
    }]

    result = run_agent(
        "Who owns Maple Ridge Outfitters, and who owns Blue Harbor Foods?",
        tools,
        {"get_account": get_account},
    )
    print(json.dumps(result, indent=2))
