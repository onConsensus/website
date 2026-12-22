#!/usr/bin/env ruby
# Run after Jekyll builds. Keep the actual downloadable bytes fixed while
# changing prose in a disposable copy, so a stale PDF regression is exercised.
require 'fileutils'
require 'nokogiri'
require 'open3'
require 'rbconfig'
require 'tmpdir'

site = File.expand_path(ARGV.fetch(0, '_site'))
source_root = File.expand_path('..', __dir__)
checker = File.join(__dir__, 'check_editions.rb')
stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, site, '--source', source_root)
abort "Current editions failed validation: #{stdout}#{stderr}" unless status.success?
abort "The inventory did not run: #{stdout}" unless stdout.include?('inventory the sources call for is complete')
puts '[test_editions] PASS current downloadable editions and their inventory'

# Copy what the checker reads (print/ and lists/) into a disposable site.
def disposable_site(site, temporary)
  %w[print lists].each { |directory| FileUtils.cp_r(File.join(site, directory), temporary) }
  temporary
end

# #282: an edition, download or link the sources call for is required even when
# its HTML is gone too. Each case removes one thing from a copy of the site.
list = Dir[File.join(source_root, '_lists', '*.md')].sort.map { |path| File.basename(path, '.md') }
                                                    .find { |slug| File.file?(File.join(source_root, 'lists', "#{slug}.pdf")) }
month = Dir[File.join(source_root, 'print', '*.pdf')].sort.map { |path| File.basename(path, '.pdf') }.last
abort 'No committed list PDF or monthly PDF to build the inventory cases from' unless list && month
unlink = lambda do |file, target|
  lambda do |root|
    path = File.join(root, file)
    document = Nokogiri::HTML(File.read(path, encoding: 'UTF-8'))
    links = document.css('a').select { |link| link['href'].to_s.end_with?(target) }
    abort "No link to #{target} in #{file}" if links.empty?
    links.each(&:remove)
    File.write(path, document.to_html)
  end
end
inventory_cases = [
  ['list PDF', ->(root) { File.delete(File.join(root, 'lists', "#{list}.pdf")) }, "missing list PDF: lists/#{list}.pdf"],
  ['list EPUB', ->(root) { File.delete(File.join(root, 'lists', "#{list}.epub")) }, "missing list EPUB: lists/#{list}.epub"],
  ['monthly PDF', ->(root) { File.delete(File.join(root, 'print', "#{month}.pdf")) }, "missing monthly PDF: print/#{month}.pdf"],
  ['monthly edition', ->(root) { FileUtils.rm_r(File.join(root, 'print', month)) },
   "missing monthly edition: print/#{month}/index.html"],
  ['monthly edition and its PDF', ->(root) { FileUtils.rm_r([File.join(root, 'print', month), File.join(root, 'print', "#{month}.pdf")]) },
   "missing monthly edition: print/#{month}/index.html"],
  ['list bundle', ->(root) { FileUtils.rm_r(File.join(root, 'lists', list, 'bundle')) },
   "missing list bundle: lists/#{list}/bundle/index.html"],
  ['list PDF link', unlink.call("lists/#{list}/index.html", "/lists/#{list}.pdf"),
   "lists/#{list}/index.html does not link lists/#{list}.pdf, which the source holds"],
  ['list EPUB link', unlink.call("lists/#{list}/index.html", "/lists/#{list}.epub"),
   "lists/#{list}/index.html does not link lists/#{list}.epub, which the source holds"],
  ['monthly PDF link', unlink.call('print/index.html', "/print/#{month}.pdf"),
   "print/index.html does not link print/#{month}.pdf, which the source holds"]
]
inventory_cases.each do |label, remove, expected|
  Dir.mktmpdir('onconsensus-edition-inventory-') do |temporary|
    copy = disposable_site(site, temporary)
    remove.call(copy)
    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, copy, '--source', source_root)
    unless !status.success? && stderr.include?('Edition inventory incomplete:') && stderr.include?(expected)
      abort "Removing the #{label} passed the inventory: #{stdout}#{stderr}"
    end
    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, copy)
    puts "[test_editions] PASS rejected a missing #{label}" +
         (status.success? ? ' (passes without --source, as before #282)' : '')
  end
end

