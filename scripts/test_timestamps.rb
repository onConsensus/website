#!/usr/bin/env ruby
# Regression tests for revision/proof association and lossless proof rotation.
# Uses only Ruby's standard library and a deliberately fake OTS executable.
# No network, Bitcoin node, real stamping, or cryptographic claims are involved.

require 'digest'
require 'fileutils'
require 'json'
require 'open3'
require 'rbconfig'
require 'tmpdir'
require 'yaml'

SCRIPT = File.expand_path('build_timestamps.rb', __dir__)

class TimestampFixture
  attr_reader :root, :source, :canonical, :public_path, :sha, :original_source

  def initialize(root)
    @root = root
    @source = File.join(root, '_posts', '2026-01-01-example.md')
    @canonical = "#{@source}.ots"
    @public_path = File.join(root, 'timestamps', 'example.ots')
    @bin = File.join(root, 'bin')
    FileUtils.mkdir_p([File.dirname(@source), File.dirname(@public_path), @bin, File.join(root, '_data')])
    @original_source = "---\ntitle: Example\nembargo_until: 2026-12-15T14:00:00Z\n---\nCurrent revision.\n"
    File.binwrite(@source, @original_source)
    @sha = Digest::SHA256.hexdigest(@original_source)
    # The timestamp builder has no authority to change a source or embargo seal.
    File.write(File.join(root, '_data', 'embargoes.yml'), "immutable seal fixture\n")
  end

  def proof(path, digest, variant = 'pending')
    bytes = JSON.generate('sha' => digest, 'variant' => variant)
    File.binwrite(path, bytes)
    bytes
  end

  def prior(record)
    File.write(File.join(@root, '_data', 'timestamps.yml'), { 'example' => record }.to_yaml)
  end

  def record
    YAML.safe_load(File.read(File.join(@root, '_data', 'timestamps.yml'))).fetch('example')
  end

  def history
    Dir[File.join(@root, 'timestamps', 'history', 'example', '*.ots')].sort
  end

  def commands
    path = File.join(@root, 'calls.log')
    File.exist?(path) ? File.readlines(path).map(&:strip) : []
  end

  def install_ots
    path = File.join(@bin, 'ots')
    File.write(path, "#!#{RbConfig.ruby}\n" + <<~'FAKE')
      require 'json'
      require 'digest'
      File.open(ENV.fetch('FAKE_OTS_LOG'), 'a') { |file| file.puts(ARGV.join(' ')) }
      command = ARGV.shift
      case command
      when 'info'
        begin
          proof = JSON.parse(File.binread(ARGV.fetch(0)))
          abort 'Invalid timestamp file' unless proof['sha'].is_a?(String)
          puts "File sha256 hash: #{proof['sha']}"
          puts 'Timestamp:'
          puts 'verify PendingAttestation(example.invalid)'
          exit(ENV['FAKE_INFO'] == 'nonzero' ? 1 : 0)
        rescue JSON::ParserError
          abort 'Invalid timestamp file'
        end
      when 'stamp'
        source = ARGV.fetch(0)
        mode = ENV.fetch('FAKE_STAMP', 'success')
        abort 'calendar unavailable' if mode == 'failure'
        exit 0 if mode == 'missing'
        if mode == 'corrupt'
          File.binwrite("#{source}.ots", 'corrupt partial timestamp')
        else
          digest = mode == 'wrong_hash' ? ('0' * 64) : Digest::SHA256.file(source).hexdigest
          File.binwrite("#{source}.ots", JSON.generate('sha' => digest, 'variant' => 'new'))
        end
        exit 0
      when 'verify'
        proof = JSON.parse(File.binread(ARGV.fetch(0)))
        source = ARGV.fetch(ARGV.index('-f') + 1)
        abort 'File does not match original!' unless proof['sha'] == Digest::SHA256.file(source).hexdigest
        case ENV.fetch('FAKE_VERIFY', 'pending')
        when 'success'
          warn 'Success! Bitcoin block 900000 attests existence as of 2026-12-03 UTC'
          exit 0
        when 'nonzero_success'
          warn 'Success! Bitcoin block 900000 attests existence as of 2026-12-03 UTC'
          exit 1
        when 'misleading'
          warn 'Not checking Bitcoin attestation; Bitcoin disabled'
          warn 'To verify manually, check that Bitcoin block 900000 has merkleroot deadbeef'
          exit 0
        else
          warn 'Pending confirmation in Bitcoin blockchain'
          exit 1
        end
      else
        abort "unsupported fake command: #{command}"
      end
    FAKE
    File.chmod(0o755, path)
  end

  def run(cli: false, env: {})
    install_ots if cli
    FileUtils.rm_f(File.join(@bin, 'ots')) unless cli
    output, status = Open3.capture2e({ 'PATH' => @bin, 'FAKE_OTS_LOG' => File.join(@root, 'calls.log') }.merge(env),
                                    RbConfig.ruby, SCRIPT, '--root', @root)
    raise "source changed: #{output}" unless File.binread(@source) == @original_source
    raise 'embargo seal changed' unless File.read(File.join(@root, '_data', 'embargoes.yml')) == "immutable seal fixture\n"
    [status.exitstatus, output]
  end
