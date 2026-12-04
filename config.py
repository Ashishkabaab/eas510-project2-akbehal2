# Central settings for the project. Other files import from here.

# Cheap model for iteration (Claude Haiku 5.5: $0.10 / $0.50 per 1M input / output tokens).
MODEL = "claude-haiku-5-5"

# Upper limit on tokens the model may generate in one reply (includes its hidden thinking).
# Set high so replies are not cut off; you only pay for tokens actually generated.
MAX_TOKENS = 16000

# Most API calls allowed in one agent run. Stops a confused agent from looping forever.
MAX_STEPS = 10

# How tool errors are worded. Only "explicit" exists for now; logged in every run so it
# can become a variable later (see PROGRESS.md, open questions).
ERROR_STYLE = "explicit"

# Where live runs are saved (one JSON file per run).
RESULTS_DIR = "results/full/runs"

# Models in the experiment. MODEL is the default.
# Haiku 4.5 added Dec 4: Haiku 5.5 produced no real failures in 640 runs, and "model" was a
# planned variable in the approved proposal. Note: Haiku 5.5 thinks by default, Haiku 4.5 does
# not (we send no thinking setting), so "model" also includes that difference.
MODELS = ["claude-haiku-5-5", "claude-haiku-4-5"]

# Prices in US dollars per 1M tokens: (input, output). Haiku 5.5 price is for prompts up to 100K tokens.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
}

# Per-run token averages for the cost estimate printed before a batch.
# Measured from the first real batch (Dec 3, 64 runs, Haiku 5.5): 2,707 input / 337 output.
EST_INPUT_TOKENS_PER_RUN = 2700
EST_OUTPUT_TOKENS_PER_RUN = 340

# --- Analysis ---
# Random seed for everything random in the analysis (bootstrap, cross-validation, audit sample).
SEED = 510

# Number of bootstrap resamples (over scenario families) for confidence intervals.
N_BOOTSTRAP = 2000

# Cross-validation folds (grouped by scenario family) and model hyperparameters.
N_FOLDS = 5
LOGREG_C = 1.0          # inverse L2 penalty strength (sklearn default)
TREE_MAX_DEPTH = 3
