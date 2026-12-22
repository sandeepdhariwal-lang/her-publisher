import test from "node:test";
import assert from "node:assert/strict";
import {
  isWorkflowInstanceNotFound,
  isReconciliationConflict,
  reserveReconciliationAttempt,
} from "./reconciliation.ts";

test("only explicit Workflow 404 errors mean the instance is missing", () => {
  assert.equal(isWorkflowInstanceNotFound({ status: 404 }), true);
  assert.equal(isWorkflowInstanceNotFound({ statusCode: 404 }), true);
  assert.equal(isWorkflowInstanceNotFound({ cause: { code: 404 } }), true);
  for (const status of [401, 403, 408, 429, 500, 503]) {
    assert.equal(isWorkflowInstanceNotFound({ status }), false, `status ${status}`);
  }
  assert.equal(isWorkflowInstanceNotFound(new Error("network timeout")), false);
  assert.equal(isWorkflowInstanceNotFound(null), false);
});

test("reconciliation reservation stops at the five-attempt ceiling", async () => {
  let attempts = 5;
  let writes = 0;
  const result = await reserveReconciliationAttempt(
    async () => attempts,
    async () => { writes++; },
    isReconciliationConflict,
  );
  assert.deepEqual(result, { kind: "limit_reached", attempt: 6 });
  assert.equal(writes, 0);
});

test("database unique constraint permits only one concurrent reservation", async () => {
  let attempts = 0;
  let committed = false;
  const count = async () => attempts;
  const append = async (attempt: number) => {
    await Promise.resolve();
    if (committed) throw { status: 409 };
    committed = true;
    assert.equal(attempt, 1);
    attempts++;
  };
  const results = await Promise.all([
    reserveReconciliationAttempt(count, append, isReconciliationConflict),
    reserveReconciliationAttempt(count, append, isReconciliationConflict),
  ]);
  assert.equal(results.filter((r) => r.kind === "reserved").length, 1);
  assert.equal(results.filter((r) => r.kind === "concurrent").length, 1);
  assert.equal(attempts, 1);
});

test("audit read and write failures fail closed and do not consume a retry", async () => {
  let persistedAttempts = 0;
  await assert.rejects(
    reserveReconciliationAttempt(async () => { throw new Error("audit read unavailable"); },
      async () => { persistedAttempts++; }, isReconciliationConflict),
    /audit read unavailable/,
  );
  await assert.rejects(
    reserveReconciliationAttempt(async () => persistedAttempts,
      async () => { throw new Error("audit write unavailable"); }, isReconciliationConflict),
    /audit write unavailable/,
  );
  assert.equal(persistedAttempts, 0);
  const retry = await reserveReconciliationAttempt(async () => persistedAttempts,
    async () => { persistedAttempts++; }, isReconciliationConflict);
  assert.deepEqual(retry, { kind: "reserved", attempt: 1 });
});

test("only unique conflicts become a concurrent-request result", async () => {
  assert.equal(isReconciliationConflict({ status: 409 }), true);
  assert.equal(isReconciliationConflict({ code: "23505" }), true);
  assert.equal(isReconciliationConflict({ status: 503 }), false);
  await assert.rejects(
    reserveReconciliationAttempt(async () => 0,
      async () => { throw new Error("audit write failed (HTTP 503)"); },
      isReconciliationConflict),
    /audit write failed/,
  );
});
