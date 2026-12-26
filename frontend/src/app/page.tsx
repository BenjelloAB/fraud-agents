import { redirect } from "next/navigation";

export default async function Home({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams;
  const keep = new URLSearchParams();
  for (const key of ["tag", "case"]) {
    const v = params[key];
    if (typeof v === "string") keep.set(key, v);
  }
  redirect(keep.size ? `/cases?${keep}` : "/cases");
}
