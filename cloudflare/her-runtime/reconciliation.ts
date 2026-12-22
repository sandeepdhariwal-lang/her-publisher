export type AttemptReservation =
  | { kind: "reserved"; attempt: number }
  | { kind: "limit_reached"; attempt: number }
  | { kind: "concurrent"; attempt: number };

/** Only an explicit HTTP 404 is safe to interpret as an absent Workflow instance. */
export function isWorkflowInstanceNotFound(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const candidate = error as { status?: unknown; statusCode?: unknown; code?: unknown; cause?: unknown };
  if (candidate.status === 404 || candidate.statusCode === 404 || candidate.code === 404) return true;
  return candidate.cause && candidate.cause !== error
    ? isWorkflowInstanceNotFound(candidate.cause)
    : false;
}

/**
 * Reserve an attempt using the database's unique (job_id, attempt) constraint
 * as the atomic concurrency gate. Read/write failures are deliberately surfaced.
 */
export async function reserveReconciliationAttempt(
  count: () => Promise<number>,
  appendStarted: (attempt: number) => Promise<void>,
  isConflict: (error: unknown) => boolean,
  limit = 5,
): Promise<AttemptReservation> {
  const attempts = await count();
  const nextAttempt = attempts + 1;
  if (attempts >= limit) return { kind: "limit_reached", attempt: nextAttempt };
  try {
    await appendStarted(nextAttempt);
    return { kind: "reserved", attempt: nextAttempt };
  } catch (error) {
    if (isConflict(error)) return { kind: "concurrent", attempt: nextAttempt };
    throw error;
  }
}

/** Recognize PostgREST's HTTP 409 and PostgreSQL unique-violation code. */
export function isReconciliationConflict(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const candidate = error as { status?: unknown; statusCode?: unknown; code?: unknown };
  return candidate.status === 409 || candidate.statusCode === 409 ||
    candidate.code === 409 || candidate.code === "23505";
}
