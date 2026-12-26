from app.db.supabase import get_admin

# All tables that should exist (in dependency order)
REQUIRED_TABLES = [
    "profiles",
    "projects",
    "thread",
    "reference",
    "reference_metrics",
    "project_reference",
    "chat",
    "chat_results",
    "paper_embeddings",
    "paper_passages",
]


def check_tables() -> None:
    """Check which required tables exist via Supabase REST API."""
    supabase = get_admin()
    missing = []
    for table in REQUIRED_TABLES:
        try:
            supabase.table(table).select("*").limit(0).execute()
        except Exception as e:
            missing.append(table)
            print(f"  [UNAVAILABLE] Table '{table}': {e}")

    if missing:
        print(f"\n  Unavailable tables: {missing}")
        print("  Run migration.sql in Supabase Dashboard > SQL Editor.")
    else:
        print("All required tables found.")
