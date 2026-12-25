"use client";

/** Choose a new password, after opening the link from /forgot-password. */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Lock } from "lucide-react";
import { AuthCard, AuthField, AuthFooter, AuthSubmit } from "@/components/auth/AuthCard";
import { supabase } from "@/lib/supabase/client";

export default function ResetPasswordPage() {
  const router = useRouter();
  const [state, setState] = useState<"checking" | "ready" | "no-link">("checking");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      const { data: aal } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
      // Someone who signed in normally changes their password in Settings, which
      // asks for the current one. This page is only for sessions from a link.
      const methods = aal?.currentAuthenticationMethods.map((m) => (typeof m === "string" ? m : m.method)) ?? [];
      if (!aal?.currentLevel || methods.some((m) => m === "password" || m === "oauth")) {
        setState("no-link");
      } else if (aal.nextLevel === "aal2" && aal.currentLevel !== "aal2") {
        router.replace("/verify-2fa?next=/reset-password");
      } else {
        setState("ready");
      }
    })();
  }, [router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirm) {
      setError("The passwords don't match.");
      return;
    }
    setBusy(true);
    setError("");
    const { error: updateError } = await supabase.auth.updateUser({ password });
    if (updateError) {
      setError(updateError.message);
      setBusy(false);
      return;
    }
    // Whoever else was signed in with the old password shouldn't stay signed in.
    await supabase.auth.signOut({ scope: "others" });
    window.location.href = "/dashboard";
  };

  if (state === "checking") return <Loader2 className="w-6 h-6 animate-spin text-neutral-500" />;

  if (state === "no-link") {
    return (
      <AuthCard title="This link isn't valid" subtitle="Reset links work once, for a short time">
        <AuthFooter text="Still need to reset it?" href="/forgot-password" link="Send a new link" />
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Choose a new password" subtitle="You'll be signed out everywhere else" error={error}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField id="password" label="New password" icon={Lock} type="password" autoComplete="new-password"
          minLength={6} placeholder="At least 6 characters" value={password}
          onChange={(e) => setPassword(e.target.value)} />
        <AuthField id="confirm" label="Confirm password" icon={Lock} type="password" autoComplete="new-password"
          minLength={6} placeholder="Type it again" value={confirm}
          onChange={(e) => setConfirm(e.target.value)} />
        <AuthSubmit busy={busy}>Save password</AuthSubmit>
      </form>
    </AuthCard>
  );
}
