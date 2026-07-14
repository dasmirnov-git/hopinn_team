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
navigation_files = %w[00_CONTEXT.md INDEX.md LOG.md EXTERNAL_LINKS.md].freeze
generic_folders = %w[Источники Решения Результаты Спецификации].freeze

relative_files = Dir.glob("**/*", base: root, flags: File::FNM_DOTMATCH).select do |path|
  full_path = File.join(root, path)
  File.file?(full_path) && excluded_prefixes.none? { |prefix| path.start_with?(prefix) }
end

markdown_files = relative_files.select { |path| path.end_with?(".md") }
errors = []
warnings = []
infos = []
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

def visible_directory?(path)
  !File.basename(path).start_with?(".")
end

def meaningful_file?(path, navigation_files)
  basename = File.basename(path)
  !basename.start_with?(".") && !navigation_files.include?(basename)
end

def meaningful_files_under(root, relative_directory, navigation_files)
  absolute_directory = File.join(root, relative_directory)
  Dir.glob("**/*", base: absolute_directory, flags: File::FNM_DOTMATCH).map do |path|
    full_path = File.join(absolute_directory, path)
    next unless File.file?(full_path)
    next unless meaningful_file?(path, navigation_files)

    File.join(relative_directory, path)
  end.compact
end

def file_count_label(count)
  "#{count} meaningful #{count == 1 ? "file" : "files"}"
end

def self_contained_technical_bundle?(root, relative_directory)
  File.file?(File.join(root, relative_directory, "SKILL.md"))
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

direction_names = Dir.children(root).select do |name|
  File.directory?(File.join(root, name)) && name.match?(/\A(?:00|0[1-9]|1[0-3])_/)
end.sort

direction_names.each do |direction|
  direction_files = meaningful_files_under(root, direction, navigation_files)
  if direction_files.length >= 10
    infos << "#{direction}: contains #{file_count_label(direction_files.length)}; thematic grouping may help but is not required"
  end

  directories = Dir.glob("**/*", base: File.join(root, direction), flags: File::FNM_DOTMATCH).map do |path|
    full_path = File.join(root, direction, path)
    next unless File.directory?(full_path)
    next unless path.split(File::SEPARATOR).all? { |part| visible_directory?(part) }

    File.join(direction, path)
  end.compact

  directories.each do |directory|
    relative_to_direction = Pathname.new(directory).relative_path_from(Pathname.new(direction)).to_s
    depth = Pathname.new(relative_to_direction).each_filename.count
    files = meaningful_files_under(root, directory, navigation_files)
    parent = File.dirname(directory)
    parent_files = meaningful_files_under(root, parent, navigation_files)
    direct_child_directories = Dir.children(File.join(root, directory)).select do |name|
      full_path = File.join(root, directory, name)
      File.directory?(full_path) && visible_directory?(name)
    end
    direct_meaningful_files = Dir.children(File.join(root, directory)).count do |name|
      full_path = File.join(root, directory, name)
      File.file?(full_path) && meaningful_file?(name, navigation_files)
    end

    if files.empty?
      warnings << "#{directory}: empty content folder; do not create folders for future use"
      next
    end

    if depth > 1
      warnings << "#{directory}: nesting exceeds the default one thematic level below a direction; review whether the parent layer is necessary"
    end

    if direct_meaningful_files.zero? && direct_child_directories.length == 1
      warnings << "#{directory}: single-child container; flatten unless an approved exception requires the extra layer"
    end

    folder_name = File.basename(directory)
    if self_contained_technical_bundle?(root, directory)
      infos << "#{directory}: recognized self-contained skill bundle exception; review only the surrounding folder layers"
    elsif files.length < 5 && parent_files.length >= 10
      infos << "#{directory}: parent contains #{file_count_label(parent_files.length)}; this folder is permitted if it improves scanning, not required"
    elsif generic_folders.include?(folder_name) && files.length < 5
      warnings << "#{directory}: generic folder contains only #{file_count_label(files.length)}; flatten or replace it with a justified subject/project folder"
    elsif files.length <= 2
      warnings << "#{directory}: contains only #{file_count_label(files.length)}; flatten unless a documented exception applies"
    elsif files.length <= 4
      infos << "#{directory}: contains #{file_count_label(files.length)}; retain only if they belong to one project, otherwise wait for 5 similar materials"
    end
  end
end

errors.uniq!
warnings.uniq!
infos.uniq!

puts "Hopinn KB lint"
puts "Root: #{root}"
puts "Checked: #{markdown_files.length} Markdown files, #{relative_files.length} files total"

infos.each { |info| puts "INFO: #{info}" }
warnings.each { |warning| puts "WARN: #{warning}" }
errors.each { |error| puts "ERROR: #{error}" }

if errors.empty?
  puts "RESULT: PASS (#{warnings.length} warnings, #{infos.length} info)"
  exit 0
end

puts "RESULT: FAIL (#{errors.length} errors, #{warnings.length} warnings, #{infos.length} info)"
exit 1
