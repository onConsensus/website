// Stable-leader joint-configuration replay. Public keys authenticate the council
// gate; the in-process transport is a specified test schedule, not a TLS model.
package main

import (
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"io"
	"log"
	"math/rand"
	"os"
	"sort"
	"strings"

	raft "go.etcd.io/raft/v3"
	pb "go.etcd.io/raft/v3/raftpb"
)

const oldRoster, incoming, everyone = "ABCDE", "ABCFG", "ABCDEFG"

type credential struct {
	ID          string `json:"id"`
	Institution string `json:"institution"`
	Public      []byte `json:"public_key_base64"`
	Signature   []byte `json:"signature_base64"`
}
type fixture struct {
	Payload          string       `json:"governance_payload_utf8"`
	Governors        []credential `json:"governance_credentials"`
	Validators       []credential `json:"validator_credentials"`
	ValidatorPayload string       `json:"validator_payload_utf8"`
}
type authorization struct {
	Credentials []string `json:"credentials"`
	Distinct    int      `json:"distinct_institutions"`
	Valid       bool     `json:"valid_signatures"`
	Accepted    bool     `json:"accepted"`
}

func authorize(f fixture, invalid bool) authorization {
	ids := []string{"A1", "B1", "C1"}
	if invalid {
		ids = []string{"A1", "A2", "B1"}
	}
	seats := map[string]bool{}
	valid := true
	for _, id := range ids {
		found := false
		for _, c := range f.Governors {
			if c.ID == id {
				found = true
				valid = valid && ed25519.Verify(c.Public, []byte(f.Payload), c.Signature)
				seats[c.Institution] = true
			}
		}
		valid = valid && found
	}
	expected := "handoff-v1\nnetwork=archive-coop\ncharter=three-institutions-v1\nfrom=40\nto=41\nold=ABCDE\nnew=ABCFG\npurpose=authorize\n"
	return authorization{ids, len(seats), valid, valid && f.Payload == expected && len(seats) >= 3}
}
func must(err error) {
	if err != nil {
		panic(err)
	}
}
func labels(ids []uint64) string {
	out := ""
	for _, id := range ids {
		out += string(rune('A' + id - 1))
	}
	return out
}
func ids(s string) []uint64 {
	out := []uint64{}
	for _, c := range s {
		out = append(out, uint64(c-'A'+1))
	}
	return out
}

type member struct {
	node        *raft.RawNode
	disk        *raft.MemoryStorage
	applied     uint64
	configIndex uint64
	conf        pb.ConfState
}
type state struct {
	Node        string `json:"node"`
	Active      bool   `json:"active"`
	Commit      uint64 `json:"committed_index"`
	Applied     uint64 `json:"applied_index"`
	ConfigIndex uint64 `json:"configuration_applied_index"`
	Incoming    string `json:"incoming_voters"`
	Outgoing    string `json:"outgoing_voters"`
	Learners    string `json:"learners"`
}
type network struct {
	members []*member
	active  []bool
	trace   []map[string]any
	tick    int
	seed    int64
	leader  uint64
	events  int
}

