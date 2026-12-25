// Replay one recovery order through three etcd/raft state machines.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"log"
	"os"

	raft "go.etcd.io/raft/v3"
	pb "go.etcd.io/raft/v3/raftpb"
)

const retries = 4
const isolated = uint64(3)

func must(err error) {
	if err != nil {
		panic(err)
	}
}

type member struct {
	node *raft.RawNode
	disk *raft.MemoryStorage
}

type network struct {
	members         []member
	cut, healOnVote bool
	requests        int
}

func newNetwork(preVote bool) *network {
	n := &network{}
	for id := uint64(1); id <= 3; id++ {
		disk := raft.NewMemoryStorage()
		must(disk.ApplySnapshot(pb.Snapshot{Metadata: pb.SnapshotMetadata{
			Index: 1, Term: 1, ConfState: pb.ConfState{Voters: []uint64{1, 2, 3}},
		}}))
		must(disk.SetHardState(pb.HardState{Term: 1, Commit: 1}))
		node, err := raft.NewRawNode(&raft.Config{ID: id, Storage: disk, Applied: 1,
			ElectionTick: 10, HeartbeatTick: 1, PreVote: preVote, CheckQuorum: false,
			MaxSizePerMsg: 4096, MaxInflightMsgs: 16,
			Logger: &raft.DefaultLogger{Logger: log.New(io.Discard, "", 0)}})
		must(err)
		n.members = append(n.members, member{node, disk})
	}
	return n
}

// Persist each Ready, then deliver its messages in FIFO batches until quiescent.
func (n *network) drain() {
	for {
		var batch []pb.Message
		ready := false
		for _, m := range n.members {
			if !m.node.HasReady() {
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
			batch = append(batch, r.Messages...)
			m.node.Advance(r)
		}
		if !ready {
			return
		}
		for _, msg := range batch {
			if msg.From == isolated && (msg.Type == pb.MsgVote || msg.Type == pb.MsgPreVote) {
				n.requests++
				if n.healOnVote {
					n.cut = false
					n.healOnVote = false
				}
			}
			if n.cut && (msg.From == isolated || msg.To == isolated) {
				continue
			}
			must(n.members[msg.To-1].node.Step(msg))
		}
	}
}

// Randomized election deadlines can move the tick within the bounded window.
// Stop at the next request; do not use elapsed ticks as a measurement.
func (n *network) nextIsolatedCampaign() {
	start := n.requests
	for tick := 0; tick < 20; tick++ {
		n.members[0].node.Tick()
		n.members[1].node.Tick()
		n.drain()
		n.members[2].node.Tick()
		n.drain()
		if n.requests > start {
			return
		}
	}
	panic("no election attempt inside randomized election window")
}

type status struct {
	Term      uint64 `json:"term"`
	Role      string `json:"role"`
	Committed uint64 `json:"committed_index"`
}

func (n *network) statuses() []status {
	var out []status
	for _, m := range n.members {
		s := m.node.BasicStatus()
		out = append(out, status{s.Term, s.RaftState.String(), s.Commit})
	}
	return out
}

type result struct {
	PreVote       bool     `json:"pre_vote"`
	MajorityWrite bool     `json:"write_during_partition"`
	Before        []status `json:"before_healing"`
	After         []status `json:"after_first_election_exchange"`
}

func replay(preVote, write bool) result {
	n := newNetwork(preVote)
	must(n.members[0].node.Campaign())
	n.drain()
	for i, s := range n.statuses() {
		if s.Term != 2 || s.Committed != 2 || (s.Role == "StateLeader") != (i == 0) {
			panic("initial state")
		}
	}
	n.cut = true
	if write {
		must(n.members[0].node.Propose([]byte("order-17")))
		n.drain()
	}
	for i := 0; i < retries; i++ {
		n.nextIsolatedCampaign()
	}
	before := n.statuses()
	wantTerm := uint64(2)
	if !preVote {
		wantTerm += retries
	}
	if before[2].Term != wantTerm || before[2].Committed != 2 || before[0].Role != "StateLeader" {
		panic("partition control")
	}
	if write && (before[0].Committed != 3 || before[1].Committed != 3) {
		panic("majority write control")
	}
	n.healOnVote = true
	n.nextIsolatedCampaign()
	after := n.statuses()
	wantLeader := -1
	if !write {
		wantLeader = 2
	} else if preVote {
		wantLeader = 0
	}
	for i, s := range after {
		if (s.Role == "StateLeader") != (i == wantLeader) {
			panic(fmt.Sprintf("unexpected leader: %+v", after))
		}
		if s.Committed < before[i].Committed {
			panic("commit index decreased")
		}
	}
	return result{preVote, write, before, after}
}

func main() {
	var results []result
	for _, write := range []bool{true, false} {
		for _, preVote := range []bool{false, true} {
			results = append(results, replay(preVote, write))
		}
	}
	output := struct {
		Module           string   `json:"module"`
		IsolatedAttempts int      `json:"isolated_attempts"`
		NodeOrder        []string `json:"node_order"`
		Cases            []result `json:"cases"`
	}{"go.etcd.io/raft/v3 v3.6.0", retries, []string{"A", "B", "C"}, results}
	encoder := json.NewEncoder(os.Stdout)
	encoder.SetIndent("", "  ")
	must(encoder.Encode(output))
}
