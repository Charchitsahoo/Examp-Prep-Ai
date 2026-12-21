import { MessageSquare } from "lucide-react";
import { ComingSoon } from "@/components/coming-soon";

export default function Page() {
  return (
    <ComingSoon
      icon={MessageSquare}
      title="Study Assistant"
      phase={6}
      description="Ask questions about your materials and get cited answers."
    />
  );
}
