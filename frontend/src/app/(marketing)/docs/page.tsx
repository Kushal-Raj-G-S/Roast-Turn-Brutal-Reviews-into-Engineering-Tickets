"use client";

/**
 * Documentation Page - API Reference & Getting Started
 * ====================================================
 * Comprehensive docs for developers
 */

import { motion } from "framer-motion";
import { Code, FileText, Zap, Shield } from "lucide-react";

const API = "https://roast-systems-api-f43013cfbb54.herokuapp.com";

const sections = [
  {
    title: "Getting Started",
    icon: Zap,
    content: [
      {
        subtitle: "Log In",
        description:
          "Create an account on this site first. Logging in returns an access token, which every other request needs. It lasts about an hour.",
        code: `curl -X POST ${API}/auth/login \\
  -H "Content-Type: application/json" \\
  -d '{"email": "you@company.com", "password": "..."}'

Response:
  {
    "access_token": "eyJ...",
    "refresh_token": "...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": { ... }
  }`,
      },
    ],
  },
  {
    title: "Uploads",
    icon: FileText,
    content: [
      {
        subtitle: "Upload Reviews",
        description: "Send a CSV file. Processing carries on in the background.",
        code: `curl -X POST ${API}/upload \\
  -H "Authorization: Bearer ACCESS_TOKEN" \\
  -F "file=@reviews.csv"

Response:
  {
    "upload_id": 42,
    "status": "pending",
    "message": "Upload created successfully. ..."
  }`,
      },
      {
        subtitle: "Check Progress",
        description: "Ask every few seconds until the status is completed or failed.",
        code: `GET /uploads/{upload_id}/progress

Response:
  {
    "upload_id": 42,
    "status": "completed",
    "filename": "reviews.csv",
    "total_reviews": 1500,
    "filtered_noise": 1138,
    "clusters_created": 2,
    ...
  }`,
      },
    ],
  },
  {
    title: "Clusters",
    icon: Code,
    content: [
      {
        subtitle: "List Clusters",
        description: "The issues found in one of your uploads",
        code: `GET /uploads/{upload_id}/clusters

Response:
  [
    {
      "id": 7,
      "title": "...",
      "severity": "high",
      "status": "fresh_roast",
      "review_count": 162,
      ...
    }
  ]`,
      },
      {
        subtitle: "Get Cluster Details",
        description: "One issue with its root-cause report and sample reviews",
        code: `GET /clusters/{cluster_id}

Response:
  {
    "id": 7,
    "title": "...",
    "severity": "high",
    "rca_title": "...",
    "rca_hypothesis": "...",
    "rca_steps": "...",
    "rca_fix": "...",
    "affected_versions": ["..."],
    "sample_reviews": [{ "content": "...", "rating": 1, ... }],
    ...
  }`,
      },
      {
        subtitle: "Change Status",
        description:
          "Mark an issue resolved, and a later upload will tell you if the fix didn't hold. Statuses: fresh_roast, assigned, in_progress, resolved, wont_fix.",
        code: `PATCH /clusters/{cluster_id}/status

Body:
  { "status": "resolved" }`,
      },
    ],
  },
  {
    title: "Everything Else",
    icon: Shield,
    content: [
      {
        subtitle: "Full API Reference",
        description: "Every endpoint, generated from the running backend. You can try them there too.",
        code: `${API}/docs`,
      },
    ],
  },
];

const csvFormat = {
  required: [["content", "The review itself. Also accepted: text, review and similar names"]],
  optional: [
    ["score", "Stars from 1 to 5. Also accepted: rating, stars"],
    ["appVersion", "Shows which app versions an issue affects"],
  ],
  example: `content,score,appVersion
"Great app! Love the features",5,2.4.0
"Crashes on startup",1,2.4.1
"Good but needs improvement",3,2.4.1`,
};

