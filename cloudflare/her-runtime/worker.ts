import { DurableObject, WorkflowEntrypoint } from "cloudflare:workers";
import type { WorkflowEvent, WorkflowStep } from "cloudflare:workers";

interface Env extends Cloudflare.Env {
  HER_API_TOKEN: string;
  HER_RUNTIME_API_TOKEN: string;
}

type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };
type JsonObject = { [key: string]: JsonValue };

type JobParams = {
  operation: "validate_content";
  content: JsonObject;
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
    if (event.payload.operation !== "validate_content") {
      throw new Error("Unsupported HER operation");
    }
    const doStep = step.do as unknown as (
      name: string,
      options: { retries: { limit: number; delay: string; backoff: "exponential" } },
      callback: () => Promise<JsonValue>,
    ) => Promise<JsonValue>;
    const result = await doStep.call(
      step,
      "validate HER content",
      { retries: { limit: 2, delay: "5 seconds", backoff: "exponential" } },
      async (): Promise<JsonValue> => {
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
    return { operation: "validate_content", result };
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
      if (raw.length > 1_000_000) return json({ error: "Request exceeds 1 MB" }, 413);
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
      if (body.operation !== "validate_content" || !body.content || typeof body.content !== "object" || Array.isArray(body.content)) {
        return json({ error: "Only validate_content with a content object is currently supported" }, 400);
      }
      const instance = await env.HER_JOB_WORKFLOW.create({
        params: { operation: "validate_content", content: body.content as JsonObject },
      });
      return json({ job_id: instance.id, status: "queued", operation: "validate_content" }, 202);
    }

    const match = url.pathname.match(/^\/v1\/jobs\/([A-Za-z0-9_-]+)$/);
    if (request.method === "GET" && match) {
      try {
        const instance = await env.HER_JOB_WORKFLOW.get(match[1]);
        return json({ job_id: match[1], ...(await instance.status()) });
      } catch {
        return json({ error: "Job not found" }, 404);
      }
    }
    return json({ error: "Not found" }, 404);
  },
};
