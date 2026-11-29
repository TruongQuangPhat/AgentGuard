import { HomeCanvas } from "@/components/canvas/home-canvas";
import { SessionSummary } from "@/components/session-summary";

// The sidebar replaces the top header, so from lg the workspace fills the whole viewport height.
export default function HomePage() {
  return (
    <main className="flex w-full flex-1 flex-col lg:h-dvh lg:flex-none lg:overflow-hidden">
      <HomeCanvas>
        <SessionSummary />
      </HomeCanvas>
    </main>
  );
}
