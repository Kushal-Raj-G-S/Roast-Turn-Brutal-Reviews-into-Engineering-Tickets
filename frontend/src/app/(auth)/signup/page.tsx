"use client";

/** Sign up with an email and password. Google sign-up is the login page's button. */

import { useState } from "react";
import { Lock, Mail, User } from "lucide-react";
import { AuthCard, AuthField, AuthFooter, AuthSubmit } from "@/components/auth/AuthCard";
import { supabase } from "@/lib/supabase/client";

export default function SignupPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { data, error: signUpError } = await supabase.auth.signUp({
      email,
      password,
      options: {
        data: { full_name: name.trim() },
        emailRedirectTo: `${window.location.origin}/api/auth/callback`,
      },
    });
    if (signUpError) {
      setError(signUpError.message);
      setBusy(false);
      return;
    }
    // No session means the address has to be confirmed by email first.
    if (data.session) window.location.href = "/dashboard";
    else setSent(true);
  };

  if (sent) {
    return (
      <AuthCard title="Check your email" subtitle={`We sent a link to ${email}`}>
        <p className="text-sm text-neutral-400 text-center">
          Open it in this browser to confirm your address and start roasting. Nothing there? Look in
          spam, or you may already have an account.
        </p>
        <AuthFooter text="Already confirmed?" href="/login" link="Sign in" />
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Create your account" subtitle="Turn brutal reviews into tickets" error={error}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField id="name" label="Name" icon={User} autoComplete="name" placeholder="Your name"
          value={name} onChange={(e) => setName(e.target.value)} />
        <AuthField id="email" label="Email" icon={Mail} type="email" autoComplete="email"
          placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <AuthField id="password" label="Password" icon={Lock} type="password" autoComplete="new-password"
          minLength={6} placeholder="At least 6 characters" value={password}
          onChange={(e) => setPassword(e.target.value)} />
        <AuthSubmit busy={busy}>Create account</AuthSubmit>
      </form>
      <AuthFooter text="Already have an account?" href="/login" link="Sign in" />
    </AuthCard>
  );
}
