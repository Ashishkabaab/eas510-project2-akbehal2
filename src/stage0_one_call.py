"""Stage 0, step 1: make one API call to Claude and print the reply and token usage.

Run from the repo root:
    venv/Scripts/python -m src.stage0_one_call
"""

import anthropic
from dotenv import load_dotenv

import config

# Read ANTHROPIC_API_KEY from the .env file into the environment.
load_dotenv()

# The client finds ANTHROPIC_API_KEY in the environment by itself.
client = anthropic.Anthropic()

response = client.messages.create(
    model=config.MODEL,
    max_tokens=config.MAX_TOKENS,
    messages=[
        {"role": "user", "content": "In one sentence, what is a CRM system?"}
    ],
)

# The reply is a list of content blocks. Print only the text blocks.
print("Reply:")
for block in response.content:
    if block.type == "text":
        print(block.text)

print()
print("Stop reason:  ", response.stop_reason)
print("Input tokens: ", response.usage.input_tokens)
print("Output tokens:", response.usage.output_tokens)
