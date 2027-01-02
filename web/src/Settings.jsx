import { useEffect, useRef, useState } from "react";
import Icon from "./icons.jsx";
import { call } from "./engine.js";

export default function Settings({ t, state, close, say }) {
  const dialog = useRef(null);
  const [name, setName] = useState(state.name);
  const [on, setOn] = useState(state.remote.on);
  const [own, setOwn] = useState(!state.remote.public);
  const [server, setServer] = useState(state.remote.public ? "" : state.remote.server);
  const [key, setKey] = useState(null); // null이면 저장된 키를 그대로 둔다
  const program = state.program || {};
  const [background, setBackground] = useState(program.background);
  const [autostart, setAutostart] = useState(program.autostart);
  const [error, setError] = useState("");
  useEffect(() => { if (!dialog.current.open) dialog.current.showModal(); dialog.current.focus(); }, []);

  async function save(event) {
    event.preventDefault();
    const address = own ? server.trim() : "";
    if (own && !address) return setError(t.errors.server);
    const { remote } = state;
    try {
      if (name.trim() && name !== state.name) await call("POST", "name", { name });
      if (on !== remote.on || own === remote.public || (own && address !== remote.server) || key !== null) await call("POST", "remote", { on, server: address, key });
      if (background !== program.background || autostart !== program.autostart) await call("POST", "program", { background, autostart });
      close();
    } catch (failure) {
      setError(t.errors[failure.message] || t.errors.other);
    }
  }
  return (
    <dialog ref={dialog} tabIndex={-1} className="card settings" onClose={close} aria-label={t.settings}>
      <form onSubmit={save}>
        <div className="line"><h2 className="grow">{t.settings}</h2><button type="button" className="plain" onClick={close} aria-label={t.close}><Icon name="close" /></button></div>
        <div className="group">
          <label className="field"><span>{t.name}</span><input value={name} maxLength={40} onChange={(event) => setName(event.target.value)} /></label>
          <div className="field"><span>{t.folder}</span>
            <div className="line"><span className="path grow" title={state.savePath}>{state.savePath}</span><button type="button" className="button small" onClick={() => call("POST", "folder").catch(say)}>{t.change}</button></div>
          </div>
        </div>
        {program.background != null && (
          <div className="group">
            {program.autostart != null && <Switch label={state.os === "macos" ? t.autostartMac : t.autostart} on={autostart} change={setAutostart} />}
            <Switch label={t.background} on={background} change={setBackground} />
          </div>
        )}
        <div className="group">
          <Switch label={t.remote} on={on} change={setOn} />
          {on && (
            <>
              <div className="segments" role="radiogroup" aria-label={t.server}>
                <button type="button" role="radio" aria-checked={!own} onClick={() => setOwn(false)}>{t.publicServer}</button>
                <button type="button" role="radio" aria-checked={own} onClick={() => setOwn(true)}>{t.ownServer}</button>
              </div>
              {own && (
                <>
                  <label className="field"><span>{t.address}</span><input value={server} maxLength={300} placeholder="tunnel.example.com" autoCapitalize="none" spellCheck={false} onChange={(event) => setServer(event.target.value)} /></label>
                  <label className="field"><span>{t.key}</span><input type="password" value={key ?? ""} maxLength={200} autoComplete="off" placeholder={state.remote.hasKey && server.trim() === state.remote.server ? t.keySaved : t.noKey} onChange={(event) => setKey(event.target.value)} /></label>
                </>
              )}
            </>
          )}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions">{program.tray === false && <button type="button" className="button first" onClick={() => call("POST", "quit").catch(say)}>{t.quit}</button>}<button type="button" className="button" onClick={close}>{t.cancel}</button><button className="button primary">{t.save}</button></div>
        <footer><span>{t.version(state.version)}</span><a href="https://www.peersend.kro.kr/open-source-licenses" target="_blank" rel="noreferrer">{t.licenses}</a><span className="grow right">© {new Date().getFullYear()} rhkr8521</span></footer>
      </form>
    </dialog>
  );
}

const Switch = ({ label, on, change }) => (
  <label className="line"><span className="grow">{label}</span><input type="checkbox" className="switch" role="switch" checked={on} onChange={(event) => change(event.target.checked)} /></label>
);
