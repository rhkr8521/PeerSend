package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/netip"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/coder/websocket"
)

// 통신 방식은 docs/protocol.md의 5번에 있다. 서버는 joined 다음의 내용을 보지 않고 전달만 한다.

const (
	maxHello     = 2048
	maxMessage   = 1<<20 + 64
	maxCheck     = 8 << 10 // 상태 확인이 주고받을 수 있는 양
	maxWaiting   = 3       // 기기 하나에 밀려 있을 수 있는 요청
	wrongPerIP   = 20      // WrongWindow 동안 틀릴 수 있는 횟수
	relayBuffer  = 64 << 10
	writeTimeout = 60 * time.Second // 받는 쪽이 이만큼 한 덩어리도 읽지 않으면 끊는다
)

type Limits struct {
	Hello, Join, Resume, Ping, Idle, WrongWindow time.Duration
	PerIP, Total                                 int
}

var defaultLimits = Limits{
	Hello: 10 * time.Second, Join: 15 * time.Second, Resume: 2 * time.Minute, Ping: 25 * time.Second,
	Idle: 4 * time.Minute, WrongWindow: 10 * time.Minute, PerIP: 256, Total: 20000, // 통신사는 IP 하나를 여러 명이 함께 쓴다
}

type message struct {
	T      string `json:"t"`
	Key    string `json:"key,omitempty"`
	Code   string `json:"code,omitempty"`
	Resume string `json:"resume,omitempty"`
	ID     string `json:"id,omitempty"`
	Error  string `json:"error,omitempty"`
	Check  bool   `json:"check,omitempty"` // 상태 페이지의 확인. 통계에 넣지 않는다
}

type device struct {
	code, resume string
	ip           netip.Addr
	conn         *websocket.Conn // 연결이 끊겨 돌아오기를 기다리는 동안에는 nil
	waiting      int
	check        bool
	expire       *time.Timer
}

// 코드를 넣은 쪽이 상대가 join 하기를 기다린다
type visit struct {
	code   string
	joined chan *websocket.Conn
	done   chan struct{}
}

type Relay struct {
	key    string // 비어 있으면 누구나 쓸 수 있다
	proxy  bool   // 앞에 있는 프록시가 적은 접속자 IP를 믿는다
	limits Limits

	mu       sync.Mutex
	byCode   map[string]*device
	byResume map[string]*device
	visits   map[string]*visit
	perIP    map[netip.Addr]int
	codes    map[netip.Addr]int // 끊긴 뒤 돌아오기를 기다리는 번호도 센다
	total    int
	wrong    map[netip.Addr]*misses

	sessions atomic.Int64
	served   atomic.Int64
	bytes    atomic.Int64
}

type misses struct {
	count int
	until time.Time
}

func NewRelay(key string, proxy bool, limits Limits) *Relay {
	return &Relay{key: key, proxy: proxy, limits: limits, byCode: map[string]*device{}, byResume: map[string]*device{},
		visits: map[string]*visit{}, perIP: map[netip.Addr]int{}, codes: map[netip.Addr]int{}, wrong: map[netip.Addr]*misses{}}
}

func (r *Relay) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /v2", r.serve)
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		// 연결된 기기의 수나 이름은 알려 주지 않는다
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Access-Control-Allow-Origin", "*") // 홈페이지가 공개 터널의 상태를 보여 준다
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "version": version, "private": r.key != ""})
	})
	return http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		mux.ServeHTTP(w, req)
	})
}

func (r *Relay) clientIP(req *http.Request) netip.Addr {
	host, _, err := net.SplitHostPort(req.RemoteAddr)
	if err != nil {
		host = req.RemoteAddr
	}
	addr, _ := netip.ParseAddr(host)
	if r.proxy && addr.Unmap().IsLoopback() {
		parts := strings.Split(strings.Join(req.Header.Values("X-Forwarded-For"), ","), ",")
		// 맨 끝이 바로 앞 프록시가 적은 값이다. 그 앞은 접속자가 꾸며 낼 수 있다
		if forwarded, err := netip.ParseAddr(strings.TrimSpace(parts[len(parts)-1])); err == nil {
			addr = forwarded
		}
	}
	return group(addr)
}

