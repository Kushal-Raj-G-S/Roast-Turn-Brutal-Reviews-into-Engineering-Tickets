"use client";

/** The logo, glass card and form pieces shared by the sign-up and password pages. */

import { motion } from "framer-motion";
import Link from "next/link";
import { AlertCircle, ArrowRight, Loader2, type LucideIcon } from "lucide-react";

export function AuthCard({
  title,
  subtitle,
  error,
  children,
}: {
  title: string;
  subtitle: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="w-full max-w-md">
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-8"
      >
        <Link href="/" className="inline-flex items-center gap-2">
          <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-orange-500 to-red-600 flex items-center justify-center shadow-lg shadow-orange-500/25">
            <span className="text-2xl">🔥</span>
          </div>
          <span className="font-black text-3xl bg-gradient-to-r from-orange-500 to-red-600 bg-clip-text text-transparent">
            ROAST
          </span>
        </Link>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="relative rounded-3xl bg-white/5 backdrop-blur-xl border border-white/10 p-8 shadow-2xl"
      >
        <div className="absolute -top-20 left-1/2 -translate-x-1/2 w-64 h-64 bg-orange-500/20 rounded-full blur-3xl pointer-events-none" />

        <div className="relative text-center mb-8">
          <h1 className="text-2xl font-bold text-white mb-2">{title}</h1>
          <p className="text-neutral-400">{subtitle}</p>
        </div>

        {error && (
          <div
            role="alert"
            className="relative mb-6 p-4 rounded-xl bg-red-500/10 border border-red-500/20 flex items-start gap-3"
          >
            <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
            <p className="text-sm text-red-300">{error}</p>
          </div>
        )}

        <div className="relative">{children}</div>
      </motion.div>
    </div>
  );
}

export function AuthField({
  label,
  icon: Icon,
  id,
  ...input
}: { label: string; icon: LucideIcon; id: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-neutral-400 mb-2">
        {label}
      </label>
      <div className="relative">
        <Icon className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-neutral-500" />
        <input
          id={id}
          required
          className="w-full pl-12 pr-4 py-3 rounded-xl bg-white/5 border border-white/10 text-white placeholder:text-neutral-600 focus:outline-none focus:border-orange-500/50 focus:ring-1 focus:ring-orange-500/50 transition-all"
          {...input}
        />
      </div>
    </div>
  );
}

export function AuthSubmit({ busy, children }: { busy: boolean; children: React.ReactNode }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="w-full flex items-center justify-center gap-2 py-3 rounded-xl bg-gradient-to-r from-orange-500 to-red-600 text-white font-semibold hover:shadow-lg hover:shadow-orange-500/25 disabled:opacity-60 disabled:cursor-not-allowed transition-all"
    >
      {children}
      {busy ? <Loader2 className="w-5 h-5 animate-spin" /> : <ArrowRight className="w-5 h-5" />}
    </button>
  );
}

export function AuthFooter({ text, href, link }: { text: string; href: string; link: string }) {
  return (
    <p className="text-center text-sm text-neutral-500 mt-8">
      {text}{" "}
      <Link href={href} className="text-orange-400 hover:text-orange-300 transition-colors">
        {link}
      </Link>
    </p>
  );
}
