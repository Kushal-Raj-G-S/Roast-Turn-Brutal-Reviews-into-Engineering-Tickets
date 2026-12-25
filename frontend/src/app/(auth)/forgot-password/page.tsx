"use client";

/** Ask for a password reset link. The link comes back through /api/auth/callback. */

import { useState } from "react";
import { Mail } from "lucide-react";
import { AuthCard, AuthField, AuthFooter, AuthSubmit } from "@/components/auth/AuthCard";
import { supabase } from "@/lib/supabase/client";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { error: resetError } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${window.location.origin}/api/auth/callback`,
    });
    if (resetError) setError(resetError.message);
    else setSent(true);
    setBusy(false);
  };

  return sent ? (
    <AuthCard title="Check your email" subtitle={`If ${email} has an account, a reset link is on its way`}>
      <p className="text-sm text-neutral-400 text-center">
        Open the link in this browser to choose a new password.
      </p>
      <AuthFooter text="Remembered it?" href="/login" link="Sign in" />
    </AuthCard>
  ) : (
    <AuthCard title="Forgot your password?" subtitle="We'll email you a link to set a new one" error={error}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField id="email" label="Email" icon={Mail} type="email" autoComplete="email"
          placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <AuthSubmit busy={busy}>Send reset link</AuthSubmit>
      </form>
      <AuthFooter text="Remembered it?" href="/login" link="Sign in" />
    </AuthCard>
  );
}
