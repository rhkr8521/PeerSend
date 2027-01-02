import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App, { Popup } from "./App.jsx";
import "./styles.css";

const Screen = location.pathname === "/popup" ? Popup : App;

createRoot(document.getElementById("root")).render(<StrictMode><Screen /></StrictMode>);
