#!/usr/bin/env ruby

require "date"
require "pathname"
require "yaml"

root = File.expand_path(ARGV[0] || ENV["HOPINN_KB_PATH"].to_s)

unless File.directory?(root)
  warn "Usage: #{File.basename($PROGRAM_NAME)} /absolute/path/to/Hopinn_ai_kb"
  exit 2
end

excluded_prefixes = [
  "90_Входящие/",
  "99_Архив/Публикации/",
  "99_Архив/Снимки/",
  ".git/",
  ".obsidian"
].freeze

required_fields = %w[id type domain status owner updated confidentiality].freeze
allowed_statuses = %w[draft working_artifact discussion current superseded archived].freeze
metadata_exceptions = %w[AGENTS.md CLAUDE.md].freeze

relative_files = Dir.glob("**/*", base: root, flags: File::FNM_DOTMATCH).select do |path|
  full_path = File.join(root, path)
  File.file?(full_path) && excluded_prefixes.none? { |prefix| path.start_with?(prefix) }
end

markdown_files = relative_files.select { |path| path.end_with?(".md") }
errors = []
warnings = []
ids = Hash.new { |hash, key| hash[key] = [] }

def frontmatter(text)
  return nil unless text.start_with?("---\n")

  closing = text.index("\n---\n", 4)
  return nil unless closing

  YAML.safe_load(
    text[4...closing],
    permitted_classes: [Date, Time],
    aliases: true
  ) || {}
rescue Psych::SyntaxError => error
  { "__yaml_error__" => error.message.lines.first.to_s.strip }
end

markdown_files.each do |path|
  text = File.read(File.join(root, path), encoding: "UTF-8")
  metadata = frontmatter(text)

  if metadata.nil?
    errors << "#{path}: missing YAML frontmatter" unless metadata_exceptions.include?(path)
    next
  end

  if metadata["__yaml_error__"]
    errors << "#{path}: invalid YAML frontmatter (#{metadata["__yaml_error__"]})"
    next
  end

  native_skill = File.basename(path) == "SKILL.md" && metadata.key?("name") && metadata.key?("description")
  next if native_skill

  required_fields.each do |field|
    errors << "#{path}: missing #{field}" unless metadata.key?(field) && !metadata[field].to_s.empty?
  end

  if metadata["status"] && !allowed_statuses.include?(metadata["status"].to_s)
    errors << "#{path}: unsupported status #{metadata["status"].inspect}"
  end

  ids[metadata["id"].to_s] << path if metadata["id"]
end

ids.each do |id, paths|
  errors << "duplicate id #{id}: #{paths.join(", ")}" if paths.length > 1
end

files_by_stem = Hash.new { |hash, key| hash[key] = [] }
relative_files.each do |path|
  stem = path.sub(/\.[^.\/]+\z/, "")
  files_by_stem[File.basename(stem)] << path
end

markdown_files.each do |path|
  text = File.read(File.join(root, path), encoding: "UTF-8")
  text.scan(/\[\[([^\]]+)\]\]/).flatten.each do |raw_target|
    target = raw_target.split("|", 2).first.split("#", 2).first.strip
    next if target.empty?

    candidates = []
    if target.include?("/")
      candidates << target
    else
      directory = File.dirname(path)
      candidates << File.join(directory, target) unless directory == "."
      candidates << target
      candidates.concat(files_by_stem[target])
    end

    expanded = candidates.flat_map do |candidate|
      File.extname(candidate).empty? ? [candidate, "#{candidate}.md"] : [candidate]
    end.uniq

    unless expanded.any? { |candidate| File.file?(File.join(root, candidate)) }
      errors << "#{path}: unresolved wikilink [[#{raw_target}]]"
    end
  end
end

relative_files.each do |path|
  warnings << "#{path}: technical noise" if File.basename(path) == ".DS_Store"
  errors << "#{path}: possible Google Drive conflict copy" if File.basename(path).match?(/conflict(?:ed)?/i)

  next unless path.end_with?(".md", ".txt", ".json", ".yaml", ".yml")

  text = File.read(File.join(root, path), encoding: "UTF-8")
  secret_patterns = [
    /(?<![A-Za-z0-9])sk-[A-Za-z0-9]{40,}(?![A-Za-z0-9])/,
    /(?<![A-Za-z0-9])sk-(?:proj|org|svcacct)-[A-Za-z0-9_-]{20,}/,
    /gh[pousr]_[A-Za-z0-9]{20,}/,
    /AIza[0-9A-Za-z_-]{30,}/,
    /-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----/
  ]
  errors << "#{path}: possible secret detected" if secret_patterns.any? { |pattern| text.match?(pattern) }
end

errors.uniq!
warnings.uniq!

puts "Hopinn KB lint"
puts "Root: #{root}"
puts "Checked: #{markdown_files.length} Markdown files, #{relative_files.length} files total"

warnings.each { |warning| puts "WARN: #{warning}" }
errors.each { |error| puts "ERROR: #{error}" }

if errors.empty?
  puts "RESULT: PASS (#{warnings.length} warnings)"
  exit 0
end

puts "RESULT: FAIL (#{errors.length} errors, #{warnings.length} warnings)"
exit 1
