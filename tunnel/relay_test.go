package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/coder/websocket"
)

func start(t *testing.T, key string, change func(*Limits)) (*Relay, string) {
	t.Helper()
	limits := defaultLimits
	if change != nil {
		change(&limits)
	}
	relay := NewRelay(key, true, limits)
	server := httptest.NewServer(relay.Handler())
	t.Cleanup(server.Close)
	return relay, "ws" + strings.TrimPrefix(server.URL, "http") + "/v2"
}

func open(t *testing.T, url string, hello message, ip ...string) *websocket.Conn {
	t.Helper()
	options := &websocket.DialOptions{HTTPHeader: http.Header{}}
	if len(ip) > 0 {
		options.HTTPHeader.Set("X-Forwarded-For", ip[0])
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	conn, _, err := websocket.Dial(ctx, url, options)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.CloseNow() })
	conn.SetReadLimit(maxMessage)
	if err := send(conn, hello); err != nil {
		t.Fatal(err)
	}
	return conn
}

func expect(t *testing.T, conn *websocket.Conn, kind string) message {
	t.Helper()
	m, err := readMessage(context.Background(), conn, 5*time.Second)
	if err != nil || (m.T != kind && m.Error != kind) {
		t.Fatalf("want %s, got %+v %v", kind, m, err)
	}
	return m
}

func join(t *testing.T, url string, listener *websocket.Conn, code string) (*websocket.Conn, *websocket.Conn) {
	t.Helper()
	sender := open(t, url, message{T: "connect", Code: code})
	receiver := open(t, url, message{T: "join", ID: expect(t, listener, "incoming").ID})
	expect(t, sender, "joined")
	expect(t, receiver, "joined")
	return sender, receiver
}

func TestRelaysBothWays(t *testing.T) {
	relay, url := start(t, "", nil)
	listener := open(t, url, message{T: "listen"})
	ready := expect(t, listener, "ready")
	if len(ready.Code) != 6 {
		t.Fatal("code", ready.Code)
	}
	var wait sync.WaitGroup
	for range 3 { // 한 기기에 동시에 세 명까지
		sender, receiver := join(t, url, listener, ready.Code)
		for _, pair := range [][2]*websocket.Conn{{sender, receiver}, {receiver, sender}} {
			wait.Go(func() {
				want := make([]byte, 3<<20)
				_, _ = rand.Read(want)
				go func() {
					for part := want; len(part) > 0; {
						n := min(len(part), 300001)
						_ = pair[0].Write(context.Background(), websocket.MessageBinary, part[:n])
						part = part[n:]
					}
				}()
				var got []byte
				ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
				defer cancel()
				for len(got) < len(want) {
					_, body, err := pair[1].Read(ctx)
					if err != nil {
						t.Error(err)
						return
					}
					got = append(got, body...)
				}
				if !bytes.Equal(got, want) {
					t.Error("different bytes")
				}
			})
		}
	}
	wait.Wait()
	if s := relay.Status(); s.Devices != 1 || s.Served != 3 || s.Bytes != 18<<20 {
		t.Fatalf("%+v", s)
	}
}

func TestChecksAreNotCounted(t *testing.T) {
	relay, url := start(t, "", nil)
	listener := open(t, url, message{T: "listen", Check: true})
	code := expect(t, listener, "ready").Code
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	sender, receiver := join(t, url, listener, code)
	for _, pair := range [][2]*websocket.Conn{{sender, receiver}, {receiver, sender}} {
		_ = pair[0].Write(ctx, websocket.MessageBinary, make([]byte, 1024))
		if _, body, err := pair[1].Read(ctx); err != nil || len(body) != 1024 {
			t.Fatal(len(body), err)
		}
	}
	if s := relay.Status(); s.Devices != 0 || s.Sessions != 0 || s.Served != 0 || s.Bytes != 0 {
		t.Fatalf("%+v", s)
	}
	// 세지 않는 길로 파일을 보낼 수는 없다
	_ = sender.Write(ctx, websocket.MessageBinary, make([]byte, maxCheck))
	if _, body, err := receiver.Read(ctx); err == nil {
		t.Fatal("relayed", len(body))
	}
	// 코드를 넣는 쪽이 적은 것은 믿지 않는다
	normal := open(t, url, message{T: "listen"})
	visitor := open(t, url, message{T: "connect", Code: expect(t, normal, "ready").Code, Check: true})
	expect(t, open(t, url, message{T: "join", ID: expect(t, normal, "incoming").ID, Check: true}), "joined")
	expect(t, visitor, "joined")
	if s := relay.Status(); s.Devices != 1 || s.Served != 1 {
		t.Fatalf("%+v", s)
	}
}

