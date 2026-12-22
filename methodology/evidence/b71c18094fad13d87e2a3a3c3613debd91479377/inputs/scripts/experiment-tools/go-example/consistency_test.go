package vectors_test

import (
	"encoding/json"
	"os"
	"testing"

	"github.com/transparency-dev/merkle/proof"
	"github.com/transparency-dev/merkle/rfc6962"
)

type consistencyVector struct {
	ID       string   `json:"id"`
	OldSize  uint64   `json:"old_size"`
	NewSize  uint64   `json:"new_size"`
	OldRoot  string   `json:"old_root_hex"`
	NewRoot  string   `json:"new_root_hex"`
	Path     []string `json:"path_hex"`
	Expected bool     `json:"expected"`
}

// TestConsistencyVectors replays scripts/experiment-tools/consistency-vectors.json (#132)
// against the upstream verifier. CONSISTENCY_VECTORS names another file, which the
// Python negative test uses to show that a flipped verdict fails this replay.
func TestConsistencyVectors(t *testing.T) {
	name := os.Getenv("CONSISTENCY_VECTORS")
	if name == "" {
		name = "../consistency-vectors.json"
	}
	raw, err := os.ReadFile(name)
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		Version int                 `json:"schema_version"`
		Vectors []consistencyVector `json:"vectors"`
	}
	if err := json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	if fixture.Version != 1 || len(fixture.Vectors) == 0 {
		t.Fatalf("expected nonempty v1 vectors, got version %d and %d cases", fixture.Version, len(fixture.Vectors))
	}
	for _, v := range fixture.Vectors {
		t.Run(v.ID, func(t *testing.T) {
			path := make([][]byte, len(v.Path))
			for i, encoded := range v.Path {
				path[i] = decode(t, encoded)
			}
			err := proof.VerifyConsistency(rfc6962.DefaultHasher, v.OldSize, v.NewSize, path,
				decode(t, v.OldRoot), decode(t, v.NewRoot))
			if (err == nil) != v.Expected {
				t.Fatalf("expected acceptance %v, verifier returned %v", v.Expected, err)
			}
		})
	}
}
