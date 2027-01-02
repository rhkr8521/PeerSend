const shapes = {
  pc: <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></>,
  phone: <><rect x="7" y="2.5" width="10" height="19" rx="2.5" /><path d="M11 18.5h2" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" /></>,
  file: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v4h4" /></>,
  image: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 16l5-5 4 4 3-3 6 6" /><circle cx="15.5" cy="8.5" r="1.2" /></>,
  video: <><rect x="3" y="5" width="13" height="14" rx="2" /><path d="M16 10.5l5-3v9l-5-3" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  send: <path d="M4 12l16-8-6 16-3-6z" />,
  settings: <><path d="M4 7h10M18 7h2M4 17h2M10 17h10" /><circle cx="16" cy="7" r="2" /><circle cx="8" cy="17" r="2" /></>,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  copy: <><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V4H4v12h4" /></>,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  refresh: <path d="M20 11a8 8 0 1 0-2 6M20 5v6h-6" />,
  folder: <path d="M3 6h6l2 2.5h10V19H3z" />,
  alert: <><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5M12 16.500v.01" /></>,
  download: <path d="M12 4v11M7.5 11l4.5 4.5L16.5 11M5 20h14" />,
};

export default function Icon({ name, size = 20 }) {
  return <svg className="icon" viewBox="0 0 24 24" width={size} height={size} aria-hidden="true">{shapes[name]}</svg>;
}

const phones = ["android", "ios", "ipados"];
export const deviceIcon = (os) => (phones.includes(os) ? "phone" : "pc");
export const fileIcon = (name) => {
  const ending = name.split(".").pop().toLowerCase();
  if (["jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "svg", "avif"].includes(ending)) return "image";
  return ["mp4", "mov", "mkv", "avi", "webm", "m4v"].includes(ending) ? "video" : "file";
};
