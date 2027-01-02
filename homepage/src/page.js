const all = (query) => document.querySelectorAll(query), one = (query) => document.querySelector(query);

// 쓰는 기기에 맞는 다운로드 단추를 보여 준다
const agent = navigator.userAgent;
const os = /android/i.test(agent) ? "android"
  : /iphone|ipad|ipod/i.test(agent) || (/mac/i.test(agent) && navigator.maxTouchPoints > 1) ? "ios" // iPad는 Mac이라고 한다
  : /win/i.test(agent) ? "windows" : /mac/i.test(agent) ? "macos" : /linux/i.test(agent) ? "linux" : "other";
const mine = one(`[data-for="${os}"]`);
if (mine && os !== "other") {
  one('[data-for="other"]').hidden = true;
  mine.hidden = false;
  one("[data-others]").hidden = mine.getAttribute("href").startsWith("#"); // 이미 전체 목록으로 가는 단추다
}

one(`[data-system="${os}"]`)?.classList.add("mine");

for (const button of all("[data-copy]")) {
  if (!navigator.clipboard) break;
  const label = button.querySelector("span"), before = label.textContent;
  let timer;
  button.hidden = false;
  button.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(button.dataset.copy); } catch { return; }
    label.textContent = button.dataset.done;
    clearTimeout(timer);
    timer = setTimeout(() => { label.textContent = before; }, 2000);
  });
}

const menu = one(".menu");
document.addEventListener("click", (event) => { if (!menu.contains(event.target) || event.target.closest(".menu a")) menu.open = false; });
document.addEventListener("keydown", (event) => { if (event.key === "Escape") menu.open = false; });
one("[data-year]").textContent = new Date().getFullYear();

// 확인한 결과가 오래되었으면 아무것도 보여 주지 않는다
const tunnel = one("[data-tunnel]");
if (tunnel) {
  fetch("/status.json", { signal: AbortSignal.timeout(6000) }).then((answer) => answer.json()).then(({ checked, now }) => {
    if (Date.now() - checked > 5 * 60_000) return;
    if (now !== "up") { tunnel.textContent = now === "server" ? tunnel.dataset.down : tunnel.dataset.relay; tunnel.classList.add("bad"); }
    tunnel.hidden = false;
  }).catch(() => {});
}
