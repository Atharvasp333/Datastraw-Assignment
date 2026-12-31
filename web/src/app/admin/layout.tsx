import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { AdminNav } from "@/components/AdminNav";

export const metadata: Metadata = { title: "Manager view | Aura Skincare" };

// The manager's pages: Dashboard, Calls and Voice settings, plus one call at /admin/CALL-0001.
// There is no login, see docs/DEPLOY.md.
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <div className="mx-auto w-full max-w-6xl px-6 py-4">
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-stone-900">Aura Skincare: manager view</h1>
          <p className="text-sm text-stone-500">How Aria is doing, every call she took, and how she sounds.</p>
        </div>
        <Link href="/" className="text-sm font-medium text-emerald-800 hover:underline">
          Customer view
        </Link>
      </header>
      <Suspense fallback={<div className="h-10" />}>
        <AdminNav />
      </Suspense>
      <div className="mt-4">{children}</div>
    </div>
  );
}