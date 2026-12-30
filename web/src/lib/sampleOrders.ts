// Test helper data: the six demo orders and what each one is good for.
// The orders themselves live in the database, defined once by reset_demo_orders() in
// agent/src/aura_agent/schema.sql. This list only lets a tester read out the right details.
// It is demo data on purpose. No route returns an order by ID.

export type SampleOrder = { id: string; last4: string; customer: string; status: string; tryThis: string };

export const SAMPLE_ORDERS: SampleOrder[] = [
  { id: "ORD-101", last4: "4321", customer: "Priya Sharma", status: "Out for Delivery", tryThis: "Where is my order?" },
  { id: "ORD-102", last4: "8890", customer: "Rahul Verma", status: "Delivered 14 days ago", tryThis: "Can I return it? (too late)" },
  { id: "ORD-103", last4: "1177", customer: "Ananya Patel", status: "Processing", tryThis: "Cancel my order" },
  { id: "ORD-104", last4: "5602", customer: "Karan Mehta", status: "Delivered 3 days ago", tryThis: "It arrived damaged (past 48 h)" },
  { id: "ORD-105", last4: "7345", customer: "Sneha Iyer", status: "Shipped", tryThis: "Cancel it (not allowed)" },
  { id: "ORD-106", last4: "2468", customer: "Imran Khan", status: "Delivered yesterday", tryThis: "It arrived damaged (human handoff)" },
];
