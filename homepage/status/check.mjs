// 1분마다 공개 터널로 시험 데이터를 주고받고 결과를 남긴다. 홈페이지의 /status가 public/status.json을 읽는다
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";

const tunnel = process.env.TUNNEL || "https://tunnel.peersend.rhkr8521.com";
const folder = process.env.DATA || "/data";
const interval = (Number(process.env.INTERVAL) || 60) * 1000;
const limit = Math.min(interval / 4, 10_000);
// 터널이 안 될 때 여기도 안 되면 이쪽 인터넷 문제이므로 기록하지 않는다
const others = (process.env.OTHERS || "https://www.cloudflare.com/cdn-cgi/trace https://www.google.com/generate_204").split(" ");

const MINUTE = 60_000, HOUR = 60 * MINUTE, QUARTER = 15 * MINUTE, DAY = 24 * HOUR, KOREA = 9 * HOUR, DAYS = 90;
const historyFile = `${folder}/history.json`;
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

// ===== 확인 =====

const reach = (url) => fetch(url, { redirect: "error", signal: AbortSignal.timeout(limit) });

async function serverWorks() {
  try { return (await (await reach(`${tunnel}/healthz`)).json()).ok === true; } catch { return false; }
}

const online = () => Promise.any(others.map(reach)).then(() => true, () => false);

let resume; // 확인할 때마다 연결 코드를 새로 쓰지 않는다

// 두 기기가 되어 1 KiB를 보내고 되받는다. 터널을 한 번 지나는 데 걸린 시간을 돌려준다
function relay() {
  const sockets = [];
  return new Promise((done, failed) => {
    const timer = setTimeout(() => failed(new Error("timeout")), limit);
    const open = (hello, onText, onBytes) => {
      const socket = new WebSocket(`${tunnel.replace(/^http/, "ws")}/v2`);
      socket.binaryType = "arraybuffer";
      sockets.push({ socket, timer });
      socket.onopen = () => socket.send(JSON.stringify(hello));
      socket.onmessage = ({ data }) => {
        try { typeof data === "string" ? onText(JSON.parse(data), socket) : onBytes?.(Buffer.from(data), socket); } catch (error) { failed(error); }
      };
      return socket;
    };
    const sent = crypto.getRandomValues(Buffer.alloc(1024));
    let started, taken;
    const connect = (code) => {
      open({ t: "connect", code }, (message, socket) => {
        if (message.t !== "joined") return failed(new Error(message.error));
        started = performance.now();
        socket.send(sent);
      }, (bytes) => (bytes.equals(sent) ? done(taken) : failed(new Error("changed")))).onclose = () => failed(new Error("closed"));
    };
    let visitors = 0;
    open({ t: "listen", check: true, ...(resume && { resume }) }, (message) => {
      if (message.t === "ready") {
        resume = message.resume;
        connect(message.code);
      } else if (message.t === "incoming" && visitors++ < 4) {
        // 다른 사람이 우연히 이 코드를 넣을 수도 있다. 보낸 내용이 온 연결에만 답한다
        open({ t: "join", id: message.id }, () => {}, (bytes, socket) => {
          if (!bytes.equals(sent)) return socket.close();
          taken = performance.now() - started;
          socket.send(bytes);
        });
      } else if (message.t === "error") failed(new Error(message.error));
    }).onclose = () => failed(new Error("closed"));
  }).finally(() => {
    for (const { socket, timer } of sockets) { clearTimeout(timer); socket.close(); }
  });
}

async function check() {
  for (let attempt = 1; ; attempt++) {
    const [server, ms] = await Promise.all([serverWorks(), relay().catch((error) => { console.log("relay:", error.message); return null; })]);
    if (ms !== null) return { ms }; // 데이터가 오갔으면 서버는 살아 있다
    resume = undefined;
    if (attempt === 2) return (await online()) ? { down: server ? "relay" : "server" } : null;
    await sleep(interval / 6); // 잠깐 끊긴 것은 장애로 세지 않는다
  }
}

// ===== 기록 =====

