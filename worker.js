export default {
  async fetch(request) {
    const url = new URL(request.url);
    const payload = {
      service: "her-publisher",
      status: "ok",
      runtime: "cloudflare-workers",
      role: "health-and-readiness",
      publishing_enabled: false
    };

    if (request.method !== "GET") {
      return new Response("Method Not Allowed", { status: 405, headers: { Allow: "GET" } });
    }
    if (url.pathname === "/" || url.pathname === "/health/live" || url.pathname === "/health/ready") {
      return Response.json(payload, {
        headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" }
      });
    }
    return new Response("Not Found", { status: 404 });
  }
};