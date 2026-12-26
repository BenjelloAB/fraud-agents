import Link from "next/link";
import { S } from "@/lib/strings";

/* The shell already renders the page's single h1. */
export default function NotFound() {
  return (
    <div className="py-12 text-center">
      <h2 className="mb-3 text-lg font-semibold">{S.notFound}</h2>
      <Link href="/cases" className="btn">{S.toCases}</Link>
    </div>
  );
}
