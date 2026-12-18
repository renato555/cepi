// Stands in front of the container: checks the key first, so strangers can't wake it.

import { DurableObject } from "cloudflare:workers";

const PORT = 8080;
// Measured: half a CPU wakes in about 1 s and the server uses 80 MB. 1/16 CPU took 17 s.
const INSTANCE = { vcpu: 0.5, memoryMib: 512, diskMb: 2000 };
const SLEEP_AFTER_MS = 10 * 60 * 1000;
const START_TIMEOUT_MS = 30 * 1000;
const MIN_KEY_LENGTH = 32;

export default {
  async fetch(request, env) {
    const key = env.TOMMY_MCP_KEY ?? "";
    if (key.length < MIN_KEY_LENGTH) {
      return new Response("TOMMY_MCP_KEY is missing or too short", { status: 503 });
    }
    if (!(await sameText(request.headers.get("Authorization") ?? "", `Bearer ${key}`))) {
      return new Response("Unauthorized", {
        status: 401,
        headers: { "WWW-Authenticate": "Bearer" },
      });
    }
    if (new URL(request.url).pathname !== "/mcp") {
      return new Response("Not found", { status: 404 });
    }
    // Always the same name, so there is only ever one container for your one account.
    return env.TOMMY.getByName("tommy", { locationHint: "eeur" }).fetch(request);
  },
};

export class TommyContainer extends DurableObject {
  #starting;

  async fetch(request) {
    this.#starting ??= this.#ensureRunning().finally(() => (this.#starting = undefined));
    try {
      await this.#starting;
    } catch (error) {
      console.error("Container did not start:", error.message);
      return new Response("The Tommy server did not start, try again", { status: 503 });
    }
    const url = new URL(request.url);
    return this.ctx.container
      .getTcpPort(PORT)
      .fetch(new Request(`http://container${url.pathname}${url.search}`, request));
  }

  async #ensureRunning() {
    const { container, storage } = this.ctx;
    const secrets = {
      TOMMY_REFRESH_TOKEN: this.env.TOMMY_REFRESH_TOKEN ?? "",
      TOMMY_STORE: this.env.TOMMY_STORE ?? "",
      TOMMY_MCP_KEY: this.env.TOMMY_MCP_KEY,
    };

    // A running container keeps the code and secrets it started with, so restart it after a
    // deployment that changed either.
    const image = container.images.base;
    const fingerprint = hex(await sha256(JSON.stringify([image, secrets])));
    if (container.running && (await storage.get("started-with")) !== fingerprint) {
      await container.destroy();
    }

    if (!container.running) {
      await storage.put("started-with", fingerprint);
      container.start({ image, instance: INSTANCE, enableInternet: true, env: secrets });
      // Also ends this way when it goes to sleep or is restarted.
      container.monitor().catch((error) => console.log("Container stopped:", error.message));
    }
    await this.#waitForPort();
    await container.setInactivityTimeout(SLEEP_AFTER_MS);
  }

  async #waitForPort() {
    const deadline = Date.now() + START_TIMEOUT_MS;
    for (;;) {
      try {
        // Any answer will do; without the key it is a 401.
        const reply = await this.ctx.container.getTcpPort(PORT).fetch("http://container/");
        await reply.body?.cancel();
        return;
      } catch (error) {
        if (Date.now() > deadline) throw error;
        await scheduler.wait(200);
      }
    }
  }
}

async function sha256(text) {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
}

function hex(buffer) {
  return [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Compares hashes, so timing says nothing about the key or its length. */
async function sameText(a, b) {
  return crypto.subtle.timingSafeEqual(await sha256(a), await sha256(b));
}
