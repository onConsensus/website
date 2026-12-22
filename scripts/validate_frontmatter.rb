#!/usr/bin/env ruby
# validate_frontmatter.rb — assert every collection file's frontmatter
# satisfies the contract documented in `_data/schemas.yml`.
#
# `_data/schemas.yml` is the single source of truth for *which fields
# are required* on each kind of content (posts, authors, series,
# lists). This script loads that file, then for every file in the
# corresponding collection, asserts:
#
#   1. Every key listed under `<kind>.required` is present and
#      non-empty.
#   2. Every required *and* optional field has a value of the type
#      the schema implies (see TYPES below for the explicit type map
#      covering every field name listed in schemas.yml).
#   3. Cross-references resolve (author → `_authors/`, section →
#      `_data/sections.yml`, series → `_series/`, list entry slug →
#      `_posts/`).
#
# When the schema and this script disagree on a *required* field, the
# schema wins — adding a field name under `required:` in schemas.yml
# automatically makes it a CI-blocking requirement here. The TYPES
# map below should be kept in sync when new fields are added to
# schemas.yml; CI runs `scripts/test_validator.rb` to flag drift.
#
# Exit codes
#   0  every file validates.
#   1  one or more files fail; details written to stderr.
#
# Optional CLI flag
#   --root <path>  validate a different root (used by the self-test
#                  fixture in scripts/test_validator.rb).
#
# Dependency-free — runs in pre-commit on the editor's machine and in
# CI without `bundle install`.

require 'yaml'
require 'date'
require 'time'

ROOT = if (idx = ARGV.index('--root'))
         ARGV[idx + 1]
       else
         File.expand_path('..', __dir__)
       end

# ---------------------------------------------------------------------------
# Schema source of truth
# ---------------------------------------------------------------------------

# Honour --root for both content trees and schema path so the
# fixture-based self-test (scripts/test_validator.rb) can substitute
# its own schema and exercise drift-detection in isolation.
SCHEMA_PATH = File.join(ROOT, '_data', 'schemas.yml')
SCHEMA = YAML.safe_load_file(SCHEMA_PATH, permitted_classes: [Date, Time])

def required_keys(kind)  ; (SCHEMA.dig(kind, 'required') || {}).keys end
def optional_keys(kind)  ; (SCHEMA.dig(kind, 'optional') || {}).keys end
def all_keys(kind)       ; required_keys(kind) + optional_keys(kind) end

