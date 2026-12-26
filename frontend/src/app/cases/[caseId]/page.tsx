"use client";
import { useParams } from "next/navigation";
import { CaseWorkspace } from "@/components/cases/CaseWorkspace";

export default function CasePage() {
  const { caseId } = useParams<{ caseId: string }>();
  return <CaseWorkspace caseId={decodeURIComponent(caseId)} />;
}