func (n *network) event(kind string, data map[string]any) {
	n.events++
	data["event"] = n.events
	data["logical_tick"] = n.tick
	data["kind"] = kind
	n.trace = append(n.trace, data)
	if n.events > 20000 {
		panic("event bound exceeded")
	}
}
func newNetwork(seed int64, maintenance string) *network {
	n := &network{seed: seed}
	conf := pb.ConfState{Voters: ids(oldRoster), Learners: ids("FG")}
	for id := uint64(1); id <= 7; id++ {
		disk := raft.NewMemoryStorage()
		must(disk.ApplySnapshot(pb.Snapshot{Metadata: pb.SnapshotMetadata{Index: 1, Term: 1, ConfState: conf}}))
		must(disk.SetHardState(pb.HardState{Term: 1, Commit: 1}))
		node, err := raft.NewRawNode(&raft.Config{ID: id, Storage: disk, Applied: 1, ElectionTick: 1000, HeartbeatTick: 1, CheckQuorum: false, PreVote: true, MaxSizePerMsg: 4096, MaxInflightMsgs: 16, Logger: &raft.DefaultLogger{Logger: log.New(io.Discard, "", 0)}})
		must(err)
		n.members = append(n.members, &member{node: node, disk: disk, applied: 1, configIndex: 1, conf: conf})
		n.active = append(n.active, true)
	}
	n.leader = 1
	if maintenance == "A" {
		n.leader = 2
	}
	must(n.members[n.leader-1].node.Campaign())
	n.drain()
	for _, m := range n.members {
		if m.node.BasicStatus().Commit != 2 || m.applied != 2 {
			panic("starting state failed")
		}
	}
	return n
}
func (n *network) states() []state {
	out := []state{}
	for i, m := range n.members {
		out = append(out, state{Node: string(rune('A' + i)), Active: n.active[i], Commit: m.node.BasicStatus().Commit,
			Applied: m.applied, ConfigIndex: m.configIndex, Incoming: labels(m.conf.Voters), Outgoing: labels(m.conf.VotersOutgoing), Learners: labels(m.conf.Learners)})
	}
	return out
}
func (n *network) drain() {
	// A seeded order over all 49 directed pairs is independent of the policy.
	rank := rand.New(rand.NewSource(n.seed + int64(n.tick)*101)).Perm(49)
	for round := 0; round < 2000; round++ {
		batch := []pb.Message{}
		ready := false
		for i, m := range n.members {
			if !n.active[i] || !m.node.HasReady() {
				continue
			}
			ready = true
			r := m.node.Ready()
			if !raft.IsEmptySnap(r.Snapshot) {
				must(m.disk.ApplySnapshot(r.Snapshot))
			}
			must(m.disk.Append(r.Entries))
			if !raft.IsEmptyHardState(r.HardState) {
				must(m.disk.SetHardState(r.HardState))
			}
			for _, entry := range r.Entries {
				n.event("persist", map[string]any{"node": string(rune('A' + i)), "index": entry.Index, "entry_type": entry.Type.String()})
			}
			for _, entry := range r.CommittedEntries {
				m.applied = entry.Index
				if entry.Type == pb.EntryConfChangeV2 {
					var cc pb.ConfChangeV2
					must(cc.Unmarshal(entry.Data))
					m.conf = *m.node.ApplyConfChange(cc)
					m.configIndex = entry.Index
					n.event("apply_configuration", map[string]any{"node": string(rune('A' + i)), "index": entry.Index, "incoming": labels(m.conf.Voters), "outgoing": labels(m.conf.VotersOutgoing)})
				}
			}
			batch = append(batch, r.Messages...)
			m.node.Advance(r)
		}
		if !ready {
			return
		}
		sort.SliceStable(batch, func(i, j int) bool {
			return rank[(batch[i].From-1)*7+batch[i].To-1] < rank[(batch[j].From-1)*7+batch[j].To-1]
		})
		for _, msg := range batch {
			delivered := n.active[msg.From-1] && n.active[msg.To-1]
			data := map[string]any{"from": string(rune('A' + msg.From - 1)), "to": string(rune('A' + msg.To - 1)), "message_type": msg.Type.String(), "term": msg.Term, "index": msg.Index, "commit": msg.Commit, "delivered": delivered}
			entries := []uint64{}
			for _, e := range msg.Entries {
				entries = append(entries, e.Index)
			}
			data["entry_indices"] = entries
			wire, err := msg.Marshal()
			must(err)
			wireDigest := sha256.Sum256(wire)
			data["wire_base64"] = wire
			data["wire_sha256"] = hex.EncodeToString(wireDigest[:])
			n.event("message", data)
			if delivered {
				err := n.members[msg.To-1].node.Step(msg)
				if err == raft.ErrStepPeerNotFound {
					n.event("ignore_removed_peer_response", map[string]any{"from": data["from"], "to": data["to"], "message_type": data["message_type"]})
				} else {
					must(err)
				}
			}
		}
	}
	panic("drain bound exceeded")
}

type frame struct {
	Tick  int     `json:"logical_tick"`
	Nodes []state `json:"nodes"`
}
type outcome struct {
	Policy        string           `json:"policy"`
	Maintenance   string           `json:"maintenance_member"`
	Seed          int64            `json:"seed"`
	TickLimit     int              `json:"logical_tick_limit"`
	Authorization authorization    `json:"authorization"`
	Submitted     bool             `json:"submitted_to_raft"`
	FixtureSHA256 string           `json:"public_fixture_sha256"`
	StartingState []state          `json:"starting_state"`
	InitialDigest string           `json:"initial_state_sha256"`
	Complete      bool             `json:"complete"`
	Waiting       bool             `json:"waiting_at_limit"`
	Frames        []frame          `json:"frames"`
	Trace         []map[string]any `json:"delivery_and_application_trace"`
}

