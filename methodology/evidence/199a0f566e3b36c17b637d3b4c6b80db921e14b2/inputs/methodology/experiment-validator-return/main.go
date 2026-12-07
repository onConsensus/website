// Delayed validator return (#130): one seven-node handover on etcd Raft v3.6.0
// from voters ABCDE to ABCFG, with every message delayed by the same number of
// logical ticks and the outgoing validator E either kept online (keep) or taken
// offline at tick 0 and returned at tick r (ret). The model is fixed by
// protocol/v1.json; this program implements it and nothing else.
//
// One case:   go run -mod=readonly . --case C --policy ret --return-tick 7 --delay 1 --order canonical --ticks 24
// Many cases: go run -mod=readonly . --batch < plan.jsonl   (one trace per line, in input order)
//
// A trace is one line of compact JSON. Its SHA-256 identifies the run.
package main

import (
	"bufio"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"log"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"

	raft "go.etcd.io/raft/v3"
	pb "go.etcd.io/raft/v3/raftpb"
)

const (
	engine   = "go.etcd.io/raft/v3 v3.6.0"
	motion   = "handoff-v1\nnetwork=archive-coop\ncharter=three-institutions-v1\nfrom=40\nto=41\nold=ABCDE\nnew=ABCFG\npurpose=authorize\n"
	incoming = "ABCFG"
	maxTicks = 24
	maxDelay = 3
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}

func name(id uint64) string { return string(rune('A' + id - 1)) }

func labels(ids []uint64) string {
	out := make([]string, 0, len(ids))
	for _, id := range ids {
		out = append(out, name(id))
	}
	sort.Strings(out)
	return strings.Join(out, "")
}

// ---------------------------------------------------------------------------
// Authorization: the council gate of experiment-raft-handover-trace.

type credential struct {
	ID        string `json:"id"`
	Seat      string `json:"institution"`
	Key       []byte `json:"public_key_base64"`
	Signature []byte `json:"signature_base64"`
}

type approvals struct {
	Keys     []string `json:"presented"`
	Valid    int      `json:"valid_signatures"`
	Seats    int      `json:"distinct_institutions"`
	Accepted bool     `json:"accepted"`
}

func authorize(fixture []byte, keys []string) approvals {
	var f struct {
		Motion      string       `json:"signed_motion"`
		Credentials []credential `json:"credentials"`
	}
	must(json.Unmarshal(fixture, &f))
	if f.Motion != motion {
		panic("unexpected motion in the council fixture")
	}
	byID := map[string]credential{}
	for _, c := range f.Credentials {
		byID[c.ID] = c
	}
	out := approvals{Keys: keys}
	seats := map[string]bool{}
	for _, id := range keys {
		if c, ok := byID[id]; ok && ed25519.Verify(c.Key, []byte(motion), c.Signature) {
			out.Valid++
			seats[c.Seat] = true
		}
	}
	out.Seats = len(seats)
	out.Accepted = out.Valid == len(keys) && out.Seats >= 3
	return out
}

// ---------------------------------------------------------------------------
// Network with a uniform delivery delay.

type member struct {
	node        *raft.RawNode
	disk        *raft.MemoryStorage
	applied     uint64
	configIndex uint64
	conf        pb.ConfState
}

type pending struct {
	msg  pb.Message
	sent int
	due  int
	seq  int
}

type network struct {
	members []*member
	active  [7]bool
	leader  uint64
	tick    int
	delay   int
	seed    int64
	seeded  bool
	queue   []pending
	seq     int
	events  []map[string]any
	record  bool
}