export default function DocsPage() {
  return (
    <div className="min-h-screen bg-black text-white">
      {/* Header Section */}
      <section className="relative pt-32 pb-20">
        <div className="max-w-7xl mx-auto px-6">
          <motion.div
            className="text-center"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
          >
            <h1 className="text-5xl md:text-6xl font-bold mb-6 tracking-tight uppercase">
              Developer{" "}
              <span className="bg-gradient-to-r from-orange-500 to-red-600 bg-clip-text text-transparent">
                Documentation
              </span>
            </h1>
            <p className="text-lg text-neutral-400 max-w-2xl mx-auto">
              Everything you need to integrate ROAST into your workflow
            </p>
          </motion.div>
        </div>
      </section>

      {/* CSV Format Section */}
      <section className="relative pb-20">
        <div className="max-w-5xl mx-auto px-6">
          <motion.div
            className="bg-neutral-900/50 border border-neutral-800 rounded-2xl p-8"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
          >
            <h2 className="text-2xl font-bold mb-6 uppercase tracking-wide">CSV Format</h2>
            
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold mb-2 text-green-500">Required Columns</h3>
                <ul className="list-disc list-inside text-neutral-300 space-y-1">
                  {csvFormat.required.map(([col, about]) => (
                    <li key={col}><code className="text-orange-500">{col}</code> - {about}</li>
                  ))}
                </ul>
              </div>

              <div>
                <h3 className="text-lg font-bold mb-2 text-blue-500">Optional Columns</h3>
                <ul className="list-disc list-inside text-neutral-300 space-y-1">
                  {csvFormat.optional.map(([col, about]) => (
                    <li key={col}><code className="text-orange-500">{col}</code> - {about}</li>
                  ))}
                </ul>
              </div>

              <div>
                <h3 className="text-lg font-bold mb-2">Example CSV</h3>
                <pre className="bg-black/50 p-4 rounded-lg overflow-x-auto text-sm border border-neutral-800">
                  <code className="text-neutral-300 font-mono">{csvFormat.example}</code>
                </pre>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* API Documentation Sections */}
      <section className="relative pb-32">
        <div className="max-w-5xl mx-auto px-6 space-y-20">
          {sections.map((section, sectionIndex) => (
            <motion.div
              key={section.title}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: sectionIndex * 0.1 }}
            >
              <div className="flex items-center gap-3 mb-8">
                <section.icon className="w-8 h-8 text-orange-500" />
                <h2 className="text-3xl font-bold">{section.title}</h2>
              </div>

              <div className="space-y-8">
                {section.content.map((item, itemIndex) => (
                  <div
                    key={itemIndex}
                    className="bg-neutral-900/50 border border-neutral-800 rounded-2xl p-8"
                  >
                    <h3 className="text-xl font-bold mb-2">{item.subtitle}</h3>
                    <p className="text-neutral-400 mb-6">{item.description}</p>

                    <pre className="bg-black/50 p-6 rounded-lg overflow-x-auto border border-neutral-800">
                      <code className="text-sm text-neutral-300 font-mono">{item.code}</code>
                    </pre>
                  </div>
                ))}
              </div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* Support Section */}
      <section className="relative pb-32">
        <div className="max-w-5xl mx-auto px-6">
          <motion.div
            className="bg-gradient-to-br from-orange-500/10 to-red-600/10 border-2 border-orange-500/50 rounded-2xl p-12 text-center"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
          >
            <h2 className="text-2xl font-bold mb-4">Need Help?</h2>
            <p className="text-neutral-300 mb-6">
              Something not working? Open an issue on GitHub
            </p>
            <a
              href="https://github.com/Kushal-Raj-G-S/Roast-Turn-Brutal-Reviews-into-Engineering-Tickets/issues"
              className="inline-block px-8 py-3 bg-gradient-to-r from-orange-500 to-red-600 rounded-full font-semibold uppercase tracking-wider text-sm hover:scale-105 transition-transform"
            >
              Open an Issue
            </a>
          </motion.div>
        </div>
      </section>
    </div>
  );
}
