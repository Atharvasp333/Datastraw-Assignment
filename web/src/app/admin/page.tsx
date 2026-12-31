import type { Metadata } from "next";
import { AdminCalls } from "@/components/AdminCalls";
export const metadata: Metadata = { title: "Calls | Aura Skincare" };
export default function AdminPage() {
  return <AdminCalls />;
}