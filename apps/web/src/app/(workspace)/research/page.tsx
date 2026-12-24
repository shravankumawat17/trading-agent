import { IntakeForm } from "@/components/intake/IntakeForm";
import { IconSparkles } from "@/components/ui/Icons";

export default function ResearchStudioPage() {
  return (
    <div className="composer-studio">
      <div className="composer-studio-header">
        <span className="research-hero-pill">
          <IconSparkles size={13} />
          <span>Autonomous AI Investment Research Agent</span>
        </span>
        <h1 className="composer-studio-title">What would you like your AI Agent to research?</h1>
        <p className="muted" style={{ maxWidth: "60ch", fontSize: 15 }}>
          Ask any question about NSE or BSE stocks, compare live Upstox prices, or open
          Deep Multi-Stock Scan to verify freshness and compute an exact INR whole-share allocation.
        </p>
      </div>
      <IntakeForm studio />
    </div>
  );
}
