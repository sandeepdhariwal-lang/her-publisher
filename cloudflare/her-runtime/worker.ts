import { DurableObject, WorkflowEntrypoint } from "cloudflare:workers";
import type { WorkflowEvent, WorkflowStep } from "cloudflare:workers";

interface Env extends Cloudflare.Env {
  HER_API_TOKEN: string;
  HER_RUNTIME_API_TOKEN: string;
  SUPABASE_URL: string;
  SUPABASE_SERVICE_ROLE_KEY: string;
  HER_ASSET_APPROVAL_PUBLIC_KEY: string;
  HER_ASSETS: R2Bucket;
}

type JobRecord = {
  id: string;
  operation: string;
  status: string;
  input: JsonObject;
  result: JsonValue | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

async function supabaseRequest(env: Env, path: string, init: RequestInit = {}): Promise<Response> {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_ROLE_KEY) {
    throw new Error("HER job persistence is not configured");
  }
  const base = env.SUPABASE_URL.replace(/\/$/, "");
  return fetch(`${base}/rest/v1/${path}`, {
    ...init,
    headers: {
      apikey: env.SUPABASE_SERVICE_ROLE_KEY,
      authorization: `Bearer ${env.SUPABASE_SERVICE_ROLE_KEY}`,
      "content-type": "application/json",
      ...init.headers,
    },
  });
}

async function updateJob(env: Env, id: string, patch: Record<string, unknown>): Promise<void> {
  const response = await supabaseRequest(
    env,
    `her_runtime_jobs?id=eq.${encodeURIComponent(id)}`,
    { method: "PATCH", headers: { Prefer: "return=minimal" }, body: JSON.stringify(patch) },
  );
  if (!response.ok) throw new Error(`HER job state update failed (HTTP ${response.status})`);
}


type WorkflowSnapshot = {
  status: "queued" | "running" | "paused" | "errored" | "terminated" | "complete" | "waiting" | "waitingForPause" | "rollingBack" | "unknown";
  error?: { name: string; message: string };
  output?: unknown;
  rollback?: { outcome: "complete" | "failed"; error: { name: string; message: string } | null } | null;
};

async function appendJobEvent(env: Env, event: {
  job_id: string; event_type: string; from_status: string | null;
  to_status: string | null; workflow_status: string | null;
  attempt: number; details: JsonObject;
}): Promise<void> {
  const response = await supabaseRequest(env, "her_runtime_job_events", {
    method: "POST", headers: { Prefer: "return=minimal" }, body: JSON.stringify(event),
  });
  if (!response.ok) throw new Error(`HER job audit write failed (HTTP ${response.status})`);
}

async function countReconciliationAttempts(env: Env, jobId: string): Promise<number> {
  const response = await supabaseRequest(env,
    `her_runtime_job_events?job_id=eq.${encodeURIComponent(jobId)}&event_type=eq.reconcile_started&select=id`,
    { method: "GET" });
  if (!response.ok) throw new Error(`HER job audit read failed (HTTP ${response.status})`);
  return (await response.json() as Array<{ id: number }>).length;
}

function isWorkflowInstanceNotFound(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const candidate = error as { status?: unknown; statusCode?: unknown; code?: unknown; cause?: unknown };
  if (candidate.status === 404 || candidate.statusCode === 404 || candidate.code === 404) return true;
  // Some runtime wrappers preserve the HTTP status on a nested cause.
  if (candidate.cause && candidate.cause !== error) return isWorkflowInstanceNotFound(candidate.cause);
  return false;
}

async function readWorkflow(env: Env, jobId: string): Promise<WorkflowSnapshot | null> {
  let instance: Awaited<ReturnType<typeof env.HER_JOB_WORKFLOW.get>>;
  try {
    instance = await env.HER_JOB_WORKFLOW.get(jobId);
  } catch (error) {
    // Only an explicit not-found response is safe to interpret as absence.
    // Auth, rate-limit, network, and platform errors must stop reconciliation;
    // treating them as missing could trigger an unnecessary dispatch.
    if (isWorkflowInstanceNotFound(error)) return null;
    throw error;
  }
  return await instance.status() as WorkflowSnapshot;
}

async function readJob(env: Env, id: string): Promise<JobRecord | null> {
  const response = await supabaseRequest(
    env,
    `her_runtime_jobs?id=eq.${encodeURIComponent(id)}&select=id,operation,status,input,result,error,created_at,started_at,completed_at,updated_at`,
    { method: "GET" },
  );
  if (!response.ok) throw new Error(`HER job state read failed (HTTP ${response.status})`);
  const rows = await response.json() as JobRecord[];
  return rows[0] ?? null;
}

