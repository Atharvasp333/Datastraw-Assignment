import { Suspense } from "react";
import { AdminDashboard } from "@/components/AdminDashboard";

// The date range (?range=today|7d|all) is read in the browser, inside Suspense.
export default function AdminPage() {
  return (
    <Suspense fallback={<p className="text-sm text-stone-600">Loading dashboard...</p>}>
      <AdminDashboard />
    </Suspense>
  );
}