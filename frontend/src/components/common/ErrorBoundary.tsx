import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertOctagon, RefreshCw } from 'lucide-react';

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public override state: ErrorBoundaryState = {
    hasError: false,
    error: null,
    errorInfo: null,
  };

  public static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return { hasError: true, error };
  }

  public override componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    console.error('Telemetrix ErrorBoundary caught an unhandled error:', error, errorInfo);
    this.setState({ errorInfo });
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, error: null, errorInfo: null });
  };

  public override render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center h-full min-h-[300px] p-6 bg-slate-900 border border-red-900/50 rounded-xl text-center shadow-2xl">
          <div className="w-12 h-12 rounded-full bg-red-950/80 border border-telemetrix-red/40 flex items-center justify-center text-telemetrix-red mb-4">
            <AlertOctagon size={24} />
          </div>

          <h3 className="text-lg font-bold text-slate-100 font-mono mb-1">
            {this.props.fallbackTitle ?? 'Component Rendering Error'}
          </h3>

          <p className="text-xs text-telemetrix-muted font-mono max-w-md mb-4">
            An unexpected error occurred during rendering. The application caught this error to prevent an unhandled crash.
          </p>

          {this.state.error && (
            <div className="w-full max-w-xl bg-slate-950 border border-slate-800 rounded p-3 text-left font-mono text-xs text-red-400 overflow-x-auto mb-4">
              <p className="font-semibold">{this.state.error.name}: {this.state.error.message}</p>
              {this.state.errorInfo?.componentStack && (
                <pre className="text-[10px] text-slate-500 mt-2 max-h-32 overflow-y-auto">
                  {this.state.errorInfo.componentStack}
                </pre>
              )}
            </div>
          )}

          <button
            onClick={this.handleReset}
            className="inline-flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 hover:border-slate-600 rounded text-xs font-mono font-semibold transition-colors"
          >
            <RefreshCw size={14} />
            Retry Component
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
