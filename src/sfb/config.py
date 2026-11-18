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
