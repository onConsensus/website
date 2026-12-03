#!/usr/bin/env ruby
# Preserve the association between a post revision and its OpenTimestamps proof.
# `sha256` describes today's Markdown; `proof_sha256` is the source digest
# carried by a proof. `proof_file_sha256` fingerprints the proof file itself.
# `ots info` reads that association offline. Only `ots verify` can establish a
# Bitcoin attestation. Merely having an .ots file establishes neither property.
# Requires a single writer per checkout: do not run this alongside ots upgrade
# or other proof edits. CI uses isolated checkouts and sequences these actions.

require 'digest'
require 'yaml'
require 'open3'
require 'time'
require 'date'
require 'fileutils'
require 'tempfile'
require 'optparse'

class TimestampBuilder
  HASH_PATTERN = /\A[0-9a-f]{64}\z/

  def initialize(root)
    @root = File.expand_path(root)
    @posts = File.join(@root, '_posts')
    @out = File.join(@root, 'timestamps')
    @data = File.join(@root, '_data', 'timestamps.yml')
    @meta = File.join(@root, '_data', 'timestamps-meta.yml')
    @ots = ENV.fetch('PATH', '').split(File::PATH_SEPARATOR).map do |dir|
      File.join(dir, 'ots')
    end.find { |path| File.file?(path) && File.executable?(path) }
    @stamped = 0
    @errors = []
  end

  def run
    FileUtils.mkdir_p(@out)
    FileUtils.mkdir_p(File.dirname(@data))
    prior = File.exist?(@data) ? YAML.safe_load(File.read(@data)) : {}
    prior = {} unless prior.is_a?(Hash)
    records = {}

    Dir[File.join(@posts, '*.md')].sort.each do |path|
      slug = File.basename(path, '.md').sub(/\A\d{4}-\d{2}-\d{2}-/, '')
      sha = Digest::SHA256.file(path).hexdigest
      previous = prior[slug].is_a?(Hash) ? prior[slug] : {}
      records[slug] = build_record(path, slug, sha, previous)
    end

    atomic_write(@data, records.sort.to_h.to_yaml)
    verified = records.values.count { |record| record['status'] == 'verified' }
    atomic_write(@meta, {
      'generated_at' => Time.now.utc.iso8601,
      'ots_available' => !@ots.nil?,
      'posts' => records.size,
      'stamped_now' => @stamped,
      'verified' => verified
    }.to_yaml)
    puts "[build_timestamps] #{records.size} posts; ots_available=#{!@ots.nil?}; " \
         "newly stamped=#{@stamped}; verified=#{verified}; errors=#{@errors.size}"
    @errors.empty?
  end

  private

  def valid_hash(value)
    value.is_a?(String) && HASH_PATTERN.match?(value.downcase) ? value.downcase : nil
  end

  def atomic_write(path, bytes)
    dir = File.dirname(path)
    FileUtils.mkdir_p(dir)
    Tempfile.create(['.timestamp-', '.tmp'], dir) do |temp|
      temp.binmode
      temp.chmod(0o644)
      temp.write(bytes)
      temp.flush
      temp.fsync
      File.rename(temp.path, path)
      # The file and its directory entry must be durable before an old proof
      # is removed. Failure here stops rotation, leaving the originals intact.
      File.open(dir, File::RDONLY) { |directory| directory.fsync }
    end
  end

  def inspect_proof(path)
    bytes = File.binread(path)
    output, result = Open3.capture2e(@ots, 'info', path)
    raise "proof changed during inspection: #{path}" unless File.binread(path) == bytes
    digest = output[/^File sha256 hash: ([0-9a-fA-F]{64})\s*$/, 1]
    {
      path: path, bytes: bytes, file_sha: Digest::SHA256.hexdigest(bytes),
      sha: result.success? ? valid_hash(digest) : nil,
      checked: result.success? && !valid_hash(digest).nil?
    }
  end

  def remembered_proof(path, previous)
    bytes = File.binread(path)
    file_sha = Digest::SHA256.hexdigest(bytes)
    # Explicit nil is meaningful: a prior inspection found no usable binding.
    # Never substitute the newly written source SHA on the next offline build.
    sha = if previous.key?('proof_sha256')
            valid_hash(previous['proof_sha256'])
          elsif previous['ots_present'] == true
            valid_hash(previous['sha256']) # migration from the legacy manifest
          end
    remembered_file_sha = valid_hash(previous['proof_file_sha256'])
    sha = nil if remembered_file_sha && remembered_file_sha != file_sha
    checked = !sha.nil? && previous['proof_hash_checked'] == true &&
              remembered_file_sha == file_sha
    { path: path, bytes: bytes, file_sha: file_sha, sha: sha, checked: checked }
  end

  def archive_proof(slug, proof)
    # A source digest can have several proof versions as calendars upgrade it.
    # Keep each distinct version instead of silently replacing an older proof.
    dir = File.join(@out, 'history', slug)
    destination = File.join(dir, "#{proof[:sha]}.ots")
    if File.exist?(destination) && File.binread(destination) != proof[:bytes]
      destination = File.join(dir, "#{proof[:sha]}-#{proof[:file_sha]}.ots")
    end
    if File.exist?(destination)
      raise "archive collision at #{destination}" unless File.binread(destination) == proof[:bytes]
    else
      atomic_write(destination, proof[:bytes])
    end
    raise "archive readback failed at #{destination}" unless File.binread(destination) == proof[:bytes]
    destination
  end

  def base_record(slug, sha)
    {
      'sha256' => sha,
      'proof_sha256' => nil,
      'proof_file_sha256' => nil,
      'proof_hash_checked' => false,
      'ots_path' => "/timestamps/#{slug}.ots",
      'ots_present' => false,
      'block_height' => nil,
      'attested_at' => nil,
      'status' => 'unstamped'
    }
  end

  def associate(record, proof)
    record['proof_sha256'] = proof[:sha]
    record['proof_file_sha256'] = proof[:file_sha]
    record['proof_hash_checked'] = proof[:checked]
    record['status'] = if proof[:sha].nil?
                         'unknown'
                       elsif proof[:sha] != record['sha256']
                         'stale'
                       elsif proof[:checked]
                         'pending'
                       else
                         'unknown'
                       end
  end

  def verify(proof_path, source_path)
    # OTS prints a date in the process timezone. UTC makes its meaning stable.
    output, result = Open3.capture2e({ 'TZ' => 'UTC' }, @ots, 'verify', proof_path, '-f', source_path)
    return nil unless result.success?
    match = output.match(/^Success! Bitcoin block ([1-9][0-9]*) attests existence as of (\d{4}-\d{2}-\d{2}) UTC\s*$/)
    return nil unless match
    [match[1].to_i, Date.iso8601(match[2]).iso8601]
  rescue Date::Error
    nil
  end

  def build_record(path, slug, sha, previous)
    record = base_record(slug, sha)
    canonical = "#{path}.ots"
    public_path = File.join(@out, "#{slug}.ots")
    paths = [canonical, public_path].select { |candidate| File.file?(candidate) }

    unless @ots
      # No stamping, deletion, or mirroring without an actual proof inspection.
      # The stored binding is reusable only for exactly the same proof bytes.
      unless paths.empty?
        proof = remembered_proof(paths.first, previous)
        associate(record, proof)
        record['ots_present'] = proof[:checked] && proof[:sha] == sha &&
                                File.file?(public_path) && File.binread(public_path) == proof[:bytes]
      end
      return record
    end

    proofs = paths.map { |candidate| inspect_proof(candidate) }
    if proofs.any? { |proof| !proof[:checked] }
      # An unreadable or unsupported proof is evidence to retain, not a reason
      # to overwrite it or to trust an older manifest's claimed association.
      proof = proofs.find { |candidate| !candidate[:checked] }
      associate(record, proof)
      record['status'] = 'invalid'
      warn "[build_timestamps] cannot read proof binding for #{slug}; existing files retained"
      return record
    end

    stale = proofs.select { |proof| proof[:sha] != sha }
    stale.each { |proof| archive_proof(slug, proof) }
    # Archive ALL variants before deleting either copy, then recheck snapshots.
    # These checks detect visible changes; they are not a cross-process lock.
    stale.each do |proof|
      raise "proof changed during archival: #{proof[:path]}" unless File.binread(proof[:path]) == proof[:bytes]
    end
    stale.each { |proof| File.unlink(proof[:path]) }

    current = proofs.find { |proof| proof[:sha] == sha }
    if !File.file?(canonical) && current
      atomic_write(canonical, current[:bytes])
    end

    unless File.file?(canonical)
      output, result = Open3.capture2e(@ots, 'stamp', path)
      unless result.success?
        warn "[build_timestamps] ots stamp failed for #{slug}: #{output.lines.last.to_s.strip}"
        # Even a failed command may leave a partial file. Retain it, but do not
        # publish it as a new proof until a later successful inspection.
        if File.file?(canonical)
          associate(record, inspect_proof(canonical))
          record['status'] = 'invalid'
        end
        return record
      end
      unless File.file?(canonical)
        warn "[build_timestamps] ots stamp produced no proof for #{slug}"
        return record
      end
      current = inspect_proof(canonical)
      associate(record, current)
      unless current[:checked] && current[:sha] == sha
        record['status'] = 'invalid' unless current[:checked]
        warn "[build_timestamps] newly stamped proof does not bind #{slug}; not published"
        return record
      end
      @stamped += 1
    else
      current = inspect_proof(canonical)
      associate(record, current)
      unless current[:checked] && current[:sha] == sha
        record['status'] = current[:checked] ? 'stale' : 'invalid'
        return record
      end
    end

    if File.file?(public_path) && File.binread(public_path) != current[:bytes]
      old_public = inspect_proof(public_path)
      raise "public proof became unreadable: #{public_path}" unless old_public[:checked]
      archive_proof(slug, old_public)
      raise "public proof changed during archival: #{public_path}" unless File.binread(public_path) == old_public[:bytes]
    end
    atomic_write(public_path, current[:bytes]) unless File.file?(public_path) && File.binread(public_path) == current[:bytes]
    record['ots_present'] = true

    if (verified = verify(canonical, path))
      record['block_height'], record['attested_at'] = verified
      record['status'] = 'verified'
    end
    raise "source changed during timestamp generation: #{path}" unless Digest::SHA256.file(path).hexdigest == sha
    record
  rescue SystemCallError, IOError, RuntimeError => error
    @errors << "#{slug}: #{error.message}"
    warn "[build_timestamps] #{@errors.last}"
    record['ots_present'] = false
    record['status'] = 'error'
    record['block_height'] = nil
    record['attested_at'] = nil
    record
  end
end

if $PROGRAM_NAME == __FILE__
  options = { root: File.expand_path('..', __dir__) }
  OptionParser.new do |parser|
    parser.on('--root PATH', 'Use a fixture or checkout root') { |value| options[:root] = value }
  end.parse!
  exit(TimestampBuilder.new(options[:root]).run ? 0 : 1)
end
