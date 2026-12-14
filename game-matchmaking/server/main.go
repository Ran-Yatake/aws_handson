// スターピックのゲームサーバー。
//
// 2 つのモードで動く:
//
//	go run . -local -port 7001   … GameLift を使わずに、手元だけで遊ぶ（04 章の最初）
//	go run . -port 7001          … GameLift Servers の Anywhere フリートにつなぐ（tools/run_servers.py から起動）
//
// GameLift モードでは、次の環境変数が必要（run_servers.py が設定する）:
//
//	GAMELIFT_SDK_ENDPOINT  コンピュートを登録したときに返る WebSocket の URL
//	GAMELIFT_FLEET_ID      Anywhere フリートの ID
//	GAMELIFT_COMPUTE_NAME  登録したコンピュートの名前
//	GAMELIFT_AUTH_TOKEN    get-compute-auth-token で取った認証トークン（短時間で失効する）
//	GAMELIFT_PROCESS_ID    このプロセスの ID（同じ PC で動かすプロセスごとに別の値）
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net"
	"os"
	"time"

	"github.com/amazon-gamelift/amazon-gamelift-servers-go-server-sdk/v5/model"
	"github.com/amazon-gamelift/amazon-gamelift-servers-go-server-sdk/v5/server"
)

// matchmakerData は、FlexMatch がゲームセッションに付けてくる「だれとだれのマッチか」の情報
type matchmakerData struct {
	MatchID string `json:"matchId"`
	Teams   []struct {
		Name    string `json:"name"`
		Players []struct {
			PlayerID string `json:"playerId"`
		} `json:"players"`
	} `json:"teams"`
}

func main() {
	port := flag.Int("port", 7001, "プレイヤーが接続してくる TCP ポート")
	local := flag.Bool("local", false, "GameLift を使わずにローカルだけで動かす")
	flag.Parse()
	log.SetFlags(log.Ltime)
	log.SetPrefix(fmt.Sprintf("[port %d] ", *port))

	// 先にポートを開いておく（ProcessReady で「このポートで待っています」と伝えるため）
	ln, err := net.Listen("tcp", fmt.Sprintf(":%d", *port))
	if err != nil {
		log.Fatalf("ポート %d を開けません: %v", *port, err)
	}

	m := &Match{}
	if *local {
		runLocal(m, ln)
		return
	}
	runGameLift(m, ln, *port)
}

// runLocal は GameLift なしで動かす。試合が終わったら、すぐ次の試合を受け付ける
func runLocal(m *Match, ln net.Listener) {
	newID := func() string { return fmt.Sprintf("local-%d", time.Now().UnixMilli()) }
	m.hooks = Hooks{
		AcceptPlayerSession: func(string) error { return nil }, // 確認しない
		SessionFinished: func(res *Result, players []*player) {
			id := newID()
			m.Begin(id, id, nil)
		},
	}
	id := newID()
	m.Begin(id, id, nil)
	log.Printf("ローカルモードで待ち受け中（GameLift は使いません）")
	m.Serve(ln)
}

// runGameLift は GameLift Servers の Anywhere フリートにつないで動かす
func runGameLift(m *Match, ln net.Listener, port int) {
	m.hooks = Hooks{
		// プレイヤーが持ってきたプレイヤーセッション ID を、GameLift に確かめてもらう
		AcceptPlayerSession: server.AcceptPlayerSession,
		// 試合が終わったら、プロセスを終える（1 プロセス = 1 試合。次は run_servers.py が起動し直す）
		SessionFinished: func(res *Result, players []*player) {
			for _, p := range players {
				if p.PSID != "" {
					_ = server.RemovePlayerSession(p.PSID)
				}
			}
			time.Sleep(500 * time.Millisecond) // 最後のメッセージがクライアントに届くのを少し待つ
			shutdown(0)
		},
	}

	// ① GameLift Servers につなぐ（Anywhere では、接続先・フリート・コンピュート・トークンを自分で渡す）
	params := server.ServerParameters{
		WebSocketURL: os.Getenv("GAMELIFT_SDK_ENDPOINT"),
		FleetID:      os.Getenv("GAMELIFT_FLEET_ID"),
		HostID:       os.Getenv("GAMELIFT_COMPUTE_NAME"),
		AuthToken:    os.Getenv("GAMELIFT_AUTH_TOKEN"),
		ProcessID:    os.Getenv("GAMELIFT_PROCESS_ID"),
	}
	if params.ProcessID == "" {
		params.ProcessID = fmt.Sprintf("starpick-%d-%d", port, time.Now().Unix())
	}
	if err := server.InitSDK(params); err != nil {
		log.Fatalf("InitSDK に失敗しました（環境変数とトークンの期限を確認）: %v", err)
	}
	log.Printf("GameLift Servers に接続しました（process=%s）", params.ProcessID)

	// ② 「このポートでゲームセッションを受け付けられます」と伝える
	err := server.ProcessReady(server.ProcessParameters{
		OnStartGameSession: func(gs model.GameSession) {
			// FlexMatch のマッチ情報から、参加してよい 2 人を取り出す
			// （CLI の create-game-session で作ったときはマッチ情報がないので、
			//   プレイヤーセッション ID の確認だけで受け付ける）
			var md matchmakerData
			_ = json.Unmarshal([]byte(gs.MatchmakerData), &md)
			var expected map[string]bool
			for _, t := range md.Teams {
				for _, p := range t.Players {
					if expected == nil {
						expected = map[string]bool{}
					}
					expected[p.PlayerID] = true
				}
			}
			matchID := md.MatchID
			if matchID == "" {
				matchID = gs.GameSessionID
			}
			m.Begin(gs.GameSessionID, matchID, expected)
			// ③ 準備ができたので、ゲームセッションを ACTIVE にする（ここでプレイヤーに接続先が通知される）
			if err := server.ActivateGameSession(); err != nil {
				log.Printf("ActivateGameSession に失敗: %v", err)
			}
			go m.WatchJoinTimeout(gs.GameSessionID)
		},
		OnUpdateGameSession: func(model.UpdateGameSession) {}, // 1 対 1 なので途中参加はない
		OnProcessTerminate: func() {
			log.Printf("GameLift から終了の指示が来ました")
			shutdown(0)
		},
		OnHealthCheck: func() bool { return true }, // 60 秒ごとに呼ばれる。元気なら true
		Port:          port,
		LogParameters: server.LogParameters{LogPaths: []string{}},
	})
	if err != nil {
		log.Fatalf("ProcessReady に失敗しました: %v", err)
	}
	log.Printf("ProcessReady: ゲームセッションの割り当てを待っています")
	m.Serve(ln)
}

// shutdown は GameLift に「このプロセスは終わります」と伝えてから終了する
func shutdown(code int) {
	if err := server.ProcessEnding(); err != nil {
		log.Printf("ProcessEnding に失敗: %v", err)
	}
	_ = server.Destroy()
	os.Exit(code)
}
