import { useEffect, useRef, useState } from "react";
import Icon, { deviceIcon, fileIcon } from "./icons.jsx";
import Settings from "./Settings.jsx";
import { call, droppedFiles, useEngine } from "./engine.js";
import { browserLanguage, duration, size, spaced, systems, textFor } from "./text.js";

const DOWNLOAD = "https://send.peersend.kro.kr/download";

export default function App() {
  const [notices, setNotices] = useState([]);
  const [settings, setSettings] = useState(false);
  const [far, setFar] = useState(false);
  const [picked, setPicked] = useState("");
  const [code, setCode] = useState("");
  const { state, link } = useEngine((event) => event.type === "finished" && finished(event));
  const t = textFor(state?.language || browserLanguage());

  function notice(item) {
    const id = Math.random();
    setNotices((all) => [...all.slice(-2), { id, ...item }]);
    if (!item.stay) setTimeout(() => dismiss(id), 6000);
  }
  const dismiss = (id) => setNotices((all) => all.filter((item) => item.id !== id));
  const say = (error) => notice({ bad: true, title: t.errors[error.message] || t.errors.other });
  const run = (method, path, body) => call(method, path, body).catch(say);

  function finished({ direction, peer, error, count }) {
    const saved = direction === "receive" && count > 0;
    if (!error) notice({ title: direction === "send" ? t.sent(peer, count) : t.received(peer, count), folder: saved, stay: saved });
    else if (error !== "cancelled" || saved) notice({ bad: error !== "cancelled", title: t.errors[error] || t.errors.other, detail: saved ? t.partly(count) : peer, folder: saved });
    if (!error && direction === "send") setCode("");
  }

  const request = link === "ready" ? state?.request : null;
  useEffect(() => { document.documentElement.lang = state?.language || browserLanguage(); }, [state?.language]);
  useEffect(() => {
    document.title = request ? `● ${t.incoming(request.name)}` : "PeerSend";
    if (!request || !document.hidden || globalThis.Notification?.permission !== "granted") return;
    const shown = new Notification(t.incoming(request.name), { body: t.andMore(request.files[0].name, request.count), icon: "/icon.png" });
    shown.onclick = () => { window.focus(); shown.close(); };
    return () => shown.close();
  }, [request?.id]);

  if (!state || link === "lost") return <Offline t={t} lost={link === "lost"} />;
  const peer = state.peers.find((item) => item.id === picked) || (state.peers.length === 1 ? state.peers[0] : null);
  return (
    <div className="app">
      <header className="top">
        <img className="logo" src="/icon.png" alt="" />
        <h1>PeerSend</h1>
        {state.latest && <a className="tag" href={DOWNLOAD} target="_blank" rel="noreferrer">{t.newVersion(state.latest)}</a>}
        <div className="me"><b>{state.name}</b><small>{state.address}</small></div>
        <button className="button square" onClick={() => setSettings(true)} aria-label={t.settings} title={t.settings}><Icon name="settings" /></button>
      </header>
      <main>
        <section className="card devices">
          <div className="segments" role="tablist">
            <button role="tab" aria-selected={!far} onClick={() => setFar(false)}>{t.nearby}</button>
            <button role="tab" aria-selected={far} onClick={() => setFar(true)}>{t.far}</button>
          </div>
          {far ? <Far t={t} remote={state.remote} code={code} setCode={setCode} turnOn={() => run("POST", "remote", { on: true, server: state.remote.public ? "" : state.remote.server })} />
            : <Nearby t={t} peers={state.peers} picked={peer?.id} pick={setPicked} refresh={() => run("POST", "refresh")} />}
          <MyCode t={t} remote={state.remote} />
        </section>
        {state.transfer ? <Progress t={t} transfer={state.transfer} cancel={() => run("POST", "cancel")} />
          : <Files t={t} files={state.files} run={run} say={say} to={far ? { code: code.length === 6 && code } : { peer }} far={far} busy={Boolean(state.request)} />}
      </main>
      <div className="corner" aria-live="polite">
        {notices.map((item) => (
          <div key={item.id} className={`card notice ${item.bad ? "bad" : ""}`}>
            <span className="badge"><Icon name={item.bad ? "alert" : "check"} /></span>
            <div className="grow"><b>{item.title}</b>{item.detail && <small>{item.detail}</small>}</div>
            {item.folder && <button className="button small" onClick={() => { run("POST", "folder/open"); dismiss(item.id); }}>{t.openFolder}</button>}
            <button className="plain" onClick={() => dismiss(item.id)} aria-label={t.close}><Icon name="close" size={18} /></button>
          </div>
        ))}
        {request && <Request key={request.id} t={t} request={request} answer={(accept) => run("POST", "answer", { id: request.id, accept })} />}
      </div>
      {settings && <Settings t={t} state={state} close={() => setSettings(false)} say={say} />}
    </div>
  );
}

