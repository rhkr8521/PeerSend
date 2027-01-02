"""macOS의 창과 메뉴 막대. 창은 주 스레드에서만 다룰 수 있어 엔진은 다른 스레드에서 돈다."""
from __future__ import annotations

import os
import threading
from typing import Any, Callable, Optional

import objc
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSApplicationActivationPolicyRegular, NSBackingStoreBuffered, NSColor, NSFloatingWindowLevel, NSImage, NSMenu, NSMenuItem,
    NSObject, NSPanel, NSPasteboard, NSPasteboardTypeString, NSScreen, NSStatusBar, NSVariableStatusItemLength, NSWindow, NSWorkspace,
)
from Foundation import NSURL, NSMakeRect, NSMakeSize, NSURLRequest
from PyObjCTools import AppHelper
from WebKit import WKNavigationActionPolicyAllow, WKNavigationActionPolicyCancel, WKWebsiteDataStore, WKWebView, WKWebViewConfiguration

WIDTH, HEIGHT, POPUP_WIDTH, MARGIN = 980, 720, 390, 16
TITLED, CLOSABLE, MINIMIZABLE, RESIZABLE, NONACTIVATING = 1, 2, 4, 8, 128
ALL_SPACES, FULLSCREEN_AUXILIARY = 1, 256
MENUS = {"ko": ("PeerSend 가리기", "PeerSend 끝내기", "편집", "실행 취소", "오려두기", "복사하기", "붙여넣기", "전체 선택", "윈도우", "닫기", "최소화"),
         "en": ("Hide PeerSend", "Quit PeerSend", "Edit", "Undo", "Cut", "Copy", "Paste", "Select All", "Window", "Close", "Minimize")}


class PeerSendPanel(NSPanel):
    def canBecomeKeyWindow(self) -> bool:
        return True


class PeerSendWebView(WKWebView):
    def acceptsFirstMouse_(self, _event: Any) -> bool:
        return True  # 다른 프로그램을 쓰던 중에도 한 번에 눌린다


class PeerSendWindows(NSObject):
    """AppKit이 부르는 것들"""

    @objc.python_method
    def attach(self, shell: "MacShell") -> "PeerSendWindows":
        self.shell = shell
        return self

    def chosen_(self, item: Any) -> None:
        self.shell.tell({"event": "menu", "id": item.representedObject()})

    def windowDidBecomeKey_(self, _note: Any) -> None:
        self.shell.tell({"event": "active", "on": True})

    def windowDidResignKey_(self, _note: Any) -> None:
        self.shell.tell({"event": "active", "on": False})

    def windowWillClose_(self, _note: Any) -> None:
        self.shell.closed()

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, _view: Any, action: Any, decide: Callable[[int], None]) -> None:
        address = str(action.request().URL().absoluteString())
        inside = address.startswith(self.shell.url + "/") and action.targetFrame() is not None
        decide(WKNavigationActionPolicyAllow if inside else WKNavigationActionPolicyCancel)
        if not inside:
            outside(address)

    def webView_createWebViewWithConfiguration_forNavigationAction_windowFeatures_(self, _view: Any, _configuration: Any, _action: Any, _features: Any) -> None:
        return None

    def webViewWebContentProcessDidTerminate_(self, view: Any) -> None:
        self.shell.load(view, "/popup" if self.shell.popup and view.window() == self.shell.popup else "/")


def outside(address: str) -> None:
    """다른 사이트는 이 창이 아니라 브라우저로 연다"""
    if address.startswith("https://"):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(address))


