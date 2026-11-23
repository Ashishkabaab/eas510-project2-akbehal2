# Central settings for the project. Other files import from here.

# Cheap model for iteration (Claude Haiku 5.5: $0.10 / $0.50 per 1M input / output tokens).
MODEL = "claude-haiku-5-5"

# Upper limit on tokens the model may generate in one reply (includes its hidden thinking).
# Set high so replies are not cut off; you only pay for tokens actually generated.
MAX_TOKENS = 16000
