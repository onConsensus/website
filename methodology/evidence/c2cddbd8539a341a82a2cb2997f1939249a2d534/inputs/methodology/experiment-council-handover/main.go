// Replay a fictional charter vote and matched joint-majority snapshots.
// Every signing seed is a public deterministic test fixture.
package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/bits"
	"os"
	"strings"

	"go.etcd.io/raft/v3/quorum"
)

const oldRoster, newRoster, union = "ABCDE", "ABCFG", "ABCDEFG"

func ballot(purpose string, epoch int) []byte {
	// Fixed ASCII fixture format, including the trailing LF.
	return []byte(fmt.Sprintf("handoff-v1\nnetwork=archive-coop\ncharter=three-institutions-v1\nfrom=40\nto=%d\nold=%s\nnew=%s\npurpose=%s\n", epoch, oldRoster, newRoster, purpose))
}

type credential struct {
	ID        string `json:"id"`
	Seat      string `json:"institution"`
	Public    []byte `json:"public_key_base64"`
	Signature []byte `json:"signature_base64"`
}

func issue(id, seat, purpose string) credential {
	seed := sha256.Sum256([]byte("onConsensus public fixture/" + purpose + "/" + id))
	key := ed25519.NewKeyFromSeed(seed[:])
	return credential{id, seat, key.Public().(ed25519.PublicKey), ed25519.Sign(key, ballot(purpose, 41))}
}

func (c credential) verifies(payload []byte) bool {
	return ed25519.Verify(c.Public, payload, c.Signature)
}