end

class TimestampAssertionFailure < StandardError; end

def check(condition, description)
  raise TimestampAssertionFailure, description unless condition
end

def expect_ok(result)
  check(result[0] == 0, "builder failed: #{result[1]}")
end

cases = []

cases << ['no CLI and no proof remains unstamped', lambda do |f|
  expect_ok(f.run)
  check(f.record['sha256'] == f.sha, 'current source hash missing')
  check(f.record['status'] == 'unstamped', 'missing proof was not unstamped')
  check(f.record['proof_sha256'].nil? && !f.record['ots_present'], 'missing proof was advertised')
end]

cases << ['legacy stale binding survives repeated builds without CLI', lambda do |f|
  old_sha = Digest::SHA256.hexdigest('old source')
  canonical = f.proof(f.canonical, old_sha, 'canonical old')
  public_bytes = f.proof(f.public_path, old_sha, 'public old')
  f.prior('sha256' => old_sha, 'ots_present' => true, 'status' => 'pending')
  2.times do
    expect_ok(f.run)
    check(f.record['sha256'] == f.sha && f.record['proof_sha256'] == old_sha, 'old proof hash was replaced by current source hash')
    check(f.record['status'] == 'stale' && !f.record['ots_present'], 'stale proof was advertised as current')
    check(File.binread(f.canonical) == canonical && File.binread(f.public_path) == public_bytes, 'offline build changed old proofs')
  end
end]

cases << ['unknown proof stays unknown on repeated offline builds', lambda do |f|
  File.binwrite(f.canonical, 'unreadable proof')
  File.binwrite(f.public_path, 'unreadable proof')
  2.times do
    expect_ok(f.run)
    check(f.record['status'] == 'unknown' && f.record['proof_sha256'].nil?, 'unknown binding acquired the source hash')
    check(!f.record['ots_present'], 'unknown proof was offered for download')
  end
end]

cases << ['a legacy matching source digest alone does not validate proof bytes', lambda do |f|
  f.proof(f.canonical, f.sha)
  f.proof(f.public_path, f.sha)
  f.prior('sha256' => f.sha, 'ots_present' => true)
  expect_ok(f.run)
  check(f.record['proof_sha256'] == f.sha, 'migration lost its recorded digest')
  check(!f.record['proof_hash_checked'] && !f.record['ots_present'], 'legacy manifest alone validated a current proof')
end]

