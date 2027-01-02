import { Suspense } from "react";
import { AdminCalls } from "@/components/AdminCalls";

// The filters (?range=7d&reason=CANCEL_ORDER) are read in the browser, inside Suspense.
export default function AdminCallsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-stone-600">Loading calls...</p>}>
      <AdminCalls />
    </Suspense>
  );
}