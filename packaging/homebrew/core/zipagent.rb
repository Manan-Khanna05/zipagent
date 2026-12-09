# For homebrew-core, which takes only formulae built from source, and only
# once the repository and the homepage are 30 days old (2026-11-23). Only
# the command line tool: the desktop app stays a cask in Manan-Khanna05/tap. No
# `za` symlink: homebrew-core's `za` formula already owns bin/za. Checked
# with `brew audit --strict --online`, `brew style`, a source build and
# `brew test` (Homebrew 7.0.11, 2026-10-30).
class Zipagent < Formula
  desc "Extract huge archives in place, needing free space only for the contents"
  homepage "https://zipagent.dev"
  url "https://github.com/Manan-Khanna05/zipagent/archive/refs/tags/v0.1.14.tar.gz"
  sha256 "0ae917bbd33d470431ca53449d615c430cad538365f2fad3f1189c3fbec8fe14"
  license any_of: ["MIT", "Apache-2.0"]
  head "https://github.com/Manan-Khanna05/zipagent.git", branch: "main"

  depends_on "rust" => :build

  deny_network_access!

  def fetch
    system "cargo", "fetch", *std_cargo_fetch_args
  end

  def install
    system "cargo", "install", *std_cargo_args(path: "crates/cli")

    generate_completions_from_executable(bin/"zipagent", "completions")
    (man1/"zipagent.1").write Utils.safe_popen_read(bin/"zipagent", "man")
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/zipagent --version")

    # A real extraction: the file comes out and the archive is gone.
    (testpath/"hello.txt").write "hatched\n"
    system "tar", "-cf", "test.tar", "hello.txt"
    rm "hello.txt"
    system bin/"zipagent", "extract", "--yes", "--keep-free", "0", "test.tar"
    assert_equal "hatched\n", (testpath/"test/hello.txt").read
    refute_path_exists testpath/"test.tar"
  end
end
