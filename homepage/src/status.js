// /status.json을 1분마다 읽어 그린다. 내용은 homepage/status/check.mjs가 정한다
const root = document.querySelector("[data-status]"), text = JSON.parse(root.dataset.text);
const find = (name) => root.querySelector(`[data-${name}]`), fill = (words, value) => words.replace("{}", value);
const MINUTE = 60_000, DAY = 1440 * MINUTE, lang = document.documentElement.lang;

// 날짜가 하루 막대와 맞도록 어디서 보든 한국 시간으로 적는다
const format = (options) => { const made = new Intl.DateTimeFormat(lang, { timeZone: "Asia/Seoul", ...options }); return (time) => made.format(time); };
const date = format({ month: lang === "ko" ? "long" : "short", day: "numeric" }), clock = format({ hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

function lasting(ms) {
  const minutes = Math.max(Math.round(ms / MINUTE), 1), hours = Math.floor(minutes / 60);
  if (hours >= 48) return fill(text.dayCount, Math.floor(hours / 24));
  return [hours && fill(text.hours, hours), (minutes % 60 || !hours) && fill(text.minutes, minutes % 60)].filter(Boolean).join(" ");
}

function draw(name, attributes) {
  const shape = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) shape.setAttribute(key, value);
  return shape;
}
function canvas(plot, width, height, shapes) {
  const svg = draw("svg", { viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none" });
  svg.append(...shapes);
  plot.replaceChildren(svg);
}

// 가리킨 칸의 설명을 띄운다. mark는 그 칸을 눈에 띄게 하고, 되돌리는 함수를 돌려준다
function hover(plot, count, words, mark) {
  let undo, tip;
  const leave = () => { undo?.(); tip?.remove(); undo = tip = null; };
  plot.onpointerleave = leave;
  plot.onpointerdown = plot.onpointermove = (event) => {
    leave();
    const { left, width } = plot.getBoundingClientRect();
    const index = Math.min(Math.max(Math.floor(((event.clientX - left) / width) * count), 0), count - 1);
    undo = mark(index);
    tip = document.createElement("span");
    tip.className = "tip";
    tip.textContent = words(index);
    plot.append(tip);
    const half = tip.offsetWidth / 2;
    tip.style.left = `${Math.min(Math.max(((index + 0.5) / count) * width, half), width - half)}px`;
  };
}

const kindOf = (day, row) => (!day ? "none" : day[0] ? "bad" : row === "relay" && day[1] ? "part" : "good");

function drawDays(row, days, checked) {
  const plot = root.querySelector(`[data-days="${row}"]`), kinds = days.map((day) => kindOf(day, row));
  const bars = kinds.map((kind, i) => draw("rect", { class: kind === "bad" ? "bad-day" : kind, x: i * 12 + 1, y: 0, width: 9, height: 44, rx: 2.5 }));
  canvas(plot, days.length * 12, 44, bars);
  hover(plot, days.length, (i) => {
    const [server, relay] = days[i] ?? [], minutes = row === "relay" ? server + relay : server;
    return `${date(checked - (days.length - 1 - i) * DAY)} · ${text[kinds[i]]}${minutes ? ` ${lasting(minutes * MINUTE)}` : ""}`;
  }, (i) => { bars[i].classList.add("near"); return () => bars[i].classList.remove("near"); });
  return kinds;
}

function drawSpeed(speed, checked) {
  const width = 950, height = 170, last = speed.length - 1, most = Math.max(...speed, 1);
  const top = [50, 100, 200, 500, 1000, 2000, 5000].find((size) => size >= most) ?? 10_000;
  const x = (i) => (i / last) * width, y = (ms) => height - (ms / top) * height, shapes = [];
  find("top").textContent = `${top}ms`;
  find("half").textContent = top / 2;
  // 기록이 없거나 장애인 곳에서는 선을 끊는다
  for (let i = 0; i <= last; i++) {
    if (speed[i] === -1) shapes.push(draw("rect", { class: "bad-day", x: Math.max(x(i) - 5, 0), y: 0, width: 10, height }));
    if (!(speed[i] >= 0) || speed[i] === null || (i && speed[i - 1] !== null && speed[i - 1] >= 0)) continue;
    let end = i;
    while (end < last && speed[end + 1] !== null && speed[end + 1] >= 0) end++;
    const line = speed.slice(i, end + 1).map((ms, k) => `${x(i + k)} ${y(ms)}`).join("L");
    shapes.unshift(draw("path", { class: "area", d: `M${line}L${x(end)} ${height}L${x(i)} ${height}Z` }));
    shapes.push(draw("path", { class: "trace", d: `M${line}${i === end ? "h0" : ""}` }));
  }
  const grid = [0, 0.5, 1].map((part) => draw("path", { class: "grid", d: `M0 ${height * part}H${width}` }));
  const plot = find("speed");
  canvas(plot, width, height, [...shapes.filter((shape) => shape.matches(".area")), ...grid, ...shapes.filter((shape) => !shape.matches(".area"))]);
  hover(plot, speed.length, (i) => `${clock(checked - (last - i) * 15 * MINUTE)}${text.zone} · ${speed[i] === null ? text.none : speed[i] < 0 ? text.silent : `${speed[i]}ms`}`, (i) => {
    const cursor = draw("path", { class: "cursor", d: `M${x(i)} 0V${height}` });
    plot.firstChild.append(cursor);
    return () => cursor.remove();
  });
}

function drawEvents(events, checked) {
  find("events").replaceChildren(...events.map(([from, to, kind]) => {
    const item = document.createElement("li"), day = document.createElement("time"), middle = document.createElement("div"), name = document.createElement("b"), when = document.createElement("small"), tag = document.createElement("span");
    day.textContent = date(from);
    day.dateTime = new Date(from).toISOString();
    name.textContent = text[`${kind}Event`];
    const ended = to && (date(to) === date(from) ? clock(to) : `${date(to)} ${clock(to)}`);
    when.textContent = to ? `${clock(from)} ~ ${ended}${text.zone} · ${lasting(to - from)}` : `${fill(text.from, clock(from) + text.zone)} · ${fill(text.lasting, lasting(checked - from))}`;
    tag.className = to ? "tag" : "tag bad";
    tag.textContent = to ? text.closed : text.open;
    middle.append(name, when);
    item.append(day, middle, tag);
    return item;
  }));
}

let data;
function show() {
  const age = data ? Date.now() - data.checked : Infinity, old = age > 5 * MINUTE; // 오래된 결과를 지금 상태라고 하지 않는다
  const state = old ? "unknown" : data.now;
  root.dataset.state = state;
  find("title").textContent = { up: text.up, server: text.down, relay: text.relayDown, unknown: text.unknown }[state];
  const open = !old && data.events.find(([, to]) => to === null);
  find("when").textContent = open ? `${fill(text.from, clock(open[0]) + text.zone)} · ${fill(text.lasting, lasting(Date.now() - open[0]))}`
    : !data ? "" : age < 1.5 * MINUTE ? text.justNow : fill(text.checked, lasting(age));
  find("ms").textContent = { up: `${data?.ms}ms`, server: text.silent, relay: text.failing, unknown: "" }[state];
}

const percent = (rate) => (rate === null ? "-" : `${rate === 100 ? 100 : rate.toFixed(2)}%`);

async function update() {
  try {
    const answer = await fetch("/status.json", { signal: AbortSignal.timeout(10_000) });
    if (!answer.ok) throw new Error(answer.status);
    data = await answer.json();
    const kinds = ["server", "relay"].flatMap((row) => {
      root.querySelector(`[data-rate="${row}"]`).textContent = percent(data[row]);
      return drawDays(row, data.days, data.checked);
    });
    root.querySelector('[data-key="none"]').hidden = !kinds.includes("none");
    for (const [days, rate] of data.uptime) root.querySelector(`[data-uptime="${days}"]`).textContent = percent(rate);
    find("since").textContent = data.checked - data.since < 90 * DAY ? fill(text.since, date(data.since)) : "";
    find("first").textContent = date(data.checked - (data.days.length - 1) * DAY);
    drawSpeed(data.speed, data.checked);
    drawEvents(data.events, data.checked);
    find("record").hidden = false;
  } catch { /* 다음에 다시 읽는다. 그동안 show가 오래된 것을 알린다 */ }
  show();
}
update();
setInterval(() => { if (!document.hidden) update(); }, MINUTE);
document.addEventListener("visibilitychange", () => { if (!document.hidden) update(); });