cases << ['actual OTS digest overrides a misleading manifest and archives both variants', lambda do |f|
  old_sha = Digest::SHA256.hexdigest('previous revision')
  canonical = f.proof(f.canonical, old_sha, 'canonical receipt')
  public_bytes = f.proof(f.public_path, old_sha, 'upgraded public receipt')
  f.prior('sha256' => f.sha, 'ots_present' => true, 'status' => 'pending')
  expect_ok(f.run(cli: true))
  check(f.record['proof_sha256'] == f.sha && f.record['proof_hash_checked'], 'new proof was not inspected against current source')
  check(f.record['ots_present'] && f.record['status'] == 'pending', 'new matching proof was not published honestly')
  check(f.history.any? { |path| File.basename(path) == "#{old_sha}.ots" }, 'hash-named historical proof missing')
  check(f.history.map { |path| File.binread(path) }.sort == [canonical, public_bytes].sort, 'a distinct historical proof version was lost')
  check(File.binread(f.canonical) == File.binread(f.public_path), 'public proof is not the canonical proof')
  check(f.commands.count { |command| command.start_with?('stamp ') } == 1, 'revision was not stamped exactly once')
end]

cases << ['corrupt existing proof blocks overwrite and ignores remembered digest', lambda do |f|
  File.binwrite(f.canonical, 'corrupt proof')
  File.binwrite(f.public_path, 'corrupt proof')
  f.prior('sha256' => f.sha, 'proof_sha256' => f.sha, 'ots_present' => true)
  expect_ok(f.run(cli: true))
  check(f.record['status'] == 'invalid' && !f.record['ots_present'] && f.record['proof_sha256'].nil?, 'corrupt proof used a manifest fallback')
  check(File.binread(f.canonical) == 'corrupt proof' && File.binread(f.public_path) == 'corrupt proof', 'corrupt evidence overwritten')
  check(f.commands.none? { |command| command.start_with?('stamp ') }, 'corrupt existing proof was silently replaced')
end]

cases << ['nonzero info command cannot establish a digest even when its text looks valid', lambda do |f|
  f.proof(f.canonical, f.sha)
  f.proof(f.public_path, f.sha)
  expect_ok(f.run(cli: true, env: { 'FAKE_INFO' => 'nonzero' }))
  check(f.record['status'] == 'invalid' && f.record['proof_sha256'].nil? && !f.record['ots_present'], 'failed info command was trusted')
end]

cases << ['a newly stamped wrong digest is never published', lambda do |f|
  old_sha = Digest::SHA256.hexdigest('old text')
  old = f.proof(f.canonical, old_sha)
  f.proof(f.public_path, old_sha)
  expect_ok(f.run(cli: true, env: { 'FAKE_STAMP' => 'wrong_hash' }))
  check(f.record['status'] == 'stale' && !f.record['ots_present'], 'wrong new proof advertised as current')
  check(!File.exist?(f.public_path), 'wrong proof copied to public path')
  check(f.history.any? { |path| File.binread(path) == old }, 'old proof lost when new proof had wrong digest')
end]

cases << ['stamp failure preserves the archived proof and reports no current proof', lambda do |f|
  old_sha = Digest::SHA256.hexdigest('old revision')
  old = f.proof(f.canonical, old_sha)
  f.proof(f.public_path, old_sha)
  expect_ok(f.run(cli: true, env: { 'FAKE_STAMP' => 'failure' }))
  check(f.record['status'] == 'unstamped' && !f.record['ots_present'], 'failed stamp produced a current proof claim')
  check(f.history.any? { |path| File.binread(path) == old }, 'failed stamp destroyed historical evidence')
end]

cases << ['successful stamp without a file, or with a corrupt file, is not sufficient', lambda do |f|
  expect_ok(f.run(cli: true, env: { 'FAKE_STAMP' => 'missing' }))
  check(f.record['status'] == 'unstamped' && !f.record['ots_present'], 'missing output accepted as a proof')
  expect_ok(f.run(cli: true, env: { 'FAKE_STAMP' => 'corrupt' }))
  check(f.record['status'] == 'invalid' && !f.record['ots_present'], 'corrupt stamp output accepted')
end]