/** Re-dispatch a persisted queued job without reusing its expired/single-use approval. */
async function dispatchPersistedJob(env: Env, job: JobRecord): Promise<string> {
  let params: JobParams;
  if (job.operation === "store_approved_asset") {
    const key = job.input.object_key;
    const expected = job.input.sha256;
    if (typeof key !== "string" || typeof expected !== "string") {
      throw new Error("Persisted asset job is missing its immutable key or digest");
    }
    const object = await env.HER_ASSETS.head(key);
    if (!object || object.customMetadata?.sha256 !== expected) {
      throw new Error("Approved R2 object is not present with the expected SHA-256; a new approval request is required");
    }
    params = { operation: "store_approved_asset", object_key: key, sha256: expected };
  } else if (job.operation === "validate_content") {
    const content = job.input.content;
    if (!content || typeof content !== "object" || Array.isArray(content)) {
      throw new Error("Persisted validation job has no valid content payload");
    }
    params = { operation: "validate_content", content: content as JsonObject };
  } else {
    throw new Error("Unsupported persisted HER operation");
  }
  const instance = await env.HER_JOB_WORKFLOW.create({ id: job.id, params });
  return instance.id;
}

type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };
type JsonObject = { [key: string]: JsonValue };

type JobParams = {
  operation: "validate_content" | "store_approved_asset";
  content?: JsonObject;
  object_key?: string;
  sha256?: string;
};

function json(data: unknown, status = 200): Response {
  return Response.json(data, { status });
}

function authorized(request: Request, token: string): boolean {
  const supplied = request.headers.get("authorization") ?? "";
  return supplied.startsWith("Bearer ") &&
    supplied.length > 7 &&
    constantTimeEqual(supplied.slice(7), token);
}

function constantTimeEqual(a: string, b: string): boolean {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
async function verifyAssetApproval(env: Env, body: JsonObject): Promise<boolean> {
  const approval = body.approval;
  if (!approval || typeof approval !== "object" || Array.isArray(approval)) return false;
  const a = approval as JsonObject;
  const fields = ["content_id", "revision", "object_key", "sha256", "content_type", "expires_at", "nonce", "signature"];
  if (fields.some((field) => typeof a[field] !== "string")) return false;
  if (!env.HER_ASSET_APPROVAL_PUBLIC_KEY) return false;
  const contentId = a.content_id as string;
  const revision = a.revision as string;
  const objectKey = a.object_key as string;
  const sha256 = a.sha256 as string;
  const contentType = a.content_type as string;
  const expiresAt = a.expires_at as string;
  const nonce = a.nonce as string;
  const signature = a.signature as string;
  if (!/^HER-[A-Z0-9-]+$/.test(contentId) || !/^\d{4}$/.test(revision) || !/^[a-f0-9]{64}$/.test(sha256) || !/^[A-Za-z0-9_-]{16,128}$/.test(nonce)) return false;
  if (objectKey !== body.object_key || sha256 !== body.sha256 || contentType !== body.content_type) return false;
  if (objectKey.split("/")[1] !== contentId || objectKey.split("/")[3] !== revision) return false;
  const expiry = Date.parse(expiresAt);
  const now = Date.now();
  if (!Number.isFinite(expiry) || expiry < now || expiry > now + 10 * 60 * 1000) return false;
  let publicKey: Uint8Array;
  let sig: Uint8Array;
  try {
    publicKey = Uint8Array.from(atob(env.HER_ASSET_APPROVAL_PUBLIC_KEY), (c) => c.charCodeAt(0));
    sig = Uint8Array.from(atob(signature), (c) => c.charCodeAt(0));
  } catch { return false; }
  if (publicKey.length !== 32 || sig.length !== 64) return false;
  const message = ["HER_ASSET_APPROVAL_V1", contentId, revision, objectKey, sha256, contentType, expiresAt, nonce].join("\n");
  try {
    const key = await crypto.subtle.importKey("raw", publicKey, { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "Ed25519" }, key, sig, new TextEncoder().encode(message));
  } catch { return false; }
}

/** One isolated Python runtime instance, supervised by a Durable Object. */
export class HerRuntimeContainer extends DurableObject<Env> {
  private starting: Promise<void> | undefined;

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startAndWaitForPort().finally(() => {
      this.starting = undefined;
    });
    await this.starting;
    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "container";
    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");
    return this.ctx.container!.getTcpPort(8080).fetch(forwarded);
  }

  private async startAndWaitForPort(): Promise<void> {
    const container = this.ctx.container!;
    if (!this.env.HER_RUNTIME_API_TOKEN) {
      throw new Error("HER_RUNTIME_API_TOKEN is not configured");
    }
    if (!container.running) {
      container.start({
        image: container.images.base,
        instance: "lite",
        enableInternet: false,
        env: { HER_RUNTIME_API_TOKEN: this.env.HER_RUNTIME_API_TOKEN },
      });
    }
    await container.setInactivityTimeout(10 * 60 * 1000);
    const port = container.getTcpPort(8080);
    let lastError: unknown;
    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/health/live", {
          signal: AbortSignal.timeout(1000),
        });
        await response.body?.cancel();
        if (response.ok) return;
        lastError = new Error(`Runtime health returned ${response.status}`);
      } catch (error) {
        lastError = error;
      }
      await scheduler.wait(200);
    }
    throw new Error("HER Python runtime did not become ready", { cause: lastError });
  }
}

