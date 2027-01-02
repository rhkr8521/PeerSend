// 홈페이지를 dist에 만든다. 외부 라이브러리를 쓰지 않는다: node build.mjs
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { privacy, terms } from "./legal.mjs";
import { downloads, install, licenses, notices, text } from "./text.mjs";

const root = new URL(".", import.meta.url), dist = new URL("dist/", root);
const read = (name) => readFileSync(new URL(`src/${name}`, root));
const esc = (value) => String(value).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const each = (list, draw) => list.map(draw).join("");

function write(name, body) {
  const file = new URL(name, dist);
  mkdirSync(new URL(".", file), { recursive: true });
  writeFileSync(file, body);
  if (!name.endsWith(".png")) writeFileSync(new URL(`${name}.gz`, dist), gzipSync(body, { level: 9 }));
}

// 내용이 바뀌면 이름도 바뀌므로 브라우저가 오래 보관해도 된다
function asset(name) {
  const body = read(name), [stem, ending] = name.split(".");
  const path = `assets/${stem}.${createHash("sha256").update(body).digest("hex").slice(0, 10)}.${ending}`;
  write(path, body);
  return `/${path}`;
}

const shapes = {
  pc: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.500a9.500 9.500 0 0 1 13 0M8.700 16a5 5 0 0 1 6.600 0M12 19.500h.01"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.500V8a4 4 0 0 1 8 0v2.500"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.500h.01M7 16.500h.01"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v4h4"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>',
  download: '<path d="M12 4v11M7.500 11l4.500 4.500L16.500 11M5 20h14"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  check: '<path d="M5 12.500l4.500 4.500L19 7.500"/>',
  cross: '<path d="M7 7l10 10M17 7L7 17"/>',
  question: '<path d="M9 9.200a3 3 0 1 1 4.400 2.650c-.900.500-1.400 1.050-1.400 2.050M12 17.500h.01"/>',
};
const icon = (name, size = 20) => `<svg class="icon" viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true">${shapes[name]}</svg>`;
const apple = '<path fill="#1d1d1f" d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.040.027-3.910 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.090 1.013 1.454 2.208 3.090 3.792 3.039 1.520-.065 2.090-.987 3.935-.987 1.831 0 2.350.987 3.960.948 1.637-.026 2.676-1.480 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.220-4.857-.026-3.040 2.480-4.494 2.597-4.559-1.429-2.090-3.623-2.324-4.390-2.376-2-.156-3.675 1.090-4.610 1.090zM15.530 3.830c.843-1.012 1.400-2.427 1.245-3.830-1.207.052-2.662.805-3.532 1.818-.780.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701"/>';
const logos = {
  windows: '<path fill="#0078d4" d="M1 1h10.400v10.400H1zM12.600 1H23v10.400H12.600zM1 12.600h10.400V23H1zM12.600 12.600H23V23H12.600z"/>',
  macos: apple,
  linux: '<path fill="#1f2328" d="M12 .6c-3 0-4.700 2.200-4.700 5.100 0 2.500.1 3.700-1.300 5.700-1.500 2.100-2.700 4.200-2.700 6.700 0 3.300 3.700 5.300 8.700 5.300s8.700-2 8.700-5.300c0-2.500-1.200-4.600-2.700-6.700-1.400-2-1.300-3.200-1.300-5.700 0-2.900-1.700-5.100-4.700-5.100z"/><path fill="#fff" d="M12 8.900c-1.500 0-2.500.5-3 1.900-.8 2.300-2.500 3.900-2.500 6.700 0 3 2.400 4.500 5.500 4.500s5.500-1.500 5.500-4.500c0-2.800-1.700-4.400-2.500-6.700-.5-1.400-1.500-1.900-3-1.900z"/><ellipse cx="10.200" cy="5.400" rx="1.250" ry="1.600" fill="#fff"/><ellipse cx="13.800" cy="5.400" rx="1.250" ry="1.600" fill="#fff"/><circle cx="10.500" cy="5.700" r=".65" fill="#1f2328"/><circle cx="13.500" cy="5.700" r=".65" fill="#1f2328"/><path fill="#f5a623" d="M12 6.900c-1.100 0-2.400.8-2.400 1.400 0 .7 1.500 1.700 2.400 1.700s2.400-1 2.400-1.700c0-.6-1.300-1.400-2.400-1.400zM6.300 18.300c-1-.5-1.700.2-2 1-.3.9-1.700 1.300-1.700 2.300 0 1.200 1.700 1.100 3 1.500 1.400.4 2.800.9 3.700-.1.900-1.100-.2-2.300-1-3.200-.6-.7-1.200-1.200-2-1.500zM17.700 18.300c1-.5 1.700.2 2 1 .3.9 1.700 1.300 1.700 2.300 0 1.200-1.700 1.100-3 1.500-1.400.4-2.800.9-3.700-.1-.9-1.100.2-2.300 1-3.200.6-.7 1.200-1.200 2-1.500z"/>',
  android: '<path fill="#34c272" d="M17.523 15.341c-.551 0-.999-.449-.999-1s.448-.999.999-.999c.551 0 .999.448.999.999 0 .551-.448 1-.999 1m-11.046 0c-.551 0-.999-.449-.999-1s.448-.999.999-.999c.551 0 .999.448.999.999 0 .551-.448 1-.999 1m11.405-6.020 1.997-3.459a.416.416 0 0 0-.152-.568.416.416 0 0 0-.568.152l-2.022 3.503C15.590 8.244 13.853 7.851 12 7.851s-3.590.393-5.137 1.099L4.841 5.447a.416.416 0 0 0-.568-.152.416.416 0 0 0-.152.568l1.997 3.459C2.689 11.187.343 14.659 0 18.761h24c-.344-4.102-2.689-7.574-6.118-9.440"/>',
  ios: apple,
};
const platform = (os) => `<span class="platform"><svg viewBox="0 0 24 24" aria-hidden="true">${logos[os]}</svg></span>`;
const badge = (name, orange) => `<span class="badge${orange ? " orange" : ""}">${icon(name, 22)}</span>`;
const mobile = (os) => ["android", "ios"].includes(os);

