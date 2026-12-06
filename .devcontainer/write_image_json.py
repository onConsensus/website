"""Write /etc/onconsensus/image.json: upstream image digests, runtime versions with licences, gems (B3, #128)."""
import json
import re
import subprocess
import sys

LICENCES = {'python': 'PSF-2.0', 'go': 'BSD-3-Clause', 'node': 'MIT', 'ruby': 'Ruby OR BSD-2-Clause', 'bundler': 'MIT'}


def output(*command):
    return subprocess.check_output(command, text=True, stderr=subprocess.STDOUT).strip()


def main(dockerfile, destination):
    upstream = []
    for line in open(dockerfile):
        match = re.match(r'FROM\s+(\S+?)@(sha256:[0-9a-f]{64})(?:\s+AS\s+(\S+))?\s*$', line.strip(), re.IGNORECASE)
        if line.strip().upper().startswith('FROM ') and not match:
            raise SystemExit(f'FROM without a digest: {line.strip()}')
        if match:
            upstream.append({'image': match.group(1), 'digest': match.group(2), 'stage': match.group(3) or 'final'})
    runtimes = {
        'python': output('python3', '--version').split()[1],
        'go': output('go', 'env', 'GOVERSION'),
        'node': output('node', '--version'),
        'ruby': output('ruby', '-e', 'print RUBY_VERSION'),
        'bundler': output('bundle', '--version').split()[-1],
    }
    gems = sorted(output('gem', 'list', '--no-verbose').splitlines())
    record = {'schema_version': 1, 'platform': 'linux/amd64', 'debian': output('cat', '/etc/debian_version'),
              'upstream_images': upstream,
              'runtimes': {name: {'version': version, 'licence': LICENCES[name]} for name, version in runtimes.items()},
              'gems': gems}
    import os
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    with open(destination, 'w') as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write('\n')


if __name__ == '__main__':
    main(*sys.argv[1:])
