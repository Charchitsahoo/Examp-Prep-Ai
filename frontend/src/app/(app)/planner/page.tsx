import { CalendarDays } from "lucide-react";
import { ComingSoon } from "@/components/coming-soon";

export default function Page() {
  return (
    <ComingSoon
      icon={CalendarDays}
      title="Study Planner"
      phase={7}
      description="A timetable built around your exam date and priorities."
    />
  );
}