func newNetwork(leader uint64) *network {
	n := &network{leader: leader}
	conf := pb.ConfState{Voters: []uint64{1, 2, 3, 4, 5}, Learners: []uint64{6, 7}}
	for id := uint64(1); id <= 7; id++ {
		disk := raft.NewMemoryStorage()
		must(disk.ApplySnapshot(pb.Snapshot{Metadata: pb.SnapshotMetadata{Index: 1, Term: 1, ConfState: conf}}))
		must(disk.SetHardState(pb.HardState{Term: 1, Commit: 1}))
		node, err := raft.NewRawNode(&raft.Config{ID: id, Storage: disk, Applied: 1,
			ElectionTick: 1000, HeartbeatTick: 1, CheckQuorum: false, PreVote: true,
			MaxSizePerMsg: 4096, MaxInflightMsgs: 16,
			Logger: &raft.DefaultLogger{Logger: log.New(io.Discard, "", 0)}})
		must(err)
		n.members = append(n.members, &member{node: node, disk: disk, applied: 1, configIndex: 1, conf: conf})
		n.active[id-1] = true
	}
	return n
}

func (n *network) event(kind string, data map[string]any) {
	if !n.record {
		return
	}
	data["kind"] = kind
	data["tick"] = n.tick
	n.events = append(n.events, data)
	if len(n.events) > 50000 {
		panic("event bound exceeded")
	}
}

// rank orders simultaneous deliveries: sorted by sender, then receiver (canonical),
// or a seeded permutation of the 49 directed pairs drawn afresh each tick.
func (n *network) rank() func(pb.Message) int {
	if !n.seeded {
		return func(m pb.Message) int { return int((m.From-1)*7 + m.To - 1) }
	}
	perm := rand.New(rand.NewSource(n.seed + int64(n.tick)*101)).Perm(49)
	return func(m pb.Message) int { return perm[(m.From-1)*7+m.To-1] }
}

func (n *network) deliver(p pending) {
	msg := p.msg
	delivered := n.active[msg.To-1]
	entries := []uint64{}
	for _, e := range msg.Entries {
		entries = append(entries, e.Index)
	}
	n.event("message", map[string]any{"from": name(msg.From), "to": name(msg.To), "type": msg.Type.String(),
		"term": msg.Term, "index": msg.Index, "commit": msg.Commit, "entries": entries,
		"sent": p.sent, "delivered": delivered})
	if !delivered {
		return
	}
	recipient := n.members[msg.To-1]
	if err := recipient.node.Step(msg); err == raft.ErrStepPeerNotFound {
		// A response from a member that the recipient has already removed.
		n.event("ignore_removed_peer_response", map[string]any{"from": name(msg.From), "to": name(msg.To), "type": msg.Type.String()})
	} else {
		must(err)
	}
}

func (n *network) sortPending(batch []pending) {
	rank := n.rank()
	sort.SliceStable(batch, func(i, j int) bool {
		ri, rj := rank(batch[i].msg), rank(batch[j].msg)
		if ri != rj {
			return ri < rj
		}
		return batch[i].seq < batch[j].seq
	})
}

// deliverDue hands over every queued message whose delivery tick has come.
func (n *network) deliverDue() {
	var due, later []pending
	for _, p := range n.queue {
		if p.due <= n.tick {
			due = append(due, p)
		} else {
			later = append(later, p)
		}
	}
	n.queue = later
	n.sortPending(due)
	for _, p := range due {
		n.deliver(p)
	}
}

// drain processes Ready batches of active members until quiescent. A message
// produced now is delivered now when the delay is 0 and queued otherwise. A
// message from an inactive member is never produced: inactive members are skipped.
func (n *network) drain() {
	for round := 0; round < 2000; round++ {
		var batch []pending
		ready := false
		for i, m := range n.members {
			if !n.active[i] || !m.node.HasReady() {
				continue
			}
			ready = true
			r := m.node.Ready()
			if !raft.IsEmptySnap(r.Snapshot) {
				panic("unexpected catch-up snapshot")
			}
			must(m.disk.Append(r.Entries))
			if !raft.IsEmptyHardState(r.HardState) {
				must(m.disk.SetHardState(r.HardState))
			}
			for _, e := range r.CommittedEntries {
				m.applied = e.Index
				if e.Type == pb.EntryConfChangeV2 {
					var cc pb.ConfChangeV2
					must(cc.Unmarshal(e.Data))
					m.conf = *m.node.ApplyConfChange(cc)
					m.configIndex = e.Index
					n.event("apply_configuration", map[string]any{"node": name(uint64(i + 1)), "index": e.Index,
						"incoming": labels(m.conf.Voters), "outgoing": labels(m.conf.VotersOutgoing)})
				}
			}
			for _, msg := range r.Messages {
				n.seq++
				batch = append(batch, pending{msg: msg, sent: n.tick, due: n.tick + n.delay, seq: n.seq})
			}
			m.node.Advance(r)
		}
		if !ready {
			return
		}
		if n.delay == 0 {
			n.sortPending(batch)
			for _, p := range batch {
				n.deliver(p)
			}
		} else {
			n.queue = append(n.queue, batch...)
		}
	}
	panic("network did not reach quiescence")
}

