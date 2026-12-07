import os


def normalize_database_url(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// URLs; SQLAlchemy must be told to use psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "postgresql+psycopg://shift:shift@localhost:5432/shift"))

# Demo-mode and capacity settings are read when needed (not at import) so tests can change them.


def read_only() -> bool:
    """READ_ONLY=1: every write is refused. Used for the public demo."""
    return os.getenv("READ_ONLY", "").lower() in ("1", "true", "yes")


def demo_max_solve_seconds() -> float:
    """In read-only mode a visitor's request can never make the solver run longer than this."""
    return float(os.getenv("DEMO_MAX_SOLVE_SECONDS", "3"))


def solver_workers() -> int:
    """Threads per solve. Keep it low on small hosts (the solver is the only heavy thing the server does)."""
    return int(os.getenv("SOLVER_WORKERS", "8"))


def max_concurrent_solves() -> int:
    return int(os.getenv("MAX_CONCURRENT_SOLVES", "2"))


def explain_requests_per_minute() -> int:
    """Per visitor. 0 turns the limit off."""
    return int(os.getenv("EXPLAIN_REQUESTS_PER_MINUTE", "20"))
