/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import type { Metadata } from "next";
import { MyShow } from "@/components/MyShow";

export const metadata: Metadata = { title: "My show", robots: { index: false, follow: false } };

export default function MyShowPage() {
  return <MyShow />;
}
