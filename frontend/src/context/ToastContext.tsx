import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

export type ToastTone = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  message?: string;
}

interface ToastContextValue {
  showToast: (title: string, options?: { tone?: ToastTone; message?: string; durationMs?: number }) => void;
  success: (title: string, message?: string) => void;
  error: (title: string, message?: string) => void;
  info: (title: string, message?: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let toastSeq = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (title: string, options?: { tone?: ToastTone; message?: string; durationMs?: number }) => {
      const id = toastSeq++;
      const tone = options?.tone ?? 'info';
      const durationMs = options?.durationMs ?? (tone === 'error' ? 5500 : 3600);
      setToasts((prev) => [...prev.slice(-3), { id, tone, title, message: options?.message }]);
      window.setTimeout(() => {
        dismiss(id);
      }, durationMs);
    },
    [dismiss],
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      showToast,
      success: (title, message) => showToast(title, { tone: 'success', message }),
      error: (title, message) => showToast(title, { tone: 'error', message }),
      info: (title, message) => showToast(title, { tone: 'info', message }),
    }),
    [showToast],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed right-4 bottom-4 z-[90] flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2.5 sm:right-6 sm:bottom-6"
      >
        {toasts.map((toast) => {
          const styles =
            toast.tone === 'success'
              ? 'border-[#B5D6C1] bg-[#FFFFFF] text-[#1B241E]'
              : toast.tone === 'error'
                ? 'border-[#E6C0BA] bg-[#FFFFFF] text-[#1B241E]'
                : 'border-[#E4DFD5] bg-[#FFFFFF] text-[#1B241E]';
          const icon =
            toast.tone === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#1F5C42]" />
            ) : toast.tone === 'error' ? (
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#B33A2B]" />
            ) : (
              <Info className="mt-0.5 h-5 w-5 shrink-0 text-[#C45A2C]" />
            );
          return (
            <div
              key={toast.id}
              role={toast.tone === 'error' ? 'alert' : 'status'}
              className={`animate-fade-in pointer-events-auto flex items-start gap-3 rounded-2xl border p-4 shadow-[0_14px_34px_-12px_rgba(27,36,30,0.18)] ${styles}`}
            >
              {icon}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold leading-snug text-[#1B241E]">{toast.title}</p>
                {toast.message && <p className="mt-0.5 text-xs leading-relaxed text-[#5A655D]">{toast.message}</p>}
              </div>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                aria-label="Dismiss notification"
                className="rounded-lg p-1 text-[#5A655D] transition hover:bg-[#F2EFE8] hover:text-[#1B241E]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}
