import { IntakeForm } from "@/components/intake/IntakeForm";

export default function ResearchStudioPage() {
  return (
    <div className="composer-studio">
      <div className="composer-studio-header">
        <h1 className="composer-studio-title">What would you like to research?</h1>
        <p className="muted" style={{ maxWidth: "54ch", fontSize: 15 }}>
          Frame your goal in plain language, pick a synthetic preset, or open structured
          constraints to set exact INR capital, horizon, and exclusions.
        </p>
      </div>
      <IntakeForm studio />
    </div>
  );
}