// hours: 시간마다 [확인, 서버 실패, 중계 실패], quarters: 15분마다 [걸린 시간의 합, 성공, 실패], events: [시작, 끝, 종류]
function load() {
  try {
    const { since, last, hours, quarters, events } = JSON.parse(readFileSync(historyFile, "utf8"));
    if (since && hours && quarters && Array.isArray(events)) return { since, last, hours, quarters, events };
    throw new Error("unexpected content");
  } catch (error) {
    if (error.code !== "ENOENT") { // 지우지 않고 옆에 둔다
      console.log("history:", error.message);
      renameSync(historyFile, `${historyFile}.broken`);
    }
    return { since: Date.now(), hours: {}, quarters: {}, events: [] };
  }
}

function save(name, value) {
  writeFileSync(`${folder}/${name}.new`, JSON.stringify(value));
  renameSync(`${folder}/${name}.new`, `${folder}/${name}`); // 읽는 쪽이 쓰다 만 파일을 보지 않는다
}

function record(history, now, result) {
  const { hours, quarters, events } = history, { down, ms } = result;
  const hour = (hours[Math.floor(now / HOUR)] ??= [0, 0, 0]), quarter = (quarters[Math.floor(now / QUARTER)] ??= [0, 0, 0]);
  hour[0]++;
  if (down === "server") hour[1]++;
  if (down) { hour[2]++; quarter[2]++; } else { quarter[0] += ms; quarter[1]++; }

  const open = events.at(-1)?.[1] === null ? events.at(-1) : null;
  if (open && now - history.last > 5 * interval) open[1] = history.last; // 확인하지 못한 동안은 장애로 세지 않는다
  else if (open && open[2] !== down) open[1] = now;
  if (down && events.at(-1)?.[1] !== null) events.push([now, null, down]);
  history.last = now;

  for (const [list, size, keep] of [[hours, HOUR, DAYS + 1], [quarters, QUARTER, 2]]) {
    for (const key of Object.keys(list)) if (key * size < now - keep * DAY) delete list[key];
  }
  history.events = events.filter(([, to]) => to === null || to > now - DAYS * DAY).slice(-500);
}

function summary(history, now, result) {
  const sum = (first, last) => {
    const total = [0, 0, 0];
    for (let key = first; key <= last; key++) history.hours[key]?.forEach((count, i) => { total[i] += count; });
    return total;
  };
  const rate = ([all, ...failed], which) => (all ? Math.floor((1 - failed[which] / all) * 10_000) / 100 : null); // 장애가 있었는데 100%로 올리지 않는다
  const hour = Math.floor(now / HOUR), today = Math.floor((now + KOREA) / DAY), quarter = Math.floor(now / QUARTER);
  const minutes = (count) => Math.ceil((count * interval) / MINUTE);
  const last = sum(hour - DAYS * 24 + 1, hour);
  return {
    checked: now, since: history.since, now: result.down ?? "up", ms: result.down ? null : Math.round(result.ms),
    server: rate(last, 0), relay: rate(last, 1),
    uptime: [1, 7, 30, DAYS].map((days) => [days, rate(sum(hour - days * 24 + 1, hour), 1)]),
    // 오래된 날부터: 기록이 없으면 null, 있으면 [연결 안 된 시간(분), 중계만 안 된 시간(분)]
    days: Array.from({ length: DAYS }, (_, i) => {
      const first = ((today - DAYS + 1 + i) * DAY - KOREA) / HOUR, [all, server, relay] = sum(first, first + 23);
      return all ? [minutes(server), minutes(relay - server)] : null;
    }),
    speed: Array.from({ length: 96 }, (_, i) => {
      const [total, good, bad] = history.quarters[quarter - 95 + i] ?? [0, 0, 0];
      return bad > good ? -1 : good ? Math.round(total / good) : null;
    }),
    events: history.events.slice(-20).reverse(),
  };
}

mkdirSync(`${folder}/public`, { recursive: true });
const history = load();
for (;;) {
  const started = Date.now();
  try {
    const result = await check();
    const now = Date.now();
    if (result) {
      record(history, now, result);
      save("history.json", history);
      save("public/status.json", summary(history, now, result));
    } else console.log("this server is offline");
  } catch (error) {
    console.log("check:", error);
  }
  await sleep(Math.max(started + interval - Date.now(), 0));
}