/** Durable execution of one approved, explicitly supported backend operation. */
export class HERJobWorkflow extends WorkflowEntrypoint<Env, JobParams> {
  override async run(event: WorkflowEvent<JobParams>, step: WorkflowStep) {
    if (event.payload.operation !== "validate_content" && event.payload.operation !== "store_approved_asset") {
      throw new Error("Unsupported HER operation");
    }
    await updateJob(this.env, event.instanceId, {
      status: "running",
      started_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      error: null,
    });
    const doStep = step.do as unknown as (
      name: string,
      options: { retries: { limit: number; delay: string; backoff: "exponential" } },
      callback: () => Promise<JsonValue>,
    ) => Promise<JsonValue>;
    try {
      const result = await doStep.call(
        step,
        event.payload.operation === "validate_content" ? "validate HER content" : "verify approved R2 asset",
        { retries: { limit: 2, delay: "5 seconds", backoff: "exponential" } },
        async (): Promise<JsonValue> => {
          if (event.payload.operation === "store_approved_asset") {
            const key = event.payload.object_key;
            const expected = event.payload.sha256;
            if (!key || !expected) throw new Error("Asset verification parameters are missing");
            const object = await this.env.HER_ASSETS.head(key);
            if (!object || object.customMetadata?.sha256 !== expected) {
              throw new Error("R2 asset missing or SHA-256 metadata mismatch");
            }
            return { object_key: key, sha256: expected, size_bytes: object.size, etag: object.etag };
          }
          const container = this.env.HER_RUNTIME_CONTAINER.getByName("her-python-runtime");
          const response = await container.fetch("https://runtime/v1/validate-content", {
            method: "POST",
            headers: {
              "content-type": "application/json",
              authorization: `Bearer ${this.env.HER_RUNTIME_API_TOKEN}`,
            },
            body: JSON.stringify({ content: event.payload.content }),
          });
          const body = await response.json() as JsonValue;
          if (!response.ok) {
            throw new Error(`Python runtime returned HTTP ${response.status}`);
          }
          return body;
        },
      );
      const completedAt = new Date().toISOString();
      await updateJob(this.env, event.instanceId, {
        status: "complete",
        result,
        completed_at: completedAt,
        updated_at: completedAt,
      });
      return { operation: event.payload.operation, result };
      } catch (error) {
      const failedAt = new Date().toISOString();
      const message = error instanceof Error ? error.message : "Unknown workflow error";
      await updateJob(this.env, event.instanceId, {
        status: "errored",
        error: message.slice(0, 2000),
        completed_at: failedAt,
        updated_at: failedAt,
      });
      throw error;
    }
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health/live") {
      return json({ status: "ok", service: "her-runtime-orchestrator" });
    }
    if (!env.HER_API_TOKEN) return json({ error: "API authentication is not configured" }, 503);
    if (!authorized(request, env.HER_API_TOKEN)) return json({ error: "Unauthorized" }, 401);