func TestClosingOneSideClosesTheOther(t *testing.T) {
	_, url := start(t, "", nil)
	listener := open(t, url, message{T: "listen"})
	sender, receiver := join(t, url, listener, expect(t, listener, "ready").Code)
	sender.CloseNow()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if _, _, err := receiver.Read(ctx); err == nil || ctx.Err() != nil {
		t.Fatal("still open", err)
	}
}

func TestWrongCodesAreLimitedPerAddress(t *testing.T) {
	_, url := start(t, "", nil)
	listener := open(t, url, message{T: "listen"}, "198.51.100.1")
	code := expect(t, listener, "ready").Code
	wrong := "000000"
	if code == wrong {
		wrong = "000001"
	}
	for range wrongPerIP {
		expect(t, open(t, url, message{T: "connect", Code: wrong}, "203.0.113.9"), "not_found")
	}
	expect(t, open(t, url, message{T: "connect", Code: code}, "203.0.113.9"), "too_many")
	// 접속자가 적어 보낸 주소로는 피할 수 없다. 프록시가 적은 마지막 값만 본다
	expect(t, open(t, url, message{T: "connect", Code: code}, "192.0.2.77, 203.0.113.9"), "too_many")
	open(t, url, message{T: "connect", Code: code}, "203.0.113.10")
	expect(t, listener, "incoming")
}

func TestAccessKey(t *testing.T) {
	_, url := start(t, "s3cret-key", nil)
	expect(t, open(t, url, message{T: "listen"}), "denied")
	expect(t, open(t, url, message{T: "listen", Key: "nope"}), "denied")
	listener := open(t, url, message{T: "listen", Key: "s3cret-key"})
	code := expect(t, listener, "ready").Code
	expect(t, open(t, url, message{T: "connect", Code: code}), "denied")
	open(t, url, message{T: "connect", Code: code, Key: "s3cret-key"})
	expect(t, listener, "incoming")
	for range wrongPerIP {
		expect(t, open(t, url, message{T: "listen", Key: "nope"}, "203.0.113.5"), "denied")
	}
	expect(t, open(t, url, message{T: "listen", Key: "s3cret-key"}, "203.0.113.5"), "denied") // 계속 틀린 주소는 맞아도 잠시 막는다
}

func TestCodeSurvivesAShortDisconnect(t *testing.T) {
	relay, url := start(t, "", func(l *Limits) { l.Resume = 300 * time.Millisecond })
	first := open(t, url, message{T: "listen"})
	ready := expect(t, first, "ready")
	// 끊긴 것을 서버가 알기 전에 다시 연결해도 같은 코드를 쓴다
	second := open(t, url, message{T: "listen", Resume: ready.Resume})
	if again := expect(t, second, "ready"); again.Code != ready.Code {
		t.Fatal("code changed")
	}
	time.Sleep(450 * time.Millisecond)
	open(t, url, message{T: "connect", Code: ready.Code})
	expect(t, second, "incoming")
	second.CloseNow()
	time.Sleep(600 * time.Millisecond)
	expect(t, open(t, url, message{T: "connect", Code: ready.Code}), "not_found")
	third := open(t, url, message{T: "listen", Resume: ready.Resume})
	if fresh := expect(t, third, "ready"); fresh.Resume == ready.Resume {
		t.Fatal("expired resume was accepted")
	}
	if n := relay.Status().Devices; n != 1 {
		t.Fatal("devices", n)
	}
}

func TestRequestsNobodyAnswers(t *testing.T) {
	_, url := start(t, "", func(l *Limits) { l.Join = 400 * time.Millisecond })
	listener := open(t, url, message{T: "listen"})
	code := expect(t, listener, "ready").Code
	var senders []*websocket.Conn
	for range maxWaiting {
		senders = append(senders, open(t, url, message{T: "connect", Code: code}))
		expect(t, listener, "incoming")
	}
	expect(t, open(t, url, message{T: "connect", Code: code}), "busy")
	for _, sender := range senders {
		expect(t, sender, "not_found")
	}
	open(t, url, message{T: "connect", Code: code})
	id := expect(t, listener, "incoming").ID
	expect(t, open(t, url, message{T: "join", ID: "00000000000000000000000000000000"}), "not_found")
	expect(t, open(t, url, message{T: "join", ID: id}), "joined")
	expect(t, open(t, url, message{T: "join", ID: id}), "not_found") // 한 번만
}

