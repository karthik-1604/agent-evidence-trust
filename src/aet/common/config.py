"""Fixed design constants. Changing any of these changes the benchmark, so log it in journey.md."""

# Snapshot strata: (label, min_age_hours inclusive, max_age_hours exclusive)
AGE_BUCKETS = [
    ("0-6h", 0, 6),
    ("6-24h", 6, 24),
    ("1-3d", 24, 72),
    ("3-7d", 72, 168),
    ("7-14d", 168, 336),
    ("14-21d", 336, 504),
]

# Generic client name: no personal details in requests to outside services.
USER_AGENT = "Mozilla/5.0 (compatible; search-freshness-bench/0.1; research benchmark)"

# Seconds between requests to the newswire site: be polite.
NEWSWIRE_DELAY_S = 1.0

# Release text sent to the authoring model is truncated to this many characters.
MAX_RELEASE_CHARS = 6000

# Models are PINNED, never auto-upgraded: a newer model can cost several times more.
# Override only deliberately, via SFB_AUTHOR_MODEL / SFB_GATE_MODEL.
AUTHOR_MODEL = ("gemini", "gemini-3.1-flash-lite")   # structured extraction; Lite is enough
GATE_MODEL = ("groq", "openai/gpt-oss-120b")         # different family from the author

# Approximate list prices, USD per 1M tokens (input, output), checked 2026-11-18.
# Used only to print a spend estimate after each run; the provider's bill is the truth.
PRICES_PER_M = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "openai/gpt-oss-120b": (0.15, 0.60),   # Groq free tier costs 0 within its daily limits
    "qwen/qwen3.8-27b": (0.80, 4.00),      # Groq list price (Nov 2026); free tier costs 0 within daily limits
    "gemini-4-argon": (2.00, 10.00),       # introductory price through 2026-11-30; doubles on 2026-12-01
}

# Stop a run after this many consecutive LLM errors instead of burning through every candidate.
MAX_CONSECUTIVE_ERRORS = 3