# A download the source does not hold yet must not be linked, and /print/ must say so.
Dir.mktmpdir('onconsensus-edition-source-') do |unrendered|
  FileUtils.cp_r(%w[_posts _lists].map { |name| File.join(source_root, name) }, unrendered)
  %w[print lists].each do |directory|
    FileUtils.mkdir_p(File.join(unrendered, directory))
    Dir[File.join(source_root, directory, '*.{pdf,epub}')].each { |file| FileUtils.cp(file, File.join(unrendered, directory)) }
  end
  File.delete(File.join(unrendered, 'print', "#{month}.pdf"))
  Dir.mktmpdir('onconsensus-edition-inventory-') do |temporary|
    copy = disposable_site(site, temporary)
    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, copy, '--source', unrendered)
    unless !status.success? && stderr.include?("print/index.html links print/#{month}.pdf, which the source does not hold") &&
           stderr.include?("print/index.html lacks \"PDF not yet rendered\" for #{month}")
      abort "A link to an unrendered PDF passed the inventory: #{stdout}#{stderr}"
    end
    archive = File.join(copy, 'print', 'index.html')
    document = Nokogiri::HTML(File.read(archive, encoding: 'UTF-8'))
    link = document.css('a').find { |node| node['href'].to_s.end_with?("/print/#{month}.pdf") }
    link.replace(Nokogiri::HTML.fragment('<span class="print-edition__unavailable">PDF not yet rendered</span>'))
    File.write(archive, document.to_html)
    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, copy, '--source', unrendered)
    abort "An unlinked, noted unrendered PDF failed the inventory: #{stdout}#{stderr}" unless status.success?
  end
  puts '[test_editions] PASS an unrendered PDF is unlinked and noted'
end

cases = [
  ['print/*/index.html', '.broadsheet__section-body > p', 'broadsheet prose'],
  ['lists/*/bundle/index.html', '.list-bundle__article-body > p', 'reading-list prose'],
  ['lists/*/bundle/index.html', '.list-bundle__article-body td', 'table cell'],
  ['print/*/index.html', '.broadsheet__section-body > p', 'numeric sign', '−2 credits', '+2 credits'],
  ['print/*/index.html', '.broadsheet__section-body > p', 'decimal value', 'winning 12.', 'winning 1.2.']
]

# #278: one article more in the HTML than in the EPUB, as after an embargo lift.
Dir.mktmpdir('onconsensus-edition-chapters-') do |temporary|
  disposable_site(site, temporary)
  file = File.join(temporary, 'lists', list, 'bundle', 'index.html')
  document = Nokogiri::HTML(File.read(file))
  article = document.at_css('article') or abort "No article in lists/#{list}/bundle/index.html"
  article.add_next_sibling(article.dup)
  File.write(file, document.to_html)
  stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, temporary)
  unless !status.success? && stderr.include?('Incorrect chapter count in')
    abort "An HTML article without an EPUB chapter passed validation: #{stdout}#{stderr}"
  end
  puts '[test_editions] PASS rejected an article without an EPUB chapter'
end

cases.each do |pattern, selector, label, before, after|
  source = Dir[File.join(site, pattern)].sort.find do |file|
    Nokogiri::HTML(File.read(file)).css(selector).any? do |node|
      before.nil? || node.text.include?(before)
    end
  end
  abort "No #{label} fixture found" unless source
  Dir.mktmpdir('onconsensus-edition-regression-') do |temporary|
    disposable_site(site, temporary)
    file = File.join(temporary, source.delete_prefix(site + '/'))
    document = Nokogiri::HTML(File.read(file))
    headings = document.css('h2').map(&:text)
    block = document.css(selector).find { |node| before.nil? || node.text.include?(before) }
    if before
      block.content = block.text.sub(before, after)
    else
      block.content = "#{block.text} This editorial correction must appear in the downloaded edition."
    end
    abort 'Regression fixture changed a heading' unless document.css('h2').map(&:text) == headings
    File.write(file, document.to_html)

    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, temporary, '--source', source_root)
    unless !status.success? && stderr.include?('PDF content differs from the HTML edition:')
      abort "Stale #{label} passed validation: #{stdout}#{stderr}"
    end
    puts "[test_editions] PASS rejected stale #{label} with unchanged headings"
  end
end