// IPv6는 한 사람이 /64를 통째로 쓰므로 앞 64비트로 센다
func group(addr netip.Addr) netip.Addr {
	addr = addr.Unmap().WithZone("")
	if addr.Is6() && !addr.IsLoopback() {
		if prefix, err := addr.Prefix(64); err == nil {
			return prefix.Addr()
		}
	}
	return addr
}

func (r *Relay) enter(ip netip.Addr) bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.total >= r.limits.Total || r.perIP[ip] >= r.limits.PerIP {
		return false
	}
	r.total++
	r.perIP[ip]++
	return true
}

func (r *Relay) leave(ip netip.Addr) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.total--
	if r.perIP[ip]--; r.perIP[ip] <= 0 {
		delete(r.perIP, ip)
	}
}

func (r *Relay) serve(w http.ResponseWriter, req *http.Request) {
	ip := r.clientIP(req)
	if !r.enter(ip) {
		http.Error(w, "too many connections", http.StatusTooManyRequests)
		return
	}
	defer r.leave(ip)
	// 브라우저의 다른 사이트에서 여는 연결은 라이브러리가 Origin을 보고 거절한다
	conn, err := websocket.Accept(w, req, &websocket.AcceptOptions{CompressionMode: websocket.CompressionDisabled})
	if err != nil {
		return
	}
	defer conn.CloseNow()
	conn.SetReadLimit(maxHello)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	hello, err := readMessage(ctx, conn, r.limits.Hello)
	if err != nil {
		r.fail(conn, "bad_request")
		return
	}
	if hello.T != "join" && !r.allowed(ip, hello.Key) {
		r.fail(conn, "denied")
		return
	}
	switch hello.T {
	case "listen":
		r.listen(ctx, conn, ip, hello)
	case "connect":
		r.connect(ctx, conn, ip, hello.Code)
	case "join":
		r.join(conn, hello.ID)
	default:
		r.fail(conn, "bad_request")
	}
}

func readMessage(ctx context.Context, conn *websocket.Conn, limit time.Duration) (message, error) {
	ctx, cancel := context.WithTimeout(ctx, limit)
	defer cancel()
	var m message
	kind, body, err := conn.Read(ctx)
	if err != nil {
		return m, err
	}
	if kind != websocket.MessageText {
		return m, errors.New("not text")
	}
	return m, json.Unmarshal(body, &m)
}

func send(conn *websocket.Conn, m message) error {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	body, _ := json.Marshal(m)
	return conn.Write(ctx, websocket.MessageText, body)
}

func (r *Relay) fail(conn *websocket.Conn, reason string) {
	if send(conn, message{T: "error", Error: reason}) == nil {
		_ = conn.Close(websocket.StatusPolicyViolation, reason)
	}
}

// ===== 접속 키와 틀린 횟수 =====

func (r *Relay) blocked(ip netip.Addr) bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	m := r.wrong[ip]
	return m != nil && m.count >= wrongPerIP && time.Now().Before(m.until)
}

func (r *Relay) miss(ip netip.Addr) {
	r.mu.Lock()
	defer r.mu.Unlock()
	now := time.Now()
	if len(r.wrong) > 10000 {
		for key, m := range r.wrong {
			if now.After(m.until) {
				delete(r.wrong, key)
			}
		}
	}
	m := r.wrong[ip]
	if m == nil || now.After(m.until) {
		m = &misses{}
		r.wrong[ip] = m
	}
	m.count++
	m.until = now.Add(r.limits.WrongWindow)
}

func (r *Relay) allowed(ip netip.Addr, key string) bool {
	if r.key == "" {
		return true
	}
	if r.blocked(ip) {
		return false
	}
	want, got := sha256.Sum256([]byte(r.key)), sha256.Sum256([]byte(key))
	if subtle.ConstantTimeCompare(want[:], got[:]) == 1 {
		return true
	}
	r.miss(ip)
	return false
}

