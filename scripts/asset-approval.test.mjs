import test from "node:test";
import assert from "node:assert/strict";
import { generateKeyPairSync, verify } from "node:crypto";
import { approvalMessage, createApproval } from "./asset-approval.mjs";

test("creates a valid Ed25519 approval bound to exact asset fields", () => {
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  const pem = privateKey.export({ type: "pkcs8", format: "pem" });
  const approval = createApproval({
    content_id: "HER-08", revision: "0001",
    object_key: "plates/HER-08/revisions/0001/slides/slide-001.jpg",
    sha256: "a".repeat(64), content_type: "image/jpeg", ttl_seconds: 300,
  }, pem, 1_800_000_000_000);
  assert.equal(verify(null, Buffer.from(approvalMessage(approval)), publicKey, Buffer.from(approval.signature, "base64")), true);
  assert.match(approval.nonce, /^[A-Za-z0-9_-]{16,128}$/);
});

test("rejects malformed identity, digest, key and TTL", () => {
  const { privateKey } = generateKeyPairSync("ed25519");
  const pem = privateKey.export({ type: "pkcs8", format: "pem" });
  const base = { content_id: "HER-08", revision: "0001", object_key: "plates/HER-08/revisions/0001/slides/slide-001.jpg", sha256: "a".repeat(64), content_type: "image/jpeg" };
  for (const change of [
    { content_id: "HER-08/../../x" }, { revision: "1" }, { sha256: "bad" },
    { object_key: "plates/HER-09/revisions/0001/slides/slide-001.jpg" },
    { content_type: "application/json" }, { ttl_seconds: 601 },
  ]) assert.throws(() => createApproval({ ...base, ...change }, pem));
});
