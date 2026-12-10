import { Component } from "react";
import type { ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

// React has no functional error boundary yet, so this stays a class component.
// It stops a render-time throw (e.g. an unexpected error shape) from unmounting
// the whole app to a blank screen.
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="auth-wrap">
          <div className="card auth-card" role="alert">
            <h1>Something went wrong</h1>
            <p className="sub">{this.state.error.message}</p>
            <button type="button" className="btn primary" onClick={() => window.location.reload()}>
              Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