func TestBadMessages(t *testing.T) {
	_, url := start(t, "", func(l *Limits) { l.Hello = 300 * time.Millisecond })
	expect(t, open(t, url, message{T: "nothing"}), "bad_request")
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	for name, body := range map[string][]byte{"long": bytes.Repeat([]byte("a"), maxHello+1), "json": []byte("[1]"), "silent": nil} {
		conn, _, err := websocket.Dial(ctx, url, nil)
		if err != nil {
			t.Fatal(err)
		}
		if body != nil {
			_ = conn.Write(ctx, websocket.MessageText, body)
		}
		for err == nil {
			_, _, err = conn.Read(ctx)
		}
		if ctx.Err() != nil {
			t.Fatal(name, "was kept open")
		}
	}
	// 기다리는 기기는 더 보낼 것이 없다
	listener := open(t, url, message{T: "listen"})
	expect(t, listener, "ready")
	_ = listener.Write(ctx, websocket.MessageText, []byte("{}"))
	if _, _, err := listener.Read(ctx); err == nil || ctx.Err() != nil {
		t.Fatal("still open")
	}
}

func TestOtherWebsitesCannotConnect(t *testing.T) {
	_, url := start(t, "", nil)
	_, response, err := websocket.Dial(context.Background(), url, &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {"https://evil.example"}}})
	if err == nil || response.StatusCode != http.StatusForbidden {
		t.Fatal(err, response)
	}
}

