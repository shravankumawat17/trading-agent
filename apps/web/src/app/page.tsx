import { IntakeForm } from "@/components/intake/IntakeForm";
import { Badge } from "@/components/ui/Badge";

export default function WorkspaceHomePage() {
  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <h1>New Investment Research</h1>
          <p className="muted">
            Define INR capital, holding horizon, asset categories, and constraints to launch a deterministic fixture
            research run.
          </p>
        </div>
        <Badge label="Synthetic Fixture" tone="warning" />
      </div>

      <div className="banner banner-warning">
        <strong>Private offline development mode</strong>
        <span>
          This interface is connected to the G0 synthetic fixture API. No live market prices, paid models, or brokerage
          execution are enabled.
        </span>
      </div>

      <section className="card stack" aria-labelledby="intake-heading">
        <div className="card-header">
          <div>
            <h2 id="intake-heading">Structured Investment Intake</h2>
            <p className="small muted">Default values match the canonical INR 5,000 one-month equity fixture case.</p>
          </div>
        </div>
        <IntakeForm />
      </section>
    </div>
  );
}