class MacShell:
    def __init__(self) -> None:
        self.url = self.key = ""
        self.window: Any = None
        self.popup: Any = None
        self.status: Any = None
        self.size = (WIDTH, HEIGHT)
        self.tell: Callable[[dict[str, Any]], None] = lambda message: None
        self.windows = PeerSendWindows.alloc().init().attach(self)

    def start(self, tell: Callable[[dict[str, Any]], None]) -> None:
        self.tell = tell

    def send(self, message: dict[str, Any]) -> None:
        AppHelper.callAfter(self._do, dict(message))

    def stop(self) -> None:
        pass

    def _do(self, message: dict[str, Any]) -> None:
        getattr(self, "do_" + message.pop("do"))(**message)

    def do_start(self, url: str, key: str, language: str, icon: str) -> None:
        self.url, self.key, self.icon = url, key, icon
        NSApplication.sharedApplication().setMainMenu_(_main_menu(MENUS[language]))

    # ===== 창 =====
    def do_open(self, activation: str) -> None:
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(NSApplicationActivationPolicyRegular)  # 창이 열려 있는 동안 Dock에 보인다
        if not self.window:
            window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, *self.size), TITLED | CLOSABLE | MINIMIZABLE | RESIZABLE, NSBackingStoreBuffered, False)
            window.setReleasedWhenClosed_(False)
            window.setTitle_("PeerSend")
            window.setContentMinSize_(NSMakeSize(380, 480))
            window.setContentView_(self.web("/"))
            window.setDelegate_(self.windows)
            window.center()
            self.window = window
        if self.window.isMiniaturized():
            self.window.deminiaturize_(None)
        self.window.makeKeyAndOrderFront_(None)
        app.activateIgnoringOtherApps_(True)

    def closed(self) -> None:
        window, self.window = self.window, None
        if window:
            frame = window.contentView().frame().size
            self.size = (frame.width, frame.height)
            window.setDelegate_(None)
            AppHelper.callAfter(window.setContentView_, None)
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        self.tell({"event": "closed"})

    def do_popup(self, height: Optional[int]) -> None:
        """높이가 None이면 화면을 준비하고, 0이면 닫고, 그 밖에는 그 높이로 보여 준다"""
        if not height:
            if self.popup:
                self.popup.orderOut_(None)
                self.popup.setContentView_(None)
                self.popup = None
            if height is None:
                panel = PeerSendPanel.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, POPUP_WIDTH, 200), NONACTIVATING, NSBackingStoreBuffered, False)
                panel.setReleasedWhenClosed_(False)
                panel.setLevel_(NSFloatingWindowLevel)
                panel.setHidesOnDeactivate_(False)
                panel.setCollectionBehavior_(ALL_SPACES | FULLSCREEN_AUXILIARY)
                panel.setOpaque_(False)
                panel.setBackgroundColor_(NSColor.clearColor())
                panel.setHasShadow_(True)
                view = self.web("/popup")
                view.setWantsLayer_(True)
                view.layer().setCornerRadius_(12)
                view.layer().setMasksToBounds_(True)
                panel.setContentView_(view)
                self.popup = panel
            return
        if self.popup:
            area = NSScreen.screens()[0].visibleFrame()
            self.popup.setFrame_display_(NSMakeRect(area.origin.x + area.size.width - POPUP_WIDTH - MARGIN, area.origin.y + MARGIN, POPUP_WIDTH, height), True)
            self.popup.orderFrontRegardless()

    def web(self, path: str) -> Any:
        configuration = WKWebViewConfiguration.alloc().init()
        configuration.setWebsiteDataStore_(WKWebsiteDataStore.nonPersistentDataStore())  # 아무것도 저장하지 않는다
        view = PeerSendWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, POPUP_WIDTH, 200), configuration)
        view.setNavigationDelegate_(self.windows)
        view.setUIDelegate_(self.windows)
        self.load(view, path)
        return view

    def load(self, view: Any, path: str) -> None:
        view.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(f"{self.url}{path}#{self.key}")))

    def do_copy(self, text: str) -> None:
        board = NSPasteboard.generalPasteboard()
        board.clearContents()
        board.setString_forType_(text, NSPasteboardTypeString)

    # ===== 메뉴 막대 =====
    def do_menu(self, status: str, items: list[Any]) -> None:
        if not self.status:
            self.status = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
            image = NSImage.alloc().initWithContentsOfFile_(os.path.join(os.path.dirname(self.icon), "desktop", "menubar.png"))
            image.setSize_(NSMakeSize(18, 18))
            image.setTemplate_(True)  # 메뉴 막대의 색에 맞춰 검게 또는 희게 나온다
            self.status.button().setImage_(image)
            self.status.button().setToolTip_("PeerSend")
            self.tell({"event": "tray", "on": True})
        menu = NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        for item in [{"label": status}, None, *items]:
            if not item:
                menu.addItem_(NSMenuItem.separatorItem())
                continue
            entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(item["label"] + (f"   {item['note']}" if item.get("note") else ""), "chosen:" if "id" in item else None, "")
            entry.setEnabled_("id" in item)
            entry.setTarget_(self.windows)
            entry.setRepresentedObject_(item.get("id"))
            entry.setState_(1 if item.get("checked") else 0)
            menu.addItem_(entry)
        self.status.setMenu_(menu)


def _main_menu(names: tuple[str, ...]) -> Any:
    """메뉴가 없으면 창에서 Command+C, Command+V, Command+W가 되지 않는다"""
    hide, quit_, edit, undo, cut, copy, paste, everything, window, close, minimize = names
    bar = NSMenu.alloc().init()
    for title, entries in (("PeerSend", ((hide, "hide:", "h"), (quit_, "terminate:", "q"))),
                           (edit, ((undo, "undo:", "z"), (cut, "cut:", "x"), (copy, "copy:", "c"), (paste, "paste:", "v"), (everything, "selectAll:", "a"))),
                           (window, ((close, "performClose:", "w"), (minimize, "performMiniaturize:", "m")))):
        menu = NSMenu.alloc().initWithTitle_(title)
        for entry in entries:
            menu.addItem_(NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(*entry))
        holder = NSMenuItem.alloc().init()
        holder.setSubmenu_(menu)
        bar.addItem_(holder)
    return bar


def run(serve: Callable[[], None], stop: Callable[[], None], show: Callable[[], None], failed: Callable[[], Any], finished: Callable[[], None]) -> None:
    """macOS는 켜져 있는 프로그램을 다시 누르면 새로 실행하지 않고 신호만 보낸다. 그 신호를 받아 창을 연다."""

    class Delegate(NSObject):
        def applicationShouldHandleReopen_hasVisibleWindows_(self, _app: Any, _visible: bool) -> bool:
            show()
            return False

        def application_openURLs_(self, _app: Any, _urls: Any) -> None:
            show()

        def applicationShouldTerminate_(self, _app: Any) -> int:
            stop()
            return 2  # NSTerminateLater: 엔진이 정리를 마치면 아래에서 끝낸다

    def work() -> None:
        code = 1
        try:
            serve()
            code = 0
        except BaseException:
            failed()
        finished()
        os._exit(code)

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = Delegate.alloc().init()
    app.setDelegate_(delegate)
    threading.Thread(target=work, daemon=True).start()
    AppHelper.runEventLoop()