type state struct {
	Node        string `json:"node"`
	Active      bool   `json:"active"`
	Stored      uint64 `json:"stored_index"`
	Commit      uint64 `json:"committed_index"`
	Applied     uint64 `json:"applied_index"`
	ConfigIndex uint64 `json:"configuration_applied_index"`
	Incoming    string `json:"incoming_voters"`
	Outgoing    string `json:"outgoing_voters"`
	Learners    string `json:"learners"`
}

func (n *network) states() []state {
	out := []state{}
	for i, m := range n.members {
		last, err := m.disk.LastIndex()
		must(err)
		out = append(out, state{name(uint64(i + 1)), n.active[i], last, m.node.BasicStatus().Commit, m.applied,
			m.configIndex, labels(m.conf.Voters), labels(m.conf.VotersOutgoing), labels(m.conf.Learners)})
	}
	return out
}

// complete is the pilot's completion rule: the leader has committed index 4 and at
// least three incoming voters, the leader among them, have applied index 4 with
// voters ABCFG and no outgoing voters.
func complete(states []state, leader uint64) bool {
	applied := 0
	for _, s := range states {
		if strings.Contains(incoming, s.Node) && s.ConfigIndex == 4 && s.Incoming == incoming && s.Outgoing == "" {
			applied++
		}
	}
	l := states[leader-1]
	return applied >= 3 && l.Commit >= 4 && l.ConfigIndex == 4 && l.Incoming == incoming && l.Outgoing == ""
}

// ---------------------------------------------------------------------------
// One run.

type params struct {
	Maintenance string `json:"maintenance"`
	Policy      string `json:"policy"`
	ReturnTick  *int   `json:"return_tick"` // null: E does not return within the horizon; only for ret
	Delay       int    `json:"delay"`
	Order       string `json:"order"`                // canonical | seeded
	OrderSeed   *int64 `json:"order_seed,omitempty"` // only for seeded
	Ticks       int    `json:"ticks"`
	Invalid     bool   `json:"invalid_authorization"`
}

type frame struct {
	Tick  int     `json:"tick"`
	Nodes []state `json:"nodes"`
}

type trace struct {
	Engine        string           `json:"engine"`
	FixtureSHA256 string           `json:"council_fixture_sha256"`
	Params        params           `json:"params"`
	Authorization approvals        `json:"authorization"`
	Leader        string           `json:"leader"`
	InitialDigest string           `json:"initial_state_sha256"`
	Submitted     bool             `json:"exit_proposed"`
	Applied       bool             `json:"applied_by_limit"`
	FirstApplied  *int             `json:"first_applied_tick"`
	Frames        []frame          `json:"frames"`
	Events        []map[string]any `json:"events"`
}

