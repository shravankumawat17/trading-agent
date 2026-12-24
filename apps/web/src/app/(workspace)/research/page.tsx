import { IntakeForm } from "@/components/intake/IntakeForm";

export default function ResearchStudioPage() {
  return (
    <div className="composer-studio">
      <div className="composer-studio-header">
        <h1 className="composer-studio-title">What would you like to research?</h1>
        <p className="muted" style={{ maxWidth: "56ch", fontSize: 15 }}>
          Ask any question about NSE or BSE stocks, compare live Upstox prices, or open
          Deep Multi-Stock Scan to compute an exact INR whole-share allocation.
        </p>
      </div>
      <IntakeForm studio />
    </div>
  );
}
