import { BarChart3 } from "lucide-react";
import { ComingSoon } from "@/components/coming-soon";

export default function Page() {
  return (
    <ComingSoon
      icon={BarChart3}
      title="Analysis"
      phase={5}
      description="Important topics, repeated questions and marks distribution."
    />
  );
}
