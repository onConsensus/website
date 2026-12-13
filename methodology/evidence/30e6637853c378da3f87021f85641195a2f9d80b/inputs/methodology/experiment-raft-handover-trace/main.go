// Drive an explicit Raft membership change in memory on a fixed delivery schedule.
package main

import (
	"crypto/ed25519"
	_ "embed"
	"encoding/json"

	"io"
	"log"
	"os"
	"sort"
	"strings"

	raft "go.etcd.io/raft/v3"
	pb "go.etcd.io/raft/v3/raftpb"
)

//go:embed council.json
var fixture []byte

const motion = "handoff-v1\nnetwork=archive-coop\ncharter=three-institutions-v1\nfrom=40\nto=41\nold=ABCDE\nnew=ABCFG\npurpose=authorize\n"
const horizon = 4

func must(err error) {
	if err != nil {
		panic(err)
	}
}

type credential struct {
	ID        string `json:"id"`
	Seat      string `json:"institution"`
	Key       []byte `json:"public_key_base64"`
	Signature []byte `json:"signature_base64"`
}

type approvals struct {
	Keys  []string `json:"presented"`
	Valid int      `json:"valid_signatures"`
	Seats int      `json:"distinct_institutions"`
}

func verify(ids []string) approvals {
	var f struct {
		Motion      string       `json:"signed_motion"`
		Credentials []credential `json:"credentials"`
	}
	must(json.Unmarshal(fixture, &f))
	if f.Motion != motion {
		panic("unexpected motion in trusted fixture")
	}
	byID := make(map[string]credential)
	for _, c := range f.Credentials {
		byID[c.ID] = c
	}
	out := approvals{Keys: ids}
	seats := make(map[string]bool)
	for _, id := range ids {
		c, ok := byID[id]
		if ok && ed25519.Verify(c.Key, []byte(motion), c.Signature) {
			out.Valid++
			seats[c.Seat] = true
		}
	}
	out.Seats = len(seats)
	return out
}

type member struct {
	node   *raft.RawNode
	disk   *raft.MemoryStorage
	conf   pb.ConfState
	online bool
}

type network struct {
	nodes  []member
	leader uint64
}

func newNetwork(leader uint64) *network {
	n := &network{leader: leader}
	for id := uint64(1); id <= 7; id++ {
		conf := pb.ConfState{Voters: []uint64{1, 2, 3, 4, 5}, Learners: []uint64{6, 7}}
		disk := raft.NewMemoryStorage()
		must(disk.ApplySnapshot(pb.Snapshot{Metadata: pb.SnapshotMetadata{Index: 1, Term: 1, ConfState: conf}}))
		must(disk.SetHardState(pb.HardState{Term: 1, Commit: 1}))
		node, err := raft.NewRawNode(&raft.Config{ID: id, Storage: disk, Applied: 1,
			ElectionTick: 10, HeartbeatTick: 1, MaxSizePerMsg: 4096, MaxInflightMsgs: 16,
			Logger: &raft.DefaultLogger{Logger: log.New(io.Discard, "", 0)},
		})
		must(err)
		n.nodes = append(n.nodes, member{node, disk, conf, true})
	}
	must(n.nodes[leader-1].node.Campaign())
	n.drain()
	return n
}

// Save the Ready batch before sending its messages. Apply only committed entries.
// Preserve the library's per-peer order and give simultaneous peer links a fixed order.
func (n *network) drain() {
	for round := 0; round < 200; round++ {
		var batch []pb.Message
		ready := false
		for i := range n.nodes {
			m := &n.nodes[i]
			if !m.online || !m.node.HasReady() {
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
				if e.Type == pb.EntryConfChangeV2 {
					var change pb.ConfChangeV2
					must(change.Unmarshal(e.Data))
					m.conf = *m.node.ApplyConfChange(change)
				}
			}
			batch = append(batch, r.Messages...)
			m.node.Advance(r)
		}
		if !ready {
			return
		}
		sort.SliceStable(batch, func(i, j int) bool {
			if batch[i].From != batch[j].From {
				return batch[i].From < batch[j].From
			}
			return batch[i].To < batch[j].To
		})
		for _, msg := range batch {
			if n.nodes[msg.From-1].online && n.nodes[msg.To-1].online {
				recipient := &n.nodes[msg.To-1]
				err := recipient.node.Step(msg)
				// A reply from the removed E may already be in flight at exit.
				if err == raft.ErrStepPeerNotFound && msg.From == 5 &&
					len(recipient.conf.VotersOutgoing) == 0 && labels(recipient.conf.Voters) == "ABCFG" {
					continue
				}
				must(err)
			}
		}
	}
	panic("network did not reach quiescence")
}