cases << ['archive failure leaves both original proof files intact and fails the build', lambda do |f|
  old_sha = Digest::SHA256.hexdigest('earlier text')
  canonical = f.proof(f.canonical, old_sha, 'canonical')
  public_bytes = f.proof(f.public_path, old_sha, 'public')
  File.write(File.join(f.root, 'timestamps', 'history'), 'blocks the archive directory')
  result = f.run(cli: true)
  check(result[0] != 0, 'archive failure was silently accepted')
  check(File.binread(f.canonical) == canonical && File.binread(f.public_path) == public_bytes, 'original removed before a durable archive existed')
  check(f.record['status'] == 'error' && !f.record['ots_present'], 'archive failure advertised a current proof')
  check(f.commands.none? { |command| command.start_with?('stamp ') }, 'archive failure still attempted restamping')
end]

cases << ['a valid public-only proof is recovered without a new stamp', lambda do |f|
  old = f.proof(f.public_path, f.sha, 'public only')
  expect_ok(f.run(cli: true))
  check(File.binread(f.canonical) == old, 'public proof was not recovered')
  check(f.record['ots_present'], 'recovered matching proof is missing')
  check(f.commands.none? { |command| command.start_with?('stamp ') }, 'public-only proof was unnecessarily restamped')
end]

cases << ['an upgraded public proof is preserved when canonical bytes replace it', lambda do |f|
  canonical = f.proof(f.canonical, f.sha, 'canonical version')
  public_bytes = f.proof(f.public_path, f.sha, 'different public version')
  expect_ok(f.run(cli: true))
  check(File.binread(f.public_path) == canonical, 'public mirror did not update')
  check(f.history.any? { |path| File.binread(path) == public_bytes }, 'previous proof variant disappeared')
end]

cases << ['verified status requires both successful exit and actual Bitcoin success output', lambda do |f|
  f.proof(f.canonical, f.sha)
  f.proof(f.public_path, f.sha)
  %w[misleading nonzero_success pending].each do |mode|
    expect_ok(f.run(cli: true, env: { 'FAKE_VERIFY' => mode }))
    check(f.record['status'] == 'pending' && f.record['block_height'].nil? && f.record['attested_at'].nil?, "#{mode} became verified")
  end
  expect_ok(f.run(cli: true, env: { 'FAKE_VERIFY' => 'success' }))
  check(f.record['status'] == 'verified' && f.record['block_height'] == 900000, 'real success output was not recognized')
  check(f.record['attested_at'] == '2026-12-03', 'date-only result implied an invented precise time')
end]

cases << ['offline reuse requires unchanged inspected proof bytes and does not reassert verification', lambda do |f|
  f.proof(f.canonical, f.sha)
  f.proof(f.public_path, f.sha)
  expect_ok(f.run(cli: true, env: { 'FAKE_VERIFY' => 'success' }))
  expect_ok(f.run)
  check(f.record['status'] == 'pending' && f.record['ots_present'], 'unchanged inspected binding was lost or falsely reverified')
  f.proof(f.canonical, f.sha, 'uninspected replacement')
  expect_ok(f.run)
  check(f.record['status'] == 'unknown' && !f.record['ots_present'] && f.record['proof_sha256'].nil?, 'changed bytes inherited a previous proof association')
end]

failures = []
cases.each do |name, body|
  begin
    Dir.mktmpdir('onconsensus-timestamps-') { |dir| body.call(TimestampFixture.new(dir)) }
    puts "  PASS #{name}"
  rescue StandardError => error
    failures << name
    warn "  FAIL #{name}: #{error.class}: #{error.message}"
  end
end

puts "[test_timestamps] #{cases.length - failures.length}/#{cases.length} scenarios passed"
exit(failures.empty? ? 0 : 1)
