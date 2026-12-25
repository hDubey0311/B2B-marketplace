import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || 'An unexpected interface error occurred.' };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('PantryBridge UI ErrorBoundary:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-[#FAF8F4] p-6">
          <div className="editorial-card max-w-md p-8 text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F7E8E6] text-[#B33A2B]">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h1 className="font-display text-2xl font-semibold text-[#1B241E]">Something went off-line</h1>
            <p className="mt-2 text-sm leading-relaxed text-[#5A655D]">{this.state.message}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-2.5 text-sm font-medium text-[#FAF8F4] transition hover:bg-[#174732]"
            >
              <RefreshCw className="h-4 w-4" /> Reload PantryBridge
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
