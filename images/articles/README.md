# Article illustrations

Twenty-three original AI-generated editorial illustrations cover the nineteen posts
and four annotated papers in this repository. Generated on 3–5 December 2026 with
the built-in image-generation tool. The shared art direction uses warm paper,
charcoal ink, restrained oxidized red, and engraved print textures.

These are conceptual editorial illustrations. They are not measurements,
protocol diagrams, evidence of an incident, or figures from the original papers.
Every article figure includes an explicit AI-generated caption.

## Files and usage

Each subject has progressive JPEG files:

- `<name>.jpg`: 1280 × 720, used for article figures and social previews.
- `<name>-640.jpg`: 640 × 360, offered in responsive image sources for cards.
- `<name>-320.jpg`: 320 × 180, available for all post thumbnails.

The generated artwork was resized and JPEG-encoded for the website; no text,
branding, or technical claims were added to the images. Keep the complete 16:9
composition when displaying these illustrations.

| Image name | Article or annotation |
| --- | --- |
| `protocol-as-literature` | Against the Protocol as Literature |
| `folding-schemes` | Folding Schemes Without Romance |
| `shadow-fork` | Post-mortem: The Shadow Fork of March Third |
| `prover-markets` | Prover Markets Against Themselves |
| `emergency-multisigs` | The Quiet Violence of Emergency Multisigs |
| `on-the-wire` | On the Wire: 29 April 2026 |
| `coordinated-disclosure` | A Coordinated Disclosure Window for the Sequencer Set |
| `pbft` | Practical Byzantine Fault Tolerance |
| `paxos` | Paxos Made Simple |
| `bitcoin` | Bitcoin: A Peer-to-Peer Electronic Cash System |
| `raft` | In Search of an Understandable Consensus Algorithm |
| `consensus-liveness` | Why consensus can be safe yet stop |
| `correct-reads` | Making reads correct in a replicated system |
| `membership-changes` | Changing membership without losing agreement |
| `quorum-certificates` | What a quorum certificate proves |
| `data-availability` | Data availability and light clients |
| `transaction-ordering` | Transaction ordering, MEV, and fairness |

## Editing the mappings

`_data/article_images.yml` maps each article slug to its image, thumbnail,
dimensions, alt text, and caption. Image paths are also configured as
path-specific `image` defaults in `_config.yml` so `jekyll-seo-tag` and
`jekyll-feed` receive the same artwork. Update both when changing an image.

Artwork metadata deliberately lives outside `_posts` and `_papers`. Post
timestamps and the disclosure seal hash the entire original Markdown file,
including frontmatter. Replacing presentation assets must not change those
source bytes or their receipt sidecars.

The disclosure illustration is generic and contains no operator or incident
information. Its article hero remains inside the existing embargo gate.

## Reproducing the direction

`generation-prompts.json` contains the shared prompt and the exact subject
prompt for each illustration. Concatenate `shared_prompt` with an image's
`subject` to reproduce its brief. Image generation is nondeterministic; a rerun
will produce a new interpretation rather than an identical file.
| `flexible-paxos` | Why a Smaller Paxos Write Quorum Makes Failover Harder |
| `leaderless-dependencies` | When Leaderless Consensus Has to Wait |
| `consensus-transaction-commit` | Who Can Decide a Transaction After the Coordinator Fails? |
| `distributed-snapshots` | Where the Missing Message Goes in a Distributed Snapshot |
| `invariant-confluence` | Which Writes Need Agreement? |
| `dag-consensus` | How a DAG Becomes an Ordered Log |
