# Transfer committed design work between two checkouts via a private attachment.
# Does not contact GitHub, create commits, or include commit messages.
require 'base64'
require 'open3'
require 'tmpdir'

def git(*args, data: '', env: {})
  stdout, stderr, status = Open3.capture3(env, 'git', *args, stdin_data: data, binmode: true)
  abort "git #{args.first} failed\n#{stderr}" unless status.success?
  stdout
end

def clean!
  abort 'Commit or set aside local changes first.' unless git('status', '--porcelain').empty?
end

begin
  command, arg, output = ARGV
  file = File.expand_path((command == 'export' ? output : arg).to_s)
  Dir.chdir(git('rev-parse', '--show-toplevel').chomp)
  case
  when command == 'export' && ARGV.length == 3
    clean!
    base = git('rev-parse', '--verify', '--end-of-options', "#{arg}^{commit}").strip
    git('merge-base', '--is-ancestor', base, 'HEAD')
    tree = git('rev-parse', 'HEAD^{tree}').strip
    diff = git('diff', '--binary', '--full-index', '--no-color', '--no-ext-diff',
               '--no-textconv', '--no-renames', '--src-prefix=a/', '--dst-prefix=b/', base, 'HEAD', '--')
    abort 'No changes to transfer.' if diff.empty?
    File.open(file, 'wx', 0o600) { |f| f.puts("design-transfer-v1", base, tree, Base64.encode64(diff)) }
    puts "Exported changes relative to #{base}. Attach privately after reviewing the diff."
  when %w[inspect apply].include?(command) && ARGV.length == 2
    fmt, base, tree, payload = File.binread(file).gsub("\r\n", "\n").split("\n", 4)
    oid = /\A[0-9a-f]{40}\z/
    abort 'Invalid attachment.' unless fmt == 'design-transfer-v1' && base =~ oid && tree =~ oid && payload
    diff = Base64.strict_decode64(payload.delete("\n"))
    git('cat-file', '-e', "#{base}^{commit}")
    Dir.mktmpdir do |dir|
      index = { 'GIT_INDEX_FILE' => File.join(dir, 'index') }
      git('read-tree', base, env: index)
      git('apply', '--cached', '--whitespace=nowarn', '-', env: index, data: diff)
      abort 'Tree mismatch. Request a fresh export.' unless git('write-tree', env: index).strip == tree
      puts "Verified original tree #{tree} at base #{base}."
      if command == 'inspect'
        print git('diff', '--cached', '--no-ext-diff', '--no-textconv', base, '--', env: index)
      else
        clean!
        branch = git('symbolic-ref', '--short', 'HEAD').strip
        abort 'Use a topic branch.' if %w[main master].include?(branch)
        git('merge-base', '--is-ancestor', base, 'HEAD')
        # Rehearse the three-way apply on the destination before staging it.
        git('read-tree', 'HEAD', env: index)
        git('apply', '--cached', '--3way', '--whitespace=nowarn', '-', env: index, data: diff)
        expected = git('write-tree', env: index).strip
        if expected == git('rev-parse', 'HEAD^{tree}').strip
          puts 'Already integrated. No files staged.'
        else
          git('apply', '--index', '--3way', '--whitespace=nowarn', '-', data: diff)
          abort 'Unexpected staged result. Inspect git status.' unless git('write-tree').strip == expected
          puts "Staged tree #{expected}. Review git diff --cached, build and test before committing."
        end
      end
    end
  else
    abort 'Usage: ruby scripts/design_transfer.rb export BASE FILE.txt | inspect FILE.txt | apply FILE.txt'
  end
rescue SystemCallError, ArgumentError => e
  abort e.message
end