func TestIdleTransferIsClosed(t *testing.T) {
	_, url := start(t, "", func(l *Limits) { l.Idle = 300 * time.Millisecond })
	listener := open(t, url, message{T: "listen"})
	sender, receiver := join(t, url, listener, expect(t, listener, "ready").Code)
	for range 5 { // 오가는 것이 있으면 끊지 않는다
		time.Sleep(120 * time.Millisecond)
		if err := sender.Write(context.Background(), websocket.MessageBinary, []byte("x")); err != nil {
			t.Fatal(err)
		}
		if _, _, err := receiver.Read(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	if _, _, err := receiver.Read(ctx); err == nil || ctx.Err() != nil {
		t.Fatal("still open")
	}
}

func TestConnectionLimitAndCleanup(t *testing.T) {
	relay, url := start(t, "", func(l *Limits) { l.PerIP = 3 })
	var conns []*websocket.Conn
	for range 3 {
		conn := open(t, url, message{T: "listen"}, "203.0.113.1")
		expect(t, conn, "ready")
		conns = append(conns, conn)
	}
	header := http.Header{"X-Forwarded-For": {"203.0.113.1"}}
	if _, response, err := websocket.Dial(context.Background(), url, &websocket.DialOptions{HTTPHeader: header}); err == nil || response.StatusCode != 429 {
		t.Fatal("limit", err)
	}
	expect(t, open(t, url, message{T: "listen"}, "203.0.113.2"), "ready")
	for _, conn := range conns {
		conn.CloseNow()
	}
	address := netip.MustParseAddr("203.0.113.1")
	for range 100 {
		relay.mu.Lock()
		left := relay.perIP[address]
		relay.mu.Unlock()
		if left == 0 {
			return
		}
		time.Sleep(20 * time.Millisecond)
	}
	t.Fatal("connections were not released")
}

func TestClientAddress(t *testing.T) {
	for _, c := range []struct {
		remote, forwarded string
		proxy             bool
		want              string
	}{
		{"203.0.113.5:1", "", false, "203.0.113.5"},
		{"203.0.113.5:1", "1.1.1.1", true, "203.0.113.5"}, // 프록시가 아닌 곳에서 온 값은 믿지 않는다
		{"127.0.0.1:1", "1.1.1.1", false, "127.0.0.1"},
		{"127.0.0.1:1", "9.9.9.9, 1.1.1.1", true, "1.1.1.1"},
		{"[2001:db8:1:2:3:4:5:6]:1", "", false, "2001:db8:1:2::"},
		{"[::ffff:203.0.113.5]:1", "", false, "203.0.113.5"},
	} {
		request := httptest.NewRequest("GET", "/", nil)
		request.RemoteAddr = c.remote
		if c.forwarded != "" {
			request.Header.Set("X-Forwarded-For", c.forwarded)
		}
		if got := NewRelay("", c.proxy, defaultLimits).clientIP(request).String(); got != c.want {
			t.Error(c, got)
		}
	}
}

func TestHealthSaysNothingAboutDevices(t *testing.T) {
	_, url := start(t, "", nil)
	expect(t, open(t, url, message{T: "listen"}), "ready")
	response, err := http.Get("http" + strings.TrimSuffix(strings.TrimPrefix(url, "ws"), "/v2") + "/healthz")
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	body, _ := io.ReadAll(response.Body)
	var got map[string]any
	if json.Unmarshal(body, &got) != nil || got["ok"] != true || len(got) != 3 {
		t.Fatal(string(body))
	}
	if response.Header.Get("Access-Control-Allow-Origin") != "*" {
		t.Fatal("the homepage cannot read the status")
	}
	if fmt.Sprint(got["private"]) != "false" {
		t.Fatal(string(body))
	}
}

// 연결했다 끊기를 되풀이해도 한 곳에서 번호를 다 가져갈 수 없다
func TestCodesLeftBehindAreLimitedPerAddress(t *testing.T) {
	relay, url := start(t, "", func(l *Limits) { l.PerIP, l.Resume = 3, time.Hour })
	ip := netip.MustParseAddr("203.0.113.1")
	count := func() (int, int) {
		relay.mu.Lock()
		defer relay.mu.Unlock()
		return relay.perIP[ip], relay.codes[ip]
	}
	wait := func(check func() bool) {
		t.Helper()
		for range 200 {
			if check() {
				return
			}
			time.Sleep(10 * time.Millisecond)
		}
		t.Fatal(count())
	}
	for range 3 {
		conn := open(t, url, message{T: "listen"}, ip.String())
		expect(t, conn, "ready")
		conn.CloseNow()
		wait(func() bool { open, _ := count(); return open == 0 })
	}
	expect(t, open(t, url, message{T: "listen"}, ip.String()), "full")
	expect(t, open(t, url, message{T: "listen"}, "203.0.113.2"), "ready")
	relay.mu.Lock()
	for _, d := range relay.byCode {
		if d.expire != nil {
			d.expire.Reset(0)
		}
	}
	relay.mu.Unlock()
	wait(func() bool { _, codes := count(); return codes == 0 })
	expect(t, open(t, url, message{T: "listen"}, ip.String()), "ready")
}

type fakeConn struct {
	net.Conn
	from   string
	closed bool
}

func (c *fakeConn) RemoteAddr() net.Addr {
	return net.TCPAddrFromAddrPort(netip.MustParseAddrPort(c.from))
}
func (c *fakeConn) Close() error { c.closed = true; return nil }

type fakeListener struct {
	net.Listener
	conns []*fakeConn
}

func (l *fakeListener) Accept() (net.Conn, error) {
	if len(l.conns) == 0 {
		return nil, io.EOF
	}
	conn := l.conns[0]
	l.conns = l.conns[1:]
	return conn, nil
}

func TestConnectionsBeforeTLSAreLimitedPerAddress(t *testing.T) {
	fake := &fakeListener{}
	listener := &perIPListener{Listener: fake, limit: 2, open: map[netip.Addr]int{}}
	accept := func(from string) (net.Conn, *fakeConn) {
		conn := &fakeConn{from: from}
		fake.conns = append(fake.conns, conn)
		accepted, _ := listener.Accept()
		return accepted, conn
	}
	first, _ := accept("203.0.113.1:1")
	accept("203.0.113.1:2")
	if conn, raw := accept("203.0.113.1:3"); conn != nil || !raw.closed {
		t.Fatal("the third connection was accepted")
	}
	for range 5 {
		if conn, _ := accept("127.0.0.1:1"); conn == nil {
			t.Fatal("the local proxy was limited")
		}
	}
	accept("[2001:db8::1]:1")
	accept("[2001:db8::2]:1")
	if conn, _ := accept("[2001:db8::3]:1"); conn != nil {
		t.Fatal("one IPv6 network got around the limit")
	}
	first.Close()
	first.Close() // 두 번 닫아도 한 번만 센다
	if conn, _ := accept("203.0.113.1:4"); conn == nil {
		t.Fatal("a closed connection was still counted")
	}
	if conn, _ := accept("203.0.113.1:5"); conn != nil {
		t.Fatal("closing twice freed two places")
	}
}
