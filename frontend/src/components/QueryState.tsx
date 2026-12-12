import type { ReactNode } from "react";

interface QueryStateProps {
  isLoading: boolean;
  isError: boolean;
  error: unknown;
  children: ReactNode;
  emptyLabel?: string;
  isEmpty?: boolean;
}

/**
 * Shared loading/error/empty wrapper so every page renders these three
 * states consistently instead of re-deriving them ad hoc - and so an API
 * failure is always visible on screen, never a silently blank page.
 */
export function QueryState({
  isLoading,
  isError,
  error,
  children,
  emptyLabel,
  isEmpty,
}: QueryStateProps) {
  if (isLoading) {
    return <p className="muted">Loading...</p>;
  }
  if (isError) {
    const message = error instanceof Error ? error.message : "Request failed.";
    return <p className="error-text">Error: {message}</p>;
  }
  if (isEmpty) {
    return <p className="muted">{emptyLabel ?? "Nothing to show yet."}</p>;
  }
  return <>{children}</>;
}
