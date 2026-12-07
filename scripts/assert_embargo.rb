#!/usr/bin/env ruby
# After Jekyll builds, check embargo page slots and actual feed/search entries.
# A related-reading link in another article is not an entry for the sealed post.
# Both root Atom paths are required: jekyll-feed otherwise generates /feed.xml
# independently of the custom /atom.xml template.

require 'yaml'
require 'time'
require 'date'
require 'json'
require 'uri'
require 'rexml/document'
require 'cgi'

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
        !explicit_summary?("---\ntitle: x\n---\nBody\n")
    }
    checks.each { |label, passed| raise "regression failed: #{label}" unless passed }
    puts "[assert_embargo] #{checks.size} entry-identity regression checks passed"
  end
end

if ARGV == ['--self-test']
  EmbargoEntries.self_test!
  exit 0
end

site = ARGV[0] || '_site'
abort "[assert_embargo] no _site at #{site}" unless Dir.exist?(site)
root = File.expand_path('..', __dir__)
# deploy.yml's verify job checks the unpacked Pages artifact with the clock and
# the generated data the build used: EMBARGO_NOW (UTC, e.g. 2026-12-15T14:00:00Z)
# and EMBARGO_DATA_DIR (a folder holding embargoes.yml and bitcoin.yml).
data_dir = ENV['EMBARGO_DATA_DIR'].to_s.empty? ? File.join(root, '_data') : ENV['EMBARGO_DATA_DIR']
data_path = File.join(data_dir, 'embargoes.yml')
unless File.exist?(data_path)
  puts '[assert_embargo] _data/embargoes.yml absent; nothing to assert'
  exit 0
end

embargoes = YAML.safe_load(File.read(data_path), permitted_classes: [Time, Date, Symbol]) || {}
bitcoin_path = File.join(data_dir, 'bitcoin.yml')
tip = (File.exist?(bitcoin_path) ? YAML.safe_load(File.read(bitcoin_path), permitted_classes: [Time, Date, Symbol]) : {}) || {}
tip_height = (tip['tip_height'] || 0).to_i
now = ENV['EMBARGO_NOW'].to_s.empty? ? Time.now.utc : Time.iso8601(ENV['EMBARGO_NOW']).utc
failures = []

# Parse required root surfaces once. Missing or malformed feeds must fail;
# treating them as empty would make an embargo check pass for a broken build.
surfaces = {}
# corrections/feed.xml lists correction notes, which are held while a post is
# sealed (_layouts/post.html), so a sealed post must have no item there.
%w[atom.xml feed.xml feed.json search.json corrections/feed.xml].each do |name|
  begin
    surfaces[name] = EmbargoEntries.read_surface(site, name)
  rescue REXML::ParseException, JSON::ParserError, ArgumentError, SystemCallError => error
    failures << "[#{name}] cannot inspect entries: #{error.message.lines.first.to_s.strip}"
  end
end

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
    # The seal page's descriptions must not come from the sealed body. The
    # source is found at its sealed path, or by slug under _posts/.
    source_root = ENV['EMBARGO_SOURCE_ROOT'].to_s.empty? ? root : ENV['EMBARGO_SOURCE_ROOT']
    sources = [rec['sealed_path'] && File.join(source_root, rec['sealed_path'].to_s)].compact
    sources += Dir.glob(File.join(source_root, '_posts', '**', "*-#{slug}.md")).sort
    source_path = sources.find { |path| File.file?(path) }
    if source_path
      source = File.read(source_path)
      unless EmbargoEntries.explicit_summary?(source)
        failures << "[#{slug}] sealed post sets no excerpt: or description:, so its page metadata comes from the body"
      end
      leaked = EmbargoEntries.leaked_description(html, source)
      failures << "[#{slug}] page metadata repeats the sealed body: #{leaked[0, 80].inspect}" if leaked
    elsif rec['sealed_path']
      failures << "[#{slug}] source not found (#{rec['sealed_path']}); cannot check the seal page's metadata"
    end
  else
    failures << "[#{slug}] body div absent though embargo lifted" unless html.include?('class="article__body"')
    failures << "[#{slug}] embargo seal still rendered post-lift" if html.include?('class="embargo-seal"')
    # Search indexes the complete visible corpus. Root feeds contain only their
    # newest entries, so an older lifted post can legitimately age out of them.
    if surfaces['search.json'] && !surfaces['search.json'].any? { |identity| EmbargoEntries.post_identity?(identity, slug) }
      failures << "[#{slug}] lifted entry missing from search.json"
    end
  end
end

if failures.empty?
  puts "[assert_embargo] ok — #{embargoes.size} embargo records checked across pages and root feeds/search"
  exit 0
end
warn "[assert_embargo] #{failures.size} assertion failures:"
failures.each { |failure| warn "  - #{failure}" }
exit 1
