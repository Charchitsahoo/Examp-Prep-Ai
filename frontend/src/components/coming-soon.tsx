import type { LucideIcon } from "lucide-react";
import { Card, EmptyState, PageHeader } from "./ui";

export function ComingSoon(props: {
  icon: LucideIcon;
  title: string;
  description: string;
  phase: number;
}) {
  return (
    <>
      <PageHeader title={props.title} subtitle={props.description} />
      <Card>
        <EmptyState icon={props.icon} title="Not available yet">
          This section is built in Phase {props.phase}. No sample or placeholder results are shown.
        </EmptyState>
      </Card>
    </>
  );
}
