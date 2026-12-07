// Read newline-delimited cases from the Python generator and return one verdict per case.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"github.com/transparency-dev/merkle/proof"
	"github.com/transparency-dev/merkle/rfc6962"
)

type proofCase struct {
	OldSize uint64   `json:"old_size"`
	NewSize uint64   `json:"new_size"`
	OldRoot []byte   `json:"old_root"`
	NewRoot []byte   `json:"new_root"`
	Path    [][]byte `json:"path"`
}

func main() {
	in := json.NewDecoder(os.Stdin)
	var verdicts []bool
	for {
		var c proofCase
		err := in.Decode(&c)
		if err == io.EOF {
			break
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		err = proof.VerifyConsistency(rfc6962.DefaultHasher, c.OldSize, c.NewSize, c.Path, c.OldRoot, c.NewRoot)
		verdicts = append(verdicts, err == nil)
	}
	if err := json.NewEncoder(os.Stdout).Encode(verdicts); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
