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
      'base path and escaped identity' => post_identity?('/website/feed/sealed%2Dexample/', slug)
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
%w[atom.xml feed.xml feed.json search.json].each do |name|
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
