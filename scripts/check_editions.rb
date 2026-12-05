#!/usr/bin/env ruby
# Compare the files a Pages build actually publishes with its reader-facing HTML.
# This also works on a branch-based build that merely copies committed editions.
require 'nokogiri'
require 'open3'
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

site = File.expand_path(ARGV.fetch(0, '_site'))
html_editions = Dir[File.join(site, 'print', '*', 'index.html')] +
                Dir[File.join(site, 'lists', '*', 'bundle', 'index.html')]
abort 'No HTML editions found' if html_editions.empty?

html_editions.each do |page|
  doc = Nokogiri::HTML(File.read(page, encoding: 'UTF-8'))
  articles = doc.css('article')
  list = !doc.at_css('body.list-bundle').nil?
  edition = list ? File.dirname(File.dirname(page)) : File.dirname(page)
  pdf = "#{edition}.pdf"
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
puts "Verified downloadable editions against #{html_editions.size} HTML editions."
