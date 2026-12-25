/**
 * Supabase Client Configuration
 * ==============================
 * Browser-side Supabase client
 */

import { createBrowserClient } from '@supabase/ssr';

export const supabase = createBrowserClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
);

// GitHub has to be switched on in Supabase (Authentication > Providers) first.
// Until then the button only leads to an error, so it stays hidden.
export const GITHUB_LOGIN_ENABLED = process.env.NEXT_PUBLIC_GITHUB_LOGIN === 'true';