// ===== 기다리는 기기 =====

func randomID() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b) // Go 1.24부터 실패하지 않는다
	return hex.EncodeToString(b)
}

func (r *Relay) newCode() string { // mu를 잡고 부른다
	for range 100 {
		n, _ := rand.Int(rand.Reader, big.NewInt(1000000))
		code := n.String()
		code = strings.Repeat("0", 6-len(code)) + code
		if r.byCode[code] == nil {
			return code
		}
	}
	return ""
}

func (r *Relay) listen(ctx context.Context, conn *websocket.Conn, ip netip.Addr, hello message) {
	r.mu.Lock()
	d := r.byResume[hello.Resume]
	var old *websocket.Conn
	if d != nil {
		if d.expire != nil {
			d.expire.Stop()
			d.expire = nil
		}
		old, d.conn = d.conn, conn
	} else {
		// 코드가 모자라면 아무 숫자나 넣어도 누군가에게 닿는다
		if len(r.byCode) < 100000 && r.codes[ip] < r.limits.PerIP {
			d = &device{code: r.newCode(), resume: randomID(), ip: ip, conn: conn, check: hello.Check}
		}
		if d == nil || d.code == "" {
			r.mu.Unlock()
			r.fail(conn, "full")
			return
		}
		r.byCode[d.code], r.byResume[d.resume] = d, d
		r.codes[ip]++
	}
	r.mu.Unlock()
	if old != nil {
		old.CloseNow()
	}
	defer r.away(d, conn)

	if send(conn, message{T: "ready", Code: d.code, Resume: d.resume}) != nil {
		return
	}
	ctx = conn.CloseRead(ctx) // 더 보낼 것이 없다. 무엇이든 보내면 끊긴다
	r.keepAlive(ctx, conn, true)
}

func (r *Relay) away(d *device, conn *websocket.Conn) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if d.conn != conn {
		return // 같은 기기가 이미 다시 연결했다
	}
	d.conn = nil
	d.expire = time.AfterFunc(r.limits.Resume, func() {
		r.mu.Lock()
		defer r.mu.Unlock()
		if d.conn == nil && r.byCode[d.code] == d {
			delete(r.byCode, d.code)
			delete(r.byResume, d.resume)
			if r.codes[d.ip]--; r.codes[d.ip] <= 0 {
				delete(r.codes, d.ip)
			}
		}
	})
}

// strict이면 답이 없을 때 끝낸다. 전달 중에는 상대가 느려 답을 늦게 읽을 수 있어 기다린다
func (r *Relay) keepAlive(ctx context.Context, conn *websocket.Conn, strict bool) {
	tick := time.NewTicker(r.limits.Ping)
	defer tick.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-tick.C:
			ping, cancel := context.WithTimeout(ctx, r.limits.Ping)
			err := conn.Ping(ping)
			cancel()
			if err != nil && strict {
				return
			}
		}
	}
}

// ===== 코드를 넣은 기기 =====

func (r *Relay) connect(ctx context.Context, conn *websocket.Conn, ip netip.Addr, code string) {
	if r.blocked(ip) {
		r.fail(conn, "too_many")
		return
	}
	r.mu.Lock()
	d := r.byCode[code]
	if d == nil || d.conn == nil {
		r.mu.Unlock()
		r.miss(ip)
		r.fail(conn, "not_found")
		return
	}
	if d.waiting >= maxWaiting {
		r.mu.Unlock()
		r.fail(conn, "busy")
		return
	}
	d.waiting++
	id, v := randomID(), &visit{code: code, joined: make(chan *websocket.Conn), done: make(chan struct{})}
	r.visits[id] = v
	target := d.conn
	r.mu.Unlock()
	defer close(v.done) // join 쪽의 연결은 전달이 끝날 때까지 열려 있다

	var peer *websocket.Conn
	if send(target, message{T: "incoming", ID: id}) == nil {
		select {
		case peer = <-v.joined:
		case <-time.After(r.limits.Join):
		}
	}
	r.mu.Lock()
	delete(r.visits, id)
	d.waiting--
	r.mu.Unlock()
	if peer == nil {
		// 지우기 직전에 들어왔을 수 있다
		select {
		case peer = <-v.joined:
		default:
			r.fail(conn, "not_found")
			return
		}
	}
	if send(peer, message{T: "joined"}) != nil || send(conn, message{T: "joined"}) != nil {
		return
	}
	r.relay(ctx, conn, peer, d.check)
}