func (n *network) advanceTicks() {
	for i := 0; i < horizon; i++ {
		for j := range n.nodes {
			if n.nodes[j].online {
				n.nodes[j].node.Tick()
			}
		}
		n.drain()
	}
}

func labels(ids []uint64) string {
	names := make([]string, 0, len(ids))
	for _, id := range ids {
		names = append(names, string(rune('A'+id-1)))
	}
	sort.Strings(names)
	return strings.Join(names, "")
}

type view struct {
	Member   string `json:"member"`
	Online   bool   `json:"online"`
	Last     uint64 `json:"stored_index"`
	Commit   uint64 `json:"commit_index"`
	Applied  uint64 `json:"applied_index"`
	Voters   string `json:"voters"`
	Outgoing string `json:"outgoing_voters"`
	Learners string `json:"learners"`
}

type frame struct {
	At    string `json:"at"`
	Nodes []view `json:"nodes"`
}

func (n *network) snapshot(at string) frame {
	f := frame{At: at}
	for i, m := range n.nodes {
		status := m.node.BasicStatus()
		last, err := m.disk.LastIndex()
		must(err)
		f.Nodes = append(f.Nodes, view{string(rune('A' + i)), m.online, last, status.Commit, status.Applied,
			labels(m.conf.Voters), labels(m.conf.VotersOutgoing), labels(m.conf.Learners)})
	}
	return f
}

func enterJoint() pb.ConfChangeV2 {
	// The exact old/new rosters in the signed fixture correspond to these changes.
	return pb.ConfChangeV2{Transition: pb.ConfChangeTransitionJointExplicit, Changes: []pb.ConfChangeSingle{
		{Type: pb.ConfChangeAddNode, NodeID: 6}, {Type: pb.ConfChangeAddNode, NodeID: 7},
		{Type: pb.ConfChangeRemoveNode, NodeID: 4}, {Type: pb.ConfChangeRemoveNode, NodeID: 5},
	}}
}

type record struct {
	Maintenance string    `json:"maintenance"`
	RetainE     bool      `json:"retain_e"`
	Leader      string    `json:"leader"`
	Approval    approvals `json:"approval"`
	Submitted   bool      `json:"submitted_enter_joint"`
	Frames      []frame   `json:"frames"`
}

func replay(maintenance byte, retainE bool, keys []string) record {
	leader := byte('A')
	if maintenance == leader {
		leader = 'B'
	}
	n := newNetwork(uint64(leader - 'A' + 1))
	proposer := n.nodes[n.leader-1].node
	r := record{Maintenance: string(maintenance), RetainE: retainE, Leader: string(leader), Approval: verify(keys)}
	r.Frames = append(r.Frames, n.snapshot("elected"))
	if r.Approval.Seats < 3 {
		return r
	}
	r.Submitted = true
	must(proposer.ProposeConfChange(enterJoint()))
	n.drain()
	r.Frames = append(r.Frames, n.snapshot("applied_joint_before_maintenance"))
	n.nodes['D'-'A'].online = false
	n.nodes['E'-'A'].online = retainE
	n.nodes[maintenance-'A'].online = false
	// An empty V2 change requests exit from joint consensus.
	must(proposer.ProposeConfChange(pb.ConfChangeV2{}))
	n.drain()
	r.Frames = append(r.Frames, n.snapshot("leave_proposed_and_messages_drained"))
	n.advanceTicks()
	r.Frames = append(r.Frames, n.snapshot("maintenance_horizon"))
	n.nodes['E'-'A'].online = true
	n.advanceTicks()
	r.Frames = append(r.Frames, n.snapshot("four_further_ticks_with_e_online"))
	return r
}

func main() {
	valid := []string{"A1", "B1", "C1"}
	var cases []record
	for _, m := range []byte("ABCFG") {
		for _, retain := range []bool{false, true} {
			cases = append(cases, replay(m, retain, valid))
		}
	}
	output := struct {
		Version  string   `json:"engine"`
		Horizon  int      `json:"ticks_per_observation_window"`
		Cases    []record `json:"cases"`
		Rejected record   `json:"authorization_control"`
	}{"go.etcd.io/raft/v3 v3.6.0", horizon, cases, replay('C', false, []string{"A1", "A2", "B1"})}

	must(json.NewEncoder(os.Stdout).Encode(output))
}