# Explicit type map per kind. Every field name appearing in
# `_data/schemas.yml` MUST also appear here — the `test_validator.rb`
# fixture script asserts this drift-detection invariant. Type symbols:
#   :string, :nonempty_string, :int, :positive_int, :bool,
#   :date_or_time, :array_of_strings, :hash, :url
# Custom symbols (per kind) are handled inline:
#   :section_slug, :author_slug, :series_slug, :corrections,
#   :retracted, :disclosures, :author_links, :list_entries, :bundle,
#   :excerpt, :featured_image, :pgp_fingerprint.
TYPES = {
  'post' => {
    'title'                  => :nonempty_string,
    'author'                  => :author_slug,
    'date'                    => :date_or_time,
    'section'                 => :section_slug,
    'subtitle'                => :nonempty_string,
    'series'                  => :series_slug,
    'tags'                    => :array_of_strings,
    'excerpt'                 => :excerpt,
    'featured_image'          => :featured_image,
    'featured_caption'        => :nonempty_string,
    'image'                   => :nonempty_string,
    'reading_time_override'   => :positive_int,
    'canonical_url'           => :url,
    'license'                 => :nonempty_string,
    'pgp_signed'              => :bool,
    'featured'                => :bool,
    'block_height'            => :positive_int,
    'corrections'             => :corrections,
    'retracted'               => :retracted,
    'embargo_until'           => :date_or_time,
    'embargo_block'           => :positive_int,
    'intent_statement'        => :nonempty_string,
    'audio_override'          => :nonempty_string,
  },
  'author' => {
    'name'                    => :nonempty_string,
    'slug'                    => :nonempty_string,
    'editor'                  => :bool,
    'bio'                     => :nonempty_string,
    'avatar'                  => :nonempty_string,
    'pgp_fingerprint'         => :pgp_fingerprint,
    'joined_date'             => :date_or_time,
    'links'                   => :author_links,
    'disclosures'             => :disclosures,
  },
  'series' => {
    'title'                   => :nonempty_string,
    'slug'                    => :nonempty_string,
    'description'             => :nonempty_string,
    'editor'                  => :author_slug,
    'status'                  => :series_status,
    'cover'                   => :nonempty_string,
    'started'                 => :date_or_time,
  },
  'post_permaid' => {
    'permaid_seed'            => :nonempty_string,
  },
  'list' => {
    'title'                   => :nonempty_string,
    'slug'                    => :nonempty_string,
    'description'             => :nonempty_string,
    'curator'                 => :author_slug,
    'entries'                 => :list_entries,
    'last_revised'            => :date_or_time,
    'bundle'                  => :bundle,
  },
  # `paper_authors` is :array_of_strings, NOT :author_slug — these are the
  # external researchers who wrote the paper, and must never be resolved
  # against `_authors/`. Only `annotator` (who wrote our notes) is a desk slug.
  'paper' => {
    'title'                   => :nonempty_string,
    'slug'                    => :nonempty_string,
    'paper_authors'           => :array_of_strings,
    'venue'                   => :nonempty_string,
    'year'                    => :int,
    'paper_url'               => :url,
    'annotator'               => :author_slug,
    'deck'                    => :nonempty_string,
    'abstract'                => :nonempty_string,
    'doi'                     => :nonempty_string,
    'arxiv'                   => :nonempty_string,
    'pdf_url'                 => :url,
    'key_results'             => :array_of_strings,
    'tags'                    => :array_of_strings,
    'annotated'               => :date_or_time,
    'math'                    => :bool,
  },
}

# ---------------------------------------------------------------------------
# Reference data (resolved at process start)
# ---------------------------------------------------------------------------

def load_reference(root)
  yaml = YAML.safe_load_file(File.join(root, '_data', 'sections.yml'))
  sections = yaml.is_a?(Array) ? yaml.map { |s| s['slug'] } : []
  {
    sections: sections,
    authors:  Dir[File.join(root, '_authors', '*.md')].map { |p| File.basename(p, '.md') },
    series:   Dir[File.join(root, '_series',  '*.md')].map { |p| File.basename(p, '.md') },
    posts:    Dir[File.join(root, '_posts',   '*.md')].map { |p| File.basename(p, '.md').sub(/^\d{4}-\d{2}-\d{2}-/, '') }
  }
end

REF = load_reference(ROOT)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_frontmatter(path)
  body = File.binread(path)
  return [nil, 'no frontmatter (file does not start with `---`)'] unless body.start_with?('---')
  fm_end = body.index("\n---", 3)
  return [nil, 'unterminated frontmatter (missing closing `---`)'] unless fm_end
  fm = YAML.safe_load(body[4..fm_end], permitted_classes: [Time, Date])
  [fm.is_a?(Hash) ? fm : {}, nil, body[(fm_end + 4)..]]
rescue Psych::SyntaxError => e
  [nil, "YAML syntax error: #{e.message}"]
end

def relpath(path)  ; path.sub("#{ROOT}/", '') end

def date_or_time?(v)
  return true if v.is_a?(Date) || v.is_a?(Time)
  return false unless v.is_a?(String)
  Time.parse(v); true
rescue ArgumentError
  false
end

def url?(v)
  v.is_a?(String) && v.match?(/\Ahttps?:\/\/\S+\z/)
end

# ---------------------------------------------------------------------------
# Per-type validators
# ---------------------------------------------------------------------------

