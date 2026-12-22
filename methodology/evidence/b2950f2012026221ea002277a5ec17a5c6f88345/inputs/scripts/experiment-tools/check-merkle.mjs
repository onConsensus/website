import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

// Rebuild the root one tree level at a time. An unpaired rightmost node
// advances without consuming a sibling.
function verifyInclusion({ leaf, leafIndex, treeSize, siblings, root }) {
  if (!Number.isSafeInteger(treeSize) || !Number.isSafeInteger(leafIndex) ||
      leafIndex < 0 || leafIndex >= treeSize || root.length !== 32) {
    return false;
  }
  let current = createHash("sha256").update(Buffer.from([0])).update(leaf).digest();
  let position = leafIndex;
  let width = treeSize;
  let consumed = 0;
  while (width > 1) {
    const leftSibling = position % 2 === 1;
    if (leftSibling || position + 1 < width) {
      const sibling = siblings[consumed++];
      if (!sibling || sibling.length !== 32) return false;
      const hash = createHash("sha256").update(Buffer.from([1]));
      current = leftSibling
        ? hash.update(sibling).update(current).digest()
        : hash.update(current).update(sibling).digest();
    }
    width = Math.ceil(width / 2);
    position = Math.floor(position / 2);
  }
  return consumed === siblings.length && current.equals(root);
}

function bytes(hex) {
  if (typeof hex !== "string" || !/^(?:[a-f0-9]{2})*$/.test(hex)) {
    throw new Error("Expected an even-length, lowercase hexadecimal string");
  }
  return Buffer.from(hex, "hex");
}

async function main() {
  const { values } = parseArgs({ options: {
    vectors: { type: "string" }, verifier: { type: "string" }, help: { type: "boolean" },
  } });
  if (values.help) {
    console.log("node check-merkle.mjs [--vectors fixtures.json] [--verifier ./adapter.mjs]");
    console.log("Export verifyInclusion({ leaf, leafIndex, treeSize, siblings, root }) from the adapter. Return a boolean or Promise<boolean>. leaf, root and each sibling are Buffers.");
    return;
  }
  const source = values.vectors ?? new URL("./merkle-vectors.json", import.meta.url);
  const data = JSON.parse(await readFile(source, "utf8"));
  if (data.schema_version !== 1 || !Array.isArray(data.vectors) || !data.vectors.length) {
    throw new Error("Expected a nonempty version 1 vector file");
  }
  const verify = values.verifier
    ? (await import(pathToFileURL(resolve(values.verifier)).href)).verifyInclusion
    : verifyInclusion;
  if (typeof verify !== "function") throw new Error("Adapter must export verifyInclusion");
  let passed = 0;
  for (const vector of data.vectors) {
    if (typeof vector.expected !== "boolean") throw new Error("Expected a boolean verdict");
    const inputs = { leaf: bytes(vector.leaf_hex), leafIndex: vector.leaf_index,
      treeSize: vector.tree_size, siblings: vector.siblings_hex.map(bytes),
      root: bytes(vector.root_hex) };
    try {
      const actual = await verify(inputs);
      if (actual !== vector.expected) {
        console.error(`${vector.id}: expected ${vector.expected}, received ${String(actual)}`);
      } else {
        passed++;
      }
    } catch (error) {
      console.error(`${vector.id}: verifier threw ${error.message}`);
    }
  }
  console.log(`Merkle inclusion: ${passed}/${data.vectors.length} vectors passed`);
  if (passed !== data.vectors.length) process.exitCode = 1;
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