rmSync(dist, { recursive: true, force: true });
const style = asset("style.css"), script = asset("page.js"), statusScript = asset("status.js"), logo = asset("icon.png");
write("icon.png", read("icon.png"));
write("version.json", read("version.json"));

for (const lang of ["ko", "en"]) {
  const t = text[lang], other = lang === "ko" ? "en" : "ko";
  const to = (path) => `${path.split("#")[0]}?lang=${lang}${path.includes("#") ? `#${path.split("#")[1]}` : ""}`;
  const command = (line) => `<div class="command"><pre tabindex="0">${esc(line)}</pre><button type="button" class="button primary" data-copy="${esc(line)}" data-done="${t.copied}" hidden>${icon("copy")}<span aria-live="polite">${t.copy}</span></button></div>`;

  const page = (name, path, title, body, description = t.description, extra = "") => {
    const links = `<a href="${to("/#download")}">${t.download}</a><a href="${to("/tunnel-server")}">${t.tunnel}</a><a href="${to("/status")}">${t.status}</a><a href="${to("/notice")}">${t.notice}</a><a href="${path}?lang=${other}" lang="${other}" hreflang="${other}">${t.other}</a>`;
    write(`${lang}/${name}.html`, `<!doctype html>
<html lang="${lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="${esc(description)}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f4f7fb" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d1724" media="(prefers-color-scheme: dark)">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(description)}">
<meta property="og:image" content="https://www.peersend.kro.kr/icon.png">
${name === "404" ? "" : `<link rel="canonical" href="https://www.peersend.kro.kr${path}?lang=${lang}">
<link rel="alternate" hreflang="ko" href="https://www.peersend.kro.kr${path}?lang=ko">
<link rel="alternate" hreflang="en" href="https://www.peersend.kro.kr${path}?lang=en">
<link rel="alternate" hreflang="x-default" href="https://www.peersend.kro.kr${path}">
`}<link rel="icon" type="image/png" href="${logo}">
<link rel="apple-touch-icon" href="${logo}">
<link rel="stylesheet" href="${style}">
<script src="${script}" defer></script>
${extra}</head>
<body>
<header class="wide top">
<a class="brand" href="${to("/")}"><img class="logo" src="${logo}" width="38" height="38" alt="">PeerSend</a>
<nav class="links">${links}</nav>
<details class="menu"><summary class="button square" aria-label="${t.menu}">${icon("menu", 22)}</summary><nav class="card">${links}</nav></details>
</header>
<main>
${body}
</main>
<footer class="wide"><a href="${to("/privacy")}">${t.privacy}</a><a href="${to("/terms")}">${t.terms}</a><a href="${to("/open-source-licenses")}">${t.licenses}</a><span>© <span data-year>${new Date().getFullYear()}</span> rhkr8521</span></footer>
</body>
</html>
`);
  };
  const document = (name, title, body) => page(name, `/${name}`, `${title} - PeerSend`, `<div class="wide document"><h1>${title}</h1>\n${body}</div>`, `PeerSend ${title}`);

  const picture = `<div class="picture card" role="img" aria-label="${t.picture}"><div aria-hidden="true">
<div class="device computer"><b>${icon("pc")}${t.pc}</b><small>${t.photos}</small><div class="photos">${"<i></i>".repeat(8)}</div></div>
<div class="device phone"><b>${icon("phone", 18)}${t.phone}</b><small>${t.receiving}</small><div class="bar"><i></i></div><strong>62%</strong></div>
<div class="flying card"><b>${icon("file", 18)}${t.file}</b><small>148 MB</small></div></div></div>`;
  const local = (link) => (link.startsWith("/") ? to(link) : link);
  const get = (item) => (item.links.length ? "" : `<span class="tag soon">${t.soon}</span>`) + each(item.links, ([label, link]) => `<a class="button" href="${local(link)}" aria-label="${t.getFor.replace("{}", label ? `${item.name} ${label}` : item.name)}">${icon("download", 18)}${t.chips[label] ?? t.get}</a>`);
  // 쓰는 기기에 맞는 단추는 page.js가 고른다
  const mine = each(downloads.filter((item) => item.links.length), (item) => `<a class="button primary" data-for="${item.os}" href="${item.links.length === 1 ? local(item.links[0][1]) : "#download"}" hidden>${icon("download")}${mobile(item.os) ? item.links[0][0] : t.getFor.replace("{}", item.name)}</a>`);

  page("index", "/", t.title, `<section class="wide hero"><div><h1>${t.hero.join("<br>")}</h1><p>${t.lead.join(" <br>")}</p>
<div class="line">${mine}<a class="button primary" data-for="other" href="#download">${icon("download")}${t.download}</a><a class="button" data-others href="#download" hidden>${t.others}</a></div></div>
${picture}</section>
<section class="band"><div class="wide"><h2>${t.how}</h2><div class="two">
<div class="card">${badge("wifi")}<h3>${t.near[0].replace("Wi-Fi", '<span class="keep">Wi-Fi</span>')}</h3><p>${t.near[1]}</p></div>
<div class="card">${badge("globe", true)}<h3>${t.far[0]}</h3><p>${t.far[1]}</p></div>
<div class="card line">${badge("lock")}<div><h3>${t.safe[0]}</h3><p>${t.safe[1]}</p></div></div></div></div></section>
<section class="wide" id="download"><h2>${t.download}</h2><div class="card downloads">${each([false, true], (phone) => `<div class="${phone ? "phones" : "computers"}">${each(downloads.filter((item) => mobile(item.os) === phone), (item) => `
<div class="system" data-system="${item.os}">${platform(item.os)}<div class="name"><b>${item.name}</b><small>${t.needs[item.os]}</small></div><div class="get">${get(item)}</div></div>`)}</div>`)}</div>
<div class="card own"><div class="line">${badge("server")}<div class="grow"><h3>${t.own[0]}</h3><p>${t.own[1]} <a href="${to("/tunnel-server")}">${t.guide}</a></p></div><a class="tag" href="${to("/status")}" data-tunnel data-down="${t.down}" data-relay="${t.live.relayDown}" hidden>${t.up}</a></div>${command(install)}</div></section>`);

  const s = t.live, stop = (shape, name, detail = "") => `<div class="stop">${icon(shape, 24)}<b>${name}</b>${detail}</div>`;
  const chart = (name, kind) => `<div class="history"><div class="head"><b id="${kind}-name">${name}</b><span class="rate" data-rate="${kind}"></span></div><div class="plot" data-days="${kind}" role="img" aria-labelledby="${kind}-name"></div></div>`;
  page("status", "/status", `${s.title} - PeerSend`, `<div data-status data-state="wait" data-text="${esc(JSON.stringify({ ...s, up: t.up, down: t.down }))}"><section class="wide now">
<div class="state"><span class="sign">${icon("question", 34)}${icon("check", 34)}${icon("cross", 34)}</span><div role="status"><h1 data-title>${s.title}</h1><p data-when>${s.checking}</p></div></div>
<div class="card route">${stop("pc", s.sender)}<i></i>${stop("server", s.tunnel, "<small data-ms></small>")}<i></i>${stop("phone", s.receiver)}</div>
<div class="card nearby">${icon("wifi", 22)}<p>${s.nearby}</p></div></section>
<section class="wide record" data-record hidden><div class="card"><div class="head"><h2>${s.days}</h2><ul class="key">${each(["good", "part", "bad", "none"], (kind) => `<li data-key="${kind}"><i class="${kind}"></i>${s[kind]}</li>`)}</ul></div>
${chart(s.server, "server")}${chart(s.relay, "relay")}<div class="ends"><span data-first></span><span>${s.today}</span></div></div>
<div class="pair"><div class="card"><div class="head"><h2>${s.speed}</h2><small>${s.day}</small></div><div class="speed"><div class="marks"><span data-top></span><span data-half></span><span>0</span></div><div class="plot" data-speed role="img" aria-label="${s.speed}"></div></div><div class="ends inset"><span>${s.ago24}</span><span>${s.ago12}</span><span>${s.now}</span></div></div>
<div class="card"><div class="head"><h2>${s.uptime}</h2><small data-since></small></div><dl>${each(Object.entries(s.spans), ([days, name]) => `<div><dt>${name}</dt><dd data-uptime="${days}"></dd></div>`)}</dl></div></div>
<div class="card"><h2>${s.events}</h2><ul class="events" data-events></ul><p class="empty" data-none>${s.noEvents}</p></div></section></div>`, s.title, `<script src="${statusScript}" defer></script>\n`);

  const guide = (name, title, steps, commands) => document(name, title, `${each(steps, ([title, lines, line], index) => `<section class="card step"><span class="number">${index + 1}</span><div class="grow"><h2>${title}</h2>${lines.length > 1 ? `<ul>${each(lines, (item) => `<li>${esc(item)}</li>`)}</ul>` : `<p>${esc(lines[0])}</p>`}${line ? command(line) : ""}</div></section>\n`)}<section class="card"><h2>${t.manage}</h2>${each(commands, ([title, line]) => `<div class="manage"><b>${title}</b>${command(line)}</div>`)}</section>`);
  guide("tunnel-server", t.own[0], t.steps, t.commands);
  guide("linux", t.linux, t.linuxSteps, t.linuxCommands);
  document("notice", t.notice, `<section class="card">${notices.length ? each(notices, (item) => `<article class="notice"><small>${item.date}</small><h2>${esc(item[lang][0])}</h2><p>${esc(item[lang][1])}</p></article>`) : `<p class="empty">${t.noNotice}</p>`}</section>`);
  document("open-source-licenses", t.licenses, each(licenses, ([title, items]) => `<section class="card"><h2>${title[lang] ?? title}</h2><ul class="licenses">${each(items, ([name, license, link]) => `<li><a href="${link}" rel="noreferrer">${esc(name)}</a><span>${esc(license)}</span></li>`)}</ul></section>\n`));
  for (const [name, content] of [["privacy", privacy[lang]], ["terms", terms[lang]]]) {
    document(name, t[name], `<section class="card legal">${each(content.intro, (line) => `<p>${esc(line)}</p>`)}${each(content.sections, (part) => `<h2>${esc(part.title)}</h2>${each(part.paragraphs ?? [], (line) => `<p>${esc(line)}</p>`)}${part.list ? `<ul>${each(part.list, (line) => `<li>${esc(line)}</li>`)}</ul>` : ""}`)}</section>`);
  }
  page("404", "/", `${t.missing} - PeerSend`, `<div class="wide missing"><h1>${t.missing}</h1><a class="button primary" href="${to("/")}">${t.goHome}</a></div>`);
}
