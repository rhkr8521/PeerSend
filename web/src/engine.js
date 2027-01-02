import { useEffect, useRef, useState } from "react";

let token = "";

// 프로그램이 창을 열 때 주소 뒤에 붙여 준 값. 이 값이 없으면 엔진이 받아 주지 않는다
function startKey() {
  if (location.hash.length > 1) {
    sessionStorage.setItem("key", location.hash.slice(1));
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem("key") || "";
}

export async function call(method, path, body) {
  const file = body instanceof Blob;
  const reply = await fetch(`/api/${path}`, {
    method,
    headers: { "X-PeerSend-Token": token, ...(body && !file ? { "Content-Type": "application/json" } : {}) },
    body: file ? body : body && JSON.stringify(body),
  });
  if (reply.ok) return reply.json();
  const error = await reply.json().catch(() => ({}));
  throw new Error(error.error || "other");
}

// 엔진의 상태를 받아 온다. 끊기면 스스로 다시 연결한다
export function useEngine(onEvent) {
  const [state, setState] = useState(null);
  const [link, setLink] = useState("starting"); // starting, ready, lost, denied
  const handler = useRef(onEvent);
  useEffect(() => { handler.current = onEvent; });

  useEffect(() => {
    let socket, timer, ended = false, tries = 0;
    const again = () => {
      if (ended) return;
      if (++tries > 2) setLink("lost");
      timer = setTimeout(connect, 1000);
    };
    async function connect() {
      try {
        const reply = await fetch("/api/token", { method: "POST", headers: { "X-PeerSend-Key": startKey() } });
        if (reply.status === 403) return setLink("denied");
        token = (await reply.json()).token;
        if (ended) return;
        socket = new WebSocket(`ws://${location.host}/api/events`);
      } catch {
        return again();
      }
      socket.onopen = () => socket.send(JSON.stringify({ token }));
      socket.onclose = again;
      socket.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        if (event.type !== "state") return handler.current(event);
        tries = 0;
        setState(event.state);
        setLink("ready");
      };
    }
    connect();
    return () => {
      ended = true;
      clearTimeout(timer);
      if (socket) { socket.onclose = null; socket.close(); }
    };
  }, []);
  return { state, link };
}

// 끌어다 놓은 것에서 파일만 꺼낸다. 폴더는 안에 있는 파일을 모두 꺼낸다
export async function droppedFiles(transfer) {
  const entries = [...transfer.items].filter((item) => item.kind === "file").map((item) => item.webkitGetAsEntry?.() || item.getAsFile());
  const files = [];
  async function walk(entry) {
    if (files.length >= 1000 || !entry) return;
    if (entry instanceof File) files.push(entry);
    else if (entry.isFile) files.push(await new Promise((done, failed) => entry.file(done, failed)));
    else {
      const reader = entry.createReader();
      for (;;) {
        const some = await new Promise((done, failed) => reader.readEntries(done, failed));
        if (!some.length) break;
        for (const child of some) await walk(child);
      }
    }
  }
  for (const entry of entries) await walk(entry);
  return files;
}