func check(p params) {
	ok := len(p.Maintenance) == 1 && strings.Contains(incoming, p.Maintenance) &&
		(p.Policy == "ret" || p.Policy == "keep") && p.Delay >= 0 && p.Delay <= maxDelay &&
		p.Ticks >= 1 && p.Ticks <= maxTicks && (p.Order == "canonical" || p.Order == "seeded") &&
		(p.Order == "seeded") == (p.OrderSeed != nil)
	if p.Policy == "keep" && p.ReturnTick != nil {
		ok = false
	}
	if p.ReturnTick != nil && (*p.ReturnTick < 0 || *p.ReturnTick > p.Ticks) {
		ok = false
	}
	if p.OrderSeed != nil && *p.OrderSeed < 0 {
		ok = false
	}
	if !ok {
		panic(fmt.Sprintf("parameters outside the registered bounds: %+v", p))
	}
}

func run(fixture []byte, p params) trace {
	check(p)
	keys := []string{"A1", "B1", "C1"}
	if p.Invalid {
		keys = []string{"A1", "A2", "B1"}
	}
	leader := uint64(1)
	if p.Maintenance == "A" {
		leader = 2
	}
	digest := sha256.Sum256(fixture)
	t := trace{Engine: engine, FixtureSHA256: hex.EncodeToString(digest[:]), Params: p,
		Authorization: authorize(fixture, keys), Leader: name(leader), Frames: []frame{}}

	// Set-up, identical for both arms: elect the leader, then (with a valid
	// authorization) enter the joint configuration on all seven members, with
	// immediate delivery in canonical order and everyone online.
	n := newNetwork(leader)
	must(n.members[leader-1].node.Campaign())
	n.drain()
	if t.Authorization.Accepted {
		must(n.members[leader-1].node.ProposeConfChange(pb.ConfChangeV2{Transition: pb.ConfChangeTransitionJointExplicit,
			Changes: []pb.ConfChangeSingle{{Type: pb.ConfChangeAddNode, NodeID: 6}, {Type: pb.ConfChangeAddNode, NodeID: 7},
				{Type: pb.ConfChangeRemoveNode, NodeID: 4}, {Type: pb.ConfChangeRemoveNode, NodeID: 5}}}))
		n.drain()
		for _, s := range n.states() {
			if s.ConfigIndex != 3 || s.Outgoing != "ABCDE" || s.Incoming != incoming {
				panic("joint configuration not applied on every member before the cut")
			}
		}
	}
	initial, err := json.Marshal(n.states())
	must(err)
	sum := sha256.Sum256(initial)
	t.InitialDigest = hex.EncodeToString(sum[:])

	// Tick 0: D and the maintenance member go offline for the run; in arm ret, E
	// goes offline until the start of tick r. The leader proposes the exit once.
	n.record, n.delay = true, p.Delay
	if p.Order == "seeded" {
		n.seeded, n.seed = true, *p.OrderSeed
	}
	n.active['D'-'A'] = false
	n.active[p.Maintenance[0]-'A'] = false
	eReturns := p.Policy == "keep" || (p.ReturnTick != nil && *p.ReturnTick == 0)
	if !eReturns {
		n.active['E'-'A'] = false
		n.event("e_offline", map[string]any{})
	}
	if t.Authorization.Accepted {
		// An empty V2 change requests exit from joint consensus.
		must(n.members[leader-1].node.ProposeConfChange(pb.ConfChangeV2{}))
		t.Submitted = true
		n.event("propose_exit", map[string]any{"leader": name(leader)})
	} else {
		n.event("authorization_rejected", map[string]any{"distinct_institutions": t.Authorization.Seats})
	}
	n.drain()
	observe := func() {
		s := n.states()
		t.Frames = append(t.Frames, frame{n.tick, s})
		if t.Submitted && t.FirstApplied == nil && complete(s, leader) {
			at := n.tick
			t.FirstApplied = &at
		}
	}
	observe()
	for tick := 1; tick <= p.Ticks; tick++ {
		n.tick = tick
		if p.Policy == "ret" && p.ReturnTick != nil && *p.ReturnTick == tick {
			n.active['E'-'A'] = true
			n.event("e_return", map[string]any{})
		}
		for i, m := range n.members {
			if n.active[i] {
				m.node.Tick()
			}
		}
		n.deliverDue()
		n.drain()
		observe()
	}
	t.Applied = t.FirstApplied != nil
	t.Events = n.events
	return t
}