func knownAnswer() bool {
	decode := func(s string) []byte {
		value, err := hex.DecodeString(s)
		if err != nil {
			panic(err)
		}
		return value
	}
	// RFC 8032 section 7.1, TEST 1, empty message.
	key := ed25519.NewKeyFromSeed(decode("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"))
	public := decode("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
	signature := decode("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155" +
		"5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
	return bytes.Equal(key.Public().(ed25519.PublicKey), public) && bytes.Equal(ed25519.Sign(key, nil), signature) &&
		ed25519.Verify(public, nil, signature)
}

type bundle struct {
	Credentials []string `json:"credentials"`
	Seats       int      `json:"distinct_signing_institutions"`
	Authorized  bool     `json:"charter_authorized"`
}

func auditBundles(keys []credential) ([]bundle, int) {
	var cases []bundle
	authorized := 0
	for mask := 0; mask < 1<<len(keys); mask++ {
		if bits.OnesCount(uint(mask)) != 3 {
			continue
		}
		seats := map[string]bool{}
		var ids []string
		for i, key := range keys {
			if mask&(1<<i) != 0 && key.verifies(ballot("authorize", 41)) {
				seats[key.Seat] = true
				ids = append(ids, key.ID)
			}
		}
		if len(ids) != 3 {
			panic("invalid public governance fixture")
		}
		pass := len(seats) >= 3
		if pass {
			authorized++
		}
		cases = append(cases, bundle{ids, len(seats), pass})
	}
	return cases, authorized
}

func roster(labels string) quorum.MajorityConfig {
	config := quorum.MajorityConfig{}
	for _, label := range []byte(labels) {
		config[uint64(label-'A'+1)] = struct{}{}
	}
	return config
}

type snapshot struct {
	Responders string `json:"affirmative_responders"`
	Old        int    `json:"old_count"`
	New        int    `json:"new_count"`
	Joint      bool   `json:"joint_won"`
}

type totals struct {
	States  int `json:"states"`
	OldOnly int `json:"old_only"`
	NewOnly int `json:"new_only"`
	Both    int `json:"both"`
	Neither int `json:"neither"`
}

func (t *totals) add(old, incoming bool) {
	t.States++
	switch {
	case old && incoming:
		t.Both++
	case old:
		t.OldOnly++
	case incoming:
		t.NewOnly++
	default:
		t.Neither++
	}
}

func auditReplies(keys []credential) ([]snapshot, []totals, totals) {
	config := quorum.JointConfig{roster(oldRoster), roster(newRoster)}
	var cases []snapshot
	byMissing := make([]totals, len(keys)+1)
	var overall totals
	for mask := 0; mask < 1<<len(keys); mask++ {
		votes := map[uint64]bool{}
		state := snapshot{}
		for i, key := range keys {
			if mask&(1<<i) == 0 {
				continue
			}
			if !key.verifies(ballot("acknowledge", 41)) {
				panic("invalid public validator fixture")
			}
			votes[uint64(i+1)] = true
			state.Responders += key.Seat
			if strings.Contains(oldRoster, key.Seat) {
				state.Old++
			}
			if strings.Contains(newRoster, key.Seat) {
				state.New++
			}
		}
		old, incoming := state.Old >= 3, state.New >= 3
		status := config.VoteResult(votes)
		state.Joint = status == quorum.VoteWon
		if (config[0].VoteResult(votes) == quorum.VoteWon) != old ||
			(config[1].VoteResult(votes) == quorum.VoteWon) != incoming ||
			state.Joint != (old && incoming) || status == quorum.VoteLost {
			panic("quorum disagrees with independent count or treated an absent reply as a no vote")
		}
		cases = append(cases, state)
		byMissing[len(keys)-len(votes)].add(old, incoming)
		overall.add(old, incoming)
	}
	return cases, byMissing, overall
}

type maintenanceCase struct {
	Offline     string   `json:"maintenance_member"`
	BothRetired snapshot `json:"retire_d_and_e_before_handoff"`
	RetainE     snapshot `json:"retain_e_until_handoff"`
}

func compareRetirement(states []snapshot) ([]maintenanceCase, int, int, bool) {
	byResponders := map[string]snapshot{}
	for _, state := range states {
		byResponders[state.Responders] = state
	}
	var cases []maintenanceCase
	bothRetired, keepOne := 0, 0
	incomingReady := true
	// D is offline under both plans. E is either already retired or signs through
	// the joint phase. Take the same one of the five incoming members offline.
	for _, label := range strings.Split(newRoster, "") {
		without := strings.ReplaceAll(newRoster, label, "")
		with := strings.ReplaceAll(strings.ReplaceAll(union, "D", ""), label, "")
		first, firstOK := byResponders[without]
		second, secondOK := byResponders[with]
		if !firstOK || !secondOK {
			panic("missing retirement scenario in the exhaustive enumeration")
		}
		if first.Joint {
			bothRetired++
		}
		if second.Joint {
			keepOne++
		}
		incomingReady = incomingReady && first.New >= 3 && second.New >= 3
		cases = append(cases, maintenanceCase{label, first, second})
	}
	return cases, bothRetired, keepOne, incomingReady
}

func main() {
	var governors, validators []credential
	for _, id := range []string{"A1", "A2", "B1", "C1", "D1", "E1"} {
		governors = append(governors, issue(id, id[:1], "authorize"))
	}
	for _, seat := range strings.Split(union, "") {
		validators = append(validators, issue(seat, seat, "acknowledge"))
	}
	bundles, authorized := auditBundles(governors)
	snapshots, missing, overall := auditReplies(validators)
	maintenance, retireBoth, retainOne, incomingReady := compareRetirement(snapshots)
	contextBound := true
	for _, c := range governors {
		contextBound = contextBound && !c.verifies(ballot("authorize", 42)) && !c.verifies(ballot("acknowledge", 41))
	}
	for _, c := range validators {
		contextBound = contextBound && !c.verifies(ballot("acknowledge", 42)) && !c.verifies(ballot("authorize", 41))
	}
	checks := map[string]bool{
		"paired_retirement_schedules_preserve_incoming_majority_but_change_joint_readiness": len(maintenance) == 5 && retireBoth == 2 && retainOne == 5 && incomingReady,
		"rfc8032_section_7_1_test_1": knownAnswer(),
		"changing_stage_or_destination_epoch_rejects_all_13_original_signatures": contextBound,
		"twenty_three_credential_bundles_including_four_same_seat_pairs":         len(bundles) == 20 && authorized == 16,
		"etcd_joint_and_component_votes_agree_with_counts_on_all_128_snapshots":  len(snapshots) == 128,
		"all_zero_one_two_missing_patterns_have_both_majorities":                 missing[0].Both == 1 && missing[1].Both == 7 && missing[2].Both == 21,
	}
	for name, ok := range checks {
		if !ok {
			panic(name)
		}
	}
	result := map[string]any{
		"old_roster": strings.Split(oldRoster, ""), "new_roster": strings.Split(newRoster, ""),
		"model":                   "One approved-roster-change candidate. Each present validator supplies one authenticated affirmative acknowledgement. Missing replies remain pending. No clocks, negative votes, replication, commits or adversarial behavior.",
		"governance_payload_utf8": string(ballot("authorize", 41)), "validator_payload_utf8": string(ballot("acknowledge", 41)),
		"governance_credentials": governors, "validator_credentials": validators,
		"governance_bundles": bundles, "credential_threshold_met": len(bundles), "institutional_threshold_met": authorized,
		"retirement_schedule_pairs": maintenance, "retire_both_joint_ready": retireBoth, "retain_e_joint_ready": retainOne,
		"validator_snapshots": snapshots, "by_number_missing_from_union": missing, "validator_totals": overall,
		"checks": checks,
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(result); err != nil {
		panic(err)
	}
}
