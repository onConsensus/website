#!/usr/bin/env ruby
# Offline EPUB math regressions. All generated editions stay in a temp dir.
require 'kramdown'
require 'rbconfig'
require 'tmpdir'
require 'zip'
require_relative 'build_list_bundles'

def assert_math(condition, message)
  abort "[test_epub_math] FAIL #{message}" unless condition
end

def math_fragment(html, path = 'math-fixture.md')
  fragment = Nokogiri::HTML::DocumentFragment.parse(html)
  render_epub_math(fragment, path)
  fragment.to_xml(save_with: Nokogiri::XML::Node::SaveOptions::AS_XML)
end

def check_math_edition(site, expected_error = nil)
  output, error, status = Open3.capture3(RbConfig.ruby, File.join(__dir__, 'check_editions.rb'), site)
  if expected_error
    assert_math(!status.success? && error.include?(expected_error), "expected #{expected_error.inspect}, got #{output}#{error}")
  else
    assert_math(status.success?, "baseline edition check: #{output}#{error}")
  end
end

markdown = <<~'MARKDOWN'
  Inline $$x+y$$, inequality $$a<b$$, and text $$\text{A \& B}$$.

  $$
  \frac{1}{2}+\binom{4}{2}
  $$

  A threshold of $$2f+1$$.[^example]

  Literal code <code>\(keep this\)</code> and currency $12 remain text.

      \[also keep this\]

  <p title="\(attribute only\)">An attribute is not an expression.</p>

  <p>An unmatched \( delimiter stays visible.</p>

  [^example]: An example source.
MARKDOWN
web_body = Kramdown::Document.new(markdown, math_engine: :mathjax).to_html
epub_body = math_fragment(web_body)
document = Nokogiri::XML(wrap_xhtml('Math chapter', epub_body)) { |config| config.strict.nonet }
maths = document.xpath('//m:math', 'm' => EPUB_MATHML_NS)
sources = maths.map { |math| math.at_xpath('./m:semantics/m:annotation', 'm' => EPUB_MATHML_NS).text }
assert_math(sources == ['x+y', 'a<b', '\text{A \& B}', '\frac{1}{2}+\binom{4}{2}', '2f+1'], 'TeX annotation round-trip')
assert_math(maths.map { |math| math['display'] == 'block' } == [false, false, false, true, false], 'inline and display modes')
assert_math(document.xpath('//*[local-name()="code"]').map(&:text).join.include?('\(keep this\)'), 'inline code retained')
assert_math(document.xpath('//*[local-name()="pre"]').text.include?('\[also keep this\]'), 'code block retained')
assert_math(document.at_xpath('//*[@title]')['title'] == '\(attribute only\)', 'attribute retained')
assert_math(document.text.include?('An unmatched \( delimiter stays visible.'), 'unmatched delimiter retained')
assert_math(document.text.include?('$12'), 'currency retained')
puts '[test_epub_math] PASS MathML namespaces, source annotations, display modes, and literal text'

begin
  math_fragment('<p>\(\unsupportedEpubMathCommand\)</p>', 'invalid-math-fixture.md')
  abort '[test_epub_math] FAIL invalid TeX was accepted'
rescue RuntimeError => error
  assert_math(error.message.include?('invalid-math-fixture.md') && error.message.include?('Expression 1'), 'parse error context')
end
puts '[test_epub_math] PASS invalid TeX fails with document and expression context'

# #278: one clock for the EPUBs and the rest of the build.
Dir.mktmpdir('onconsensus-epub-clock-') do |source|
  lift = Time.utc(2030, 1, 1, 12)
  sealed = { 'embargo_until' => lift.iso8601 }
  { -1 => false, 0 => true, 1 => true }.each do |offset, shown|
    now = lift + offset
    ENV['EMBARGO_NOW'] = now.iso8601
    site = bundle_site(source)
    assert_math(site.time == now, "site time #{site.time.utc.iso8601} at EMBARGO_NOW #{now.iso8601}")
    assert_math(visible?(sealed, site.time.to_i, 0) == shown, "embargo at T#{format('%+d', offset)} s")
  end
  ENV.delete('EMBARGO_NOW')
  assert_math((bundle_site(source).time - Time.now).abs < 60, 'the wall clock without EMBARGO_NOW')
end
_, clock_error, clock_status = Open3.capture3({ 'EMBARGO_NOW' => 'tomorrow' }, RbConfig.ruby,
                                              File.join(__dir__, 'build_list_bundles.rb'))
assert_math(!clock_status.success? && clock_error.include?('EMBARGO_NOW is not an ISO 8601 time'), 'an unreadable EMBARGO_NOW')
puts '[test_epub_math] PASS EPUB site time, embargo boundary, and unreadable clock'

Dir.mktmpdir('onconsensus-epub-math-') do |temporary|
  list_fm = { 'slug' => 'math-fixture', 'title' => 'Math fixture', 'curator' => 'test', 'last_revised' => Date.new(2026, 12, 4) }
  common = { 'date' => Time.utc(2026, 12, 4), 'author' => 'test' }
  entries = [
    [common.merge('slug' => 'math', 'title' => 'Math chapter'), epub_body, {}],
    [common.merge('slug' => 'plain', 'title' => 'Plain chapter'), '<p>Unchanged plain prose.</p>', {}]
  ]
  site = Struct.new(:collections, :data).new({ 'authors' => Struct.new(:docs).new([]) }, {})
  epub = File.join(temporary, 'lists', 'math-fixture.epub')
  cover = math_fragment('<p>Cover equation \(c^2\).</p>')
  render_epub(list_fm, cover, entries, epub, site)
  original_epub = File.binread(epub)
  render_epub(list_fm, cover, entries, epub, site)
  assert_math(File.binread(epub) == original_epub, 'deterministic EPUB bytes')

  Zip::File.open(epub) do |zip|
    package = Nokogiri::XML(zip.read('OEBPS/content.opf')) { |config| config.strict.nonet }
    items = package.xpath('//*[local-name()="item"]').to_h { |item| [item['id'], item['properties'].to_s.split] }
    assert_math(items['cover'].include?('mathml'), 'mathematical cover manifest property')
    assert_math(items['ch-01-math'].include?('mathml'), 'mathematical chapter manifest property')
    assert_math(!items['ch-02-plain'].include?('mathml'), 'plain chapter has no mathml property')
  end
  puts '[test_epub_math] PASS deterministic packaging and per-document manifest properties'

  html = <<~HTML
    <!DOCTYPE html><html><body class="list-bundle">
    <article><header><h2>Math chapter</h2></header>
    <div class="list-bundle__article-body">#{web_body}</div></article>
    <article><header><h2>Plain chapter</h2></header>
    <div class="list-bundle__article-body"><p>Unchanged plain prose.</p></div></article>
    </body></html>
  HTML
  web_path = File.join(temporary, 'lists', 'math-fixture', 'bundle', 'index.html')
  FileUtils.mkdir_p(File.dirname(web_path))
  File.write(web_path, html)
  check_math_edition(temporary)
  puts '[test_epub_math] PASS source comparison counts each mathematical expression once'

  File.write(web_path, html.sub('x+y', 'x-y'))
  check_math_edition(temporary, 'EPUB math differs from the HTML edition:')
  File.write(web_path, html.sub('\(x+y\)', '\[x+y\]'))
  check_math_edition(temporary, 'EPUB math differs from the HTML edition:')
  File.write(web_path, html.sub('Unchanged plain prose.', 'Corrected plain prose.'))
  check_math_edition(temporary, 'Stale chapter in')
  File.write(web_path, html)
  puts '[test_epub_math] PASS rejected changed operator, display mode, and prose'

  Zip::File.open(epub) do |zip|
    path = 'OEBPS/ch-01-math.xhtml'
    chapter = Nokogiri::XML(zip.read(path)) { |config| config.strict.nonet }
    chapter.at_xpath('//m:annotation', 'm' => EPUB_MATHML_NS).remove
    zip.get_output_stream(path) { |stream| stream.write(chapter.to_xml) }
  end
  check_math_edition(temporary, 'Missing or ambiguous EPUB TeX annotation:')
  File.binwrite(epub, original_epub)

  %w[cover ch-01-math].each do |id|
    Zip::File.open(epub) do |zip|
      path = 'OEBPS/content.opf'
      package = Nokogiri::XML(zip.read(path)) { |config| config.strict.nonet }
      package.at_xpath("//*[local-name()='item' and @id='#{id}']").remove_attribute('properties')
      zip.get_output_stream(path) { |stream| stream.write(package.to_xml) }
    end
    check_math_edition(temporary, 'Missing EPUB mathml manifest property:')
    File.binwrite(epub, original_epub)
  end
  puts '[test_epub_math] PASS rejected missing TeX annotation and mathml manifest properties'
end
