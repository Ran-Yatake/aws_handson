package main

// プレイヤーの接続を受け付け、2 人そろったら試合を進める。
//
// 通信は TCP の上に「1 行 = 1 つの JSON」を流すだけの単純なしくみ。
//   クライアント → サーバー: {"type":"join","playerId":"alice","playerSessionId":"psess-..."}
//                            {"type":"pick","side":"L"}
//   サーバー → クライアント: wait / start / state / picked / end / error

import (
	"bufio"
	"encoding/json"
	"fmt"
	"log"
	"net"
	"sync"
	"time"
)

const (
	joinTimeout = 60 * time.Second // ゲームセッションが始まってから、2 人がそろうまでの待ち時間
	turnTimeout = 20 * time.Second // 1 手の持ち時間（過ぎたらサーバーが代わりに選ぶ）
)

// inMsg はクライアントから届くメッセージ
type inMsg struct {
	Type            string `json:"type"`
	PlayerID        string `json:"playerId"`
	PlayerSessionID string `json:"playerSessionId"`
	Side            string `json:"side"`
}

// player は接続中のプレイヤー 1 人
type player struct {
	ID    string
	PSID  string
	conn  net.Conn
	mu    sync.Mutex
	picks chan string   // 届いた「L / R」
	gone  chan struct{} // 接続が切れたら close される
}

func (p *player) send(v any) {
	b, _ := json.Marshal(v)
	p.mu.Lock()
	defer p.mu.Unlock()
	_ = p.conn.SetWriteDeadline(time.Now().Add(5 * time.Second))
	_, _ = p.conn.Write(append(b, '\n'))
}

// Result はゲームサーバーが報告する試合結果（RESULT 行として標準出力に出す）
type Result struct {
	MatchID       string         `json:"matchId"`
	GameSessionID string         `json:"gameSessionId"`
	Players       []PlayerResult `json:"players"`
	Winner        *string        `json:"winner"` // 引き分けは null
	Reason        string         `json:"reason"`
	Picks         []Pick         `json:"picks"`
	EndedAt       string         `json:"endedAt"`
}

// PlayerResult は 1 人分の得点
type PlayerResult struct {
	PlayerID string `json:"playerId"`
	Score    int    `json:"score"`
}

// Hooks は GameLift とつなぐ部分（ローカルモードでは何もしない関数を入れる）
type Hooks struct {
	AcceptPlayerSession func(psid string) error
	SessionFinished     func(res *Result, players []*player)
}

// Match は 1 つのゲームセッション（= 1 試合）の受付と進行を受け持つ
type Match struct {
	mu        sync.Mutex
	hooks     Hooks
	active    bool            // ゲームセッションが始まっている（接続を受け付けてよい）
	expected  map[string]bool // 参加してよいプレイヤー（nil ならだれでも = ローカルモード）
	sessionID string
	matchID   string
	joined    []*player
	started   bool
}

// Begin はゲームセッションの開始（GameLift の OnStartGameSession か、ローカルモードの起動時に呼ぶ）
func (m *Match) Begin(sessionID, matchID string, expected map[string]bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.active, m.started = true, false
	m.sessionID, m.matchID, m.expected = sessionID, matchID, expected
	m.joined = nil
	log.Printf("ゲームセッション開始: %s（参加予定: %v）", sessionID, keys(expected))
}

// Serve は TCP の接続を受け付け続ける
func (m *Match) Serve(ln net.Listener) {
	for {
		conn, err := ln.Accept()
		if err != nil {
			log.Printf("accept error: %v", err)
			return
		}
		go m.handleConn(conn)
	}
}

func (m *Match) handleConn(conn net.Conn) {
	defer conn.Close()
	scanner := bufio.NewScanner(conn)
	p := &player{conn: conn, picks: make(chan string, 1), gone: make(chan struct{})}
	defer close(p.gone)

	// ① 最初の 1 行は join（10 秒以内に送られてこなければ切る）
	_ = conn.SetReadDeadline(time.Now().Add(10 * time.Second))
	if !scanner.Scan() {
		return
	}
	var join inMsg
	if err := json.Unmarshal(scanner.Bytes(), &join); err != nil || join.Type != "join" || join.PlayerID == "" {
		p.send(map[string]any{"type": "error", "message": "最初に join を送ってください"})
		return
	}
	p.ID, p.PSID = join.PlayerID, join.PlayerSessionID

	if err := m.admit(p); err != nil {
		log.Printf("参加を断りました (%s): %v", p.ID, err)
		p.send(map[string]any{"type": "error", "message": err.Error()})
		return
	}

	// ② あとは L / R が届くたびに、picks に入れる（手番の処理は play() が行う）
	_ = conn.SetReadDeadline(time.Time{})
	for scanner.Scan() {
		var msg inMsg
		if json.Unmarshal(scanner.Bytes(), &msg) != nil || msg.Type != "pick" {
			continue
		}
		select {
		case p.picks <- msg.Side:
		default: // まだ前の入力が残っている（連打など）ときは捨てる
		}
	}
	log.Printf("切断: %s", p.ID)
}

