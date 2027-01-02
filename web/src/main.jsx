import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App, { Popup } from "./App.jsx";
import Launch from "./Launch.jsx";
import "./styles.css";

// 프로그램이 연 창이면 파일을 주고받고, 인터넷에 올린 화면이면 프로그램을 열거나 받게 한다
const local = ["127.0.0.1", "localhost"].includes(location.hostname) && !location.pathname.startsWith("/download");

const Screen = !local ? Launch : location.pathname === "/popup" ? Popup : App;

createRoot(document.getElementById("root")).render(<StrictMode><Screen /></StrictMode>);
