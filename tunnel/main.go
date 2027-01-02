// peersend-tunnel은 멀리 있는 PeerSend 기기끼리 이어 주는 서버다.
package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net"
	"net/http"
	"net/netip"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"

	"golang.org/x/crypto/acme"
	"golang.org/x/crypto/acme/autocert"
)

var version = "dev"

// korean은 서버의 언어가 한국어인지 알려 준다. 설치 화면과 같은 기준이다.
func korean() bool {
	for _, name := range []string{"LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"} {
		if value := os.Getenv(name); value != "" {
			return strings.HasPrefix(value, "ko")
		}
	}
	return false
}

// tr은 서버의 언어에 맞는 문구를 고른다. 로그는 늘 영어로 남긴다.
func tr(english, inKorean string) string {
	if korean() {
		return inKorean
	}
	return english
}

const usage = `peersend-tunnel %s

  sudo peersend-tunnel status     show the server and how much it relays
  sudo peersend-tunnel key        show the access key of a private server
  peersend-tunnel version         show the version

  Change the settings: sudo dpkg-reconfigure peersend-tunnel
  See the log:         journalctl -u peersend-tunnel
`

const usageKorean = `peersend-tunnel %s

  sudo peersend-tunnel status     서버 상태와 중계한 양 보기
  sudo peersend-tunnel key        비공개 서버의 접속 키 보기
  peersend-tunnel version         버전 보기

  설정 바꾸기: sudo dpkg-reconfigure peersend-tunnel
  기록 보기:   journalctl -u peersend-tunnel
`

func env(name, fallback string) string {
	if value := strings.TrimSpace(os.Getenv(name)); value != "" {
		return value
	}
	return fallback
}

func main() {
	log.SetFlags(0) // 시각은 journald가 붙인다
	command := ""
	if len(os.Args) == 2 {
		command = os.Args[1]
	}
	var err error
	switch command {
	case "serve":
		err = serve()
	case "status":
		err = status()
	case "key":
		err = showKey()
	case "version":
		fmt.Println(version)
	default:
		fmt.Printf(tr(usage, usageKorean), version)
		if command != "" && command != "help" {
			os.Exit(2)
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "[ERR]", err)
		os.Exit(1)
	}
}

func serve() error {
	domain := strings.ToLower(env("DOMAIN", ""))
	useTLS := env("TLS", "auto") != "off"
	address := env("LISTEN", ":443")
	if useTLS && domain == "" {
		return errors.New("DOMAIN is not set. Run: sudo dpkg-reconfigure peersend-tunnel")
	}
	relay := NewRelay(env("ACCESS_KEY", ""), env("TRUST_PROXY", "off") == "on", defaultLimits)
	started := time.Now().Unix()

	server := &http.Server{
		Addr: address, Handler: relay.Handler(), ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 60 * time.Second, MaxHeaderBytes: 16 << 10,
		// 인터넷을 훑는 접속의 TLS 오류로 로그가 차지 않게 한다
		ErrorLog: log.New(quiet{}, "", 0),
	}
	listener, err := net.Listen("tcp", address)
	if err != nil {
		return err
	}
	listener = &perIPListener{Listener: listener, limit: 2 * defaultLimits.PerIP, open: map[netip.Addr]int{}}
	if useTLS {
		manager := &autocert.Manager{
			Prompt: autocert.AcceptTOS, HostPolicy: autocert.HostWhitelist(domain),
			Cache: autocert.DirCache(env("STATE_DIRECTORY", "/var/lib/peersend-tunnel")), Email: env("EMAIL", ""),
		}
		if directory := env("ACME_DIRECTORY", ""); directory != "" {
			manager.Client = &acme.Client{DirectoryURL: directory}
		}
		config := manager.TLSConfig() // 443만 열려 있어도 인증서를 받는다 (TLS-ALPN-01)
		config.MinVersion = tls.VersionTLS12
		config.NextProtos = []string{"http/1.1", acme.ALPNProto} // WebSocket은 HTTP/1.1로만 받는다
		server.TLSConfig = config
		listener = tls.NewListener(listener, config)
		go warm(manager, domain)
	}

	stop, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer cancel()
	control, err := serveStatus(relay, started, domain, address, useTLS)
	if err != nil {
		log.Printf("status is unavailable: %v", err)
	} else {
		defer control.Close()
	}
	failed := make(chan error, 1)
	go func() { failed <- server.Serve(listener) }()
	log.Printf("PeerSend Tunnel %s is listening on %s", version, address)
	select {
	case err := <-failed:
		return err
	case <-stop.Done():
		return server.Close() // 이어 주던 연결도 끊긴다. 앱이 스스로 다시 연결한다
	}
}

// TLS를 맺기 전의 연결도 IP마다 세어, 한 곳에서 열 수 있는 연결을 모두 차지하지 못하게 한다.
// 앞에 프록시가 있으면 모두 이 컴퓨터에서 오므로 세지 않는다
type perIPListener struct {
	net.Listener
	limit int
	mu    sync.Mutex
	open  map[netip.Addr]int
}

type countedConn struct {
	net.Conn
	once  sync.Once
	leave func()
}

func (c *countedConn) Close() error {
	c.once.Do(c.leave)
	return c.Conn.Close()
}

