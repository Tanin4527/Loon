// Short-link front for Tanin's rule files, split across three repos
// (since 2026-12-02): Tanin4527/Loon holds the 37 .list sets at its root,
// Tanin4527/Clash holds the 37 .yaml sets plus Mirror/, Tanin4527/Full
// holds the full upstream mirrors (served by GitHub long links, not here).
//   /Meta  /Meta.list   -> Loon repo: Meta.list
//   /Meta.yaml          -> Clash repo: Meta.yaml
//   /Loon/<Name>.list   -> Loon repo: <Name>.list
//   /Clash/<Name>.yaml  -> Clash repo: <Name>.yaml
//   /mirror/<name>      -> Clash repo: Mirror/<Name>.yaml
// Content is fetched live from the public repos (edge-cached 5 min),
// so the weekly GitHub updates flow through automatically.
const BASE_LOON = "https://raw.githubusercontent.com/Tanin4527/Loon/main/";
const BASE_CLASH = "https://raw.githubusercontent.com/Tanin4527/Clash/main/";
// Targets are "L:<path in Loon repo>" or "C:<path in Clash repo>".
const ROUTES = {
  "/meta": "L:Meta.list",
  "/meta.list": "L:Meta.list",
  "/linuxdo": "L:LinuxDO.list",
  "/linuxdo.list": "L:LinuxDO.list",
  "/manus": "L:Manus.list",
  "/manus.list": "L:Manus.list",
  "/meta.yaml": "C:Meta.yaml",
  "/linuxdo.yaml": "C:LinuxDO.yaml",
  "/manus.yaml": "C:Manus.yaml",
};
// Mirrored mihomo rule sets (generated weekly from blackmatrix7, the
// upstream data kelee's ShuntRules builds on): /mirror/<name> serves
// Mirror/<Name>.yaml from the Clash repo. The same slug->Name map names
// the merged comprehensive sets in both repos.
const MIRRORS = {
  youtube: "YouTube", disney: "Disney", hbo: "HBO", primevideo: "PrimeVideo",
  spotify: "Spotify", twitch: "Twitch", appletv: "AppleTV", telegram: "Telegram",
  discord: "Discord", reddit: "Reddit", whatsapp: "WhatsApp", line: "Line",
  google: "Google", microsoft: "Microsoft", apple: "Apple", github: "GitHub",
  steam: "Steam", epic: "Epic", playstation: "PlayStation", xbox: "Xbox",
  nintendo: "Nintendo", twitter: "Twitter", paypal: "PayPal", binance: "Binance",
  docker: "Docker", netflix: "Netflix",
  tiktok: "TikTok", ai: "AI", speedtestintl: "SpeedtestIntl", game: "Game",
  lan: "LAN", direct: "Direct", proxy: "Proxy", eset_china: "ESET_China",
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const rawPath = url.pathname;
    const path = rawPath.toLowerCase();

    // Managed Loon config, served from KV at a secret path held in the
    // CFG_PATH secret binding (never in this source). The config file
    // contains subscription credentials, so the path is the password.
    if (env && env.CFG_PATH && rawPath === env.CFG_PATH) {
      const value = await env.CFG.get("loon-hardened");
      if (value === null) {
        return new Response("not found\n", { status: 404 });
      }
      return new Response(value, {
        headers: {
          "content-type": "text/plain; charset=utf-8",
          "cache-control": "no-store",
        },
      });
    }

    if (path === "/" || path === "") {
      const host = url.host;
      const lines = [
        "Tanin rule files",
        "",
        `Loon:   https://${host}/Loon/<Name>.list   (Meta, LinuxDO, Manus + 34 merged sets)`,
        `Clash:  https://${host}/Clash/<Name>.yaml  (same 37 sets)`,
        `Mirror: https://${host}/mirror/<name>  (youtube, netflix, google, telegram, ... 34 sets)`,
        "",
        "Source: https://github.com/Tanin4527/Loon · https://github.com/Tanin4527/Clash · https://github.com/Tanin4527/Full",
      ];
      return new Response(lines.join("\n") + "\n", {
        headers: { "content-type": "text/plain; charset=utf-8" },
      });
    }

    let target = ROUTES[path];
    if (!target && path.startsWith("/mirror/")) {
      const name = MIRRORS[path.slice("/mirror/".length)];
      if (name) target = `C:Mirror/${name}.yaml`;
    }
    // Merged comprehensive sets (scripts/merge_sets.py): /set/<name>
    // serves <Name>.list from the Loon repo, /set/<name>.yaml serves
    // <Name>.yaml from the Clash repo. Same slug->Name map as MIRRORS.
    if (!target && path.startsWith("/set/")) {
      let slug = path.slice("/set/".length);
      let yaml = false;
      if (slug.endsWith(".yaml")) { yaml = true; slug = slug.slice(0, -5); }
      else if (slug.endsWith(".list")) { slug = slug.slice(0, -5); }
      const name = MIRRORS[slug];
      if (name) target = yaml ? `C:${name}.yaml` : `L:${name}.list`;
    }
    // Platform-separated form (kelee-style, canonical since 2026-12-02):
    // /Loon/<Name>.list and /Clash/<Name>.yaml, for the 3 core sets and
    // the 34 merged sets.
    if (!target && (path.startsWith("/loon/") || path.startsWith("/clash/"))) {
      const isLoon = path.startsWith("/loon/");
      let slug = path.slice(isLoon ? "/loon/".length : "/clash/".length);
      if (slug.endsWith(".list")) slug = slug.slice(0, -5);
      else if (slug.endsWith(".yaml")) slug = slug.slice(0, -5);
      const ALL = { meta: "Meta", linuxdo: "LinuxDO", manus: "Manus", ...MIRRORS };
      const name = ALL[slug];
      if (name) target = isLoon ? `L:${name}.list` : `C:${name}.yaml`;
    }
    if (!target) {
      return new Response("not found\n", { status: 404 });
    }

    const base = target.startsWith("L:") ? BASE_LOON : BASE_CLASH;
    const upstream = await fetch(base + target.slice(2), {
      cf: { cacheTtl: 300, cacheEverything: true },
      headers: { "user-agent": "tanin-rules-worker/1.0" },
    });
    if (!upstream.ok) {
      return new Response("upstream error\n", { status: 502 });
    }
    const body = await upstream.text();
    return new Response(body, {
      headers: {
        "content-type": "text/plain; charset=utf-8",
        "cache-control": "public, max-age=300",
      },
    });
  },
};
