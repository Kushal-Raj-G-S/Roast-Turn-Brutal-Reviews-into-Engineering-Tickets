-- Lock the tables that the website reads straight from the browser.
--
-- The website's public key is in every visitor's browser, so these rules are the
-- only thing between a visitor and the data. Signed-in users can read their own
-- rows and delete their own uploads; nothing else goes through the public API.
-- The backend is not affected: it connects as the owner of these tables.
--
-- Safe to run again. To undo: ALTER TABLE ... DISABLE ROW LEVEL SECURITY, then
-- GRANT ALL ON ... TO anon, authenticated.

BEGIN;
-- Give up quickly rather than block the site behind another transaction.
SET LOCAL lock_timeout = '5s';

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'uploads', 'clusters', 'profiles', 'reviews', 'severity_explanations',
    'user_monthly_usage', 'user_statistics', 'push_subscriptions', 'processed_events'
  ] LOOP
    IF to_regclass('public.' || t) IS NOT NULL THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
      EXECUTE format('REVOKE ALL ON public.%I FROM anon, authenticated', t);
    END IF;
  END LOOP;
END $$;

GRANT SELECT, DELETE ON public.uploads TO authenticated;
GRANT SELECT ON public.clusters, public.profiles TO authenticated;

DROP POLICY IF EXISTS "Read own uploads" ON public.uploads;
CREATE POLICY "Read own uploads" ON public.uploads
  FOR SELECT TO authenticated USING (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS "Delete own uploads" ON public.uploads;
CREATE POLICY "Delete own uploads" ON public.uploads
  FOR DELETE TO authenticated USING (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS "Read clusters of own uploads" ON public.clusters;
CREATE POLICY "Read clusters of own uploads" ON public.clusters
  FOR SELECT TO authenticated
  USING (upload_id IN (SELECT id FROM public.uploads WHERE user_id = (SELECT auth.uid())));

DROP POLICY IF EXISTS "Read own profile" ON public.profiles;
CREATE POLICY "Read own profile" ON public.profiles
  FOR SELECT TO authenticated USING (id = (SELECT auth.uid()));

COMMIT;
