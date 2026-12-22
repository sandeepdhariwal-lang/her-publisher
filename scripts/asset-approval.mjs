#!/usr/bin/env node
import { generateKeyPairSync, sign, randomBytes } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

const DOMAIN = "HER_ASSET_APPROVAL_V1";
const usage = () => {
  console.error("Usage:\n  node scripts/asset-approval.mjs keygen --private-out FILE --public-out FILE\n  HER_ASSET_APPROVAL_PRIVATE_KEY_PEM=... node scripts/asset-approval.mjs sign --content-id HER-08 --revision 0001 --object-key plates/HER-08/revisions/0001/slides/slide-001.jpg --sha256 HEX --content-type image/jpeg [--ttl-seconds 300]");
  process.exit(2);
};
function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i < 0 ? fallback : process.argv[i + 1];
}
export function approvalMessage(a) {
  return [DOMAIN, a.content_id, a.revision, a.object_key, a.sha256, a.content_type, a.expires_at, a.nonce].join("\n");
}
export function createApproval(fields, privateKeyPem, now = Date.now()) {
  const { content_id, revision, object_key, sha256, content_type } = fields;
  if (!/^HER-[A-Z0-9-]+$/.test(content_id ?? "") || !/^\d{4}$/.test(revision ?? "")) throw new Error("Invalid HER content ID or revision");
  if (!/^[a-f0-9]{64}$/.test(sha256 ?? "")) throw new Error("SHA-256 must be 64 lowercase hex characters");
  if (object_key !== `plates/${content_id}/revisions/${revision}/slides/slide-001.jpg` &&
      object_key !== `plates/${content_id}/revisions/${revision}/manifest.json` &&
      !new RegExp(`^plates/${content_id}/revisions/${revision}/slides/slide-\\d{3}\\.jpg$`).test(object_key ?? "")) throw new Error("Object key does not match the HER revision");
  if (!["image/jpeg", "application/json"].includes(content_type) ||
      (object_key.endsWith("manifest.json") !== (content_type === "application/json"))) throw new Error("Content type does not match object key");
  const ttl = Number(fields.ttl_seconds ?? 300);
  if (!Number.isInteger(ttl) || ttl < 30 || ttl > 600) throw new Error("TTL must be between 30 and 600 seconds");
  const approval = { content_id, revision, object_key, sha256, content_type,
    expires_at: new Date(now + ttl * 1000).toISOString(),
    nonce: randomBytes(18).toString("base64url") };
  approval.signature = sign(null, Buffer.from(approvalMessage(approval)), privateKeyPem).toString("base64");
  return approval;
}
async function main() {
  const command = process.argv[2];
  if (command === "keygen") {
    const privateOut = arg("--private-out");
    const publicOut = arg("--public-out");
    if (!privateOut || !publicOut || privateOut === publicOut) usage();
    const { publicKey, privateKey } = generateKeyPairSync("ed25519");
    const privatePem = privateKey.export({ type: "pkcs8", format: "pem" });
    const publicDer = publicKey.export({ type: "spki", format: "der" });
    const rawPublic = publicDer.subarray(-32).toString("base64");
    await writeFile(privateOut, privatePem, { flag: "wx", mode: 0o600 });
    await writeFile(publicOut, rawPublic + "\n", { flag: "wx", mode: 0o644 });
    console.log(`Public key (configure as HER_ASSET_APPROVAL_PUBLIC_KEY): ${rawPublic}`);
    console.log(`Private key saved to ${privateOut}; keep offline and back it up securely.`);
    return;
  }
  if (command === "sign") {
    const pem = process.env.HER_ASSET_APPROVAL_PRIVATE_KEY_PEM;
    if (!pem) throw new Error("Set HER_ASSET_APPROVAL_PRIVATE_KEY_PEM in the trusted offline environment");
    const approval = createApproval({
      content_id: arg("--content-id"), revision: arg("--revision"),
      object_key: arg("--object-key"), sha256: arg("--sha256"),
      content_type: arg("--content-type"), ttl_seconds: arg("--ttl-seconds", "300"),
    }, pem);
    console.log(JSON.stringify(approval, null, 2));
    return;
  }
  usage();
}
if (process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) {
  main().catch((error) => { console.error(error.message); process.exit(1); });
}