// admit は参加してよいかを確かめ、2 人そろったら試合を始める
func (m *Match) admit(p *player) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	if !m.active {
		return fmt.Errorf("ゲームセッションがまだ始まっていません")
	}
	if m.started || len(m.joined) >= 2 {
		return fmt.Errorf("この試合はもう満員です")
	}
	if m.expected != nil && !m.expected[p.ID] {
		return fmt.Errorf("このゲームセッションの参加者ではありません: %s", p.ID)
	}
	for _, q := range m.joined {
		if q.ID == p.ID {
			return fmt.Errorf("同じプレイヤーがすでに参加しています: %s", p.ID)
		}
	}
	// GameLift に「このプレイヤーセッション ID は本物か」を確かめてもらう（ローカルモードでは何もしない）
	if err := m.hooks.AcceptPlayerSession(p.PSID); err != nil {
		return fmt.Errorf("プレイヤーセッションを確認できません: %v", err)
	}
	m.joined = append(m.joined, p)
	log.Printf("参加: %s（%d/2）", p.ID, len(m.joined))
	p.send(map[string]any{"type": "wait", "message": "相手を待っています"})
	if len(m.joined) == 2 {
		m.started = true
		go m.play(m.joined[0], m.joined[1], m.sessionID, m.matchID)
	}
	return nil
}

// WatchJoinTimeout は、時間内に 2 人そろわなかったら試合を取りやめる（GameLift モードで使う）
func (m *Match) WatchJoinTimeout(sessionID string) {
	time.Sleep(joinTimeout)
	m.mu.Lock()
	if !m.active || m.started || m.sessionID != sessionID {
		m.mu.Unlock()
		return
	}
	joined := m.joined
	m.active = false
	m.mu.Unlock()
	log.Printf("時間内に 2 人そろわなかったので、試合を取りやめます: %s", sessionID)
	for _, p := range joined {
		p.send(map[string]any{"type": "error", "message": "相手が接続してきませんでした。もう一度マッチングしてください"})
	}
	m.hooks.SessionFinished(nil, joined)
}

// play は 1 試合を最初から最後まで進める
func (m *Match) play(p0, p1 *player, sessionID, matchID string) {
	ps := [2]*player{p0, p1}
	g := NewGame([2]string{p0.ID, p1.ID})
	broadcast := func(v any) {
		for _, p := range ps {
			p.send(v)
		}
	}
	scores := func() map[string]int {
		return map[string]int{p0.ID: g.Scores[0], p1.ID: g.Scores[1]}
	}

	log.Printf("試合開始: %s vs %s（先手: %s）", p0.ID, p1.ID, g.Players[g.Turn])
	broadcast(map[string]any{"type": "start", "players": g.Players, "first": g.Players[g.Turn], "cards": g.Cards})

	reason, forfeitLoser := "normal", -1
	for !g.Over() && forfeitLoser < 0 {
		cur := ps[g.Turn]
		// 手番が来る前に送られていた入力は捨てる
		select {
		case <-cur.picks:
		default:
		}
		broadcast(map[string]any{
			"type": "state", "cards": g.Cards, "scores": scores(), "turn": cur.ID, "timeLimitSec": int(turnTimeout.Seconds()),
		})

		side, auto := "", false
		select {
		case side = <-cur.picks:
		case <-time.After(turnTimeout):
			side, auto, reason = g.BestSide(), true, "timeout"
		case <-p0.gone:
			forfeitLoser = 0
		case <-p1.gone:
			forfeitLoser = 1
		}
		if forfeitLoser >= 0 {
			break
		}
		pick, err := g.Take(side, auto)
		if err != nil {
			cur.send(map[string]any{"type": "error", "message": err.Error()})
			continue
		}
		broadcast(map[string]any{"type": "picked", "pick": pick, "scores": scores()})
	}

	// 勝敗を決める（途中で切断した人は負け）
	var winner *string
	if forfeitLoser >= 0 {
		reason = "disconnect"
		w := g.Players[1-forfeitLoser]
		winner = &w
	} else if w := g.Winner(); w != "" {
		winner = &w
	}
	res := &Result{
		MatchID:       matchID,
		GameSessionID: sessionID,
		Players:       []PlayerResult{{p0.ID, g.Scores[0]}, {p1.ID, g.Scores[1]}},
		Winner:        winner,
		Reason:        reason,
		Picks:         g.Picks,
		EndedAt:       time.Now().UTC().Format("2006-01-02T15:04:05Z"),
	}
	broadcast(map[string]any{"type": "end", "scores": scores(), "winner": winner, "reason": reason})
	log.Printf("試合終了: %v 勝者=%v 理由=%s", scores(), deref(winner), reason)

	// 結果は「ゲームサーバー」が出す。クライアントには結果を報告させない（改ざん防止）
	b, _ := json.Marshal(res)
	fmt.Printf("RESULT %s\n", b)

	m.mu.Lock()
	m.active = false
	m.mu.Unlock()
	m.hooks.SessionFinished(res, ps[:])
}

func keys(m map[string]bool) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	return out
}

func deref(s *string) string {
	if s == nil {
		return "(引き分け)"
	}
	return *s
}
