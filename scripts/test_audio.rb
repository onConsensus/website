#!/usr/bin/env ruby
# A text revision must not keep advertising an older recording as current.
require 'digest'
require 'fileutils'
require 'minitest/autorun'
require 'open3'
require 'tmpdir'
require 'yaml'

class AudioRevisionTest < Minitest::Test
  def setup
    @root = Dir.mktmpdir('onconsensus-audio-test-')
    %w[scripts _posts _data audio].each { |dir| FileUtils.mkdir_p(File.join(@root, dir)) }
    FileUtils.cp(File.join(__dir__, 'build_audio.rb'), File.join(@root, 'scripts/build_audio.rb'))
    @slug = 'revision-example'
    File.write(File.join(@root, '_posts/2026-12-04-revision-example.md'),
               "---\ntitle: Example\n---\nCurrent article text.\n")
    @entry = {
      'url' => "/audio/#{@slug}.mp3",
      'hash' => Digest::SHA256.hexdigest('Current article text.'),
      'bytes' => 4,
      'duration' => '00:00:01'
    }
    File.binwrite(File.join(@root, 'audio', "#{@slug}.mp3"), 'test')
  end

  def teardown
    FileUtils.remove_entry(@root)
  end

  def generate
    File.write(File.join(@root, '_data/audio.yml'), { @slug => @entry }.to_yaml)
    output, status = Open3.capture2e(
      { 'PIPER_BIN' => File.join(@root, 'unavailable-piper'),
        'FFMPEG_BIN' => File.join(@root, 'unavailable-ffmpeg') },
      RbConfig.ruby, File.join(@root, 'scripts/build_audio.rb')
    )
    assert status.success?, output
    YAML.safe_load_file(File.join(@root, '_data/audio.yml'))
  end

  def test_unchanged_existing_narration_remains_available
    assert_equal @entry, generate.fetch(@slug)
  end

  def test_revised_text_omits_earlier_narration
    @entry['hash'] = Digest::SHA256.hexdigest('Earlier article text.')
    refute generate.key?(@slug)
    assert File.exist?(File.join(@root, 'audio', "#{@slug}.mp3")), 'Existing recording should remain intact'
  end

  def test_missing_recording_is_not_advertised
    File.unlink(File.join(@root, 'audio', "#{@slug}.mp3"))
    refute generate.key?(@slug)
  end
end