function Offline({ t, lost }) {
  return (
    <div className="center">
      <img className="logo large" src="/icon.png" alt="" />
      <h1>{lost ? t.lost : t.starting}</h1>
      {lost && <a className="button primary" href="peersend://reconnect">{t.reopen}</a>}
    </div>
  );
}

function Nearby({ t, peers, picked, pick, refresh }) {
  return (
    <>
      <div className="line">
        <small className="grow">{peers.length ? t.found(peers.length) : t.searching}</small>
        <button className="plain blue" onClick={refresh} aria-label={t.refresh} title={t.refresh}><Icon name="refresh" size={18} /></button>
      </div>
      {peers.length ? (
        <div className="peers" role="radiogroup" aria-label={t.nearby}>
          {peers.map((peer) => (
            <button key={peer.id} className="peer" role="radio" aria-checked={picked === peer.id} onClick={() => pick(peer.id)}>
              <DeviceBadge os={peer.os} />
              <span className="grow"><b>{peer.name}</b><small>{[systems[peer.os], peer.address].filter(Boolean).join(" · ")}</small></span>
              {picked === peer.id && <Icon name="check" />}
            </button>
          ))}
        </div>
      ) : <div className="empty">{t.noPeers}</div>}
    </>
  );
}

const DeviceBadge = ({ os }) => <span className={`badge ${deviceIcon(os) === "phone" ? "orange" : ""}`}><Icon name={deviceIcon(os)} size={22} /></span>;

function Far({ t, remote, code, setCode, turnOn }) {
  if (!remote.on) return <div className="empty"><span>{t.off}</span><button className="button" onClick={turnOn}>{t.turnOn}</button></div>;
  return (
    <label className="field far">
      <span>{t.peerCode}</span>
      <input className="code" inputMode="numeric" autoComplete="off" placeholder="000 000" autoFocus value={code.length > 3 ? `${code.slice(0, 3)} ${code.slice(3)}` : code}
        onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))} />
    </label>
  );
}

function MyCode({ t, remote }) {
  const [copied, setCopied] = useState(false);
  if (!remote.on) return null;
  const copy = () => navigator.clipboard.writeText(remote.code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }, () => {});
  return (
    <div className="mine">
      <small>{t.myCode}</small>
      {remote.code ? (
        <div className="line">
          <span className="code grow">{spaced(remote.code)}</span>
          <button className="button small" onClick={copy}><Icon name={copied ? "check" : "copy"} size={18} />{copied ? t.copied : t.copy}</button>
        </div>
      ) : <div className={`status ${remote.error && t.remoteErrors[remote.error] ? "bad" : ""}`}>{t.remoteErrors[remote.error] || t.remoteConnect}</div>}
    </div>
  );
}

