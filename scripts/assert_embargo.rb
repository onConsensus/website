#!/usr/bin/env ruby
# After Jekyll builds, check embargo page slots and actual feed/search entries.
# A related-reading link in another article is not an entry for the sealed post.
# Both root Atom paths are required: jekyll-feed otherwise generates /feed.xml
# independently of the custom /atom.xml template.
# With --downloads (after the PDFs and EPUBs are rendered), a sealed body must
# not appear in any PDF, EPUB or HTML edition, and a lifted post must appear in
# its month edition and list bundles; --gate-state adds the edition gate's
# withheld posts to the text that must be absent (#282).

require 'yaml'
require 'time'
require 'date'
require 'json'
require 'uri'
require 'rexml/document'
require 'cgi'
require 'open3'
require 'zlib'

module EmbargoEntries
  module_function

  def post_identity?(value, slug)
    return false unless value.is_a?(String)
    value = value.strip
    return true if value == slug
    path = URI.parse(value).path.to_s
    path = URI::DEFAULT_PARSER.unescape(path)
    # Query strings and fragments are not part of URI#path. Accept both Jekyll
    # permalink forms, including a configured base path, without substring
    # matches against similarly named posts or links inside another entry.
    /(?:\A|\/)feed\/#{Regexp.escape(slug)}(?:\.html)?\/?\z/.match?(path)
  rescue URI::InvalidURIError, ArgumentError
    false
  end

  def direct_children(element, name)
    children = []
    element.each_element { |child| children << child if child.name == name }
    children
  end

  def xml_identities(body)
    document = REXML::Document.new(body)
    root = document.root
    raise ArgumentError, 'XML document has no root element' unless root
    entries, fields = case root.name
                      when 'feed'
                        [direct_children(root, 'entry'), %w[id link]]
                      when 'rss'
                        channel = direct_children(root, 'channel').first
                        raise ArgumentError, 'RSS feed has no channel' unless channel
                        [direct_children(channel, 'item'), %w[guid id link]]
                      else
                        raise ArgumentError, "expected an Atom or RSS feed, found #{root.name}"
                      end
    entries.map do |entry|
      identities = []
      entry.each_element do |child|
        next unless fields.include?(child.name)
        if root.name == 'feed' && child.name == 'link'
          next unless [nil, '', 'alternate'].include?(child.attributes['rel'])
          identities << child.attributes['href']
        else
          identities << child.text
        end
      end
      identities = identities.select { |value| value.is_a?(String) && !value.strip.empty? }
      raise ArgumentError, 'feed entry has no usable identity' if identities.empty?
      identities
    end.flatten
  end

  def json_identities(body, search: false)
    document = JSON.parse(body)
    items = search ? document : (document.is_a?(Hash) ? document['items'] : nil)
    raise ArgumentError, 'expected an array of search records or feed items' unless items.is_a?(Array)
    items.map do |item|
      raise ArgumentError, 'entry must be a JSON object' unless item.is_a?(Hash)
      identities = (search ? [item['url']] : [item['id'], item['url']]).select do |value|
        value.is_a?(String) && !value.strip.empty?
      end
      raise ArgumentError, 'JSON entry has no usable identity' if identities.empty?
      identities
    end.flatten
  end

  def read_surface(site, name)
    path = File.join(site, name)
    raise ArgumentError, 'required surface is missing' unless File.file?(path)
    body = File.read(path)
    name.end_with?('.xml') ? xml_identities(body) : json_identities(body, search: name == 'search.json')
  end

  # Descriptions a page hands to search engines and social cards: the meta
  # description, og:description, twitter:description and every JSON-LD
  # `description`. jekyll-seo-tag and _includes/jsonld.html emit these
  # outside the embargo gate, so a sealed page must not take them from the body.
  def page_descriptions(html)
    found = []
    html.scan(/<meta\s[^>]*>/i) do |tag|
      key = tag[/\b(?:name|property)\s*=\s*["']([^"']+)["']/i, 1].to_s.downcase
      next unless %w[description og:description twitter:description].include?(key)
      found << CGI.unescapeHTML(tag[/\bcontent\s*=\s*"([^"]*)"/i, 1] || tag[/\bcontent\s*=\s*'([^']*)'/i, 1] || '')
    end
    html.scan(%r{<script[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>}im) do |(body)|
      begin
        collect_descriptions(JSON.parse(body), found)
      rescue JSON::ParserError
        found << body
      end
    end
    found
  end

  def collect_descriptions(value, found)
    case value
    when Hash
      value.each { |key, item| key == 'description' && item.is_a?(String) ? found << item : collect_descriptions(item, found) }
    when Array
      value.each { |item| collect_descriptions(item, found) }
    end
  end

  def words(text)
    text.to_s.downcase.gsub(/<[^>]*>/, ' ').gsub(/[^a-z0-9]+/, ' ').split
  end

  # The first prose paragraph of a post's body (front matter removed), as
  # words. Headings, HTML, Liquid, quotes, lists, tables and reference
  # definitions are skipped; Markdown links keep their text.
  def first_paragraph_words(source)
    body = source.sub(/\A---\s*\n.*?\n---\s*\n/m, '')
    body.split(/\n\s*\n/).each do |chunk|
      text = chunk.strip
      next if text.empty? || text.start_with?('{%', '{{', '<', '#', '>', '!', '|', '-', '*', '[^', '```')
      next if text.match?(/\A\[[^\]]+\]:/)
      text = text.gsub(/!?\[([^\]]*)\]\([^)]*\)/, '\1')
      list = words(text)
      return list if list.size >= 6
    end
    []
  end

  # Returns the first description that repeats the opening of the body
  # (its first six words in order), or nil.
  def leaked_description(html, source)
    opening = first_paragraph_words(source).first(6)
    return nil if opening.size < 6
    page_descriptions(html).find { |text| words(text).each_cons(opening.size).include?(opening) }
  end

  # ---- Downloads (--downloads) ---------------------------------------------
  # A sealed or withheld post's prose must not reach a reader through a PDF,
  # an EPUB or the HTML edition a PDF is printed from; once the embargo lifts,
  # its month edition and the list bundles that carry it must contain it.
  # Text is compared as lower-case letters and digits only, so line breaks,
  # hyphenation, ligatures, typography and markup do not matter.
  PROBE_MIN = 40 # letters and digits: about eight words
  BREAK = "\u0000"

  def flat(text)
    CGI.unescapeHTML(text.to_s).unicode_normalize(:nfkc).downcase.scan(/[\p{L}\p{N}]/).join
  end

  # The prose of a post body as [flat, readable] sentence probes. Front matter,
  # Liquid, fenced code, tables, HTML blocks, reference and footnote definitions
  # are skipped; mathematics, inline code and footnote markers split a sentence,
  # because a PDF prints them differently from the source.
  def body_probes(source)
    body = source.sub(/\A---\s*\n.*?\n---\s*\n/m, '')
    body = body.gsub(/^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$/m, "\n\n")
    probes = []
    body.split(/\n\s*\n/).each do |chunk|
      text = chunk.strip
      next if text.empty? || text.start_with?('{%', '{{', '<', '|', '$$', '\\[')
      next if text.match?(/\A\[[^\]]+\]:/) || text.match?(/\A\[\^[^\]]+\]:/)
      text = text.gsub(/\{%.*?%\}|\{\{.*?\}\}/m, BREAK)
                 .gsub(/\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$|`[^`]*`|\[\^[^\]]*\]/m, BREAK)
                 .gsub(/!?\[([^\]]*)\]\([^)]*\)/, '\1')
                 .gsub(/!?\[([^\]]*)\]\[[^\]]*\]/, '\1')
                 .gsub(/<[^>]*>/, ' ')
                 .gsub(/^[ \t]*(?:#+|>+|[-*+]|\d+[.)])[ \t]+/, BREAK)
      text.split(/#{BREAK}|(?<=[.!?:;])["'”’)\]]*\s+/).each do |piece|
        flat_piece = flat(piece)
        probes << [flat_piece, piece.gsub(/\s+/, ' ').strip] if flat_piece.size >= PROBE_MIN
      end
    end
    probes.uniq(&:first)
  end

  # Entries of a ZIP archive (an EPUB), stored or deflated, read with the
  # standard library: the verify and rollback jobs install no gems.
  def zip_entries(path)
    data = File.binread(path)
    eocd = data.rindex("PK\x05\x06".b) or raise ArgumentError, 'not a ZIP archive'
    count, offset = data[eocd + 10, 2].unpack1('v'), data[eocd + 16, 4].unpack1('V')
    entries = {}
    count.times do
      raise ArgumentError, 'damaged ZIP directory' unless data[offset, 4] == "PK\x01\x02".b
      method = data[offset + 10, 2].unpack1('v')
      size = data[offset + 20, 4].unpack1('V')
      name_length, extra_length, comment_length = data[offset + 28, 6].unpack('vvv')
      local = data[offset + 42, 4].unpack1('V')
      name = data[offset + 46, name_length].force_encoding('UTF-8')
      offset += 46 + name_length + extra_length + comment_length
      raise ArgumentError, "damaged ZIP entry #{name}" unless data[local, 4] == "PK\x03\x04".b
      local_name, local_extra = data[local + 26, 4].unpack('vv')
      stored = data[local + 30 + local_name + local_extra, size].to_s
      entries[name] = case method
                      when 0 then stored
                      when 8
                        inflater = Zlib::Inflate.new(-Zlib::MAX_WBITS)
                        begin
                          inflater.inflate(stored)
                        ensure
                          inflater.close
                        end
                      else raise ArgumentError, "unsupported ZIP method #{method} for #{name}"
                      end
    end
    entries
  end

  def html_text(html)
    html.to_s.gsub(%r{<(script|style)\b.*?</\1\s*>}mi, ' ').gsub(/<[^>]*>/, ' ')
  end

  # The text a reader gets from one download, flattened.
  def download_text(path)
    case File.extname(path)
    when '.pdf'
      text, status = Open3.capture2('pdftotext', '-raw', '-enc', 'UTF-8', path, '-')
      raise ArgumentError, 'pdftotext could not read it' unless status.success?
      flat(text.force_encoding('UTF-8').scrub)
    when '.epub'
      zip_entries(path).select { |name, _| name.match?(/\.x?html?\z/i) }
                       .map { |_, body| flat(html_text(body.force_encoding('UTF-8').scrub)) }.join(' ')
    else
      flat(html_text(File.read(path, encoding: 'UTF-8').scrub))
    end
  end

  # Every PDF and EPUB the site serves, and the HTML editions they are printed from.
  def download_paths(site)
    (Dir.glob(File.join(site, '**', '*.{pdf,epub}')) +
     Dir.glob(File.join(site, 'print', '*', 'index.html')) +
     Dir.glob(File.join(site, 'lists', '*', 'bundle', 'index.html'))).sort.uniq
  end

  def front_matter(source)
    front = source[/\A---\s*\n(.*?)\n---\s*\n/m, 1]
    data = front ? YAML.safe_load(front, permitted_classes: [Time, Date, Symbol]) : nil
    data.is_a?(Hash) ? data : {}
  end

  # The files a lifted post must appear in: its month's edition and PDF, and the
  # bundle, PDF and EPUB of every list that names it. Only files the site has are
  # returned: that each one exists is the download inventory's check (#282).
  def lifted_paths(site, source_root, source_path, slug)
    data = front_matter(File.read(source_path, encoding: 'UTF-8'))
    month = data['date'].to_s[/\A\d{4}-\d{2}/] || File.basename(source_path)[/\A\d{4}-\d{2}/]
    paths = month ? ["print/#{month}/index.html", "print/#{month}.pdf"] : []
    Dir.glob(File.join(source_root, '_lists', '*.md')).sort.each do |list|
      list_data = front_matter(File.read(list, encoding: 'UTF-8'))
      entries = Array(list_data['entries']).map { |entry| entry.is_a?(Hash) ? entry['slug'] : entry }
      next unless entries.include?(slug)
      name = list_data['slug'] || File.basename(list, '.md')
      paths += ["lists/#{name}/bundle/index.html", "lists/#{name}.pdf", "lists/#{name}.epub"]
    end
    paths.select { |path| File.file?(File.join(site, path)) }
  end

  def explicit_summary?(source)
    front = source[/\A---\s*\n(.*?)\n---\s*\n/m, 1]
    data = front ? YAML.safe_load(front, permitted_classes: [Time, Date, Symbol]) : nil
    data.is_a?(Hash) && %w[excerpt description].any? { |key| data[key].is_a?(String) && !data[key].strip.empty? }
  end

  def self_test!
    slug = 'sealed-example'
    safe_atom = <<~XML
      <feed xmlns="http://www.w3.org/2005/Atom">
        <entry><id>https://example.invalid/feed/other-post</id>
          <content type="html"><![CDATA[<a href="/feed/sealed-example#research-context">Related background</a>]]></content>
        </entry>
      </feed>
    XML
    leaked_atom = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://example.invalid/feed/sealed-example/</id><content>Sealed article body</content></entry></feed>'
    leaked_rss = '<rss version="2.0"><channel><item><guid>https://example.invalid/feed/sealed-example#correction-1</guid></item></channel></rss>'
    safe_json = JSON.generate('items' => [{ 'id' => '/feed/other-post', 'content_html' => '<a href="/feed/sealed-example">Context</a>' }])
    leaked_json = JSON.generate('items' => [{ 'id' => 'opaque-id', 'url' => '/feed/sealed-example.html?from=feed' }])
    safe_search = JSON.generate([{ 'url' => '/feed/other-post', 'excerpt' => 'See sealed-example for background' }])
    checks = {
      'safe Atom related-reading link' => !xml_identities(safe_atom).any? { |id| post_identity?(id, slug) },
      'actual Atom entry' => xml_identities(leaked_atom).any? { |id| post_identity?(id, slug) },
      'RSS guid with fragment' => xml_identities(leaked_rss).any? { |id| post_identity?(id, slug) },
      'safe JSON content link' => !json_identities(safe_json).any? { |id| post_identity?(id, slug) },
      'JSON item URL' => json_identities(leaked_json).any? { |id| post_identity?(id, slug) },
      'safe search excerpt' => !json_identities(safe_search, search: true).any? { |id| post_identity?(id, slug) },
      'similarly named post' => !post_identity?('/feed/sealed-example-follow-up', slug),
      'base path and escaped identity' => post_identity?('/website/feed/sealed%2Dexample/', slug),
      'meta description from the body' => !leaked_description(
        '<meta name="description" content="The four operators agreed to hold the disclosure until the window closed.">',
        "---\ntitle: x\n---\nThe four operators agreed to hold the disclosure until the window closed.\n"
      ).nil?,
      'JSON-LD description from the body' => !leaked_description(
        '<script type="application/ld+json">{"@type":"Article","description":"The four operators agreed to hold it"}</script>',
        "---\ntitle: x\n---\n## Heading\n\nThe four operators agreed to hold it back.\n"
      ).nil?,
      'explicit excerpt is not a leak' => leaked_description(
        '<meta property="og:description" content="An embargoed editorial commitment.">',
        "---\nexcerpt: An embargoed editorial commitment.\n---\nThe four operators agreed to hold the disclosure.\n"
      ).nil?,
      'explicit summary detected' => explicit_summary?("---\ndescription: Sealed.\n---\nBody\n") &&
        !explicit_summary?("---\ntitle: x\n---\nBody\n"),
      'download probes keep prose and drop markup' => body_probes(<<~MD).map(&:last) == [
        ---
        title: The front matter is never a probe, however long this title is
        ---

        The operators agreed to hold the [disclosure](/verify/) until the window closed.

        {% include figure.html caption="Liquid is skipped even when the caption is long enough" %}

        ```
        code fences are skipped even when the line inside is long enough
        ```

        A bound \\(n \\ge 3f + 1\\) splits this sentence where the formula sits in the PDF text.

        - A list item that is long enough to be checked as one probe on its own.
      MD
        'The operators agreed to hold the disclosure until the window closed.',
        'splits this sentence where the formula sits in the PDF text.',
        'A list item that is long enough to be checked as one probe on its own.'
      ],
      'flat text ignores layout' => flat("dis-\nclosure &amp; ﬁnal") == flat('disclosure & final')
    }
    checks.each { |label, passed| raise "regression failed: #{label}" unless passed }
    puts "[assert_embargo] #{checks.size} entry-identity regression checks passed"
  end
end

if ARGV == ['--self-test']
  EmbargoEntries.self_test!
  exit 0
end

arguments = ARGV.dup
downloads = !arguments.delete('--downloads').nil?
allow_lifted_seal = !arguments.delete('--allow-lifted-seal').nil?
gate_state = nil
if (index = arguments.index('--gate-state'))
  gate_state = arguments[index + 1]
  abort '[assert_embargo] --gate-state needs a file' if gate_state.nil? || gate_state.start_with?('--')
  arguments.slice!(index, 2)
end
if arguments.size > 1 || arguments.any? { |argument| argument.start_with?('--') }
  abort 'usage: assert_embargo.rb [--self-test] | [--downloads [--gate-state FILE]] [--allow-lifted-seal] [SITE]'
end
abort '[assert_embargo] --gate-state is only read with --downloads' if gate_state && !downloads
site = arguments[0] || '_site'
abort "[assert_embargo] no _site at #{site}" unless Dir.exist?(site)
root = File.expand_path('..', __dir__)
# deploy.yml's verify job checks the unpacked Pages artifact with the clock and
# the generated data the build used: EMBARGO_NOW (UTC, e.g. 2026-12-15T14:00:00Z)
# and EMBARGO_DATA_DIR (a folder holding embargoes.yml and bitcoin.yml).
# EMBARGO_SOURCE_ROOT is the checkout holding the posts (default: this one).
# With --downloads, the sealed text must also be absent from every PDF, EPUB and
# HTML edition, and a lifted post present in its month edition and list bundles.
# --gate-state names the edition gate's state; its withheld posts' text must be
# absent from the same files.
# --allow-lifted-seal is for deploy.yml's rollback job only (owner decision,
# 23 December 2026): a site kept before a lift may still show the whole seal
# page of a post whose embargo has lifted since. A post still under embargo is
# checked exactly as without it.
data_dir = ENV['EMBARGO_DATA_DIR'].to_s.empty? ? File.join(root, '_data') : ENV['EMBARGO_DATA_DIR']
source_root = ENV['EMBARGO_SOURCE_ROOT'].to_s.empty? ? root : ENV['EMBARGO_SOURCE_ROOT']
data_path = File.join(data_dir, 'embargoes.yml')
unless File.exist?(data_path) || gate_state
  puts '[assert_embargo] _data/embargoes.yml absent; nothing to assert'
  exit 0
end

embargoes = File.exist?(data_path) ? YAML.safe_load(File.read(data_path), permitted_classes: [Time, Date, Symbol]) || {} : {}
bitcoin_path = File.join(data_dir, 'bitcoin.yml')
tip = (File.exist?(bitcoin_path) ? YAML.safe_load(File.read(bitcoin_path), permitted_classes: [Time, Date, Symbol]) : {}) || {}
tip_height = (tip['tip_height'] || 0).to_i
now = ENV['EMBARGO_NOW'].to_s.empty? ? Time.now.utc : Time.iso8601(ENV['EMBARGO_NOW']).utc
failures = []

# The source is found at its sealed path, or by slug under _posts/.
find_source = lambda do |slug, sealed_path = nil|
  sources = [sealed_path && File.join(source_root, sealed_path.to_s)].compact
  sources += Dir.glob(File.join(source_root, '_posts', '**', "*-#{slug}.md")).sort
  sources.find { |path| File.file?(path) }
end

# Parse required root surfaces once. Missing or malformed feeds must fail;
# treating them as empty would make an embargo check pass for a broken build.
surfaces = {}
# corrections/feed.xml lists correction notes, which are held while a post is
# sealed (_layouts/post.html), so a sealed post must have no item there.
if File.exist?(data_path)
  %w[atom.xml feed.xml feed.json search.json corrections/feed.xml].each do |name|
    begin
      surfaces[name] = EmbargoEntries.read_surface(site, name)
    rescue REXML::ParseException, JSON::ParserError, ArgumentError, SystemCallError => error
      failures << "[#{name}] cannot inspect entries: #{error.message.lines.first.to_s.strip}"
    end
  end
end

# [slug, source path, public page text or nil, label] for --downloads.
withheld = []
lifted = []
still_sealed = []
embargoes.each do |slug, rec|
  candidates = [File.join(site, 'feed', "#{slug}.html"), File.join(site, 'feed', slug, 'index.html')]
  page_path = candidates.find { |path| File.file?(path) }
  unless page_path
    failures << "[#{slug}] post page missing (tried #{candidates.join(', ')})"
    next
  end
  html = File.read(page_path)
  time_passed = !rec['embargo_until'] || now >= Time.parse(rec['embargo_until'].to_s)
  block_passed = !rec['embargo_block'] || tip_height >= rec['embargo_block'].to_i
  embargoed_now = !(time_passed && block_passed)
  source_path = find_source.call(slug, rec['sealed_path'])

  if embargoed_now
    failures << "[#{slug}] missing article--embargoed class" unless html.include?('article--embargoed')
    failures << "[#{slug}] missing embargo-seal aside" unless html.include?('class="embargo-seal"')
    failures << "[#{slug}] body div leaked despite active embargo" if html.include?('class="article__body"')
    failures << "[#{slug}] methodology appendix leaked" if html.include?('class="methodology"')
    failures << "[#{slug}] PGP signature block leaked" if html.include?('class="pgp-signature-block"')
    surfaces.each do |name, identities|
      if identities.any? { |identity| EmbargoEntries.post_identity?(identity, slug) }
        failures << "[#{slug}] embargoed entry appears in #{name}"
      end
    end
    # The seal page's descriptions must not come from the sealed body.
    if source_path
      source = File.read(source_path)
      unless EmbargoEntries.explicit_summary?(source)
        failures << "[#{slug}] sealed post sets no excerpt: or description:, so its page metadata comes from the body"
      end
      leaked = EmbargoEntries.leaked_description(html, source)
      failures << "[#{slug}] page metadata repeats the sealed body: #{leaked[0, 80].inspect}" if leaked
      withheld << [slug, source_path, EmbargoEntries.flat(EmbargoEntries.html_text(html)), 'sealed']
    elsif rec['sealed_path']
      failures << "[#{slug}] source not found (#{rec['sealed_path']}); cannot check the seal page's metadata"
    end
    failures << "[#{slug}] source not found; cannot check the downloads" if downloads && !source_path
  elsif allow_lifted_seal && html.include?('article--embargoed') && html.include?('class="embargo-seal"') &&
        !html.include?('class="article__body"')
    still_sealed << slug
  else
    failures << "[#{slug}] body div absent though embargo lifted" unless html.include?('class="article__body"')
    failures << "[#{slug}] embargo seal still rendered post-lift" if html.include?('class="embargo-seal"')
    # Search indexes the complete visible corpus. Root feeds contain only their
    # newest entries, so an older lifted post can legitimately age out of them.
    if surfaces['search.json'] && !surfaces['search.json'].any? { |identity| EmbargoEntries.post_identity?(identity, slug) }
      failures << "[#{slug}] lifted entry missing from search.json"
    end
    if source_path
      lifted << [slug, source_path]
    elsif downloads
      failures << "[#{slug}] source not found; cannot check the downloads"
    end
  end
end

checked = 0
if downloads
  if gate_state
    begin
      state = JSON.parse(File.read(gate_state))
      raise ArgumentError, 'no withheld list' unless state.is_a?(Hash) && state['withheld'].is_a?(Array)
      state['withheld'].each do |slug|
        source_path = find_source.call(slug)
        if source_path
          withheld << [slug, source_path, nil, 'withheld']
        else
          failures << "[#{slug}] withheld post's source not found; cannot check the downloads"
        end
      end
    rescue JSON::ParserError, ArgumentError, SystemCallError => error
      failures << "[gate-state] cannot read #{gate_state}: #{error.message.lines.first.to_s.strip}"
    end
  end

  texts = {}
  text_of = lambda do |relative|
    texts.fetch(relative) do
      texts[relative] = begin
        EmbargoEntries.download_text(File.join(site, relative))
      rescue ArgumentError, SystemCallError, Zlib::Error => error
        failures << "[downloads] cannot read #{relative}: #{error.message.lines.first.to_s.strip}"
        ''
      end
    end
  end
  paths = EmbargoEntries.download_paths(site).map { |path| path.delete_prefix(File.join(site, '')) }
  checked = paths.size

  withheld.each do |slug, source_path, public_text, label|
    # Sentences the seal page already shows are public; the rest must not appear.
    probes = EmbargoEntries.body_probes(File.read(source_path, encoding: 'UTF-8'))
    probes = probes.reject { |flat, _| public_text.include?(flat) } if public_text
    if probes.empty?
      failures << "[#{slug}] the #{label} body has no sentence of eight words or more to look for in the downloads"
      next
    end
    paths.each do |relative|
      hit = probes.find { |flat, _| text_of.call(relative).include?(flat) }
      failures << "[#{slug}] #{label} text appears in #{relative}: #{hit[1][0, 80].inspect}" if hit
    end
  end

  lifted.each do |slug, source_path|
    probes = EmbargoEntries.body_probes(File.read(source_path, encoding: 'UTF-8'))
    expected = EmbargoEntries.lifted_paths(site, source_root, source_path, slug)
    unless expected.any? { |path| path.match?(%r{\Aprint/[^/]+/index\.html\z}) }
      failures << "[#{slug}] no month edition (print/<month>/index.html) for the lifted post"
    end
    next if probes.empty?

    # A footnote marker or a page break can split a printed sentence, so half suffices.
    needed = (probes.size + 1) / 2
    expected.each do |relative|
      found = probes.count { |flat, _| text_of.call(relative).include?(flat) }
      next if found >= needed

      failures << "[#{slug}] lifted post missing from #{relative} (#{found} of #{probes.size} sentences found)"
    end
  end
end

if failures.empty?
  summary = "[assert_embargo] ok — #{embargoes.size} embargo records checked across pages and root feeds/search"
  summary += "; #{withheld.size} withheld and #{lifted.size} lifted posts checked in #{checked} downloads" if downloads
  puts summary
  puts "[assert_embargo] lifted, but still sealed on this site: #{still_sealed.join(', ')}" unless still_sealed.empty?
  exit 0
end
warn "[assert_embargo] #{failures.size} assertion failures:"
failures.each { |failure| warn "  - #{failure}" }
exit 1
