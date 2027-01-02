import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminCall } from "@/components/AdminCall";

export const metadata: Metadata = { title: "Call | Aura Skincare" };

// The call ID is read in the browser (useParams), inside Suspense, so the page itself stays static.
export default function AdminCallPage() {
  return (
    <Suspense fallback={<p className="text-sm text-stone-600">Loading call...</p>}>
      <AdminCall />
    </Suspense>
  );
}