    if (request.method === "POST" && url.pathname === "/v1/jobs") {
      const raw = await request.text();
      if (raw.length > 12_000_000) return json({ error: "Request exceeds 12 MB" }, 413);
      let body: JsonObject;
      try {
        const parsed = JSON.parse(raw) as JsonValue;
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          return json({ error: "Request body must be a JSON object" }, 400);
        }
        body = parsed as JsonObject;
      } catch {
        return json({ error: "Invalid JSON" }, 400);
      }
      const isValidation = body.operation === "validate_content" && !!body.content && typeof body.content === "object" && !Array.isArray(body.content);
      const isAsset = body.operation === "store_approved_asset";
      if (!isValidation && !isAsset) {
        return json({ error: "Supported operations: validate_content, store_approved_asset" }, 400);
      }
      if (isAsset) {
        if (!env.HER_ASSET_APPROVAL_PUBLIC_KEY) return json({ error: "Signed asset approval is not configured" }, 503);
        if (typeof body.object_key !== "string" || !/^plates\/HER-[A-Z0-9-]+\/revisions\/\d{4}\/(slides\/slide-\d{3}\.jpg|manifest\.json)$/.test(body.object_key)) {
          return json({ error: "Invalid HER immutable asset key" }, 400);
        }
        if (typeof body.sha256 !== "string" || !/^[a-f0-9]{64}$/.test(body.sha256) ||
            typeof body.content_base64 !== "string" || typeof body.content_type !== "string") {
          return json({ error: "Asset requires content_base64, content_type and SHA-256" }, 400);
        }
        if (!["image/jpeg", "application/json"].includes(body.content_type)) return json({ error: "Unsupported asset content type" }, 415);
        const isManifestKey = (body.object_key as string).endsWith("/manifest.json");
        if ((isManifestKey && body.content_type !== "application/json") || (!isManifestKey && body.content_type !== "image/jpeg")) {
          return json({ error: "Asset content type does not match immutable object key" }, 415);
        }
        if (!(await verifyAssetApproval(env, body))) {
          return json({ error: "A valid, unexpired, asset-specific Ed25519 approval is required" }, 403);
        }
      }
      const jobId = crypto.randomUUID();
      const now = new Date().toISOString();
      let assetBytes: Uint8Array | undefined;
      if (isAsset) {
        try {
          const encoded = body.content_base64 as string;
          if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
            return json({ error: "Invalid base64 asset payload" }, 400);
          }
          const binary = atob(encoded);
          if (binary.length > 8 * 1024 * 1024) return json({ error: "Asset exceeds 8 MB" }, 413);
          assetBytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
          const digest = await crypto.subtle.digest("SHA-256", assetBytes);
          const actual = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
          if (actual !== body.sha256) return json({ error: "Asset SHA-256 does not match payload" }, 422);
        } catch { return json({ error: "Invalid base64 asset payload" }, 400); }
      }
      const inserted = await supabaseRequest(env, "her_runtime_jobs", {
        method: "POST",
        headers: { Prefer: "return=minimal" },
        body: JSON.stringify({
          id: jobId,
          operation: isAsset ? "store_approved_asset" : "validate_content",
          status: "queued",
          input: isAsset ? { object_key: body.object_key, sha256: body.sha256, content_type: body.content_type, approval: body.approval } : body,
          approval_nonce: isAsset ? ((body.approval as JsonObject).nonce as string) : null,
          created_at: now,
          updated_at: now,
        }),
      });
      if (!inserted.ok) {
        // A nonce is single-use across all asset approvals. PostgREST reports a
        // unique-index collision as HTTP 409; never write R2 on this path.
        if (isAsset && inserted.status === 409) {
          return json({ error: "Asset approval nonce has already been used" }, 409);
        }
        return json({ error: "Unable to persist job before dispatch" }, 503);
      }
      try {
        let workflowParams: JobParams;
        if (isAsset && assetBytes) {
          const key = body.object_key as string;
          const existing = await env.HER_ASSETS.head(key);
          if (existing) {
            if (existing.customMetadata?.sha256 !== body.sha256) throw new Error("Immutable R2 key already exists with different content");
          } else {
            const stored = await env.HER_ASSETS.put(key, assetBytes, {
              onlyIf: { etagDoesNotMatch: "*" },
              httpMetadata: { contentType: body.content_type as string, cacheControl: "public, max-age=31536000, immutable" },
              customMetadata: { sha256: body.sha256 as string, contentId: key.split("/")[1], approvalGate: "ed25519-signed-v1", approvalNonce: (body.approval as JsonObject).nonce as string, approvalExpiresAt: (body.approval as JsonObject).expires_at as string },
            });
            if (!stored) {
              const raced = await env.HER_ASSETS.head(key);
              if (!raced || raced.customMetadata?.sha256 !== body.sha256) throw new Error("Immutable R2 conditional write conflict");
            }
          }
          workflowParams = { operation: "store_approved_asset", object_key: key, sha256: body.sha256 as string };
        } else {
          workflowParams = { operation: "validate_content", content: body.content as JsonObject };
        }
        const instance = await env.HER_JOB_WORKFLOW.create({
          id: jobId,
          params: workflowParams,
        });
        return json({ job_id: instance.id, status: "queued", operation: workflowParams.operation }, 202);
      } catch (error) {
        const failedAt = new Date().toISOString();
        // Keep the ledger queued: if the immutable R2 write succeeded but
        // Workflow creation failed, the authenticated dispatch-recovery route
        // can verify the object and resume without consuming another approval.
        await updateJob(env, jobId, {
          status: "queued",
          error: error instanceof Error ? error.message.slice(0, 2000) : "Workflow dispatch failed",
          updated_at: failedAt,
        });
        return json({ error: "Unable to dispatch durable job; it remains queued for recovery", job_id: jobId }, 503);
      }
    }

    const dispatchMatch = url.pathname.match(/^\/v1\/jobs\/([A-Za-z0-9_-]+)\/dispatch$/);
    if (request.method === "POST" && dispatchMatch) {
      const jobId = dispatchMatch[1];
      try {
        const job = await readJob(env, jobId);
        if (!job) return json({ error: "Job not found" }, 404);
        if (job.status !== "queued") {
          return json({ error: "Only queued jobs can be re-dispatched", status: job.status }, 409);
        }
        const instanceId = await dispatchPersistedJob(env, job);
        const dispatchedAt = new Date().toISOString();
        await updateJob(env, jobId, { error: null, updated_at: dispatchedAt });
        return json({ job_id: instanceId, status: "queued", operation: job.operation, recovered: true }, 202);
      } catch (error) {
        const message = error instanceof Error ? error.message : "Dispatch recovery failed";
        if (message.includes("not present with the expected SHA-256")) {
          const failedAt = new Date().toISOString();
          await updateJob(env, jobId, { status: "errored", error: message.slice(0, 2000), completed_at: failedAt, updated_at: failedAt });
          return json({ error: "Asset promotion cannot be recovered; a new approval request is required", job_id: jobId }, 409);
        }
        return json({ error: "Unable to re-dispatch queued job", job_id: jobId }, 503);
      }
    }


    const reconcileMatch = url.pathname.match(/^\/v1\/jobs\/([A-Za-z0-9_-]+)\/reconcile$/);
    if (request.method === "POST" && reconcileMatch) {
      const jobId = reconcileMatch[1];
      try {
        const job = await readJob(env, jobId);
        if (!job) return json({ error: "Job not found" }, 404);
        const attempts = await countReconciliationAttempts(env, jobId);
        const nextAttempt = attempts + 1;
        if (job.status === "queued" && attempts >= 5) {
          await appendJobEvent(env, { job_id: jobId, event_type: "reconcile_limit_reached",
            from_status: job.status, to_status: job.status, workflow_status: null,
            attempt: nextAttempt, details: { limit: 5 } });
          return json({ error: "Recovery limit reached; operator review required", job_id: jobId }, 429);
        }
        await appendJobEvent(env, { job_id: jobId, event_type: "reconcile_started",
          from_status: job.status, to_status: job.status, workflow_status: null,
          attempt: nextAttempt, details: { source: "authenticated_operator_request" } });

        let workflowStatus = await readWorkflow(env, jobId);
        if (!workflowStatus && job.status === "queued") {
          try { await dispatchPersistedJob(env, job); }
          catch (dispatchError) {
            workflowStatus = await readWorkflow(env, jobId);
            if (!workflowStatus) {
              const message = dispatchError instanceof Error ? dispatchError.message : "Workflow dispatch failed";
              if (message.includes("not present with the expected SHA-256")) {
                const failedAt = new Date().toISOString();
                await updateJob(env, jobId, { status: "errored", error: message.slice(0, 2000),
                  completed_at: failedAt, updated_at: failedAt });
                await appendJobEvent(env, { job_id: jobId, event_type: "asset_recovery_rejected",
                  from_status: job.status, to_status: "errored", workflow_status: null,
                  attempt: nextAttempt, details: { reason: message.slice(0, 1000) } });
                return json({ error: "Asset cannot be recovered; new signed approval required", job_id: jobId }, 409);
              }
              await appendJobEvent(env, { job_id: jobId, event_type: "dispatch_failed",
                from_status: job.status, to_status: job.status, workflow_status: null,
                attempt: nextAttempt, details: { reason: message.slice(0, 1000) } });
              return json({ error: "Dispatch could not be confirmed; job remains queued", job_id: jobId }, 503);
            }
          }
          workflowStatus ??= await readWorkflow(env, jobId);
        }
        if (!workflowStatus) {
          await appendJobEvent(env, { job_id: jobId, event_type: "workflow_missing_manual_review",
            from_status: job.status, to_status: job.status, workflow_status: null,
            attempt: nextAttempt, details: { policy: "running and terminal jobs are never restarted" } });
          return json({ error: "Workflow missing or unavailable; automatic restart blocked",
            job_id: jobId, ledger_status: job.status, manual_review_required: true }, 409);
        }

        const now = new Date().toISOString();
        const patch: Record<string, unknown> = { updated_at: now };
        let ledgerStatus = job.status;
        if (workflowStatus.status === "queued") {
          ledgerStatus = "queued"; patch.status = "queued"; patch.error = null;
        } else if (["running", "paused", "waiting", "waitingForPause", "rollingBack"].includes(workflowStatus.status)) {
          ledgerStatus = "running"; patch.status = "running";
          patch.started_at = job.started_at ?? now;
          patch.error = workflowStatus.error?.message ?? workflowStatus.rollback?.error?.message ?? null;
        } else if (workflowStatus.status === "complete") {
          ledgerStatus = "complete"; patch.status = "complete";
          patch.result = workflowStatus.output ?? job.result; patch.completed_at = now; patch.error = null;
        } else if (workflowStatus.status === "errored" || workflowStatus.status === "terminated") {
          ledgerStatus = "errored"; patch.status = "errored";
          patch.error = (workflowStatus.error?.message ?? workflowStatus.rollback?.error?.message ?? `Workflow ${workflowStatus.status}`).slice(0, 2000);
          patch.completed_at = now;
        } else {
          await appendJobEvent(env, { job_id: jobId, event_type: "workflow_missing_manual_review",
            from_status: job.status, to_status: job.status, workflow_status: workflowStatus.status,
            attempt: nextAttempt, details: { policy: "unrecognized Workflow status; ledger left unchanged" } });
          return json({ error: "Unrecognized Workflow status; ledger left unchanged",
            job_id: jobId, ledger_status: job.status, workflow_status: workflowStatus.status,
            manual_review_required: true }, 409);
        }
        await updateJob(env, jobId, patch);
        await appendJobEvent(env, { job_id: jobId, event_type: "reconciled",
          from_status: job.status, to_status: ledgerStatus, workflow_status: workflowStatus.status,
          attempt: nextAttempt, details: { workflow_error: workflowStatus.error?.message ?? null,
            status_changed: job.status !== ledgerStatus } });
        return json({ job_id: jobId, ledger_status: ledgerStatus,
          workflow_status: workflowStatus.status, attempt: nextAttempt, reconciled: true });
      } catch (error) {
        const message = error instanceof Error ? error.message : "Reconciliation failed";
        if (message.includes("HER job audit write failed (HTTP 409)")) {
          return json({ error: "A reconciliation attempt is already being processed for this job", job_id: jobId }, 409);
        }
        return json({ error: "HER job reconciliation failed", job_id: jobId, detail: message.slice(0, 1000) }, 503);
      }
    }

    const eventsMatch = url.pathname.match(/^\/v1\/jobs\/([A-Za-z0-9_-]+)\/events$/);
    if (request.method === "GET" && eventsMatch) {
      try {
        const response = await supabaseRequest(env,
          `her_runtime_job_events?job_id=eq.${encodeURIComponent(eventsMatch[1])}&select=id,event_type,from_status,to_status,workflow_status,attempt,details,created_at&order=id.asc`,
          { method: "GET" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return json({ job_id: eventsMatch[1], events: await response.json() });
      } catch { return json({ error: "Unable to read HER job audit history" }, 503); }
    }

    const match = url.pathname.match(/^\/v1\/jobs\/([A-Za-z0-9_-]+)$/);
    if (request.method === "GET" && match) {
      try {
        const job = await readJob(env, match[1]);
        if (!job) return json({ error: "Job not found" }, 404);
        return json({
          job_id: job.id,
          operation: job.operation,
          status: job.status,
          result: job.result,
          error: job.error,
          created_at: job.created_at,
          started_at: job.started_at,
          completed_at: job.completed_at,
          updated_at: job.updated_at,
        });
      } catch {
        return json({ error: "Job not found" }, 404);
      }
    }
    return json({ error: "Not found" }, 404);
  },
};
