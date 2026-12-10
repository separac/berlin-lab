import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/**
 * Without a boundary React removes the whole page on an uncaught error, which on
 * a phone looks like a black screen with nothing to tap (B-067). This shows what
 * went wrong and offers a reload instead.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Berlin Lab:", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return <Fault message={this.state.error.message} />;
  }
}

export function Fault({ message, title }: { message: string; title?: string }) {
  return (
    <div className="fault" role="alert">
      <strong>{title ?? "Da ist etwas schiefgelaufen."}</strong>
      <span className="small">{message}</span>
      <button type="button" onClick={() => window.location.reload()}>
        Neu laden
      </button>
    </div>
  );
}
