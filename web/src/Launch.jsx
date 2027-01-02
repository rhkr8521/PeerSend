import { useEffect, useState } from "react";
import Icon from "./icons.jsx";
import { browserLanguage, textFor } from "./text.js";

const files = "https://github.com/rhkr8521/PeerSend/releases/latest/download";
const downloads = [
  { os: "windows", name: "Windows", links: [["", `${files}/PeerSend-Setup.exe`]] },
  { os: "macos", name: "macOS", links: [["Apple", `${files}/PeerSend-macos-arm64.dmg`], ["Intel", `${files}/PeerSend-macos-x64.dmg`]] },
  { os: "linux", name: "Linux", links: [["", "https://www.peersend.kro.kr/linux"]] },
  { os: "android", name: "Android", links: [] /* 2.0 앱이 나오면 스토어 주소를 넣는다 */ },
  { os: "ios", name: "iPhone · iPad", links: [] },
];

function system() {
  const agent = navigator.userAgent;
  if (/android/i.test(agent)) return "android";
  if (/iphone|ipad|ipod/i.test(agent) || (/mac/i.test(agent) && navigator.maxTouchPoints > 1)) return "ios"; // iPad는 Mac이라고 한다
  return /win/i.test(agent) ? "windows" : /mac/i.test(agent) ? "macos" : "linux";
}

// 인터넷에 올리는 화면. 엔진에는 접속하지 않는다
export default function Launch() {
  const t = textFor(browserLanguage()), os = system(), mobile = ["android", "ios"].includes(os);
  const mine = downloads.find((item) => item.os === os);
  const [opened, setOpened] = useState(false);
  useEffect(() => { document.documentElement.lang = browserLanguage(); }, []);
  return (
    <div className="launch">
      <section className="card hero">
        <img className="logo large" src="/icon.png" alt="" />
        <h1>PeerSend</h1>
        {mobile ? <p>{mine.links.length ? t.launch.app : t.launch.soonApp}</p> : <a className="button primary wide" href="peersend://launch" onClick={() => setOpened(true)}>{t.launch.open}</a>}
        {mine.links.map(([label, link]) => <a key={link} className={`button wide ${mobile ? "primary" : ""}`} href={link}><Icon name="download" size={18} />{mobile ? label : `${t.launch.get(mine.name)}${label && ` (${label})`}`}</a>)}
        <p>{t.launch.ended}</p>
        {opened && <p>{t.launch.help}<br /><a href="http://127.0.0.1:8765">{t.launch.running}</a></p>}
      </section>
      <h2>{t.launch.others}</h2>
      <div className="systems">
        {downloads.filter((item) => item !== mine).map((item) => (
          <div key={item.os} className="card line">
            <span className={`badge ${["android", "ios"].includes(item.os) ? "orange" : ""}`}><Icon name={["android", "ios"].includes(item.os) ? "phone" : "pc"} size={22} /></span>
            <b className="grow">{item.name}</b>
            {!item.links.length && <span className="tag soon">{t.launch.soon}</span>}
            {item.links.map(([label, link]) => <a key={link} className="button small" href={link}>{label || t.launch.download}</a>)}
          </div>
        ))}
      </div>
      <footer>© {new Date().getFullYear()} rhkr8521</footer>
    </div>
  );
}
