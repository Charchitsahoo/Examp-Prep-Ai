import { ClipboardCheck } from "lucide-react";
import { ComingSoon } from "@/components/coming-soon";

export default function Page() {
  return (
    <ComingSoon
      icon={ClipboardCheck}
      title="Mock Tests"
      phase={8}
      description="Practise under exam conditions and find weak topics."
    />
  );
}
