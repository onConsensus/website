#!/usr/bin/env ruby
# Run after Jekyll builds. Keep the actual downloadable bytes fixed while
# changing prose in a disposable copy, so a stale PDF regression is exercised.
require 'fileutils'
require 'nokogiri'
require 'open3'
require 'rbconfig'
require 'tmpdir'

site = File.expand_path(ARGV.fetch(0, '_site'))
checker = File.join(__dir__, 'check_editions.rb')
stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, site)
abort "Current editions failed validation: #{stdout}#{stderr}" unless status.success?
puts '[test_editions] PASS current downloadable editions'

cases = [
  ['print/*/index.html', '.broadsheet__section-body > p', 'broadsheet prose'],
  ['lists/*/bundle/index.html', '.list-bundle__article-body > p', 'reading-list prose'],
  ['lists/*/bundle/index.html', '.list-bundle__article-body td', 'table cell'],
  ['print/*/index.html', '.broadsheet__section-body > p', 'numeric sign', '−2 credits', '+2 credits'],
  ['print/*/index.html', '.broadsheet__section-body > p', 'decimal value', 'winning 12.', 'winning 1.2.']
]

cases.each do |pattern, selector, label, before, after|
  source = Dir[File.join(site, pattern)].sort.find do |file|
    Nokogiri::HTML(File.read(file)).css(selector).any? do |node|
      before.nil? || node.text.include?(before)
    end
  end
  abort "No #{label} fixture found" unless source
  Dir.mktmpdir('onconsensus-edition-regression-') do |temporary|
    %w[print lists].each do |directory|
      FileUtils.cp_r(File.join(site, directory), temporary)
    end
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

    stdout, stderr, status = Open3.capture3(RbConfig.ruby, checker, temporary)
    unless !status.success? && stderr.include?('PDF content differs from the HTML edition:')
      abort "Stale #{label} passed validation: #{stdout}#{stderr}"
    end
    puts "[test_editions] PASS rejected stale #{label} with unchanged headings"
  end
end
