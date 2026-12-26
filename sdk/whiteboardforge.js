"use strict";
/* WhiteboardForge Node/browser SDK — clean-room, zero dependencies.
 * Usage (Node):  const { WhiteboardForge } = require("./whiteboardforge");
 *                const wf = new WhiteboardForge({ baseUrl: "http://127.0.0.1:8766" });
 *                const options = await wf.options();
 * Browser: load as a classic script; window.WhiteboardForge is exposed.
 * Base URL resolution: options.baseUrl > env WF_API (Node) > http://127.0.0.1:8766.
 */
(function (global) {
  const DEFAULT_BASE = "http://127.0.0.1:8766";

  class WhiteboardForgeError extends Error {
    constructor(message, { status = null, body = null, cause = null } = {}) {
      super(message);
      this.name = "WhiteboardForgeError";
      this.status = status;
      this.body = body;
      if (cause) this.cause = cause;
    }
  }

  function envBase() {
    try {
      if (typeof process !== "undefined" && process.env && process.env.WF_API) {
        return process.env.WF_API;
      }
    } catch (_) { /* browser */ }
    return DEFAULT_BASE;
  }

  class WhiteboardForge {
    constructor({ baseUrl, fetch: fetchImpl, headers = {}, timeoutMs = 30000 } = {}) {
      this.baseUrl = String(baseUrl || envBase()).replace(/\/+$/, "");
      this._fetch = fetchImpl || (typeof fetch === "function" ? fetch : null);
      if (!this._fetch) {
        throw new WhiteboardForgeError("no fetch available; pass { fetch } (Node >= 18 has global fetch)");
      }
      this.headers = { ...headers };
      this.timeoutMs = timeoutMs;
    }

    async request(path, { method = "GET", body } = {}) {
      const url = this.baseUrl + (path.startsWith("/") ? path : "/" + path);
      const init = { method, headers: { Accept: "application/json", ...this.headers } };
      if (body !== undefined) {
        if (body === null || typeof body !== "object" || Array.isArray(body)) {
          throw new WhiteboardForgeError("request body must be a plain object");
        }
        init.headers["Content-Type"] = "application/json";
        init.body = JSON.stringify(body);
      }
      let timer = null;
      if (this.timeoutMs > 0 && typeof AbortController === "function") {
        const ctl = new AbortController();
        init.signal = ctl.signal;
        timer = setTimeout(() => ctl.abort(), this.timeoutMs);
        if (timer && typeof timer.unref === "function") timer.unref();
      }
      let res;
      try {
        res = await this._fetch(url, init);
      } catch (err) {
        throw new WhiteboardForgeError(`request to ${url} failed: ${err && err.message}`, { cause: err });
      } finally {
        if (timer) clearTimeout(timer);
      }
      const text = typeof res.text === "function" ? await res.text() : "";
      let data = null;
      if (text) {
        try { data = JSON.parse(text); } catch (_) { data = text; }
      }
      const ok = typeof res.ok === "boolean" ? res.ok : res.status >= 200 && res.status < 300;
      if (!ok) {
        const detail = data && typeof data === "object" && data.error ? `: ${data.error}` : "";
        throw new WhiteboardForgeError(`WhiteboardForge ${method} ${path} -> HTTP ${res.status}${detail}`,
          { status: res.status, body: data });
      }
      return data;
    }

    /** GET /api/options — styles, kinds, voices, channel presets. */
    options() { return this.request("/api/options"); }

    /** POST /api/render — { title, prompt|script, style, kind, voice, slug, ... } -> { job, status } */
    render(payload = {}) { return this.request("/api/render", { method: "POST", body: payload }); }

    /** GET /api/jobs — map of slug -> { status, final?, duration?, error? } */
    jobs() { return this.request("/api/jobs"); }

    /** GET /api/projects — list of project slugs. */
    projects() { return this.request("/api/projects"); }

    /** POST /api/storyboard — { title, prompt|script, style, kind, ... } -> storyboard scenes. */
    storyboard(payload = {}) { return this.request("/api/storyboard", { method: "POST", body: payload }); }

    /** POST /api/edit — { slug|job, scene?, changes... } -> edited project/job state. */
    edit(payload = {}) { return this.request("/api/edit", { method: "POST", body: payload }); }

    /** Health probe: GET /api/health, falling back to /api/options (watchdog.py parity). */
    async health() {
      try {
        let data;
        try { data = await this.request("/api/health"); }
        catch (err) {
          if (!err || err.status !== 404) throw err;
          data = await this.options();
        }
        return { ok: true, baseUrl: this.baseUrl, health: data };
      } catch (err) {
        return { ok: false, baseUrl: this.baseUrl, error: String(err && err.message) };
      }
    }
  }

  function createClient(options) { return new WhiteboardForge(options); }

  const api = { WhiteboardForge, WhiteboardForgeError, createClient, DEFAULT_BASE };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (global) global.WhiteboardForge = WhiteboardForge, global.WhiteboardForgeSDK = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