# An opening result marker with either quote style, or its closing tag.
EXCERPT_MARKER = %r{<span data-result=(?:"[^"<>]*"|'[^'<>]*')>|</span>}

def check_type(kind, key, val, errors, file)
  type = TYPES.dig(kind, key)
  unless type
    errors << "[#{file}] field `#{key}` is not in the type map for `#{kind}` " \
              "— add it to TYPES in scripts/validate_frontmatter.rb (or remove " \
              "from _data/schemas.yml)"
    return
  end

  case type
  when :string
    err(errors, file, key, 'must be a string') unless val.is_a?(String)
  when :nonempty_string
    err(errors, file, key, 'must be a non-empty string') unless val.is_a?(String) && !val.strip.empty?
  when :int
    err(errors, file, key, 'must be an integer') unless val.is_a?(Integer)
  when :positive_int
    err(errors, file, key, 'must be a positive integer') unless val.is_a?(Integer) && val >= 1
  when :bool
    err(errors, file, key, 'must be true or false') unless [true, false].include?(val)
  when :date_or_time
    err(errors, file, key, "does not parse as a date/time: #{val.inspect}") unless date_or_time?(val)
  when :url
    err(errors, file, key, 'must be an http(s) URL') unless url?(val)
  when :array_of_strings
    unless val.is_a?(Array) && val.all? { |x| x.is_a?(String) && !x.strip.empty? }
      err(errors, file, key, 'must be an array of non-empty strings')
    end
  when :hash
    err(errors, file, key, 'must be a map') unless val.is_a?(Hash)

  when :section_slug
    if val.is_a?(String) && !REF[:sections].include?(val)
      err(errors, file, key, "references unknown section `#{val}` (not in _data/sections.yml)")
    elsif !val.is_a?(String)
      err(errors, file, key, 'must be a section slug string')
    end
  when :author_slug
    if val.is_a?(String) && !REF[:authors].include?(val)
      err(errors, file, key, "references unknown author slug `#{val}` (no file at _authors/#{val}.md)")
    elsif !val.is_a?(String)
      err(errors, file, key, 'must be an author slug string')
    end
  when :series_slug
    if val.is_a?(String) && !REF[:series].include?(val)
      err(errors, file, key, "references unknown series slug `#{val}` (no file at _series/#{val}.md)")
    elsif !val.is_a?(String)
      err(errors, file, key, 'must be a series slug string')
    end
  when :series_status
    err(errors, file, key, "must be `open` or `closed` (got `#{val}`)") unless %w[open closed].include?(val)

  when :corrections
    unless val.is_a?(Array) && val.all? { |c| c.is_a?(Hash) && date_or_time?(c['date']) && c['note'].is_a?(String) && !c['note'].strip.empty? }
      err(errors, file, key, 'must be an array of `{date, note}` maps with parseable date and non-empty note')
    end
  when :retracted
    unless val.is_a?(Hash) && date_or_time?(val['date']) && val['reason'].is_a?(String) && !val['reason'].strip.empty?
      err(errors, file, key, 'must be a `{date, reason}` map')
    end

  when :author_links
    unless val.is_a?(Hash)
      err(errors, file, key, 'must be a map of {provider: url}')
    else
      val.each do |provider, link|
        if provider == 'nostr'
          unless link.is_a?(String) && link.match?(/\Anpub1[a-z0-9]+\z/)
            err(errors, file, "#{key}.nostr", "must be an `npub1…` bech32 string; got #{link.inspect}")
          end
        else
          unless url?(link)
            err(errors, file, "#{key}.#{provider}", "must be an http(s) URL; got #{link.inspect}")
          end
        end
      end
    end

  when :excerpt
    if !val.is_a?(String) || val.strip.empty?
      err(errors, file, key, 'must be a non-empty string')
    else
      # Result markers (#124) are the only markup allowed. The 300 cap applies
      # to what readers see: cards, feeds and the meta description strip tags.
      visible = val.gsub(EXCERPT_MARKER, '')
      if (tag = visible[/<[^>]*>?/])
        err(errors, file, key, "may contain only <span data-result=\"…\"> markup; found #{tag.inspect}")
      elsif visible.length > 300
        err(errors, file, key, "is #{visible.length} visible characters; cap is 300 (truncates badly in cards/feeds)")
      end
    end

  when :featured_image
    if !val.is_a?(String) || val.strip.empty?
      err(errors, file, key, 'must be a non-empty string path under `/images/`')
    else
      rel = val.start_with?('/') ? val[1..] : val
      disk = File.join(ROOT, rel)
      unless File.file?(disk)
        err(errors, file, key, "references missing file `#{val}` (looked for #{relpath(disk)})")
      end
    end

  when :pgp_fingerprint
    if !val.is_a?(String) || val.strip.empty?
      err(errors, file, key, 'must be a non-empty string')
    else
      compact = val.gsub(/\s+/, '')
      unless compact.match?(/\A[0-9A-Fa-f]{40}\z/)
        err(errors, file, key, "must be a 40-hex-character fingerprint (whitespace allowed); got #{val.inspect}")
      end
    end
  when :disclosures
    unless val.is_a?(Hash)
      err(errors, file, key, 'must be a map')
    else
      err(errors, file, "#{key}.employer", 'must be a non-empty string') if val.key?('employer') && !(val['employer'].is_a?(String) && !val['employer'].strip.empty?)
      %w[holdings grants advisory paid_writing recusals].each do |k|
        next unless val.key?(k)
        unless val[k].is_a?(Array) && val[k].all? { |x| x.is_a?(String) && !x.strip.empty? }
          err(errors, file, "#{key}.#{k}", 'must be an array of non-empty strings')
        end
      end
      if val.key?('last_reviewed') && !date_or_time?(val['last_reviewed'])
        err(errors, file, "#{key}.last_reviewed", 'does not parse as a date')
      end
    end

  when :list_entries
    unless val.is_a?(Array) && !val.empty?
      err(errors, file, key, 'must be a non-empty array')
    else
      val.each_with_index do |e, i|
        unless e.is_a?(Hash) && e['slug'].is_a?(String) && !e['slug'].strip.empty?
          err(errors, file, "#{key}[#{i}]", 'is missing `slug`')
          next
        end
        unless REF[:posts].include?(e['slug'])
          err(errors, file, "#{key}[#{i}].slug", "`#{e['slug']}` does not match any post in _posts/")
        end
        if e.key?('annotation') && !(e['annotation'].is_a?(String))
          err(errors, file, "#{key}[#{i}].annotation", 'must be a string')
        end
      end
    end
  when :bundle
    unless val.is_a?(Hash)
      err(errors, file, key, 'must be a `{pdf, epub}` map')
    else
      %w[pdf epub].each do |fmt|
        next unless val.key?(fmt)
        v = val[fmt]
        unless v.is_a?(String) # empty string allowed = "pending"
          err(errors, file, "#{key}.#{fmt}", 'must be a string (empty = pending)')
        end
      end
    end
  end
end

def err(errors, file, key, msg)
  errors << "[#{file}] field `#{key}` #{msg}"
end

# ---------------------------------------------------------------------------
# Per-file validation
# ---------------------------------------------------------------------------

def validate_file(kind, path, errors)
  rel = relpath(path)
  fm, e, body = parse_frontmatter(path)
  if e
    errors << "[#{rel}] #{e}"
    return
  end

  # A citation can stand alone. A reading guide retains its desk byline and deck.
  required = required_keys(kind)
  if kind == 'paper' && (!body.strip.empty? || fm['key_results'] || fm['annotated'] || fm['annotator'])
    required += %w[annotator deck]
  end

  # 1. Required-field presence.
  required.each do |k|
    v = fm[k]
    if v.nil?
      errors << "[#{rel}] required field `#{k}` is missing for this #{kind}"
    elsif v.is_a?(String) && v.strip.empty?
      errors << "[#{rel}] required field `#{k}` is an empty string (per _data/schemas.yml)"
    elsif (v.is_a?(Array) || v.is_a?(Hash)) && v.empty?
      errors << "[#{rel}] required field `#{k}` is empty (per _data/schemas.yml)"
    end
  end

  # 2. Type checks for every schema-listed field that is present.
  all_keys(kind).each do |k|
    next unless fm.key?(k)
    next if fm[k].nil? # absence handled above
    check_type(kind, k, fm[k], errors, rel)
  end

  if kind == 'post'
    all_keys('post_permaid').each { |k| check_type('post_permaid', k, fm[k], errors, rel) if fm.key?(k) }
  end

  # 3. Cross-field invariants. featured_image requires featured_caption
  #    (an image without alt-text/credit is an editorial regression).
  if kind == 'post' && fm['featured_image'].is_a?(String) && !fm['featured_image'].strip.empty?
    cap = fm['featured_caption']
    if !cap.is_a?(String) || cap.strip.empty?
      errors << "[#{rel}] field `featured_caption` is required when `featured_image` is set"
    end
  end

  # 3b. An embargoed post sets its own summary. jekyll-seo-tag and
  #     _includes/jsonld.html run outside the embargo gate; without an
  #     explicit `excerpt:` (or `description:`) they take Jekyll's automatic
  #     excerpt, the first body paragraph, and publish it in the sealed page's
  #     meta, Open Graph and JSON-LD descriptions. scripts/assert_embargo.rb
  #     checks the built page as well.
  if kind == 'post' && (fm.key?('embargo_until') || fm.key?('embargo_block'))
    summary = %w[excerpt description].any? { |k| fm[k].is_a?(String) && !fm[k].strip.empty? }
    unless summary
      errors << "[#{rel}] an embargoed post (embargo_until/embargo_block) needs `excerpt:` or `description:`, " \
                'or its first paragraph leaks into the seal page metadata'
    end
  end

  # 4. Slug ↔ filename coupling for non-post collections.
  if %w[author series list paper].include?(kind) && fm['slug'].is_a?(String) && fm['slug'] != File.basename(path, '.md')
    errors << "[#{rel}] field `slug` (`#{fm['slug']}`) must equal the filename (`#{File.basename(path, '.md')}`)"
  end
end

# ---------------------------------------------------------------------------
# Drift detection: every schema field name has a TYPES entry.
# ---------------------------------------------------------------------------

def detect_schema_drift(errors)
  %w[post post_permaid author series list paper].each do |kind|
    schema_fields = (required_keys(kind) + optional_keys(kind)).uniq
    type_fields   = (TYPES[kind] || {}).keys
    (schema_fields - type_fields).each do |missing|
      errors << "[scripts/validate_frontmatter.rb] schema drift: `#{kind}.#{missing}` is in _data/schemas.yml but missing from TYPES map"
    end
  end
end

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def run
  errors = []
  detect_schema_drift(errors)

  Dir[File.join(ROOT, '_posts',   '*.md')].sort.each { |p| validate_file('post',   p, errors) }
  Dir[File.join(ROOT, '_authors', '*.md')].sort.each { |p| validate_file('author', p, errors) }
  Dir[File.join(ROOT, '_series',  '*.md')].sort.each { |p| validate_file('series', p, errors) }
  Dir[File.join(ROOT, '_lists',   '*.md')].sort.each { |p| validate_file('list',   p, errors) }
  Dir[File.join(ROOT, '_papers',  '*.md')].sort.each { |p| validate_file('paper',  p, errors) }

  if errors.empty?
    puts "[validate_frontmatter] ok — " \
         "#{REF[:posts].size} posts, #{REF[:authors].size} authors, " \
         "#{REF[:series].size} series, #{Dir[File.join(ROOT, '_lists', '*.md')].size} lists, " \
         "#{Dir[File.join(ROOT, '_papers', '*.md')].size} papers " \
         "(schema source: _data/schemas.yml; required: " \
         "post=#{required_keys('post').size}, author=#{required_keys('author').size}, " \
         "series=#{required_keys('series').size}, list=#{required_keys('list').size}, " \
         "paper=#{required_keys('paper').size})"
    return 0
  else
    warn "[validate_frontmatter] FAIL — #{errors.size} issue(s):"
    errors.each { |e| warn "  · #{e}" }
    return 1
  end
end

exit(run) if $PROGRAM_NAME == __FILE__