func (l *perIPListener) Accept() (net.Conn, error) {
	for {
		conn, err := l.Listener.Accept()
		if err != nil {
			return nil, err
		}
		remote, err := netip.ParseAddrPort(conn.RemoteAddr().String())
		ip := group(remote.Addr())
		if err != nil || ip.IsLoopback() {
			return conn, nil
		}
		l.mu.Lock()
		full := l.open[ip] >= l.limit
		if !full {
			l.open[ip]++
		}
		l.mu.Unlock()
		if full {
			conn.Close()
			continue
		}
		return &countedConn{Conn: conn, leave: func() {
			l.mu.Lock()
			defer l.mu.Unlock()
			if l.open[ip]--; l.open[ip] <= 0 {
				delete(l.open, ip)
			}
		}}, nil
	}
}

// 첫 접속자가 기다리지 않도록 인증서를 미리 받고, 안 되면 이유를 로그에 남긴다
func warm(manager *autocert.Manager, domain string) {
	for wait := time.Minute; ; wait = min(wait*2, 6*time.Hour) {
		_, err := manager.GetCertificate(&tls.ClientHelloInfo{ServerName: domain, SupportedProtos: []string{"http/1.1"},
			SupportedCurves: []tls.CurveID{tls.CurveP256}, SignatureSchemes: []tls.SignatureScheme{tls.ECDSAWithP256AndSHA256},
			CipherSuites: []uint16{tls.TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256}})
		if err == nil {
			log.Printf("The HTTPS certificate for %s is ready", domain)
			return
		}
		log.Printf("No HTTPS certificate for %s yet. Check that its DNS points here and that TCP 443 is open. Retrying in %s. (%v)", domain, wait, err)
		time.Sleep(wait)
	}
}

type quiet struct{}

func (quiet) Write(p []byte) (int, error) {
	if !strings.Contains(string(p), "TLS handshake error") {
		log.Print(strings.TrimSpace(string(p)))
	}
	return len(p), nil
}

// ===== 상태 보기: 이 컴퓨터의 관리자만 읽을 수 있는 소켓 =====

func socketPath() string { return env("RUNTIME_DIRECTORY", "/run/peersend-tunnel") + "/status.sock" }

func serveStatus(relay *Relay, started int64, domain, address string, useTLS bool) (net.Listener, error) {
	path := socketPath()
	_ = os.Remove(path)
	listener, err := net.Listen("unix", path)
	if err != nil {
		return nil, err
	}
	if err := os.Chmod(path, 0o600); err != nil {
		listener.Close()
		return nil, err
	}
	shown := "http://" + address
	if useTLS {
		shown = domain
	}
	go func() {
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			now := relay.Status()
			now.Started, now.Address = started, shown
			_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
			_ = json.NewEncoder(conn).Encode(now)
			conn.Close()
		}
	}()
	return listener, nil
}

func status() error {
	conn, err := net.DialTimeout("unix", socketPath(), 2*time.Second)
	if errors.Is(err, os.ErrPermission) {
		return errors.New(tr("run it with sudo", "sudo로 실행하세요"))
	}
	if err != nil {
		return errors.New(tr("the server is not running. See why:", "서버가 꺼져 있습니다. 이유 보기:") + " journalctl -u peersend-tunnel -n 30")
	}
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(3 * time.Second))
	var s Status
	if err := json.NewDecoder(conn).Decode(&s); err != nil {
		return err
	}
	access := tr("public, anyone can use it", "공개, 누구나 쓸 수 있음")
	if s.Private {
		access = tr("private, needs the access key", "비공개, 접속 키가 필요함")
	}
	up := time.Since(time.Unix(s.Started, 0)).Round(time.Minute)
	fmt.Printf(tr(
		"  Address     %s\n  Access      %s\n  Running     %s\n  Devices     %d waiting\n  Transfers   %d now, %d since start\n  Relayed     %s\n  Version     %s\n",
		"  주소        %s\n  접속        %s\n  켜진 시간   %s\n  기기        %d대 대기 중\n  전송        지금 %d건, 켠 뒤 %d건\n  중계한 양   %s\n  버전        %s\n"),
		s.Address, access, up, s.Devices, s.Sessions, s.Served, size(s.Bytes), s.Version)
	return nil
}

const settingsFile = "/etc/default/peersend-tunnel"

func showKey() error {
	body, err := os.ReadFile(settingsFile)
	if errors.Is(err, os.ErrPermission) {
		return errors.New(tr("run it with sudo", "sudo로 실행하세요"))
	}
	if err != nil {
		return errors.New(tr("the server is not set up. Run:", "아직 설정하지 않았습니다. 설정하기:") + " sudo dpkg-reconfigure peersend-tunnel")
	}
	key := ""
	for line := range strings.Lines(string(body)) {
		if value, found := strings.CutPrefix(strings.TrimSpace(line), "ACCESS_KEY="); found {
			key = value
		}
	}
	if key == "" {
		return errors.New(tr("this server is public and has no access key", "공개 서버라서 접속 키가 없습니다"))
	}
	fmt.Println(key)
	return nil
}

func size(n int64) string {
	value, unit := float64(n), 0
	for value >= 1000 && unit < 5 {
		value /= 1000
		unit++
	}
	return fmt.Sprintf("%.4g %s", value, []string{"B", "KB", "MB", "GB", "TB", "PB"}[unit])
}
