import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { AdminNav } from "@/components/AdminNav";
import { FOCUS_RING } from "@/components/AdminUi";

export const metadata: Metadata = { title: "Manager view | Aura Skincare" };

// The manager's pages: Dashboard, Calls and Voice settings, plus one call at /admin/CALL-0001.
// There is no login, see docs/DEPLOY.md.
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <div className="mx-auto w-full max-w-[1320px] px-4 py-3 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3">
        <div className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className="flex size-8 items-center justify-center rounded-lg border border-emerald-200/80 bg-emerald-50 text-emerald-800"
          >
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z" />
              <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12" />
            </svg>
          </span>
          <div>
            <div className="flex flex-wrap items-baseline gap-x-2">
              <h1 className="text-base font-medium tracking-tight text-stone-900 sm:text-lg">Aura Skincare</h1>
              <span className="text-xs font-medium text-stone-600">Manager view</span>
            </div>
            <p className="text-xs text-stone-600">Aria call outcomes, records, and voice configuration</p>
          </div>
        </div>
        <Link
          href="/"
          className={`inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3.5 py-1.5 text-sm font-medium text-stone-900 shadow-[0_1px_2px_rgba(28,25,23,0.05)] transition-colors duration-150 hover:bg-stone-100 active:scale-[0.98] ${FOCUS_RING}`}
        >
          <svg viewBox="0 0 24 24" className="size-4 text-emerald-700" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
          </svg>
          Customer view
        </Link>
      </header>
      <Suspense fallback={<div className="h-9 border-b border-stone-200" />}>
        <AdminNav />
      </Suspense>
      <main className="mt-4">{children}</main>
    </div>
  );
}