func replay(f fixture, seed int64, maintenance, policy string, limit int, invalid bool) outcome {
	n := newNetwork(seed, maintenance)
	starting := n.states()
	initial, _ := json.Marshal(starting)
	hash := sha256.Sum256(initial)
	auth := authorize(f, invalid)
	n.active[3] = false
	n.active[4] = policy == "retain_e_until_handoff"
	n.active[int(maintenance[0]-'A')] = false
	n.event("retirement_policy", map[string]any{"policy": policy, "maintenance": maintenance, "active": n.active})
	result := outcome{Policy: policy, Maintenance: maintenance, Seed: seed, TickLimit: limit, Authorization: auth, StartingState: starting, InitialDigest: hex.EncodeToString(hash[:]), Frames: []frame{}}
	if auth.Accepted {
		change := pb.ConfChangeV2{Transition: pb.ConfChangeTransitionJointExplicit, Context: []byte(f.Payload), Changes: []pb.ConfChangeSingle{
			{Type: pb.ConfChangeRemoveNode, NodeID: 4}, {Type: pb.ConfChangeRemoveNode, NodeID: 5},
			{Type: pb.ConfChangeAddNode, NodeID: 6}, {Type: pb.ConfChangeAddNode, NodeID: 7}}}
		must(n.members[n.leader-1].node.ProposeConfChange(change))
		result.Submitted = true
		n.event("propose_joint_configuration", map[string]any{"leader": string(rune('A' + n.leader - 1))})
	} else {
		n.event("authorization_rejected", map[string]any{"distinct_institutions": auth.Distinct})
	}
	leaveSubmitted := false
	for tick := 0; tick <= limit; tick++ {
		n.tick = tick
		if tick > 0 {
			for i, m := range n.members {
				if n.active[i] {
					m.node.Tick()
				}
			}
		}
		n.drain()
		// The application submits the leave entry only AFTER the committed
		// joint entry has been applied and Advance has acknowledged that batch.
		leaderMember := n.members[n.leader-1]
		if auth.Accepted && !leaveSubmitted && leaderMember.configIndex == 3 && len(leaderMember.conf.VotersOutgoing) > 0 {
			must(leaderMember.node.ProposeConfChange(pb.ConfChangeV2{}))
			n.event("propose_leave_joint", map[string]any{"leader": string(rune('A' + n.leader - 1))})
			leaveSubmitted = true
			n.drain()
		}
		states := n.states()
		result.Frames = append(result.Frames, frame{tick, states})
		applied := 0
		for _, s := range states {
			if strings.Contains(incoming, s.Node) && s.ConfigIndex == 4 && s.Incoming == incoming && s.Outgoing == "" {
				applied++
			}
		}
		leader := states[n.leader-1]
		result.Complete = auth.Accepted && applied >= 3 && leader.Commit >= 4 && leader.ConfigIndex == 4 && leader.Outgoing == ""
		if result.Complete {
			break
		}
	}
	result.Waiting = !result.Complete && auth.Accepted
	result.Trace = n.trace
	return result
}
func main() {
	fixturePath := flag.String("fixture", "../result.json", "public signed fixtures")
	seed := flag.Int64("seed", 0, "schedule seed 0..31")
	maintenance := flag.String("case", "C", "one of A,B,C,F,G")
	policy := flag.String("policy", "retain_e_until_handoff", "allowlisted retirement policy")
	limit := flag.Int("ticks", 12, "logical ticks 1..40")
	invalid := flag.Bool("invalid-authorization", false, "negative control with two institutions")
	flag.Parse()
	if *seed < 0 || *seed > 31 || len(*maintenance) != 1 || !strings.Contains(incoming, *maintenance) || (*policy != "retain_e_until_handoff" && *policy != "retire_d_and_e_before_handoff") || *limit < 1 || *limit > 40 {
		panic("case, seed, policy or tick limit outside preregistered bounds")
	}
	raw, err := os.ReadFile(*fixturePath)
	must(err)
	var f fixture
	must(json.Unmarshal(raw, &f))
	if len(f.Validators) != 7 {
		panic("missing validator credentials")
	}
	for _, c := range f.Validators {
		if !ed25519.Verify(c.Public, []byte(f.ValidatorPayload), c.Signature) {
			panic("invalid validator fixture")
		}
	}
	result := replay(f, *seed, *maintenance, *policy, *limit, *invalid)
	fixtureDigest := sha256.Sum256(raw)
	result.FixtureSHA256 = hex.EncodeToString(fixtureDigest[:])
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	must(enc.Encode(result))
}
