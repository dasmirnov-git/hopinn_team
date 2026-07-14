#!/usr/bin/env ruby

require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

LINTER = File.expand_path("../scripts/lint-hopinn-kb.rb", __dir__)

class HopinnKbLintTest < Minitest::Test
  def lint_with(files)
    Dir.mktmpdir("hopinn-kb-lint") do |root|
      files.each do |path, content|
        absolute_path = File.join(root, path)
        FileUtils.mkdir_p(File.dirname(absolute_path))
        File.write(absolute_path, content)
      end

      stdout, stderr, status = Open3.capture3("ruby", LINTER, root)
      return [stdout + stderr, status]
    end
  end

  def text_files(prefix, count)
    (1..count).to_h { |number| ["#{prefix}/material-#{number}.txt", "material #{number}"] }
  end

  def test_warns_about_thin_folder
    output, status = lint_with("01_Продукт/Спецификации/one.txt" => "one")

    assert status.success?, output
    assert_includes output, "WARN: 01_Продукт/Спецификации: generic folder contains only 1 meaningful file"
  end

  def test_five_similar_materials_need_no_size_finding
    output, status = lint_with(text_files("01_Продукт/Исследования", 5))

    assert status.success?, output
    refute_match(/(?:WARN|INFO): 01_Продукт\/Исследования: (?:contains only|contains 5|parent contains)/, output)
  end

  def test_three_materials_are_reported_as_possible_project_bundle
    output, status = lint_with(text_files("01_Продукт/Проект-А", 3))

    assert status.success?, output
    assert_includes output, "INFO: 01_Продукт/Проект-А: contains 3 meaningful files; retain only if they belong to one project"
  end

  def test_parent_with_ten_materials_makes_grouping_optional
    files = text_files("01_Продукт", 8).merge(text_files("01_Продукт/Исследования", 2))
    output, status = lint_with(files)

    assert status.success?, output
    assert_includes output, "INFO: 01_Продукт/Исследования: parent contains 10 meaningful files; this folder is permitted"
    refute_includes output, "WARN: 01_Продукт/Исследования: contains only"
  end

  def test_warns_about_excessive_nesting_and_single_child_container
    output, status = lint_with("01_Продукт/Результаты/Спецификации/one.txt" => "one")

    assert status.success?, output
    assert_includes output, "WARN: 01_Продукт/Результаты: single-child container"
    assert_includes output, "WARN: 01_Продукт/Результаты/Спецификации: nesting exceeds the default one thematic level"
  end

  def test_recognizes_self_contained_skill_bundle_exception
    files = {
      "13_AI_и_скиллы/traffic-analysis/SKILL.md" => "---\nname: traffic-analysis\ndescription: test\n---\n",
      "13_AI_и_скиллы/traffic-analysis/analyze.rb" => "puts :ok"
    }
    output, status = lint_with(files)

    assert status.success?, output
    assert_includes output, "INFO: 13_AI_и_скиллы/traffic-analysis: recognized self-contained skill bundle exception"
    refute_includes output, "WARN: 13_AI_и_скиллы/traffic-analysis: contains only"
  end
end