func encode(t trace) []byte {
	raw, err := json.Marshal(t)
	must(err)
	return append(raw, '\n')
}

// ---------------------------------------------------------------------------
// Held-out delivery orders are accepted only when a committed confirmation
// folder already records them (receipt.json "block_seeds"). This guards against
// accidents; it cannot stop a determined person (see the protocol's limits).

func recordedSeeds(folder string) map[int64]bool {
	if folder == "" {
		return nil
	}
	clean := filepath.ToSlash(filepath.Clean(folder))
	if !strings.Contains(clean, "experiment-validator-return/confirmation/") {
		panic("--confirmation must name a folder under methodology/experiment-validator-return/confirmation/")
	}
	raw, err := os.ReadFile(filepath.Join(folder, "receipt.json"))
	must(err)
	var receipt struct {
		Seeds map[string]int64 `json:"block_seeds"`
	}
	must(json.Unmarshal(raw, &receipt))
	out := map[int64]bool{}
	for _, s := range receipt.Seeds {
		out[s] = true
	}
	return out
}

func guard(p params, seeds map[int64]bool) {
	if p.OrderSeed != nil && !seeds[*p.OrderSeed] {
		panic("a held-out delivery order needs --confirmation naming a committed confirmation folder that records its seed")
	}
}

func runBatch(fixture []byte, seeds map[int64]bool) {
	in := bufio.NewScanner(os.Stdin)
	in.Buffer(make([]byte, 1<<20), 1<<20)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for in.Scan() {
		var p params
		must(json.Unmarshal(in.Bytes(), &p))
		line := func() (raw []byte) {
			// One failing case is reported as failed and cannot hide the rest.
			defer func() {
				if r := recover(); r != nil {
					failure, _ := json.Marshal(map[string]string{"failed": fmt.Sprint(r)})
					raw = append(failure, '\n')
				}
			}()
			guard(p, seeds)
			return encode(run(fixture, p))
		}()
		_, err := out.Write(line)
		must(err)
	}
	must(in.Err())
}

func main() {
	fixturePath := flag.String("fixture", "../experiment-raft-handover-trace/council.json", "signed council fixture")
	batch := flag.Bool("batch", false, "read one parameter object per line on stdin; write one trace per line")
	confirmation := flag.String("confirmation", "", "committed confirmation folder whose receipt records held-out seeds")
	maintenance := flag.String("case", "C", "maintenance member: A, B, C, F or G")
	policy := flag.String("policy", "ret", "ret (E offline at tick 0, back at --return-tick) or keep")
	returnTick := flag.String("return-tick", "never", "ret only: 0..ticks, or never")
	delay := flag.Int("delay", 0, "uniform message delay in logical ticks, 0..3")
	order := flag.String("order", "canonical", "canonical, or a held-out seed (needs --confirmation)")
	ticks := flag.Int("ticks", maxTicks, "logical-tick horizon, 1..24")
	invalid := flag.Bool("invalid-authorization", false, "negative control: keys A1, A2 and B1")
	flag.Parse()
	fixture, err := os.ReadFile(*fixturePath)
	must(err)
	seeds := recordedSeeds(*confirmation)
	if *batch {
		runBatch(fixture, seeds)
		return
	}
	p := params{Maintenance: *maintenance, Policy: *policy, Delay: *delay, Order: "canonical", Ticks: *ticks, Invalid: *invalid}
	if *policy == "keep" && *returnTick != "never" {
		panic("--return-tick applies to --policy ret only")
	}
	if *policy == "ret" && *returnTick != "never" {
		r, err := strconv.Atoi(*returnTick)
		must(err)
		p.ReturnTick = &r
	}
	if *order != "canonical" {
		s, err := strconv.ParseInt(*order, 10, 64)
		must(err)
		p.Order, p.OrderSeed = "seeded", &s
	}
	guard(p, seeds)
	_, err = os.Stdout.Write(encode(run(fixture, p)))
	must(err)
}
