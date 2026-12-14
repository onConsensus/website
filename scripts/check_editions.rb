#!/usr/bin/env ruby
# Compare the files a Pages build actually publishes with its reader-facing HTML.
# This also works on a branch-based build that merely copies committed editions.
#
#   check_editions.rb [SITE] [--source DIR]
#
# With --source (#282), first check the inventory the sources call for, so a
# missing edition cannot pass just because its HTML is missing too:
#   - every month with a post in DIR/_posts (the rule of build_print.rb) has
#     print/YYYY-MM/index.html and print/YYYY-MM.pdf;
#   - every DIR/_lists/*.md with a `bundle:` has its bundle page and the PDF and
#     EPUB that `bundle:` names;
#   - pages link a download exactly when the source holds that file, which is
#     when Jekyll's static_files sees it: /print/ shows the PDF link, otherwise
#     "PDF not yet rendered"; a list page shows its PDF and EPUB links, otherwise
#     none. A deploy renders every PDF after Jekyll, so a new month's first PDF
#     is published unlinked until it is committed.
require 'nokogiri'
require 'date'
require 'open3'
require 'yaml'
require 'zip'

MATH_DELIMITERS = /\\\((.*?)\\\)|\\\[(.*?)\\\]/m
MATH_EXCLUDED_ELEMENTS = %w[script style pre code textarea noscript svg math].freeze
MATHML_NS = 'http://www.w3.org/1998/Math/MathML'

def normalize_text(text)
  compact = text.unicode_normalize(:nfkc).downcase.gsub(/\s+/, '').tr('−‐‑–—', '-----')
  compact.scan(/[\p{L}\p{N}]|[+-](?=\d)|(?<=\d)\.(?=\d)/).join
end

# Preserve operators and internal whitespace when comparing equations. The
# prose normalizer deliberately drops punctuation and cannot check mathematics.
def normalize_tex(tex)
  tex.gsub(/\r\n?/, "\n").strip
end

def web_math_sources(element)
  element.xpath('.//text()').flat_map do |node|
    next [] if node.ancestors.any? { |ancestor|
      MATH_EXCLUDED_ELEMENTS.include?(ancestor.name) ||
        (ancestor.element? && (ancestor.key?('contenteditable') ||
          (ancestor['class'].to_s.split & %w[katex kdmath]).any?))
    }

    node.text.scan(MATH_DELIMITERS).map do |inline, display|
      [normalize_tex(inline || display), !display.nil?]
    end
  end
end

def epub_math_sources(chapter, location)
  chapter.xpath('//m:math', 'm' => MATHML_NS).map do |math|
    annotations = math.xpath('./m:semantics/m:annotation[@encoding="application/x-tex"]', 'm' => MATHML_NS)
    abort "Missing or ambiguous EPUB TeX annotation: #{location}" unless annotations.size == 1

    [normalize_tex(annotations.first.text), math['display'] == 'block']
  end
end

def epub_source_text(chapter)
  source = chapter.dup
  source.xpath('//m:math', 'm' => MATHML_NS).each do |math|
    annotation = math.at_xpath('./m:semantics/m:annotation[@encoding="application/x-tex"]', 'm' => MATHML_NS)
    # Count the equation once, using its source rather than both the displayed
    # MathML glyphs and its annotation. Retain the original delimiters so a
    # trailing digit, sentence period, and footnote do not become a decimal.
    opening, closing = math['display'] == 'block' ? ['\\[', '\\]'] : ['\\(', '\\)']
    math.replace(Nokogiri::XML::Text.new("#{opening}#{annotation.text}#{closing}", source))
  end
  source.text
end

# Printed line breaks, ligatures and hyphenation are normalized above.
# A floated formula can be extracted after a paragraph's last line on a page.
# Match the remaining prose on the following page without losing any words.
def pdf_fragment_present?(pages, expected)
  pages.each_index do |start|
    remaining = expected
    pages.drop(start).each do |text|
      return true if text.include?(remaining)

      low = 0
      high = remaining.length
      while low < high
        midpoint = (low + high + 1) / 2
        if text.include?(remaining[0, midpoint])
          low = midpoint
        else
          high = midpoint - 1
        end
      end
      break if low < [8, remaining.length].min

      remaining = remaining[low..]
    end
  end
  false
