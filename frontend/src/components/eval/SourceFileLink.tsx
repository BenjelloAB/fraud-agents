import { CopyButton } from "@/components/atoms";
export const SourceFileLink = ({ path }: { path: string }) => <p className="font-mono text-text-muted">{path} <CopyButton text={path} label="path" /></p>;