function Files({ t, files, run, say, to, far, busy }) {
  const [adding, setAdding] = useState(0);
  const [over, setOver] = useState(false);
  const upload = useRef(null);
  useEffect(() => {
    upload.current = async (transfer) => {
      try {
        const list = await droppedFiles(transfer);
        setAdding(list.length);
        for (const [index, file] of list.entries()) {
          await call("PUT", `files?name=${encodeURIComponent(file.name)}`, file);
          setAdding(list.length - index - 1);
        }
      } catch (error) {
        say(error);
      }
      setAdding(0);
    };
  });
  useEffect(() => {
    // 화면 어디에 놓아도 받는다. 막지 않으면 브라우저가 그 파일을 열어 버린다
    let leave;
    const drag = (event) => {
      event.preventDefault();
      setOver(true);
      clearTimeout(leave);
      leave = setTimeout(() => setOver(false), 200);
    };
    const drop = (event) => { event.preventDefault(); setOver(false); upload.current(event.dataTransfer); };
    window.addEventListener("dragover", drag);
    window.addEventListener("drop", drop);
    return () => { clearTimeout(leave); window.removeEventListener("dragover", drag); window.removeEventListener("drop", drop); };
  }, []);

  const total = files.reduce((sum, file) => sum + file.size, 0);
  const ready = far ? to.code : to.peer;
  const label = ready && !far ? t.sendTo(to.peer.name) : t.send;
  return (
    <section className="card files">
      <div className="line"><h2 className="grow">{t.files}</h2>{files.length > 0 && <small>{t.count(files.length)} · {size(total)}</small>}</div>
      <button className={`drop ${over ? "over" : ""}`} onClick={() => run("POST", "files")}>
        <span className="badge"><Icon name="plus" size={22} /></span>
        <b>{over ? t.dropNow : adding ? t.adding(adding) : t.drop}</b>
      </button>
      <ul className="list">
        {files.map((file) => (
          <li key={file.id}>
            <span className="badge small"><Icon name={fileIcon(file.name)} size={18} /></span>
            <span className="grow name" title={file.name}>{file.name}</span>
            <small>{size(file.size)}</small>
            <button className="plain" onClick={() => run("DELETE", `files/${file.id}`)} aria-label={t.remove(file.name)}><Icon name="close" size={16} /></button>
          </li>
        ))}
      </ul>
      <div className="actions">
        {files.length > 0 && <button className="button" onClick={() => run("DELETE", "files")}>{t.clear}</button>}
        <button className="button primary" disabled={!ready || !files.length || adding > 0 || busy} title={!files.length ? t.addFiles : !ready ? (far ? t.enterCode : t.pickPeer) : undefined}
          onClick={() => run("POST", "send", far ? { code: to.code } : { peer: to.peer.id })}><Icon name="send" size={18} /><span className="cut">{label}</span></button>
      </div>
    </section>
  );
}

function Progress({ t, transfer, cancel }) {
  const sending = transfer.direction === "send";
  const percent = transfer.total ? Math.min(100, Math.floor((transfer.done / transfer.total) * 100)) : transfer.phase === "saving" ? 100 : 0;
  const other = <DeviceBadge os={transfer.os} />;
  const mine = <span className="badge"><Icon name="pc" size={22} /></span>;
  return (
    <section className="card progress">
      <h2>{sending ? t.sendingTo(transfer.peer) : t.receivingFrom(transfer.peer)}</h2>
      <div className="line">
        {sending ? mine : other}
        <div className="bar grow" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${percent}%` }} /></div>
        {sending ? other : mine}
      </div>
      {transfer.phase === "moving" || transfer.phase === "saving" ? (
        <>
          <div className="line">
            <span className="percent grow">{percent}%</span>
            <div className="right">{transfer.phase === "saving" ? <b>{t.saving}</b> : transfer.remaining != null && <b>{t.left(duration(t, transfer.remaining))}</b>}
              <small>{transfer.speed > 0 && transfer.phase === "moving" ? t.perSecond(size(transfer.speed)) : `${size(transfer.done)} / ${size(transfer.total)}`}</small></div>
          </div>
          <small className="name">{transfer.file && t.position(transfer.file, transfer.index, transfer.count)}</small>
        </>
      ) : <b className="status">{transfer.phase === "connecting" ? t.connecting : t.waiting}</b>}
      {transfer.pin && <Pin t={t} pin={transfer.pin} />}
      <div className="actions"><button className="button" onClick={cancel}>{t.stop}</button></div>
    </section>
  );
}

const Pin = ({ t, pin }) => <div className="pin"><small className="grow">{t.pin}</small><b>{spaced(pin)}</b></div>;

function Request({ t, request, answer }) {
  const [answered, setAnswered] = useState(false);
  const reply = (accept) => { setAnswered(true); answer(accept); };
  return (
    <div className="card request" role="alertdialog" aria-label={t.incoming(request.name)}>
      <div className="line">
        <DeviceBadge os={request.os} />
        <div className="grow"><b>{t.incoming(request.name)}</b><small className="name">{t.andMore(request.files[0].name, request.count)} · {size(request.total)}</small></div>
      </div>
      <Pin t={t} pin={request.pin} />
      <div className="actions">
        <button className="button" disabled={answered} onClick={() => reply(false)}>{t.reject}</button>
        <button className="button primary" disabled={answered} onClick={() => reply(true)}>{t.accept}</button>
      </div>
    </div>
  );
}
