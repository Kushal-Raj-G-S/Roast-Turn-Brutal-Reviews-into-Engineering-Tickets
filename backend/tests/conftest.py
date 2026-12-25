"""The app refuses to import without a login service address; tests never call it."""

import os

os.environ.setdefault("SUPABASE_URL", "http://supabase.invalid")
os.environ.setdefault("SUPABASE_ANON_KEY", "test.placeholder.key")