func (r *Relay) join(conn *websocket.Conn, id string) {
	r.mu.Lock()
	v := r.visits[id]
	delete(r.visits, id) // 한 번만 쓸 수 있다
	r.mu.Unlock()
	if v == nil {
		r.fail(conn, "not_found")
		return
	}
	select {
	case v.joined <- conn:
		<-v.done
	case <-v.done:
	}
}

// ===== 전달 =====

func (r *Relay) relay(ctx context.Context, a, b *websocket.Conn, check bool) {
	total, limit := &r.bytes, int64(0)
	if check {
		total, limit = new(atomic.Int64), maxCheck // 세지 않는 대신 파일을 보낼 만큼은 전달하지 않는다
	} else {
		r.sessions.Add(1)
		r.served.Add(1)
		defer r.sessions.Add(-1)
	}
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	var last atomic.Int64
	last.Store(time.Now().UnixNano())
	for _, conn := range []*websocket.Conn{a, b} {
		conn.SetReadLimit(maxMessage)
		go r.keepAlive(ctx, conn, false)
	}
	done := make(chan struct{}, 2)
	go func() { r.pump(ctx, a, b, &last, total, limit); done <- struct{}{} }()
	go func() { r.pump(ctx, b, a, &last, total, limit); done <- struct{}{} }()
	tick := time.NewTicker(max(r.limits.Idle/8, 10*time.Millisecond))
	defer tick.Stop()
	for {
		select {
		case <-done:
			_ = a.Close(websocket.StatusNormalClosure, "")
			_ = b.Close(websocket.StatusNormalClosure, "")
			return
		case <-tick.C:
			if time.Since(time.Unix(0, last.Load())) > r.limits.Idle {
				return
			}
		}
	}
}

func (r *Relay) pump(ctx context.Context, from, to *websocket.Conn, last, total *atomic.Int64, limit int64) {
	buffer := make([]byte, relayBuffer)
	for {
		kind, reader, err := from.Reader(ctx)
		if err != nil || kind != websocket.MessageBinary {
			return
		}
		// 메시지를 다 모으지 않고 들어오는 대로 넘긴다
		for {
			n, err := io.ReadFull(reader, buffer)
			if n > 0 {
				last.Store(time.Now().UnixNano())
				if sum := total.Add(int64(n)); limit > 0 && sum > limit {
					return
				}
				write, cancel := context.WithTimeout(ctx, writeTimeout)
				failed := to.Write(write, websocket.MessageBinary, buffer[:n])
				cancel()
				if failed != nil {
					return
				}
			}
			if err == io.EOF || err == io.ErrUnexpectedEOF {
				break
			}
			if err != nil {
				return
			}
		}
	}
}

type Status struct {
	Version  string `json:"version"`
	Devices  int    `json:"devices"`
	Sessions int64  `json:"sessions"`
	Served   int64  `json:"served"`
	Bytes    int64  `json:"bytes"`
	Started  int64  `json:"started"`
	Private  bool   `json:"private"`
	Address  string `json:"address"`
}

func (r *Relay) Status() Status {
	r.mu.Lock()
	online := 0
	for _, d := range r.byCode {
		if d.conn != nil && !d.check {
			online++
		}
	}
	r.mu.Unlock()
	return Status{Version: version, Devices: online, Sessions: r.sessions.Load(), Served: r.served.Load(), Bytes: r.bytes.Load(), Private: r.key != ""}
}
