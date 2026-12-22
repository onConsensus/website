#!/usr/bin/env ruby
# Say whether `main` is inside the no-merge window of an embargo lift (#278).
#
#   merge_freeze.rb              exit 0: open; exit 3: frozen; any other code: the answer is unknown, do not push
#   merge_freeze.rb --self-test
#
# The window runs from 2 hours before to 1 hour after each `embargo_until` in
# _data/embargoes.yml, both ends included, as in .github/research-desk/embargo-lift.md.
# Bot writers run this immediately before each push to `main`. EMBARGO_NOW (UTC,
# e.g. 2026-12-15T14:00:00Z) replaces the wall clock, and EMBARGO_DATA_DIR the
# _data folder. An embargo set by block height only has no known time, so it
# opens no window. Standard library only.
require 'date'
require 'time'
require 'yaml'

BEFORE = 2 * 3600
AFTER = 3600
FROZEN = 3

# The records whose window holds NOW, as [[slug, lift time], ...].
def freezing(records, now)
  records.filter_map do |slug, record|
    value = record['embargo_until']
    next if value.nil?

    lift = value.is_a?(Time) ? value.utc : Time.iso8601(value.to_s).utc
    [slug, lift] if now >= lift - BEFORE && now <= lift + AFTER
  end
end

def self_test
  lift = Time.utc(2030, 1, 1, 12)
  records = { 'timed' => { 'embargo_until' => lift.iso8601 }, 'block' => { 'embargo_block' => 900_000 } }
  { 'T-2h-1s' => [-7201, false], 'T-2h' => [-7200, true], 'T' => [0, true],
    'T+1h' => [3600, true], 'T+1h+1s' => [3601, false] }.each do |label, (offset, expected)|
    [records, { 'timed' => { 'embargo_until' => lift } }].each do |data|
      found = !freezing(data, lift + offset).empty?
      abort "[merge_freeze] self-test FAIL #{label}: #{found}" unless found == expected
    end
  end
  begin
    freezing({ 'bad' => { 'embargo_until' => 'soon' } }, lift)
    abort '[merge_freeze] self-test FAIL an unreadable time was accepted'
  rescue ArgumentError
    puts '[merge_freeze] self-test passed: T-2h-1s, T-2h, T, T+1h, T+1h+1s, block-only and unreadable records'
  end
end

if $PROGRAM_NAME == __FILE__
  if ARGV == ['--self-test']
    self_test
    exit 0
  end
  abort 'usage: merge_freeze.rb [--self-test]' unless ARGV.empty?

  data_dir = ENV['EMBARGO_DATA_DIR'].to_s.empty? ? File.expand_path('../_data', __dir__) : ENV['EMBARGO_DATA_DIR']
  begin
    now = ENV['EMBARGO_NOW'].to_s.empty? ? Time.now.utc : Time.iso8601(ENV['EMBARGO_NOW']).utc
    records = YAML.safe_load(File.read(File.join(data_dir, 'embargoes.yml')), permitted_classes: [Date, Time]) || {}
    held = freezing(records, now)
  rescue ArgumentError, NoMethodError, TypeError, SystemCallError, Psych::Exception => error
    abort "[merge_freeze] cannot tell whether main is frozen: #{error.message.lines.first.to_s.strip}"
  end
  if held.empty?
    puts "[merge_freeze] main is open at #{now.iso8601}"
    exit 0
  end
  held.each do |slug, lift|
    puts "[merge_freeze] main is frozen at #{now.iso8601}: #{slug} lifts at #{lift.iso8601}; " \
         "the window ends at #{(lift + AFTER).iso8601}"
  end
  exit FROZEN
end
