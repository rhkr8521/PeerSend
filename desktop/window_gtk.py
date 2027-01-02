#!/usr/bin/python3
"""Linux의 창과 상단 막대 메뉴. 시스템의 Python과 WebKitGTK를 쓰므로 묶은 프로그램과 따로 실행한다: window_gtk.py main|popup"""
import json
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except (ImportError, ValueError):
    AppIndicator = None

WIDTH, HEIGHT, POPUP_WIDTH, MARGIN = 980, 720, 390, 16
WATCHER = ("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher")


def tell(event, **more):
    sys.stdout.write(json.dumps({"event": event, **more}) + "\n")
    sys.stdout.flush()


class Shell:
    def __init__(self, role):
        self.role = role
        self.window = self.popup = self.indicator = self.menu = None
        self.size = (WIDTH, HEIGHT)
        self.context = WebKit2.WebContext.new_ephemeral()  # 아무것도 저장하지 않는다

    # ===== 지시 =====
    def do(self, message):
        getattr(self, "do_" + message.pop("do"))(**message)

    def do_start(self, url, key, language, icon):
        self.url, self.key, self.icon = url, key, icon
        if self.role == "main":
            Gtk.Window.set_default_icon_from_file(icon)
            self.watch_tray()

    def do_open(self, activation):
        if not self.window:
            self.window = Gtk.Window(title="PeerSend")
            self.window.set_default_size(*self.size)
            self.window.set_size_request(380, 480)
            self.window.add(self.web("/"))
            self.window.connect("delete-event", self.closed)
            self.window.connect("notify::is-active", lambda window, _: tell("active", on=window.is_active()))
            self.window.show_all()
        if activation:
            self.window.set_startup_id(activation)
        self.window.present_with_time(Gdk.CURRENT_TIME)

    def closed(self, *_):
        self.size = self.window.get_size()
        self.window.destroy()
        self.window = None
        tell("closed")

    def do_popup(self, height):
        if height is None or height == 0:
            if self.popup:
                self.popup.destroy()
                self.popup = None
            if height is None:
                self.popup = Gtk.Window(title="PeerSend", decorated=False, resizable=False, skip_taskbar_hint=True, skip_pager_hint=True)
                self.popup.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
                self.popup.set_keep_above(True)
                self.popup.set_accept_focus(False)  # 쓰던 창에서 글자를 치다가 받기가 눌리지 않게
                self.popup.stick()
                self.popup.add(self.web("/popup"))
                self.popup.connect("delete-event", lambda *_: tell("popup_closed"))
            return
        if self.popup:
            self.popup.get_child().set_size_request(POPUP_WIDTH, height)
            self.popup.resize(POPUP_WIDTH, height)
            display = Gdk.Display.get_default()
            area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
            self.popup.move(area.x + area.width - POPUP_WIDTH - MARGIN, area.y + area.height - height - MARGIN)
            self.popup.show_all()

    def do_copy(self, text):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)

    def do_menu(self, status, items):
        if not AppIndicator:
            return
        if not self.indicator:
            self.indicator = AppIndicator.Indicator.new("peersend", self.icon, AppIndicator.IndicatorCategory.APPLICATION_STATUS)
            self.indicator.set_title("PeerSend")
            self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        self.menu = Gtk.Menu()
        heading = Gtk.MenuItem(label=status, sensitive=False)
        self.menu.append(heading)
        self.menu.append(Gtk.SeparatorMenuItem())
        for item in items:
            if not item:
                self.menu.append(Gtk.SeparatorMenuItem())
                continue
            label = item["label"] + (f"  {item['note']}" if item.get("note") else "")
            entry = Gtk.CheckMenuItem(label=label, active=item["checked"]) if "checked" in item else Gtk.MenuItem(label=label)
            entry.connect("activate", lambda _, name: tell("menu", id=name), item["id"])
            self.menu.append(entry)
        self.menu.show_all()
        self.indicator.set_menu(self.menu)

    # ===== 상단 막대 =====
    def watch_tray(self):
        """GNOME처럼 상단 막대에 아이콘을 보여 주지 않는 곳이면 설정에 끝내기 버튼을 둔다"""
        def check(*_):
            shown = False
            try:
                value = bus.call_sync(*WATCHER, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (WATCHER[0], "IsStatusNotifierHostRegistered")), None, 0, 1000, None)
                shown = bool(value.unpack()[0])
            except GLib.Error:
                pass
            tell("tray", on=shown and AppIndicator is not None)
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        except GLib.Error:
            tell("tray", on=False)
            return
        Gio.bus_watch_name_on_connection(bus, WATCHER[0], 0, lambda *_: GLib.timeout_add(500, check) and None, check)

    # ===== 화면 =====
    def web(self, path):
        view = WebKit2.WebView.new_with_context(self.context)
        settings = view.get_settings()
        settings.set_enable_developer_extras(False)
        settings.set_javascript_can_access_clipboard(True)
        view.connect("decide-policy", self.decide)
        view.connect("create", lambda *_: None)
        view.connect("context-menu", lambda _view, _menu, _event, hit: not hit.context_is_editable())
        view.connect("web-process-terminated", lambda *_: view.load_uri(f"{self.url}{path}#{self.key}"))
        color = Gdk.RGBA()
        color.parse("#0d1724" if Gtk.Settings.get_default().get_property("gtk-application-prefer-dark-theme") else "#f4f7fb")
        view.set_background_color(color)
        view.load_uri(f"{self.url}{path}#{self.key}")
        return view

    def decide(self, _view, decision, kind):
        if kind == WebKit2.PolicyDecisionType.RESPONSE:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION and uri.startswith(self.url + "/"):
            return False
        if uri.startswith("https://"):  # 다른 사이트는 이 창이 아니라 브라우저로 연다
            Gio.AppInfo.launch_default_for_uri_async(uri, None, None, None)
        decision.ignore()
        return True


def read(shell):
    for line in sys.stdin:
        GLib.idle_add(lambda message: shell.do(message) and None, json.loads(line))
    GLib.idle_add(Gtk.main_quit)  # 프로그램이 꺼졌다


def main():
    GLib.set_prgname("peersend")  # 창과 바로 가기(peersend.desktop)를 잇는다
    if not Gtk.init_check(None)[0]:
        raise SystemExit("no display")
    shell = Shell(sys.argv[1])
    threading.Thread(target=read, args=(shell,), daemon=True).start()
    Gtk.main()


main()