end

def front_matter(path)
  match = File.read(path, encoding: 'UTF-8').match(/\A---\s*\n(.*?)\n---\s*$/m)
  match ? (YAML.safe_load(match[1], permitted_classes: [Date, Time]) || {}) : {}
end

def html_at(site, relative)
  path = File.join(site, relative)
  File.file?(path) ? Nokogiri::HTML(File.read(path, encoding: 'UTF-8')) : nil
end

def links_to?(nodes, target)
  nodes.any? { |link| link['href'].to_s.end_with?(target) }
end

# Return one line per edition, download or link the sources call for and the site lacks.
def inventory_problems(site, source)
  problems = []
  months = Dir[File.join(source, '_posts', '*.md')]
           .filter_map { |path| File.basename(path)[/\A(\d{4}-\d{2})-/, 1] }.uniq.sort
  archive = html_at(site, 'print/index.html')
  problems << 'missing the print archive: print/index.html' if archive.nil? && months.any?
  months.each do |month|
    pdf = "print/#{month}.pdf"
    problems << "missing monthly edition: print/#{month}/index.html" unless File.file?(File.join(site, 'print', month, 'index.html'))
    problems << "missing monthly PDF: #{pdf}" unless File.file?(File.join(site, pdf))
    next if archive.nil?

    card = archive.css('li.print-edition').find { |item| links_to?(item.css('a'), "/print/#{month}/") }
    if card.nil?
      problems << "print/index.html has no entry for #{month}"
      next
    end
    linked = links_to?(card.css('a'), "/#{pdf}")
    noted = !card.at_css('.print-edition__unavailable').nil?
    if File.file?(File.join(source, pdf))
      problems << "print/index.html does not link #{pdf}, which the source holds" unless linked && !noted
    else
      problems << "print/index.html links #{pdf}, which the source does not hold" if linked
      problems << "print/index.html lacks \"PDF not yet rendered\" for #{month}" unless noted
    end
  end
  Dir[File.join(source, '_lists', '*.md')].sort.each do |path|
    slug = File.basename(path, '.md')
    bundle = front_matter(path)['bundle']
    next if bundle.nil?

    problems << "missing list bundle: lists/#{slug}/bundle/index.html" unless File.file?(File.join(site, 'lists', slug, 'bundle', 'index.html'))
    page = html_at(site, "lists/#{slug}/index.html")
    problems << "missing list page: lists/#{slug}/index.html" if page.nil?
    links = page ? page.css('.reading-list__bundle a') : []
    %w[pdf epub].each do |kind|
      target = bundle.is_a?(Hash) ? bundle[kind] : nil
      unless target.is_a?(String) && target.match?(%r{\A/lists/[^/]+\.#{kind}\z})
        problems << "_lists/#{slug}.md: bundle.#{kind} is not a /lists/*.#{kind} path"
        next
      end
      file = target.delete_prefix('/')
      problems << "missing list #{kind.upcase}: #{file}" unless File.file?(File.join(site, file))
      next if page.nil?

      if File.file?(File.join(source, file))
        problems << "lists/#{slug}/index.html does not link #{file}, which the source holds" unless links_to?(links, target)
      elsif links_to?(links, target)
        problems << "lists/#{slug}/index.html links #{file}, which the source does not hold"
      end
    end
  end
  problems
end

arguments = ARGV.dup
source_index = arguments.index('--source')
source = nil
if source_index
  source = arguments.delete_at(source_index + 1) or abort 'check_editions.rb: --source needs a directory'
  arguments.delete_at(source_index)
  source = File.expand_path(source)
  abort "check_editions.rb: no source directory at #{source}" unless File.directory?(source)
end
abort "check_editions.rb: unexpected arguments: #{arguments.drop(1).join(' ')}" if arguments.size > 1
site = File.expand_path(arguments.fetch(0, '_site'))
if source
  problems = inventory_problems(site, source)
  abort "Edition inventory incomplete:\n  #{problems.join("\n  ")}" if problems.any?
end
html_editions = Dir[File.join(site, 'print', '*', 'index.html')] +
                Dir[File.join(site, 'lists', '*', 'bundle', 'index.html')]
abort 'No HTML editions found' if html_editions.empty?

html_editions.each do |page|
  doc = Nokogiri::HTML(File.read(page, encoding: 'UTF-8'))
  articles = doc.css('article')
  list = !doc.at_css('body.list-bundle').nil?
  edition = list ? File.dirname(File.dirname(page)) : File.dirname(page)
  pdf = "#{edition}.pdf"
  # Without --source an absent PDF is skipped; with it, the inventory has already required it.
  if File.file?(pdf)
    extracted, status = Open3.capture2('pdftotext', '-raw', pdf, '-')
    abort "Unreadable PDF: #{pdf}" unless status.success?
    raw_pages = extracted.split("\f")
    pages = raw_pages.map do |page|
      prose = page.lines.reject do |line|
        line.match?(/\AOn Consensus(?: · Reading list.*| \d{4}-\d{2})\s*\z/) ||
          line.match?(/\APage \d+ of \d+\s*\z/)
      end.join
      normalize_text(prose)
    end
    articles.css('h2, h3, h4, p, li, th, td, pre').each do |block|
      next unless block.css('p, li, pre').empty?

      # KaTeX source and its extracted glyph order differ. Check each prose
      # segment around formulas; EPUB validation below retains the full body.
      fragments = block.text.split(/\\\(.*?\\\)|\\\[.*?\\\]/m)
      fragments.each_with_index do |fragment, index|
        expected = normalize_text(fragment)
        next if expected.empty? || pdf_fragment_present?(pages, expected)

        # The broadsheet floats this paragraph's first letter. Chromium writes
        # that letter separately at the start of the chapter's opening page.
        drop_cap = index.zero? && block.name == 'p' &&
                   block.parent['class'].to_s.split.include?('broadsheet__lead') &&
                   block == block.parent.at_xpath('./p[1]')
        if drop_cap && raw_pages.each_with_index.any? { |raw, page_index|
          initial = normalize_text(raw.lines.find { |line| !line.strip.empty? }.to_s)
          initial == expected[0] && pdf_fragment_present?(pages.drop(page_index), expected[1..])
        }
          next
        end
        abort "PDF content differs from the HTML edition: #{pdf} (#{fragment.strip[0, 90]})"
      end
    end
  end
  next unless list

  epub = "#{edition}.epub"
  abort "Missing EPUB: #{epub}" unless File.file?(epub)
  Zip::File.open(epub) do |zip|
    abort "Invalid EPUB container: #{epub}" unless zip.read('mimetype') == 'application/epub+zip'
    package = Nokogiri::XML(zip.read('OEBPS/content.opf')) { |config| config.strict.nonet }
    manifest = package.xpath('//*[local-name()="item"]').to_h { |item| [item['id'], item] }
    content_documents = {}
    manifest.each_value do |item|
      next unless item['media-type'] == 'application/xhtml+xml'

      content = Nokogiri::XML(zip.read("OEBPS/#{item['href']}")) { |config| config.strict.nonet }
      if content.at_xpath('//m:math', 'm' => MATHML_NS) && !item['properties'].to_s.split.include?('mathml')
        abort "Missing EPUB mathml manifest property: #{epub} (#{item['href']})"
      end
      content_documents[item['href']] = content
    end
    chapter_paths = package.xpath('//*[local-name()="itemref"]').map { |ref| manifest.fetch(ref['idref'])['href'] }
                           .select { |href| href.start_with?('ch-') }
    abort "Incorrect chapter count in #{epub}" unless chapter_paths.size == articles.size
    articles.zip(chapter_paths).each do |article, href|
      chapter = content_documents.fetch(href)
      title = article.at_css('header h2').text.strip
      abort "Incorrect chapter order in #{epub}" unless chapter.at_xpath('//*[local-name()="h1"]').text.strip == title
      web_body = article.at_css('.list-bundle__article-body')
      unless web_math_sources(web_body) == epub_math_sources(chapter, "#{epub} (#{title})")
        abort "EPUB math differs from the HTML edition: #{epub} (#{title})"
      end
      body = normalize_text(web_body.text)
      abort "Stale chapter in #{epub}: #{title}" unless normalize_text(epub_source_text(chapter)).include?(body)
    end
  end
end
puts "Verified downloadable editions against #{html_editions.size} HTML editions." +
     (source ? ' The inventory the sources call for is complete.' : '')
