package main

// スターピック（Star Pick）のルール。ネットワークや GameLift のことは書かず、ゲームの中身だけを書く。
//
//   - 星のカードが 8 枚、1 列に並んでいる（数字は 1〜9。1 枚だけ「流れ星★」があり、点数が 2 倍）
//   - 2 人が交互に、列の「左はし (L)」か「右はし (R)」から 1 枚取る
//   - 全部なくなったら終わり。取ったカードの合計点が多い方の勝ち（同点は引き分け）

import (
	"fmt"
	"math/rand/v2"
)

// NumCards は 1 試合で並べるカードの枚数（偶数にすると 2 人の手番の数が同じになる）
const NumCards = 8

// Card は 1 枚のカード
type Card struct {
	Value int  `json:"v"`
	Star  bool `json:"star"`
}

// Points はカードの点数（流れ星は 2 倍）
func (c Card) Points() int {
	if c.Star {
		return c.Value * 2
	}
	return c.Value
}

// Pick は 1 手の記録
type Pick struct {
	Player string `json:"player"`
	Side   string `json:"side"`
	Card   Card   `json:"card"`
	Points int    `json:"points"`
	Auto   bool   `json:"auto,omitempty"` // 時間切れでサーバーが代わりに選んだ
}

// Game は 1 試合の状態
type Game struct {
	Players [2]string
	Cards   []Card
	Scores  [2]int
	Turn    int // いま選ぶ人（0 か 1）
	Picks   []Pick
}

// NewGame はカードを配って、先手をランダムに決める
func NewGame(players [2]string) *Game {
	cards := make([]Card, NumCards)
	for i := range cards {
		cards[i] = Card{Value: rand.IntN(9) + 1}
	}
	cards[rand.IntN(NumCards)].Star = true
	return &Game{Players: players, Cards: cards, Turn: rand.IntN(2)}
}

// Over は試合が終わったかどうか
func (g *Game) Over() bool {
	return len(g.Cards) == 0
}

// Take は、いまの手番の人が side（"L" か "R"）のはしのカードを取る
func (g *Game) Take(side string, auto bool) (Pick, error) {
	if g.Over() {
		return Pick{}, fmt.Errorf("試合はもう終わっています")
	}
	var c Card
	switch side {
	case "L":
		c = g.Cards[0]
		g.Cards = g.Cards[1:]
	case "R":
		c = g.Cards[len(g.Cards)-1]
		g.Cards = g.Cards[:len(g.Cards)-1]
	default:
		return Pick{}, fmt.Errorf("L か R を選んでください（受け取った値: %q）", side)
	}
	p := Pick{Player: g.Players[g.Turn], Side: side, Card: c, Points: c.Points(), Auto: auto}
	g.Scores[g.Turn] += p.Points
	g.Picks = append(g.Picks, p)
	g.Turn = 1 - g.Turn
	return p, nil
}

// BestSide は、点数が大きい方のはし（時間切れのときにサーバーが代わりに選ぶ）
func (g *Game) BestSide() string {
	if g.Cards[0].Points() >= g.Cards[len(g.Cards)-1].Points() {
		return "L"
	}
	return "R"
}

// Winner は勝った人の名前。引き分けは ""
func (g *Game) Winner() string {
	switch {
	case g.Scores[0] > g.Scores[1]:
		return g.Players[0]
	case g.Scores[1] > g.Scores[0]:
		return g.Players[1]
	default:
		return ""
	}
}
