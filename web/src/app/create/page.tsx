/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import type { Metadata } from "next";
import { Studio } from "@/components/create/Studio";

export const metadata: Metadata = { title: "Create" };

export default function CreatePage() {
  return <Studio />;
}
