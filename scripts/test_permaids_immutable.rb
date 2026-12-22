#!/usr/bin/env ruby
# Tests for check_permaids_immutable.rb in a temporary repository (#283, J4).
require 'fileutils'
require 'minitest/autorun'
require 'open3'
require 'tmpdir'
require 'yaml'

class PermaidBaselineTest < Minitest::Test
  IDS = { 'a' => 'oc:2026/0001', 'b' => 'oc:2026/0002' }.freeze

  def setup
    @root = Dir.mktmpdir('onconsensus-permaids-')
    %w[scripts _data _posts].each { |name| FileUtils.mkdir_p(File.join(@root, name)) }
    %w[check_permaids_immutable.rb build_permaids.rb].each do |name|
      FileUtils.cp(File.join(__dir__, name), File.join(@root, 'scripts', name))
    end
    git('init', '--quiet', '-b', 'main')
    @base = commit(IDS)
  end

  def teardown
    FileUtils.remove_entry(@root)
  end

  def git(*arguments)
    output, status = Open3.capture2e({ 'GIT_CONFIG_GLOBAL' => File::NULL, 'GIT_CONFIG_NOSYSTEM' => '1' }, 'git',
                                     '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', *arguments, chdir: @root)
    assert status.success?, output
    output.strip
  end

  def commit(ids)
    File.write(File.join(@root, '_data/permaids.yml'), ids.to_yaml)
    git('add', '-A')
    git('commit', '--quiet', '--allow-empty', '-m', 'ids')
    git('rev-parse', 'HEAD')
  end

  def check(before, base_ref: nil)
    output, status = Open3.capture2e({ 'GITHUB_EVENT_BEFORE' => before, 'GITHUB_BASE_REF' => base_ref },
                                     RbConfig.ruby, File.join(@root, 'scripts/check_permaids_immutable.rb'))
    [status.success?, output]
  end

  def test_a_rewrite_in_the_first_commit_of_a_push_fails
    changed = IDS.merge('a' => 'oc:2026/0009')
    commit(changed)
    commit(changed.merge('c' => 'oc:2026/0010'))
    success, output = check(@base)
    refute success, output
    assert_includes output, 'a: oc:2026/0001  ->  oc:2026/0009'
    assert check(nil).first, 'the first parent alone does not show it'
  end

  def test_append_only_pushes_pass
    commit(IDS.merge('c' => 'oc:2026/0003'))
    success, output = check(@base)
    assert success, output
    assert_includes output, '1 new permaid(s) appended: c'
  end

  def test_an_unreadable_supplied_baseline_fails
    success, output = check('f' * 40)
    refute success, output
    assert_includes output, 'the supplied baseline is unreadable'
    refute check(nil, base_ref: 'missing').first
  end

  def test_without_a_supplied_baseline_a_first_commit_is_skipped
    ['', '0' * 40, nil].each do |before|
      success, output = check(before)
      assert success, output
      assert_includes output, 'skipping drift check'
    end
  end
end
