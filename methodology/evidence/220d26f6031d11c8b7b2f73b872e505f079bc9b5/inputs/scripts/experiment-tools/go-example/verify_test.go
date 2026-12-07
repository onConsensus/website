package vectors_test

import (
	"encoding/hex"
	"encoding/json"
	"os"
	"testing"

	"github.com/transparency-dev/merkle/proof"
	"github.com/transparency-dev/merkle/rfc6962"
)

type vector struct {
	ID       string   `json:"id"`
	Size     uint64   `json:"tree_size"`
	Index    uint64   `json:"leaf_index"`
	Leaf     string   `json:"leaf_hex"`
	Root     string   `json:"root_hex"`
	Siblings []string `json:"siblings_hex"`
	Expected bool     `json:"expected"`
}

func decode(t *testing.T, value string) []byte {
	t.Helper()
	raw, err := hex.DecodeString(value)
	if err != nil {
		t.Fatal(err)
	}
	return raw
}

func TestMerkleVectors(t *testing.T) {
	raw, err := os.ReadFile("../merkle-vectors.json")
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		Version int      `json:"schema_version"`
		Vectors []vector `json:"vectors"`
	}
	if err := json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	if fixture.Version != 1 || len(fixture.Vectors) == 0 {
		t.Fatalf("expected nonempty v1 vectors, got version %d and %d cases", fixture.Version, len(fixture.Vectors))
	}
	hasher := rfc6962.DefaultHasher
	for _, v := range fixture.Vectors {
		t.Run(v.ID, func(t *testing.T) {
			siblings := make([][]byte, len(v.Siblings))
			for i, encoded := range v.Siblings {
				siblings[i] = decode(t, encoded)
			}
			leafHash := hasher.HashLeaf(decode(t, v.Leaf))
			err := proof.VerifyInclusion(hasher, v.Index, v.Size, leafHash, siblings, decode(t, v.Root))
			if (err == nil) != v.Expected {
				t.Fatalf("expected acceptance %v, verifier returned %v", v.Expected, err)
			}
		})
	}
}
